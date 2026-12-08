# -*- coding: utf-8 -*-
"""IrriGIS: barra com três botões (Novo projeto, Ligar rede, Exportar CSV)."""
import os
import uuid

from qgis.core import (Qgis, QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsDistanceArea,
                       QgsFeature, QgsGeometry, QgsMapLayerProxyModel, QgsPointXY,
                       QgsProject, QgsSettings, QgsSpatialIndex)
from qgis.gui import QgsMapLayerComboBox, QgsProjectionSelectionDialog
from qgis.PyQt.QtCore import QVariant
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import (QAction, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                                 QFormLayout, QInputDialog, QLabel, QMessageBox)

from . import camadas
from .exportar import escrever_csv
from .laterais import conexoes, gerar as gerar_laterais_geom
from .limpeza import NoInfo, limpar as limpar_nos
from .rede import (No, Trecho, ligar, TIPO_ENTRADA, TIPO_CAPTACAO, TIPO_BOMBA, REDE_DERIVACAO,
                   REDE_LATERAL)
from . import setores as regras_setor
from . import curvas

MENU = "IrriGIS"


def _valor(v):
    """Converte o NULL do QGIS em None."""
    if v is None:
        return None
    if isinstance(v, QVariant) and v.isNull():
        return None
    try:
        from qgis.core import NULL
        if v == NULL:
            return None
    except Exception:
        pass
    return v


def _poligonos(camada, campo, crs, ctx, elipsoide):
    """Índice dos polígonos da camada (no CRS dos trechos) e a área de cada um em hectares.
    Devolve (função geometria -> valor do campo, mudanças de área para gravar)."""
    if camada is None:
        return (lambda geom: None), {}
    lista = []
    idx = QgsSpatialIndex()
    transf = QgsCoordinateTransform(camada.crs(), crs, ctx)
    da = QgsDistanceArea()
    da.setSourceCrs(camada.crs(), ctx)
    da.setEllipsoid(elipsoide)
    i_area = camada.fields().indexOf("area_ha")
    mudancas = {}
    for f in camada.getFeatures():
        g = QgsGeometry(f.geometry())
        if g.isEmpty():
            continue
        if i_area >= 0:
            mudancas[f.id()] = {i_area: da.measureArea(f.geometry()) / 10000.0}
        g.transform(transf)
        lista.append((_valor(f[campo]), g))
        ff = QgsFeature(len(lista) - 1)
        ff.setGeometry(g)
        idx.addFeature(ff)

    def em(geom):
        for k in idx.intersects(geom.boundingBox()):
            valor, g = lista[k]
            if g.intersects(geom):
                return valor
        return None
    return em, mudancas


def _plantio(camada, talhao_em, crs, ctx, elipsoide):
    """Comprimento de cada linha de plantio e o talhão onde ela está."""
    da = QgsDistanceArea()
    da.setSourceCrs(camada.crs(), ctx)
    da.setEllipsoid(elipsoide)
    transf = QgsCoordinateTransform(camada.crs(), crs, ctx)
    i_comp, i_tal = camada.fields().indexOf("comprimento_m"), camada.fields().indexOf("talhao")
    mudancas = {}
    for f in camada.getFeatures():
        g = f.geometry()
        if g.isEmpty():
            continue
        m = {i_comp: da.measureLength(g)}
        if i_tal >= 0:
            gg = QgsGeometry(g)
            gg.transform(transf)
            meio = gg.interpolate(gg.length() / 2.0)
            m[i_tal] = talhao_em(meio) if not meio.isEmpty() else None
        mudancas[f.id()] = m
    return mudancas


DO_TALHAO = ("cultura", "espac_linhas_m", "espac_plantas_m")


def emissor_para_setor(lset, ltal):
    """Projetos até a 0.8: os dados do emissor e da lateral estavam no talhão. Copia para cada
    setor que ainda não tem nenhum deles os do talhão onde o setor está. Devolve quantos setores."""
    if lset is None or ltal is None:
        return 0
    pares = [(t, s) for t, s in camadas.EMISSOR_TALHAO_SETOR.items()
             if ltal.fields().indexOf(t) >= 0 and lset.fields().indexOf(s) >= 0]
    if not pares:
        return 0
    transf = QgsCoordinateTransform(lset.crs(), ltal.crs(), QgsProject.instance().transformContext())
    talhoes = [(QgsGeometry(f.geometry()), {s: _valor(f[t]) for t, s in pares}) for f in ltal.getFeatures()
               if not f.geometry().isEmpty()]
    mud = {}
    for f in lset.getFeatures():
        if any(_valor(f[s]) is not None for _t, s in pares) or f.geometry().isEmpty():
            continue
        g = QgsGeometry(f.geometry())
        g.transform(transf)
        p = g.pointOnSurface()
        for gt, dados in talhoes:
            if gt.intersects(p):
                m = {lset.fields().indexOf(s): v for s, v in dados.items() if v is not None}
                if m:
                    mud[f.id()] = m
                break
    if mud and lset.dataProvider().changeAttributeValues(mud):
        lset.reload()
        return len(mud)
    return 0


def _novo_id():
    return uuid.uuid4().hex[:8]


class IrriGIS:
    def __init__(self, iface):
        self.iface = iface
        self.acoes = []
        self.barra = None

    # ------------------------------------------------------------------ interface
    def initGui(self):
        pasta = os.path.join(os.path.dirname(__file__), "icones")

        def proprio(nome):
            return QIcon(os.path.join(pasta, nome))

        def do_qgis(nome):
            return QgsApplication.getThemeIcon(nome)

        # caixa de texto vazia aparece vazia, sem a palavra NULL (Joelmir, 08/12/2026)
        try:
            QgsApplication.setNullRepresentation("")
        except Exception:
            pass
        self.barra = self.iface.addToolBar("IrriGIS")
        self.barra.setObjectName("IrriGIS")
        for texto, dica, funcao, icone, na_barra in (
            ("Novo projeto", "Criar o arquivo .gpkg com as camadas do IrriGIS", self.novo_projeto,
             proprio("novo.svg"), True),
            ("Abrir projeto", "Abrir um .gpkg do IrriGIS já existente", self.abrir_projeto,
             proprio("abrir.svg"), False),
            ("Ligar rede", "Ligar as pontas dos trechos, orientar a rede a partir da entrada, "
                           "medir comprimentos e áreas e ler as cotas do MDE", self.ligar_rede,
             proprio("ligar.svg"), True),
            ("Atualizar projeto", "Recalcular o que vem do desenho sem mexer na rede: talhão de cada linha de "
                                  "plantio, setor de nós e trechos, comprimentos e áreas",
             self.atualizar_projeto, do_qgis("/mActionRefresh.svg"), True),
            ("Desenhar trecho", "Ativar a camada Trechos e a ferramenta de desenho",
             lambda: self.desenhar("trechos"), proprio("des_trecho.svg"), True),
            ("Desenhar nó", "Ativar a camada Nós e a ferramenta de desenho",
             lambda: self.desenhar("nos"), proprio("des_no.svg"), True),
            ("Desenhar setor", "Ativar a camada Setores e a ferramenta de desenho",
             lambda: self.desenhar("setores"), proprio("des_setor.svg"), True),
            ("Desenhar talhão", "Ativar a camada Talhões e a ferramenta de desenho",
             lambda: self.desenhar("talhoes"), proprio("des_talhao.svg"), True),
            ("Desenhar linha de plantio", "Ativar a camada Linhas de plantio e a ferramenta de desenho",
             lambda: self.desenhar("plantio"), proprio("des_plantio.svg"), True),
            ("Gerar laterais", "Criar as laterais (Linha lateral) a partir das linhas de plantio: estica cada "
                               "linha até a derivação e divide a derivação no ponto de encontro",
             self.gerar_laterais, proprio("laterais.svg"), True),
            ("Exportar CSV", "Exportar os dados em CSV para a planilha de cálculo", self.exportar_csv,
             proprio("exportar.svg"), True),
            ("Curvas de nível", "Gerar curvas de nível do MDE dentro dos talhões", self.curvas_nivel,
             proprio("curvas.svg"), False),
            ("Folha ABNT", "Montar a prancha do desenho em folha no padrão ABNT", self.folha_abnt,
             proprio("folha.svg"), False),
        ):
            a = QAction(icone, texto, self.iface.mainWindow())
            a.setToolTip(dica)
            a.triggered.connect(funcao)
            if na_barra and texto in ("Desenhar trecho", "Gerar laterais"):
                self.barra.addSeparator()   # ferramentas de desenho num bloco à parte
            if na_barra:
                self.barra.addAction(a)
            self.iface.addPluginToMenu(MENU, a)
            self.acoes.append(a)
        # ao abrir um projeto, a linha de plantio volta a pegar o talhão sozinha
        QgsProject.instance().readProject.connect(self._vincular)
        self._vincular()

    def _vincular(self, *_):
        try:
            camadas.vincular_talhao(camadas.achar("plantio"), camadas.achar("talhoes"), camadas.achar("setores"))
            for chave in camadas.ORDEM_CAMADAS:
                camadas.estilo_em_dia(camadas.achar(chave), chave)
                camadas.formulario_em_dia(camadas.achar(chave), chave)
            emissor_para_setor(camadas.achar("setores"), camadas.achar("talhoes"))
        except Exception:
            pass

    def unload(self):
        try:
            QgsProject.instance().readProject.disconnect(self._vincular)
        except Exception:
            pass
        for a in self.acoes:
            self.iface.removePluginMenu(MENU, a)
        self.acoes = []
        if self.barra is not None:
            self.barra.deleteLater()
            self.barra = None

    def _msg(self, texto, nivel=Qgis.Info):
        dur = 6 if nivel in (Qgis.Info, Qgis.Success) else 0
        self.iface.messageBar().pushMessage("IrriGIS", texto, nivel, dur)

    def _camadas(self):
        c = {k: camadas.achar(k) for k in camadas.ORDEM_CAMADAS}
        faltam = [camadas.ESQUEMA[k]["titulo"] for k in camadas.OBRIGATORIAS if c[k] is None]
        if faltam:
            QMessageBox.warning(self.iface.mainWindow(), "IrriGIS",
                                "Não achei a(s) camada(s): " + ", ".join(faltam)
                                + ".\nUse Novo projeto ou abra o .gpkg do IrriGIS.")
            return None
        for v in [x for x in c.values() if x is not None]:
            if v.isEditable():
                if v.isModified():
                    QMessageBox.warning(self.iface.mainWindow(), "IrriGIS",
                                        f"A camada {v.name()} tem edições não salvas.\n"
                                        "Salve as edições (ou descarte) e tente de novo.")
                    return None
                v.commitChanges()
        camadas.vincular_talhao(c.get("plantio"), c.get("talhoes"), c.get("setores"))
        # versões até 0.5.11 marcavam a bomba como "Entrada": vira Bomba
        lnos = c.get("nos")
        i_tipo = lnos.fields().indexOf("tipo") if lnos is not None else -1
        if i_tipo >= 0:
            velhos = {f.id(): {i_tipo: TIPO_BOMBA} for f in lnos.getFeatures() if _valor(f["tipo"]) == TIPO_ENTRADA}
            if velhos and lnos.dataProvider().changeAttributeValues(velhos):
                lnos.reload()
        for chave in camadas.ORDEM_CAMADAS:
            camadas.estilo_em_dia(c.get(chave), chave)
            camadas.formulario_em_dia(c.get(chave), chave)
        emissor_para_setor(c.get("setores"), c.get("talhoes"))
        return c

    # ------------------------------------------------------------------ novo projeto
    def novo_projeto(self):
        s = QgsSettings()
        pasta = s.value("irrigis/pasta", os.path.expanduser("~"))
        caminho, _ = QFileDialog.getSaveFileName(self.iface.mainWindow(), "Onde salvar o projeto IrriGIS",
                                                 os.path.join(pasta, "rede_irrigacao.gpkg"), "GeoPackage (*.gpkg)")
        if not caminho:
            return
        if not caminho.lower().endswith(".gpkg"):
            caminho += ".gpkg"
        s.setValue("irrigis/pasta", os.path.dirname(caminho))

        crs = QgsProject.instance().crs()
        if not crs.isValid() or crs.isGeographic():
            dlg = QgsProjectionSelectionDialog(self.iface.mainWindow())
            dlg.setWindowTitle("Escolha um sistema em metros (ex.: SIRGAS 2000 / UTM da sua zona)")
            dlg.setCrs(QgsCoordinateReferenceSystem("EPSG:31985"))
            if not dlg.exec_():
                return
            crs = dlg.crs()
            if crs.isGeographic():
                QMessageBox.warning(self.iface.mainWindow(), "IrriGIS",
                                    "O sistema escolhido está em graus. Escolha um em metros (UTM).")
                return
        erro = camadas.criar_geopackage(caminho, crs)
        if erro:
            QMessageBox.critical(self.iface.mainWindow(), "IrriGIS", "Não consegui criar o arquivo:\n" + erro)
            return
        _, erro = camadas.carregar(caminho)
        if erro:
            QMessageBox.critical(self.iface.mainWindow(), "IrriGIS", erro)
            return
        self._msg("Projeto criado. Desenhe a rede a partir da captação: marque um nó como Captação e outro como Bomba.", Qgis.Success)

    def abrir_projeto(self):
        s = QgsSettings()
        caminho, _ = QFileDialog.getOpenFileName(self.iface.mainWindow(), "Abrir projeto IrriGIS",
                                                 s.value("irrigis/pasta", ""), "GeoPackage (*.gpkg)")
        if not caminho:
            return
        s.setValue("irrigis/pasta", os.path.dirname(caminho))
        _, erro = camadas.carregar(caminho)
        if erro:
            QMessageBox.warning(self.iface.mainWindow(), "IrriGIS", erro)

    def desenhar(self, chave):
        camada = camadas.achar(chave)
        if camada is None:
            QMessageBox.information(self.iface.mainWindow(), "IrriGIS",
                                    "Crie ou abra um projeto primeiro (Novo projeto ou Abrir projeto).")
            return
        self.iface.setActiveLayer(camada)
        if not camada.isEditable():
            camada.startEditing()
        self.iface.actionAddFeature().trigger()

    def folha_abnt(self):
        from .layout import PAPERS, create_layout
        win = self.iface.mainWindow()
        titulo, ok = QInputDialog.getText(win, "Folha ABNT", "Título da prancha:")
        if not ok or not titulo:
            return
        autor, ok = QInputDialog.getText(win, "Folha ABNT", "Autor:", text=QgsSettings().value("irrigis/autor", ""))
        if not ok:
            return
        QgsSettings().setValue("irrigis/autor", autor)
        folha, ok = QInputDialog.getItem(win, "Folha ABNT", "Tamanho da folha:", list(PAPERS), 0, False)
        if ok:
            create_layout(self.iface, titulo, autor, folha)

    # ------------------------------------------------------------------ curvas de nível
    def curvas_nivel(self):
        win = self.iface.mainWindow()
        ltal = camadas.achar("talhoes")
        if ltal is None or not any(not f.geometry().isEmpty() for f in ltal.getFeatures()):
            QMessageBox.critical(win, "IrriGIS", "Não há talhão desenhado.\n"
                                 "As curvas de nível são geradas só dentro dos talhões: desenhe pelo menos um talhão.")
            return
        if ltal.isEditable() and ltal.isModified():
            QMessageBox.warning(win, "IrriGIS", "A camada Talhões tem edições não salvas. Salve e tente de novo.")
            return
        s = QgsSettings()
        dlg = QDialog(win)
        dlg.setWindowTitle("Curvas de nível")
        form = QFormLayout(dlg)
        mde = QgsMapLayerComboBox()
        mde.setFilters(QgsMapLayerProxyModel.RasterLayer)
        id_mde = s.value("irrigis/mde", "")
        if id_mde and QgsProject.instance().mapLayer(id_mde):
            mde.setLayer(QgsProject.instance().mapLayer(id_mde))
        intervalo = QDoubleSpinBox()
        intervalo.setDecimals(2)
        intervalo.setRange(0.1, 100.0)
        intervalo.setSingleStep(0.5)
        intervalo.setSuffix(" m")
        intervalo.setValue(1.0)
        form.addRow(QLabel("Modelo de elevação (MDE)"), mde)
        form.addRow(QLabel("Intervalo entre as curvas"), intervalo)
        form.addRow(QLabel("As curvas são geradas só dentro dos talhões e substituem as anteriores."))
        b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        b.accepted.connect(dlg.accept)
        b.rejected.connect(dlg.reject)
        form.addRow(b)
        if dlg.exec_() != QDialog.Accepted:
            return
        if mde.currentLayer() is None:
            QMessageBox.critical(win, "IrriGIS", "Escolha o raster do MDE.")
            return
        s.setValue("irrigis/mde", mde.currentLayer().id())
        gpkg = ltal.source().split("|")[0]
        r = curvas.gerar(ltal, mde.currentLayer(), intervalo.value(), gpkg)
        if r["erro"]:
            QMessageBox.critical(win, "IrriGIS", r["erro"])
            return
        curvas.carregar(gpkg)
        texto = f"{r['n']} curvas de nível geradas nos talhões, a cada {intervalo.value():g} m."
        if r["cota_min"] is not None:
            texto += f" Na região dos talhões, cotas de {r['cota_min']:.1f} a {r['cota_max']:.1f} m (desnível de {r['cota_max'] - r['cota_min']:.1f} m)."
        if r["parcial"]:
            texto += " Parte dos talhões fica fora do MDE e ficou sem curvas."
        pixel_m = r["pixel"] * (111320.0 if mde.currentLayer().crs().isGeographic() else 1.0)
        if intervalo.value() < 1.0 and pixel_m >= 10:
            texto += (f" Atenção: o MDE tem pixel de {pixel_m:.0f} m; com intervalo menor que 1 m as curvas "
                      "podem mostrar ruído do MDE, e não o relevo.")
            self._msg(texto, Qgis.Warning)
        elif r["n"] == 0:
            self._msg(texto + " O terreno é plano demais para esse intervalo: tente um intervalo menor.", Qgis.Warning)
        else:
            self._msg(texto, Qgis.Success)

    # ------------------------------------------------------------------ ligar rede
    def _pedir_opcoes(self):
        s = QgsSettings()
        dlg = QDialog(self.iface.mainWindow())
        dlg.setWindowTitle("Ligar rede")
        form = QFormLayout(dlg)
        tol = QDoubleSpinBox()
        tol.setDecimals(2)
        tol.setRange(0.01, 50.0)
        tol.setSuffix(" m")
        tol.setValue(float(s.value("irrigis/tolerancia", 0.5)))
        mde = QgsMapLayerComboBox()
        mde.setFilters(QgsMapLayerProxyModel.RasterLayer)
        mde.setAllowEmptyLayer(True)
        mde.setLayer(None)
        id_mde = s.value("irrigis/mde", "")
        if id_mde and QgsProject.instance().mapLayer(id_mde):
            mde.setLayer(QgsProject.instance().mapLayer(id_mde))
        form.addRow(QLabel("Distância para juntar pontas"), tol)
        form.addRow(QLabel("Modelo de elevação (opcional)"), mde)
        form.addRow(QLabel("As cotas digitadas à mão não são trocadas pelo MDE."))
        b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        b.accepted.connect(dlg.accept)
        b.rejected.connect(dlg.reject)
        form.addRow(b)
        if dlg.exec_() != QDialog.Accepted:
            return None
        s.setValue("irrigis/tolerancia", tol.value())
        s.setValue("irrigis/mde", mde.currentLayer().id() if mde.currentLayer() else "")
        return tol.value(), mde.currentLayer()

    def _conectar_laterais(self, ltre, tol_m=0.5):
        """Onde uma lateral toca uma derivação (na ponta ou no meio dela), corta a derivação e, se
        for o caso, a lateral, para nascer um nó ali. O corte da derivação é provisório: serve às
        regras de secundária e de aparar, e a limpeza de nós une os pedaços de novo (derivação
        inteira, Joelmir, 08/12/2026). Devolve (nº de laterais cortadas, ok)."""
        lat, der, feicoes = {}, {}, {}
        for f in ltre.getFeatures():
            rede = _valor(f["rede"])
            if rede not in (REDE_LATERAL, REDE_DERIVACAO) or f.geometry().isEmpty():
                continue
            g = f.geometry()
            partes = g.asMultiPolyline() if g.isMultipart() else [g.asPolyline()]
            if len(partes) != 1 or len(partes[0]) < 2:
                continue
            chave = f.id()
            (lat if rede == REDE_LATERAL else der)[chave] = [(v.x(), v.y()) for v in partes[0]]
            feicoes[chave] = f
        if not lat or not der:
            return 0, True
        tol = tol_m / 111320.0 if ltre.crs().isGeographic() else tol_m
        div_d, div_l = conexoes(lat, der, tol)
        campos = ltre.fields()
        novos, mudar_geom = [], {}
        for div in (div_d, div_l):
            for fid, partes in div.items():
                f = feicoes[fid]
                mudar_geom[fid] = QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in partes[0]])
                for parte in partes[1:]:
                    nf = QgsFeature(campos)
                    nf.setAttributes(f.attributes())
                    if "fid" in campos.names():
                        nf["fid"] = None
                    nf["id"] = _novo_id()
                    for k in ("no_montante", "no_jusante", "trecho_montante", "nivel", "ordem",
                              "cota_montante_m", "cota_jusante_m"):
                        nf[k] = None
                    nf.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in parte]))
                    novos.append(nf)
        if not novos:
            return 0, True
        # primeiro grava as partes novas; só se deu certo encurta os trechos originais
        ok = ltre.dataProvider().addFeatures(novos)[0]
        if ok:
            ok = ltre.dataProvider().changeGeometryValues(mudar_geom)
        ltre.reload()
        return sum(len(p) - 1 for p in div_l.values()), ok

    def _linhas(self, ltre):
        """Trechos de uma parte só: fid -> (vértices, rede), e as feições."""
        linhas, feicoes = {}, {}
        for f in ltre.getFeatures():
            g = f.geometry()
            if g.isEmpty():
                continue
            partes = g.asMultiPolyline() if g.isMultipart() else [g.asPolyline()]
            if len(partes) != 1 or len(partes[0]) < 2:
                continue
            linhas[f.id()] = ([(v.x(), v.y()) for v in partes[0]], _valor(f["rede"]))
            feicoes[f.id()] = f
        return linhas, feicoes

    def _gravar_divisoes(self, ltre, feicoes, div):
        """Grava as partes de cada trecho dividido: a primeira fica no trecho, as outras viram
        trechos novos com os mesmos atributos. Devolve (nº de partes novas, ok)."""
        campos = ltre.fields()
        novos, mudar_geom = [], {}
        for fid, partes in div.items():
            f = feicoes[fid]
            mudar_geom[fid] = QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in partes[0]])
            for parte in partes[1:]:
                nf = QgsFeature(campos)
                nf.setAttributes(f.attributes())
                if "fid" in campos.names():
                    nf["fid"] = None
                nf["id"] = _novo_id()
                for k in ("no_montante", "no_jusante", "trecho_montante", "nivel", "ordem",
                          "cota_montante_m", "cota_jusante_m"):
                    if campos.indexOf(k) >= 0:
                        nf[k] = None
                nf.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in parte]))
                novos.append(nf)
        if not novos:
            return 0, True
        ok = ltre.dataProvider().addFeatures(novos)[0]
        if ok:
            ok = ltre.dataProvider().changeGeometryValues(mudar_geom)
        ltre.reload()
        return len(novos), ok

    def _nos_desenhados(self, lnos, ltre):
        """Pontos (no sistema dos trechos) dos nós desenhados à mão com tipo escolhido
        (captação, bomba, filtro, registro...), que cortam o trecho onde estão."""
        if lnos is None:
            return []
        automaticos = (None, "", "Ponta", "Passagem", "Junção")
        tem_origem = lnos.fields().indexOf("origem") >= 0
        conv = QgsCoordinateTransform(lnos.crs(), ltre.crs(), QgsProject.instance().transformContext())
        pts = []
        for f in lnos.getFeatures():
            if f.geometry().isEmpty() or _valor(f["tipo"]) in automaticos:
                continue
            if tem_origem and _valor(f["origem"]) == "Gerado":
                continue
            p = conv.transform(f.geometry().asPoint())
            pts.append((p.x(), p.y()))
        return pts

    def _ligar_redes(self, ltre, tol_m=0.5, lnos=None):
        """Corta a principal onde uma secundária ou derivação encosta (cavalete) e a secundária
        onde uma derivação encosta; depois apara a derivação que passa da última lateral.
        Também troca para Secundária o trecho entre o cavalete e a primeira lateral.
        Devolve (nº de cortes, nº de trechos que viraram secundária, nº de pedaços aparados, ok)."""
        tol = tol_m / 111320.0 if ltre.crs().isGeographic() else tol_m
        linhas, feicoes = self._linhas(ltre)
        # nó desenhado no meio de um trecho (bomba, filtro, registro...): corta o trecho ali
        n_cortes, ok = self._gravar_divisoes(
            ltre, feicoes, regras_setor.cortes_por_nos(linhas, self._nos_desenhados(lnos, ltre), tol))
        if not ok:
            return n_cortes, 0, 0, False
        linhas, feicoes = self._linhas(ltre)
        n, ok = self._gravar_divisoes(ltre, feicoes, regras_setor.cortes_por_pontas(linhas, tol))
        n_cortes += n
        if not ok:
            return n_cortes, 0, 0, False
        linhas, _f = self._linhas(ltre)
        virar = regras_setor.virar_secundaria(linhas, tol)
        if virar:
            i_rede = ltre.fields().indexOf("rede")
            ok = ltre.dataProvider().changeAttributeValues({fid: {i_rede: "Secundária"} for fid in virar})
            ltre.reload()
            if not ok:
                return n_cortes, 0, 0, False
            linhas, _f = self._linhas(ltre)
        apagar = regras_setor.aparar(linhas, tol)
        if apagar:
            ok = ltre.dataProvider().deleteFeatures(apagar)
            ltre.reload()
        return n_cortes, len(virar), len(apagar), ok

    def _setor_trechos(self, ltre, setor_em, tol_m=0.5):
        """Setor de cada trecho (fid -> setor) pelas regras de setores.py, e avisos."""
        tol = tol_m / 111320.0 if ltre.crs().isGeographic() else tol_m
        dados = {}
        for f in ltre.getFeatures():
            g = f.geometry()
            if g.isEmpty():
                continue
            partes = g.asMultiPolyline() if g.isMultipart() else [g.asPolyline()]
            meio = g.interpolate(g.length() / 2.0)
            dados[f.id()] = ([(v.x(), v.y()) for v in partes[0]] if partes else [], _valor(f["rede"]),
                             setor_em(meio) if not meio.isEmpty() else None)
        return regras_setor.herdar(dados, tol)

    def _limpar_nos(self, lnos, ltre, tol_m=0.5):
        """Une trechos iguais em nós de passagem gerados e trata nós sem conexão (ver limpeza.py).
        Devolve (frase para o resumo ou "", ok)."""
        ctx = QgsProject.instance().transformContext()
        crs = ltre.crs()
        tol = tol_m / 111320.0 if crs.isGeographic() else tol_m
        para_trechos = QgsCoordinateTransform(lnos.crs(), crs, ctx)
        nos, fid_no = [], {}
        for f in lnos.getFeatures():
            if f.geometry().isEmpty():
                continue
            nid = _valor(f["id"]) or f"fid{f.id()}"
            origem = _valor(f["origem"]) if lnos.fields().indexOf("origem") >= 0 else None
            if origem:
                gerado = origem == "Gerado"
            else:  # nós de versões antigas: gerado é o de tipo automático, sem nome nem observação
                gerado = (_valor(f["tipo"]) in (None, "Ponta", "Passagem", "Junção")
                          and not _valor(f["nome"]) and not _valor(f["obs"]))
            p = para_trechos.transform(f.geometry().asPoint())
            nos.append(NoInfo(nid, p.x(), p.y(), gerado))
            fid_no[nid] = f
        trechos, fid_tre = {}, {}
        for f in ltre.getFeatures():
            g = f.geometry()
            if g.isEmpty():
                continue
            partes = g.asMultiPolyline() if g.isMultipart() else [g.asPolyline()]
            partes = [p for p in partes if len(p) >= 2]
            if not partes:
                continue
            chave = tuple(_valor(f[k]) for k in ("rede", "material", "diametro_mm", "pn", "ref_tubo"))
            # trecho com várias partes: o Ligar rede liga só a primeira (e avisa). Aqui ela também conta,
            # senão os nós dele ficam com zero conexões (vermelho); mas ele nunca é unido a outro,
            # para não perder as outras partes
            if len(partes) > 1:
                chave = (chave[0], "várias partes", f.id())
            trechos[f.id()] = ([(v.x(), v.y()) for v in partes[0]], chave)
            fid_tre[f.id()] = f
        r = limpar_nos(nos, trechos, tol)

        ok = True
        frases = []
        apagar_nos = [fid_no[n].id() for u in r.unir for n in u[3]]
        if r.unir:
            ok &= ltre.dataProvider().changeGeometryValues(
                {fica: QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in verts]) for fica, verts, _a, _n in r.unir})
            if ok:
                ok &= ltre.dataProvider().deleteFeatures([t for u in r.unir for t in u[2]])
            if apagar_nos:
                frases.append(f"{len(apagar_nos)} nós de passagem sobrando foram tirados e os trechos unidos.")
            if r.derivacoes_unidas:
                frases.append("Derivações mantidas inteiras: as laterais saem do meio delas "
                              f"({r.derivacoes_unidas} junções).")
        if r.soltos_gerados:
            resp = QMessageBox.question(
                self.iface.mainWindow(), "IrriGIS",
                f"{len(r.soltos_gerados)} nó(s) criados pelo IrriGIS estão sem nenhum trecho ligado "
                "(círculo vermelho no mapa).\n\nApagar esses nós?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if resp == QMessageBox.Yes:
                apagar_nos += [fid_no[n].id() for n in r.soltos_gerados]
                frases.append(f"{len(r.soltos_gerados)} nós sem conexão apagados.")
            else:
                frases.append(f"{len(r.soltos_gerados)} nós gerados estão sem conexão (em vermelho).")
        if r.soltos_desenhados:
            frases.append(f"{len(r.soltos_desenhados)} nós desenhados estão sem conexão (em vermelho): "
                          + ", ".join(r.soltos_desenhados[:5]) + ("…" if len(r.soltos_desenhados) > 5 else "") + ".")
        i_con = lnos.fields().indexOf("conexoes")
        if ok and i_con >= 0:
            ok &= lnos.dataProvider().changeAttributeValues(
                {fid_no[n].id(): {i_con: k} for n, k in r.conexoes.items() if fid_no[n].id() not in apagar_nos})
        if ok and apagar_nos:
            ok &= lnos.dataProvider().deleteFeatures(apagar_nos)
        lnos.reload()
        ltre.reload()
        return " ".join(frases), ok

    def ligar_rede(self):
        c = self._camadas()
        if c is None:
            return
        opcoes = self._pedir_opcoes()
        if opcoes is None:
            return
        tol_m, mde = opcoes
        lnos, ltre, lset = c["nos"], c["trechos"], c["setores"]
        cortes_lat, ok_lat = self._conectar_laterais(ltre, tol_m)
        if not ok_lat:
            QMessageBox.critical(self.iface.mainWindow(), "IrriGIS",
                                 "Não consegui dividir as derivações onde as laterais encostam. "
                                 "Confira se o arquivo .gpkg não está aberto em outro programa.")
            return
        cortes_red, viraram, aparados, ok_red = self._ligar_redes(ltre, tol_m, lnos)
        if not ok_red:
            QMessageBox.critical(self.iface.mainWindow(), "IrriGIS",
                                 "Não consegui cortar ou aparar as linhas. "
                                 "Confira se o arquivo .gpkg não está aberto em outro programa.")
            return
        frase_nos, ok_nos = self._limpar_nos(lnos, ltre, tol_m)
        if not ok_nos:
            QMessageBox.critical(self.iface.mainWindow(), "IrriGIS",
                                 "Não consegui limpar os nós. Confira se o arquivo .gpkg não está aberto em outro programa.")
            return
        proj = QgsProject.instance()
        ctx = proj.transformContext()
        crs = ltre.crs()
        tol = tol_m / 111320.0 if crs.isGeographic() else tol_m
        para_trechos = QgsCoordinateTransform(lnos.crs(), crs, ctx)
        para_nos = QgsCoordinateTransform(crs, lnos.crs(), ctx)

        da = QgsDistanceArea()
        da.setSourceCrs(crs, ctx)
        da.setEllipsoid(proj.ellipsoid() if proj.ellipsoid() not in ("", "NONE") else "GRS80")

        avisos = []
        # --- nós desenhados
        fid_no = {}
        nos = []
        mudancas_nos = {}
        i_id_no = lnos.fields().indexOf("id")
        for f in lnos.getFeatures():
            if f.geometry().isEmpty():
                continue
            nid = _valor(f["id"])
            if not nid:
                nid = _novo_id()
                mudancas_nos.setdefault(f.id(), {})[i_id_no] = nid
            if nid in fid_no:
                avisos.append(f"Dois nós com o mesmo identificador {nid}; o segundo recebeu outro.")
                nid = _novo_id()
                mudancas_nos.setdefault(f.id(), {})[i_id_no] = nid
            p = para_trechos.transform(f.geometry().asPoint())
            nos.append(No(nid, p.x(), p.y(), _valor(f["tipo"]) or ""))
            fid_no[nid] = f.id()

        # --- trechos desenhados
        trechos = []
        fid_tre = {}
        mudancas_tre = {}
        geom_tre = {}
        i_id_tre = ltre.fields().indexOf("id")
        for f in ltre.getFeatures():
            g = f.geometry()
            if g.isEmpty():
                continue
            partes = g.asMultiPolyline() if g.isMultipart() else [g.asPolyline()]
            partes = [p for p in partes if len(p) >= 2]
            if not partes:
                continue
            tid = _valor(f["id"])
            if not tid or tid in fid_tre:
                tid = _novo_id()
                mudancas_tre.setdefault(f.id(), {})[i_id_tre] = tid
            if len(partes) > 1:
                avisos.append(f"Trecho {tid} tem {len(partes)} partes; só a primeira foi ligada. Separe as partes.")
            linha = partes[0]
            trechos.append(Trecho(tid, (linha[0].x(), linha[0].y()), (linha[-1].x(), linha[-1].y()),
                                  [(v.x(), v.y()) for v in linha[1:-1]], _valor(f["rede"]) or ""))
            fid_tre[tid] = f.id()
            geom_tre[tid] = QgsGeometry.fromPolylineXY(linha)

        if not any(n.tipo in (TIPO_CAPTACAO, TIPO_BOMBA) for n in nos):
            QMessageBox.warning(self.iface.mainWindow(), "IrriGIS",
                                "Nenhum nó está marcado como Captação.\n"
                                "A rede começa na captação: desenhe um nó nela e escolha o tipo Captação. "
                                "Depois desenhe a sucção até o nó da Bomba.")
            return
        # captação: vale a cota do nível da água ou a Cota (m) digitada à mão (a do MDE é a do terreno)
        if lnos.fields().indexOf("nivel_agua_m") >= 0:
            for f in lnos.getFeatures():
                if (_valor(f["tipo"]) == TIPO_CAPTACAO and _valor(f["nivel_agua_m"]) is None
                        and not (_valor(f["cota_m"]) is not None and _valor(f["cota_origem"]) == "Digitada")):
                    avisos.append(f"Captação {_valor(f['id']) or f.id()}: digite a cota do nível da água (m) "
                                  "no formulário do nó (a cota do MDE é a do terreno, não a da água).")

        r = ligar(nos, trechos, tol, _novo_id)
        avisos.extend(r.avisos)

        # --- setores e talhões: área de cada um e "em qual polígono está" para nós, trechos e plantio
        setor_em, mud_set = _poligonos(lset, "num_setor", crs, ctx, da.ellipsoid())
        talhao_em, mud_tal = _poligonos(c.get("talhoes"), "id", crs, ctx, da.ellipsoid())

        # --- cota pelo MDE
        amostrar = None
        if mde is not None:
            prov = mde.dataProvider()
            para_mde = QgsCoordinateTransform(crs, mde.crs(), ctx)

            def amostrar(x, y):
                try:
                    v, ok = prov.sample(para_mde.transform(QgsPointXY(x, y)), 1)
                except Exception:
                    return None
                return float(v) if ok and v == v else None

        flds = lnos.fields()
        i_tipo, i_cota, i_orig, i_set = (flds.indexOf("tipo"), flds.indexOf("cota_m"),
                                         flds.indexOf("cota_origem"), flds.indexOf("setor"))
        cota_no = {}
        novos = []
        atuais = {f.id(): f for f in lnos.getFeatures()}
        # trechos ligados em cada nó (nó novo vinha sem esse número e não ficava vermelho quando devia)
        i_con = flds.indexOf("conexoes")
        # conta as pontas de trecho a até a tolerância do nó (ligado ou não à captação)
        celula = {}
        for t in trechos:
            for p in (t.inicio, t.fim):
                celula.setdefault((int(p[0] // tol), int(p[1] // tol)), []).append(p)
        grau = {}
        for n in r.nos.values():
            cx, cy = int(n.x // tol), int(n.y // tol)
            grau[n.id] = sum(1 for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                             for p in celula.get((cx + dx, cy + dy), [])
                             if (p[0] - n.x) ** 2 + (p[1] - n.y) ** 2 <= tol * tol)
        setor_tre, avisos_setor = self._setor_trechos(ltre, setor_em, tol_m)
        avisos.extend(avisos_setor)
        rede_t = {t.id: t.rede for t in trechos}
        setor_no = regras_setor.setor_dos_nos(
            {n.id: (n.tipo, setor_em(QgsGeometry.fromPointXY(QgsPointXY(n.x, n.y)))) for n in r.nos.values()},
            [(rede_t.get(tid), setor_tre.get(fid), r.trechos[tid].no_montante, r.trechos[tid].no_jusante)
             for tid, fid in fid_tre.items() if tid in r.trechos])
        sem_cota = 0
        for n in r.nos.values():
            f = atuais.get(fid_no[n.id]) if not n.novo else None
            cota = _valor(f["cota_m"]) if f is not None else None
            origem = _valor(f["cota_origem"]) if f is not None else None
            if amostrar is not None and (cota is None or origem == "MDE"):
                v = amostrar(n.x, n.y)
                if v is not None:
                    cota, origem = v, "MDE"
            if cota is None:
                sem_cota += 1
            cota_no[n.id] = cota
            setor = setor_no.get(n.id)
            if n.novo:
                nf = QgsFeature(flds)
                nf.setGeometry(QgsGeometry.fromPointXY(para_nos.transform(QgsPointXY(n.x, n.y))))
                nf["id"] = n.id
                nf["tipo"] = n.tipo or None
                nf["cota_m"] = cota
                nf["cota_origem"] = origem
                nf["setor"] = setor
                if i_con >= 0:
                    nf["conexoes"] = grau.get(n.id, 0)
                if flds.indexOf("origem") >= 0:
                    nf["origem"] = "Gerado"
                novos.append(nf)
            else:
                m = mudancas_nos.setdefault(fid_no[n.id], {})
                m[i_tipo] = n.tipo or None
                m[i_cota] = cota
                m[i_orig] = origem
                m[i_set] = setor
                if i_con >= 0:
                    m[i_con] = grau.get(n.id, 0)

        tf = ltre.fields()
        col = {k: tf.indexOf(k) for k in ("setor", "comprimento_m", "no_montante", "no_jusante", "trecho_montante",
                                          "nivel", "ordem", "cota_montante_m", "cota_jusante_m", "dist_montante_m")}
        # ponta ligada a um nó a até a tolerância dele: a ponta vai para cima do nó, para o
        # desenho mostrar a ligação que a rede já fez (mexe no máximo a tolerância)
        mover = {}
        for tid, fid in fid_tre.items():
            tl = r.trechos.get(tid)
            if not tl or not tl.no_montante or not tl.no_jusante:
                continue
            ini, fim = (tl.no_jusante, tl.no_montante) if tl.invertido else (tl.no_montante, tl.no_jusante)
            linha = geom_tre[tid].asPolyline()
            mudou = False
            for pos, nid in ((0, ini), (-1, fim)):
                n = r.nos.get(nid)
                if n is not None and (abs(linha[pos].x() - n.x) > 1e-9 or abs(linha[pos].y() - n.y) > 1e-9):
                    linha[pos] = QgsPointXY(n.x, n.y)
                    mudou = True
            if mudou:
                geom_tre[tid] = QgsGeometry.fromPolylineXY(linha)
                mover[fid] = geom_tre[tid]
        comp = {tid: da.measureLength(g) for tid, g in geom_tre.items()}
        for tid, fid in fid_tre.items():
            g = geom_tre[tid]
            tl = r.trechos.get(tid)
            m = mudancas_tre.setdefault(fid, {})
            m[col["comprimento_m"]] = comp[tid]
            if col["dist_montante_m"] >= 0:
                m[col["dist_montante_m"]] = (tl.frac_montante * comp[tl.trecho_montante]
                                             if tl and tl.frac_montante is not None
                                             and tl.trecho_montante in comp else None)
            m[col["setor"]] = setor_tre.get(fid)
            m[col["no_montante"]] = tl.no_montante if tl else None
            m[col["no_jusante"]] = tl.no_jusante if tl else None
            m[col["trecho_montante"]] = tl.trecho_montante if tl else None
            m[col["nivel"]] = tl.nivel if tl else None
            m[col["ordem"]] = tl.ordem if tl else None
            m[col["cota_montante_m"]] = cota_no.get(tl.no_montante) if tl and tl.no_montante else None
            m[col["cota_jusante_m"]] = cota_no.get(tl.no_jusante) if tl and tl.no_jusante else None

        ok = True
        ok &= lnos.dataProvider().changeAttributeValues(mudancas_nos)
        if novos:
            ok &= lnos.dataProvider().addFeatures(novos)[0]
        ok &= ltre.dataProvider().changeAttributeValues(mudancas_tre)
        if mover:
            ok &= ltre.dataProvider().changeGeometryValues(mover)
        if mud_set:
            ok &= lset.dataProvider().changeAttributeValues(mud_set)
        if mud_tal:
            ok &= c["talhoes"].dataProvider().changeAttributeValues(mud_tal)
        lpla = c.get("plantio")
        if lpla is not None:
            ok &= lpla.dataProvider().changeAttributeValues(_plantio(lpla, talhao_em, crs, ctx, da.ellipsoid()))
        for camada in [x for x in c.values() if x is not None]:
            camada.reload()
            camada.triggerRepaint()
        if not ok:
            QMessageBox.critical(self.iface.mainWindow(), "IrriGIS",
                                 "Alguma gravação falhou. Confira se o arquivo .gpkg não está aberto em outro programa.")
            return

        ligados = sum(1 for t in r.trechos.values() if t.no_montante)
        resumo = (f"{ligados} de {len(trechos)} trechos ligados ao início da rede; {len(novos)} nós criados nas pontas.")
        if cortes_lat:
            resumo += f" {cortes_lat} laterais cortadas onde cruzam a derivação."
        if cortes_red:
            resumo += f" {cortes_red} cortes onde um nó ou uma secundária/derivação encosta no meio de um trecho."
        if viraram:
            resumo += f" {viraram} trechos entre cavalete e derivação passaram a Secundária."
        if mover:
            resumo += f" {len(mover)} pontas levadas para cima do nó onde se ligam."
        if aparados:
            resumo += f" {aparados} pedaços de derivação depois da última lateral foram aparados."
        if frase_nos:
            resumo += " " + frase_nos
        if sem_cota:
            resumo += f"\n{sem_cota} nós sem cota (digite a cota ou escolha um MDE)."
        if avisos:
            caixa = QMessageBox(QMessageBox.Warning, "IrriGIS",
                                resumo + f"\n\n{len(avisos)} aviso(s). Veja os detalhes.", QMessageBox.Ok,
                                self.iface.mainWindow())
            caixa.setDetailedText("\n".join(avisos))
            caixa.exec_()
        else:
            self._msg(resumo.replace("\n", " "), Qgis.Success)

    # ------------------------------------------------------------------ atualizar projeto
    def atualizar_projeto(self):
        """Talhão das linhas de plantio, setor de nós e trechos, comprimentos e áreas.
        Não liga a rede nem mexe em cotas: serve, por exemplo, depois de desenhar um talhão
        por cima de linhas de plantio que já existiam."""
        c = self._camadas()
        if c is None:
            return
        lnos, ltre = c["nos"], c["trechos"]
        tol_m = float(QgsSettings().value("irrigis/tolerancia", 0.5))
        cortes_lat, ok_lat = self._conectar_laterais(ltre, tol_m)
        if not ok_lat:
            QMessageBox.critical(self.iface.mainWindow(), "IrriGIS",
                                 "Não consegui dividir as derivações onde as laterais encostam. "
                                 "Confira se o arquivo .gpkg não está aberto em outro programa.")
            return
        cortes_red, viraram, aparados, ok_red = self._ligar_redes(ltre, tol_m, lnos)
        if not ok_red:
            QMessageBox.critical(self.iface.mainWindow(), "IrriGIS",
                                 "Não consegui cortar ou aparar as linhas. "
                                 "Confira se o arquivo .gpkg não está aberto em outro programa.")
            return
        frase_nos, ok_nos = self._limpar_nos(lnos, ltre, tol_m)
        if not ok_nos:
            QMessageBox.critical(self.iface.mainWindow(), "IrriGIS",
                                 "Não consegui limpar os nós. Confira se o arquivo .gpkg não está aberto em outro programa.")
            return
        proj = QgsProject.instance()
        ctx = proj.transformContext()
        crs = ltre.crs()
        elipsoide = proj.ellipsoid() if proj.ellipsoid() not in ("", "NONE") else "GRS80"
        da = QgsDistanceArea()
        da.setSourceCrs(crs, ctx)
        da.setEllipsoid(elipsoide)
        setor_em, mud_set = _poligonos(c.get("setores"), "num_setor", crs, ctx, elipsoide)
        talhao_em, mud_tal = _poligonos(c.get("talhoes"), "id", crs, ctx, elipsoide)

        col_set, col_comp = ltre.fields().indexOf("setor"), ltre.fields().indexOf("comprimento_m")
        setor_tre, avisos_setor = self._setor_trechos(ltre, setor_em, tol_m)
        mud_tre = {}
        ligacoes = []
        for f in ltre.getFeatures():
            g = f.geometry()
            if g.isEmpty():
                continue
            mud_tre[f.id()] = {col_comp: da.measureLength(g), col_set: setor_tre.get(f.id())}
            ligacoes.append((_valor(f["rede"]), setor_tre.get(f.id()), _valor(f["no_montante"]),
                             _valor(f["no_jusante"])))
        para_trechos = QgsCoordinateTransform(lnos.crs(), crs, ctx)
        i_set = lnos.fields().indexOf("setor")
        dados_nos, fid_no = {}, {}
        for f in lnos.getFeatures():
            if f.geometry().isEmpty():
                continue
            g = QgsGeometry(f.geometry())
            g.transform(para_trechos)
            chave = _valor(f["id"]) or f"fid{f.id()}"
            dados_nos[chave] = (_valor(f["tipo"]), setor_em(g))
            fid_no[chave] = f.id()
        setor_no = regras_setor.setor_dos_nos(dados_nos, ligacoes)
        mud_nos = {fid_no[k]: {i_set: v} for k, v in setor_no.items()}

        ok = True
        ok &= lnos.dataProvider().changeAttributeValues(mud_nos) if mud_nos else True
        ok &= ltre.dataProvider().changeAttributeValues(mud_tre) if mud_tre else True
        if mud_set:
            ok &= c["setores"].dataProvider().changeAttributeValues(mud_set)
        if mud_tal:
            ok &= c["talhoes"].dataProvider().changeAttributeValues(mud_tal)
        lpla = c.get("plantio")
        mud_pla = _plantio(lpla, talhao_em, crs, ctx, elipsoide) if lpla is not None else {}
        if mud_pla:
            ok &= lpla.dataProvider().changeAttributeValues(mud_pla)
        for camada in [x for x in c.values() if x is not None]:
            camada.reload()
            camada.triggerRepaint()
        if not ok:
            QMessageBox.critical(self.iface.mainWindow(), "IrriGIS",
                                 "Alguma gravação falhou. Confira se o arquivo .gpkg não está aberto em outro programa.")
            return
        i_tal = lpla.fields().indexOf("talhao") if lpla is not None else -1
        sem_talhao = sum(1 for m in mud_pla.values() if m.get(i_tal) is None)
        resumo = (f"Projeto atualizado: {len(mud_pla)} linhas de plantio, {len(mud_tre)} trechos, "
                  f"{len(mud_nos)} nós, {len(mud_set)} setores e {len(mud_tal)} talhões.")
        if cortes_lat:
            resumo += f" {cortes_lat} laterais cortadas onde cruzam a derivação."
        if cortes_red:
            resumo += f" {cortes_red} cortes onde um nó ou uma secundária/derivação encosta no meio de um trecho."
        if viraram:
            resumo += f" {viraram} trechos entre cavalete e derivação passaram a Secundária."
        if aparados:
            resumo += f" {aparados} pedaços de derivação depois da última lateral foram aparados."
        if frase_nos:
            resumo += " " + frase_nos
        if avisos_setor:
            resumo += " " + " ".join(avisos_setor)
        if sem_talhao:
            self._msg(resumo + f" {sem_talhao} linhas de plantio estão fora de qualquer talhão.", Qgis.Warning)
        else:
            self._msg(resumo, Qgis.Success)

    # ------------------------------------------------------------------ gerar laterais
    def _pedir_laterais(self):
        s = QgsSettings()
        dlg = QDialog(self.iface.mainWindow())
        dlg.setWindowTitle("Gerar laterais")
        form = QFormLayout(dlg)
        dist = QDoubleSpinBox()
        dist.setRange(0.1, 200.0)
        dist.setSuffix(" m")
        dist.setValue(float(s.value("irrigis/lat_dist", 5.0)))
        tol = QDoubleSpinBox()
        tol.setDecimals(2)
        tol.setRange(0.01, 10.0)
        tol.setSuffix(" m")
        tol.setValue(float(s.value("irrigis/lat_tol", 0.5)))
        form.addRow(QLabel("Distância máxima da linha de plantio até a derivação"), dist)
        form.addRow(QLabel("Juntar encontros mais próximos que (laterais dos dois lados)"), tol)
        form.addRow(QLabel("Cada linha de plantio vira uma lateral (rede Linha lateral); se cruza a derivação no meio,\n"
                           "vira duas, uma de cada lado. A derivação é dividida\n"
                           "no ponto de encontro. Linhas que já viraram lateral são puladas. Depois, use Ligar rede."))
        b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        b.accepted.connect(dlg.accept)
        b.rejected.connect(dlg.reject)
        form.addRow(b)
        if dlg.exec_() != QDialog.Accepted:
            return None
        s.setValue("irrigis/lat_dist", dist.value())
        s.setValue("irrigis/lat_tol", tol.value())
        return dist.value(), tol.value()

    def gerar_laterais(self):
        c = self._camadas()
        if c is None:
            return
        lpla, ltre = c.get("plantio"), c["trechos"]
        if lpla is None:
            QMessageBox.warning(self.iface.mainWindow(), "IrriGIS", "Não achei a camada Linhas de plantio.")
            return
        opcoes = self._pedir_laterais()
        if opcoes is None:
            return
        dist_max, tol = opcoes
        ctx = QgsProject.instance().transformContext()
        crs = ltre.crs()
        if crs.isGeographic():
            QMessageBox.warning(self.iface.mainWindow(), "IrriGIS",
                                "A camada Trechos está em graus. Use um sistema em metros (UTM).")
            return
        para_trechos = QgsCoordinateTransform(lpla.crs(), crs, ctx)

        existentes = {_valor(f["id"]) for f in ltre.getFeatures()}
        derivacoes, fid_der, avisos = {}, {}, []
        for f in ltre.getFeatures():
            g = f.geometry()
            if g.isEmpty() or _valor(f["rede"]) != REDE_DERIVACAO:  # laterais só nascem em derivação
                continue
            partes = g.asMultiPolyline() if g.isMultipart() else [g.asPolyline()]
            partes = [p for p in partes if len(p) >= 2]
            tid = _valor(f["id"])
            if len(partes) != 1 or not tid:
                avisos.append(f"Trecho {tid or f.id()}: sem id ou com mais de uma parte; não foi usado como derivação.")
                continue
            derivacoes[tid] = [(v.x(), v.y()) for v in partes[0]]
            fid_der[tid] = f
        plantio, puladas = [], 0
        for f in lpla.getFeatures():
            g = f.geometry()
            pid = _valor(f["id"])
            if g.isEmpty() or not pid:
                continue
            if "L" + str(pid) in existentes:
                puladas += 1
                continue
            g = QgsGeometry(g)
            g.transform(para_trechos)
            partes = g.asMultiPolyline() if g.isMultipart() else [g.asPolyline()]
            if partes and len(partes[0]) >= 2:
                plantio.append((pid, [(v.x(), v.y()) for v in partes[0]]))
        if not plantio:
            self._msg(f"Nenhuma linha de plantio nova para virar lateral ({puladas} já viraram).", Qgis.Warning)
            return
        if not derivacoes:
            QMessageBox.warning(self.iface.mainWindow(), "IrriGIS",
                                "Não há trechos de Derivação para receber as laterais.\n"
                                "Laterais só se ligam em derivação: marque a rede desses trechos como Derivação.")
            return

        r = gerar_laterais_geom(plantio, derivacoes, dist_max, tol)
        avisos.extend(r.avisos)
        campos = ltre.fields()
        novos, mudar_geom, ok = [], {}, True
        for tid, partes in r.divisoes.items():
            f = fid_der[tid]
            mudar_geom[f.id()] = QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in partes[0]])
            for parte in partes[1:]:
                nf = QgsFeature(campos)
                nf.setAttributes(f.attributes())
                if "fid" in campos.names():
                    nf["fid"] = None  # o GeoPackage numera sozinho; repetir o fid da derivação faz a gravação falhar
                nf["id"] = _novo_id()
                for k in ("no_montante", "no_jusante", "trecho_montante", "nivel", "ordem",
                          "cota_montante_m", "cota_jusante_m"):
                    nf[k] = None
                nf.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in parte]))
                novos.append(nf)
        for lid, pid, vertices in r.laterais:
            nf = QgsFeature(campos)
            nf["id"] = lid
            nf["rede"] = "Linha lateral"
            nf["obs"] = f"Gerada da linha de plantio {pid}"
            nf.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in vertices]))
            novos.append(nf)
        # primeiro grava as partes novas; só se deu certo encurta a derivação (nunca fica só a 1ª parte)
        ok &= ltre.dataProvider().addFeatures(novos)[0] if novos else True
        if ok and mudar_geom:
            ok &= ltre.dataProvider().changeGeometryValues(mudar_geom)
        ltre.reload()
        ltre.triggerRepaint()
        if not ok:
            QMessageBox.critical(self.iface.mainWindow(), "IrriGIS",
                                 "Alguma gravação falhou. Confira se o arquivo .gpkg não está aberto em outro programa.")
            return
        resumo = (f"{len(r.laterais)} laterais criadas; {len(r.divisoes)} derivações divididas "
                  f"({sum(len(p) - 1 for p in r.divisoes.values())} cortes). Agora use Ligar rede.")
        if puladas:
            resumo += f" {puladas} linhas já tinham lateral."
        if avisos:
            caixa = QMessageBox(QMessageBox.Warning, "IrriGIS", resumo + f"\n\n{len(avisos)} aviso(s). Veja os detalhes.",
                                QMessageBox.Ok, self.iface.mainWindow())
            caixa.setDetailedText("\n".join(avisos))
            caixa.exec_()
        else:
            self._msg(resumo, Qgis.Success)

    # ------------------------------------------------------------------ exportar
    def exportar_csv(self):
        c = self._camadas()
        if c is None:
            return
        lnos, ltre = c["nos"], c["trechos"]
        trechos = [f for f in ltre.getFeatures()]
        if trechos and all(_valor(f["ordem"]) is None for f in trechos):
            QMessageBox.information(self.iface.mainWindow(), "IrriGIS",
                                    "A rede ainda não foi ligada. Clique em Ligar rede antes de exportar.")
            return
        s = QgsSettings()
        pasta = QFileDialog.getExistingDirectory(self.iface.mainWindow(), "Pasta para os arquivos CSV",
                                                 s.value("irrigis/pasta_csv", s.value("irrigis/pasta", "")))
        if not pasta:
            return
        s.setValue("irrigis/pasta_csv", pasta)

        def linhas(camada, extra=None):
            nomes = camada.fields().names()
            out = []
            for f in camada.getFeatures():
                d = {k: _valor(f[k]) for k in nomes}
                if extra:
                    d.update(extra(f))
                out.append(d)
            return out

        colunas_t = [(k, a) for k, _t, a, _o in camadas.ESQUEMA["trechos"]["campos"]]
        ord_t = ["ordem", "id", "rede", "setor", "trecho_montante", "dist_montante_m", "no_montante", "no_jusante", "nivel",
                 "comprimento_m", "cota_montante_m", "cota_jusante_m", "vazao_lh", "ref_tubo", "material", "diametro_mm",
                 "pn", "obs"]
        colunas_t = sorted(colunas_t, key=lambda c: ord_t.index(c[0]) if c[0] in ord_t else len(ord_t))
        lt = linhas(ltre)
        lt.sort(key=lambda d: (d.get("ordem") is None, d.get("ordem") or 0))

        def xy(f):
            p = f.geometry().asPoint() if not f.geometry().isEmpty() else None
            return {"x": p.x() if p else None, "y": p.y() if p else None}
        colunas_n = [(k, a) for k, _t, a, _o in camadas.ESQUEMA["nos"]["campos"]] + [("x", "X"), ("y", "Y")]
        ln = linhas(lnos, xy)
        ln.sort(key=lambda d: ({TIPO_CAPTACAO: 0, TIPO_BOMBA: 1}.get(d.get("tipo"), 2), str(d.get("id"))))

        arquivos = [("irrigis_trechos.csv", colunas_t, lt), ("irrigis_nos.csv", colunas_n, ln)]
        extras = []
        for chave, nome, ordem in (("setores", "irrigis_setores.csv", "num_setor"),
                                   ("talhoes", "irrigis_talhoes.csv", "id"),
                                   ("plantio", "irrigis_plantio.csv", "id")):
            camada = c.get(chave)
            if camada is None:
                continue
            cols = [(k, a) for k, _t, a, _o in camadas.ESQUEMA[chave]["campos"]]
            dados = linhas(camada)
            if chave == "plantio":
                # cultura e espaçamentos são dados do talhão: o CSV da linha traz os do talhão dela
                ltal = c.get("talhoes")
                do_talhao = {}
                if ltal is not None:
                    for f in ltal.getFeatures():
                        do_talhao[_valor(f["id"])] = {k: _valor(f[k]) for k in DO_TALHAO}
                for d in dados:
                    d.update(do_talhao.get(d.get("talhao"), {}))
                i = [k for k, _a in cols].index("talhao") + 1
                cols = cols[:i] + [("cultura", "Cultura (do talhão)"),
                                   ("espac_linhas_m", "Espaçamento entre linhas (m) (do talhão)"),
                                   ("espac_plantas_m", "Espaçamento entre plantas (m) (do talhão)")] + cols[i:]
            if chave == "setores":
                # cavalete e trechos do cavalete até a captação: a planilha soma neles a perda do
                # setor que está operando (topologia, sem cálculo)
                cam = regras_setor.caminhos(lt)
                for d in dados:
                    cav, ids, _av = cam.get(d.get("num_setor"), (None, [], None))
                    d["cavalete"] = cav
                    d["caminho"] = " ".join(ids) if ids else None
                cols = cols + [("cavalete", "Cavalete (nó)"),
                               ("caminho", "Trechos do cavalete até a captação")]
            dados.sort(key=lambda d: (d.get(ordem) is None, d.get(ordem) if d.get(ordem) is not None else 0))
            arquivos.append((nome, cols, dados))
            extras.append(f"{len(dados)} {camadas.ESQUEMA[chave]['titulo'].lower()}")

        try:
            for nome, cols, dados in arquivos:
                escrever_csv(os.path.join(pasta, nome), cols, dados)
        except OSError as e:
            QMessageBox.critical(self.iface.mainWindow(), "IrriGIS",
                                 f"Não consegui gravar os CSV (o arquivo está aberto no Excel?).\n{e}")
            return
        resumo = ", ".join([f"{len(lt)} trechos", f"{len(ln)} nós"] + extras)
        self._msg(f"CSV exportados em {pasta}: {resumo}.", Qgis.Success)
