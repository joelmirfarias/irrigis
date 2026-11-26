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
from .rede import No, Trecho, ligar, TIPO_ENTRADA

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

        self.barra = self.iface.addToolBar("IrriGIS")
        self.barra.setObjectName("IrriGIS")
        for texto, dica, funcao, icone, na_barra in (
            ("Novo projeto", "Criar o arquivo .gpkg com as camadas do IrriGIS", self.novo_projeto,
             proprio("novo.svg"), True),
            ("Abrir projeto", "Abrir um .gpkg do IrriGIS já existente", self.abrir_projeto,
             proprio("abrir.svg"), True),
            ("Ligar rede", "Ligar as pontas dos trechos, orientar a rede a partir da entrada, "
                           "medir comprimentos e áreas e ler as cotas do MDE", self.ligar_rede,
             proprio("ligar.svg"), True),
            ("Exportar CSV", "Exportar os dados em CSV para a planilha de cálculo", self.exportar_csv,
             proprio("exportar.svg"), True),
            ("Folha ABNT", "Montar a prancha do desenho em folha no padrão ABNT", self.folha_abnt,
             proprio("folha.svg"), True),
            ("Desenhar trecho", "Ativar a camada Trechos e a ferramenta de desenho",
             lambda: self.desenhar("trechos"), do_qgis("/mActionCaptureLine.svg"), False),
            ("Desenhar nó", "Ativar a camada Nós e a ferramenta de desenho",
             lambda: self.desenhar("nos"), do_qgis("/mActionCapturePoint.svg"), False),
            ("Desenhar setor", "Ativar a camada Setores e a ferramenta de desenho",
             lambda: self.desenhar("setores"), do_qgis("/mActionCapturePolygon.svg"), False),
            ("Desenhar talhão", "Ativar a camada Talhões e a ferramenta de desenho",
             lambda: self.desenhar("talhoes"), do_qgis("/mActionCapturePolygon.svg"), False),
            ("Desenhar linha de plantio", "Ativar a camada Linhas de plantio e a ferramenta de desenho",
             lambda: self.desenhar("plantio"), do_qgis("/mActionCaptureLine.svg"), False),
        ):
            a = QAction(icone, texto, self.iface.mainWindow())
            a.setToolTip(dica)
            a.triggered.connect(funcao)
            if na_barra:
                self.barra.addAction(a)
            self.iface.addPluginToMenu(MENU, a)
            self.acoes.append(a)

    def unload(self):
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
        self._msg("Projeto criado. Desenhe a rede e marque o nó da bomba como Entrada.", Qgis.Success)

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

    def ligar_rede(self):
        c = self._camadas()
        if c is None:
            return
        opcoes = self._pedir_opcoes()
        if opcoes is None:
            return
        tol_m, mde = opcoes
        lnos, ltre, lset = c["nos"], c["trechos"], c["setores"]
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
                                  [(v.x(), v.y()) for v in linha[1:-1]]))
            fid_tre[tid] = f.id()
            geom_tre[tid] = QgsGeometry.fromPolylineXY(linha)

        if not any(n.tipo == TIPO_ENTRADA for n in nos):
            QMessageBox.warning(self.iface.mainWindow(), "IrriGIS",
                                "Nenhum nó está marcado como Entrada.\n"
                                "Desenhe um nó na bomba (ou captação) e escolha o tipo Entrada.")
            return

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
        sem_cota = 0
        for n in r.nos.values():
            p_geo = QgsGeometry.fromPointXY(QgsPointXY(n.x, n.y))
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
            setor = setor_em(p_geo)
            if n.novo:
                nf = QgsFeature(flds)
                nf.setGeometry(QgsGeometry.fromPointXY(para_nos.transform(QgsPointXY(n.x, n.y))))
                nf["id"] = n.id
                nf["tipo"] = n.tipo or None
                nf["cota_m"] = cota
                nf["cota_origem"] = origem
                nf["setor"] = setor
                novos.append(nf)
            else:
                m = mudancas_nos.setdefault(fid_no[n.id], {})
                m[i_tipo] = n.tipo or None
                m[i_cota] = cota
                m[i_orig] = origem
                m[i_set] = setor

        tf = ltre.fields()
        col = {k: tf.indexOf(k) for k in ("setor", "comprimento_m", "no_montante", "no_jusante", "trecho_montante",
                                          "nivel", "ordem", "cota_montante_m", "cota_jusante_m")}
        for tid, fid in fid_tre.items():
            g = geom_tre[tid]
            tl = r.trechos.get(tid)
            m = mudancas_tre.setdefault(fid, {})
            m[col["comprimento_m"]] = da.measureLength(g)
            meio = g.interpolate(g.length() / 2.0)
            m[col["setor"]] = setor_em(meio) if not meio.isEmpty() else None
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
        resumo = (f"{ligados} de {len(trechos)} trechos ligados à entrada; {len(novos)} nós criados nas pontas.")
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
        ord_t = ["ordem", "id", "rede", "setor", "trecho_montante", "no_montante", "no_jusante", "nivel",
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
        ln.sort(key=lambda d: (d.get("tipo") != TIPO_ENTRADA, str(d.get("id"))))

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
