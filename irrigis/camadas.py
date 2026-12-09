# -*- coding: utf-8 -*-
"""Camadas do IrriGIS: estrutura do GeoPackage, formulários, aliases e estilo."""
import os

from qgis.core import (Qgis, QgsAttributeEditorContainer, QgsAttributeEditorField, QgsCategorizedSymbolRenderer,
                       QgsDefaultValue, QgsEditFormConfig, QgsEditorWidgetSetup, QgsExpression,
                       QgsOptionalExpression, QgsValueMapFieldFormatter,
                       QgsField, QgsFieldConstraints, QgsFields, QgsLineSymbol, QgsMarkerSymbol,
                       QgsFillSymbol, QgsPalLayerSettings, QgsProject, QgsRendererCategory, QgsSingleSymbolRenderer,
                       QgsTextFormat, QgsVectorFileWriter, QgsVectorLayer, QgsVectorLayerSimpleLabeling, QgsWkbTypes)
from qgis.PyQt.QtCore import QVariant
from qgis.PyQt.QtGui import QColor, QFont

PAPEL = "irrigis/papel"

TIPOS_NO = ["Captação", "Bomba", "Cabeçal de controle", "Válvula de setor", "Junção", "Passagem", "Ponta", "Registro", "Filtro", "Hidrante",
            "Emissor", "Outro"]
REDES = ["Sucção", "Adutora", "Principal", "Secundária", "Derivação", "Linha lateral"]
EMISSORES = ["Gotejador", "Microaspersor", "Aspersor", "Outro"]
SIM_NAO = ["Sim", "Não"]
MATERIAIS = ["PVC", "PEAD", "PEBD", "Aço galvanizado", "Outro"]
ORIGEM_COTA = ["Digitada", "MDE"]
ORIGEM_NO = ["Desenhado", "Gerado"]
SEM_CONEXAO = "Sem conexão"
FORA_DO_SETOR = "Fora do setor"
# derivação sem setor (fora de todo polígono de setor) aparece em vermelho TRACEJADO
# (vermelho contínuo é a adutora)
EXPR_TRECHOS = ("CASE WHEN \"rede\" = 'Derivação' AND \"setor\" IS NULL THEN '%s' ELSE \"rede\" END"
                % FORA_DO_SETOR)
# nome mostrado no formulário e na legenda, quando difere do valor gravado
ROTULOS = {"Válvula de setor": "Cavalete (válvula de setor)"}

# estilo: tipo de nó -> (cor, tamanho, símbolo); rede -> (cor, espessura). Têm de cobrir TIPOS_NO e REDES
# (tests/test_estilos.py confere), senão o valor cai em "Sem tipo"/"Sem rede".
CORES_NO = {"Captação": ("#0277bd", "4.4", "hexagon"), "Bomba": ("#d32f2f", "4.0", "square"),
            "Cabeçal de controle": ("#455a64", "3.6", "square"), "Válvula de setor": ("#7b1fa2", "3.2", "diamond"),
            "Junção": ("#1565c0", "2.6", "circle"), "Ponta": ("#2e7d32", "2.2", "circle"),
            "Passagem": ("#607d8b", "1.8", "circle"), "Registro": ("#ef6c00", "2.8", "triangle"),
            "Filtro": ("#00838f", "2.8", "pentagon"), "Hidrante": ("#ad1457", "2.8", "star"),
            "Emissor": ("#43a047", "2.0", "circle"), "Outro": ("#9e9e9e", "2.2", "circle")}
CORES_REDE = {"Sucção": ("#4e342e", "1.4"), "Adutora": ("#c62828", "1.4"), "Principal": ("#1565c0", "1.0"),
              "Secundária": ("#6a1b9a", "0.9"), "Derivação": ("#00897b", "0.8"),
              "Linha lateral": ("#81c784", "0.4")}
ESTILO_FORA_DO_SETOR = {"line_color": "#d50000", "line_width": "1.0", "line_style": "dash"}
# rótulo dos polígonos de setor (definido pelo Joelmir em 09/12/2026): número do setor,
# Open Sans negrito 30 pt, laranja #ff8f00 com 37,6 % de opacidade, sem contorno
ROTULO_SETOR = {"campo": "num_setor", "fonte": "Open Sans", "estilo": "Bold", "tamanho": 30,
                "cor": "#ff8f00", "opacidade": 0.376}

# (nome técnico, tipo, alias, opções)  opções: lista = lista de valores; "ro" = somente leitura; "oculto"
ESQUEMA = {
    "nos": {
        "titulo": "Nós", "geom": QgsWkbTypes.Point,
        "campos": [
            ("id", QVariant.String, "Identificador", "id"),
            ("tipo", QVariant.String, "Tipo", TIPOS_NO),
            ("nome", QVariant.String, "Nome", None),
            ("vazao_lh", QVariant.Double, "Vazão (L/h)", None),
            ("cota_m", QVariant.Double, "Cota (m)", "cota"),
            ("cota_origem", QVariant.String, "Origem da cota", ORIGEM_COTA),
            # só aparece no formulário quando o tipo é Captação
            ("nivel_agua_m", QVariant.Double, "Cota do nível da água (m)", "cota"),
            ("setor", QVariant.Int, "Setor", "ro"),
            ("origem", QVariant.String, "Origem", ORIGEM_NO),
            ("conexoes", QVariant.Int, "Trechos ligados", "ro"),
            ("obs", QVariant.String, "Observação", None),
        ],
    },
    "trechos": {
        "titulo": "Trechos", "geom": QgsWkbTypes.LineString,
        "campos": [
            ("id", QVariant.String, "Identificador", "id"),
            ("rede", QVariant.String, "Rede", REDES),
            ("ref_tubo", QVariant.String, "Código do tubo (catálogo da planilha)", None),
            ("material", QVariant.String, "Material", MATERIAIS),
            ("diametro_mm", QVariant.Double, "Diâmetro nominal (mm)", None),
            ("pn", QVariant.String, "Classe de pressão (PN)", None),
            ("vazao_lh", QVariant.Double, "Vazão própria do trecho (L/h)", None),
            ("setor", QVariant.Int, "Setor", "ro"),
            ("comprimento_m", QVariant.Double, "Comprimento (m)", "len"),
            ("no_montante", QVariant.String, "Nó de montante", "ro"),
            ("no_jusante", QVariant.String, "Nó de jusante", "ro"),
            ("trecho_montante", QVariant.String, "Trecho de montante", "ro"),
            # onde o trecho sai do trecho de montante, medido a partir do nó de montante dele
            # (lateral no meio da derivação inteira; nos outros, o comprimento do de montante)
            ("dist_montante_m", QVariant.Double, "Distância na linha de montante (m)", "ro"),
            ("nivel", QVariant.Int, "Nível a partir da entrada", "ro"),
            ("ordem", QVariant.Int, "Ordem de cálculo", "ro"),
            ("cota_montante_m", QVariant.Double, "Cota de montante (m)", "ro"),
            ("cota_jusante_m", QVariant.Double, "Cota de jusante (m)", "ro"),
            ("obs", QVariant.String, "Observação", None),
        ],
    },
    "setores": {
        "titulo": "Setores", "geom": QgsWkbTypes.MultiPolygon,
        "campos": [
            ("num_setor", QVariant.Int, "Número do setor", "num"),
            ("nome", QVariant.String, "Nome", None),
            # informações hidráulicas (emissor e lateral). Setor e talhão são independentes
            # (Joelmir, 08/12/2026): um setor pode cobrir parte de um talhão ou pedaços de vários
            ("tipo_emissor", QVariant.String, "Tipo de emissor", EMISSORES),
            # gotejador autocompensante (Joelmir, 08/12/2026): faixa de compensação; os campos só
            # aparecem quando valem. A pressão de operação é a própria pressão de serviço
            ("autocompensante", QVariant.String, "Autocompensante", SIM_NAO),
            ("pressao_min_mca", QVariant.Double, "Pressão mínima da faixa de compensação (m.c.a.)", None),
            ("pressao_max_mca", QVariant.Double, "Pressão máxima da faixa de compensação (m.c.a.)", None),
            ("espac_emissores_m", QVariant.Double, "Espaçamento entre emissores (m)", None),
            ("vazao_nominal_lh", QVariant.Double, "Vazão nominal do emissor (L/h)", None),
            ("pressao_mca", QVariant.Double, "Pressão de serviço (m.c.a.)", None),
            ("diametro_interno_mm", QVariant.Double, "Diâmetro interno da lateral (mm)", None),
            ("coef_k", QVariant.Double, "Coeficiente k do emissor", None),
            ("expoente_x", QVariant.Double, "Expoente x do emissor", None),
            ("area_ha", QVariant.Double, "Área (ha)", "area"),
            ("obs", QVariant.String, "Observação", None),
        ],
    },
    "talhoes": {
        "titulo": "Talhões", "geom": QgsWkbTypes.MultiPolygon,
        "campos": [
            ("id", QVariant.String, "Identificador", "id"),
            ("nome", QVariant.String, "Nome", None),
            ("cultura", QVariant.String, "Cultura", None),
            ("espac_linhas_m", QVariant.Double, "Espaçamento entre linhas (m)", None),
            ("espac_plantas_m", QVariant.Double, "Espaçamento entre plantas (m)", None),
            ("area_ha", QVariant.Double, "Área (ha)", "area"),
            ("obs", QVariant.String, "Observação", None),
        ],
    },
    "plantio": {
        "titulo": "Linhas de plantio", "geom": QgsWkbTypes.LineString,
        "campos": [
            ("id", QVariant.String, "Identificador", "id"),
            ("talhao", QVariant.String, "Talhão", "ro"),
            ("comprimento_m", QVariant.Double, "Comprimento (m)", "len"),
            ("obs", QVariant.String, "Observação", None),
        ],
    },
}

# dados do emissor e da lateral: até a 0.8 ficavam no talhão; agora no setor (Joelmir, 08/12/2026:
# talhão registra informações agronômicas, setor registra informações hidráulicas)
EMISSOR_TALHAO_SETOR = {"tipo_emissor": "tipo_emissor", "espac_emissores_m": "espac_emissores_m",
                        "vazao_nominal_lh": "vazao_nominal_lh", "pressao_servico_mca": "pressao_mca",
                        "diametro_interno_mm": "diametro_interno_mm", "coef_k": "coef_k",
                        "expoente_x": "expoente_x"}

# dica mostrada na lista enquanto nada foi escolhido (valor gravado: vazio)
DICAS = {"autocompensante": "Selecione", "tipo": "Selecione o tipo", "rede": "Selecione a rede", "material": "Selecione o material",
         "tipo_emissor": "Selecione o emissor"}
# listas que já começam com um valor (não levam dica nem repetem a última escolha)
COM_PADRAO = {"cota_origem": "'MDE'", "origem": "'Desenhado'"}

# ordem no painel: de cima para baixo
ORDEM_CAMADAS = ["nos", "trechos", "plantio", "setores", "talhoes"]
OBRIGATORIAS = ["nos", "trechos"]


def _campos(chave):
    f = QgsFields()
    for nome, tipo, _alias, _op in ESQUEMA[chave]["campos"]:
        f.append(QgsField(nome, tipo))
    return f


def criar_geopackage(caminho, crs):
    """Cria o .gpkg com as cinco camadas vazias. Devolve mensagem de erro ou None."""
    ctx = QgsProject.instance().transformContext()
    primeira = True
    for chave in ORDEM_CAMADAS:
        opcoes = QgsVectorFileWriter.SaveVectorOptions()
        opcoes.driverName = "GPKG"
        opcoes.layerName = chave
        opcoes.fileEncoding = "UTF-8"
        opcoes.actionOnExistingFile = (QgsVectorFileWriter.CreateOrOverwriteFile if primeira
                                       else QgsVectorFileWriter.CreateOrOverwriteLayer)
        w = QgsVectorFileWriter.create(caminho, _campos(chave), ESQUEMA[chave]["geom"], crs, ctx, opcoes)
        if w.hasError() != QgsVectorFileWriter.NoError:
            return w.errorMessage()
        del w
        primeira = False
    return None


def _lista(valores, dica=None):
    mapa = [{ROTULOS.get(v, v): v} for v in valores]
    if dica:
        mapa.insert(0, {dica: QgsValueMapFieldFormatter.NULL_VALUE})
    return QgsEditorWidgetSetup("ValueMap", {"map": mapa})


def _so_leitura(camada, i):
    cfg = camada.editFormConfig()
    cfg.setReadOnly(i, True)
    camada.setEditFormConfig(cfg)


def configurar_camada(camada, chave):
    """Aliases, formulário, valores padrão e estilo."""
    camada.setCustomProperty(PAPEL, chave)
    _formulario(camada, chave)
    _estilo(camada, chave)


def _formulario(camada, chave):
    garantir_campos(camada, chave)
    # campos de versões antigas que saíram do esquema (ex.: espaçamentos na linha de plantio,
    # que agora ficam só no talhão) somem do formulário; os dados continuam no .gpkg
    conhecidos = {nome for nome, _t, _a, _o in ESQUEMA[chave]["campos"]} | {"fid"}
    for i, f in enumerate(camada.fields()):
        if f.name() not in conhecidos or f.name() == "fid":   # fid é interno do .gpkg
            camada.setEditorWidgetSetup(i, QgsEditorWidgetSetup("Hidden", {}))
    for nome, _tipo, alias, op in ESQUEMA[chave]["campos"]:
        i = camada.fields().indexOf(nome)
        if i < 0:
            continue
        camada.setFieldAlias(i, alias)
        if isinstance(op, list):
            camada.setEditorWidgetSetup(i, _lista(op, None if nome in COM_PADRAO else DICAS.get(nome)))
            if nome in COM_PADRAO:
                camada.setDefaultValueDefinition(i, QgsDefaultValue(COM_PADRAO[nome]))
            else:  # formulários em sequência lembram a última escolha
                cfg = camada.editFormConfig()
                cfg.setReuseLastValue(i, True)
                camada.setEditFormConfig(cfg)
        elif op == "cota":
            # mostra 3 casas; grava o valor como veio (sem arredondar)
            camada.setEditorWidgetSetup(i, QgsEditorWidgetSetup("Range", {
                "Style": "SpinBox", "Precision": 3, "Min": -1e6, "Max": 1e6, "Step": 0.001,
                "AllowNull": True}))
        elif op == "ro":
            camada.setEditorWidgetSetup(i, QgsEditorWidgetSetup("TextEdit", {}))
            _so_leitura(camada, i)
        elif op in ("len", "area"):
            # atualiza sozinho ao desenhar ou editar a geometria (sem arredondar)
            expr = "$length" if op == "len" else "$area / 10000"
            camada.setDefaultValueDefinition(i, QgsDefaultValue(expr, True))
            # o valor fica gravado sem arredondar; o formulário mostra 3 casas (área: 4)
            camada.setEditorWidgetSetup(i, QgsEditorWidgetSetup("Range", {
                "Style": "SpinBox", "Precision": 3 if op == "len" else 4, "Min": 0.0, "Max": 1e12,
                "Step": 0.001, "AllowNull": True}))
            _so_leitura(camada, i)
        elif op == "id":
            camada.setDefaultValueDefinition(i, QgsDefaultValue("substr(uuid(), 2, 8)"))
            _so_leitura(camada, i)
        elif op == "num":
            camada.setDefaultValueDefinition(i, QgsDefaultValue('coalesce(maximum("num_setor"), 0) + 1'))
            camada.setConstraintExpression(i, '"num_setor" >= 1', "O número do setor começa em 1.")
            camada.setFieldConstraint(i, QgsFieldConstraints.ConstraintNotNull)
            camada.setFieldConstraint(i, QgsFieldConstraints.ConstraintUnique)
    if chave in GRUPOS:
        _layout_grupos(camada, chave)
    if chave == "trechos":
        # repete também o diâmetro, a PN e o código do tubo: menos cliques ao desenhar
        cfg = camada.editFormConfig()
        for nome in ("diametro_mm", "pn", "ref_tubo"):
            cfg.setReuseLastValue(camada.fields().indexOf(nome), True)
        camada.setEditFormConfig(cfg)


# campos que só aparecem em certa condição: campo -> (título da caixa, expressão)
GRUPOS = {
    "nos": {"nivel_agua_m": ("Captação", "\"tipo\" = 'Captação'")},
    "setores": {
        "autocompensante": ("Gotejador", "\"tipo_emissor\" = 'Gotejador'"),
        "pressao_min_mca": ("Autocompensante",
                            "\"tipo_emissor\" = 'Gotejador' AND \"autocompensante\" = 'Sim'"),
        "pressao_max_mca": ("Autocompensante",
                            "\"tipo_emissor\" = 'Gotejador' AND \"autocompensante\" = 'Sim'"),
    },
}


def _layout_grupos(camada, chave):
    """Formulário montado campo a campo; os campos de GRUPOS ficam numa caixa que só aparece
    quando vale (ex.: cota do nível da água só na captação; faixa de compensação só no
    gotejador autocompensante). Campos seguidos com o mesmo título ficam na mesma caixa."""
    cfg = camada.editFormConfig()
    cfg.setLayout(QgsEditFormConfig.TabLayout)
    raiz = cfg.invisibleRootContainer()
    raiz.clear()
    grupos = GRUPOS[chave]
    caixa, titulo_atual = None, None
    for nome, _t, _a, _op in ESQUEMA[chave]["campos"]:
        i = camada.fields().indexOf(nome)
        if i < 0:
            continue
        if nome in grupos:
            titulo, expr = grupos[nome]
            if caixa is None or titulo != titulo_atual:
                caixa = QgsAttributeEditorContainer(titulo, raiz)
                try:
                    caixa.setType(Qgis.AttributeEditorContainerType.GroupBox)
                except AttributeError:  # QGIS antes da 3.32
                    caixa.setIsGroupBox(True)
                caixa.setVisibilityExpression(QgsOptionalExpression(QgsExpression(expr)))
                raiz.addChildElement(caixa)
                titulo_atual = titulo
            caixa.addChildElement(QgsAttributeEditorField(nome, i, caixa))
        else:
            caixa, titulo_atual = None, None
            raiz.addChildElement(QgsAttributeEditorField(nome, i, raiz))
    camada.setEditFormConfig(cfg)


def garantir_campos(camada, chave):
    """Projetos de versões antigas: acrescenta ao .gpkg os campos novos do esquema (sem apagar nada)."""
    faltam = [QgsField(n, t) for n, t, _a, _o in ESQUEMA[chave]["campos"] if camada.fields().indexOf(n) < 0]
    if faltam and camada.dataProvider().addAttributes(faltam):
        camada.updateFields()


def _estilo(camada, chave):
    if chave == "nos":
        cores = CORES_NO
        cats = [QgsRendererCategory(k, QgsMarkerSymbol.createSimple(
            {"color": c, "size": s, "name": n, "outline_color": "#ffffff"}), ROTULOS.get(k, k))
            for k, (c, s, n) in cores.items()]
        cats.append(QgsRendererCategory(None, QgsMarkerSymbol.createSimple(
            {"color": "#000000", "size": "2.0", "outline_color": "#ffffff"}), "Sem tipo"))
        cats.insert(0, QgsRendererCategory(SEM_CONEXAO, QgsMarkerSymbol.createSimple(
            {"color": "255,255,255,0", "size": "4.0", "outline_color": "#d50000", "outline_width": "0.8"}),
            "Sem conexão"))
        camada.setRenderer(QgsCategorizedSymbolRenderer(
            "CASE WHEN \"conexoes\" = 0 THEN '%s' ELSE \"tipo\" END" % SEM_CONEXAO, cats))
    elif chave == "trechos":
        cores = CORES_REDE
        cats = [QgsRendererCategory(k, QgsLineSymbol.createSimple({"line_color": c, "line_width": w}), k)
                for k, (c, w) in cores.items()]
        cats.append(QgsRendererCategory(None, QgsLineSymbol.createSimple(
            {"line_color": "#757575", "line_width": "0.6", "line_style": "dash"}), "Sem rede"))
        cats.insert(0, QgsRendererCategory(FORA_DO_SETOR, QgsLineSymbol.createSimple(
            dict(ESTILO_FORA_DO_SETOR)), "Derivação fora do setor"))
        camada.setRenderer(QgsCategorizedSymbolRenderer(EXPR_TRECHOS, cats))
    elif chave == "plantio":
        camada.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple(
            {"line_color": "#8d6e63", "line_width": "0.3", "line_style": "dot"})))
    elif chave == "talhoes":
        camada.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
            {"color": "139,195,74,35", "outline_color": "#558b2f", "outline_width": "0.5"})))
    else:
        camada.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
            {"color": "255,193,7,40", "outline_color": "#ff8f00", "outline_width": "0.6"})))
        if chave == "setores":
            _rotulo_setor(camada)


def _rotulo_setor(camada):
    r = ROTULO_SETOR
    fonte = QFont(r["fonte"])
    fonte.setBold(True)
    fmt = QgsTextFormat()
    fmt.setFont(fonte)
    fmt.setNamedStyle(r["estilo"])
    fmt.setSize(r["tamanho"])
    fmt.setColor(QColor(r["cor"]))
    fmt.setOpacity(r["opacidade"])
    rot = QgsPalLayerSettings()
    rot.fieldName = r["campo"]
    rot.isExpression = False
    rot.priority = 5
    rot.placement = getattr(Qgis.LabelPlacement, "AroundPoint", 0) if hasattr(Qgis, "LabelPlacement") \
        else QgsPalLayerSettings.AroundPoint
    rot.setFormat(fmt)
    camada.setLabeling(QgsVectorLayerSimpleLabeling(rot))
    camada.setLabelsEnabled(True)


def _fora_do_setor_tracejado(r):
    for c in r.categories():
        if c.value() == FORA_DO_SETOR and c.symbol() is not None and c.symbol().symbolLayerCount():
            return c.symbol().symbolLayer(0).properties().get("line_style") == "dash"
    return False


def formulario_em_dia(camada, chave):
    """Projeto aberto com formulário de versão antiga: esconde o fid e mostra comprimento com
    3 casas (área com 4), sem mexer no resto."""
    if camada is None or chave not in ESQUEMA:
        return
    _formulario(camada, chave)


def estilo_em_dia(camada, chave):
    """Projeto aberto com estilo de versão antiga (ex.: sem a categoria Secundária, que caía em
    "Sem rede", cinza tracejado): refaz o estilo. Estilo já completo não é mexido."""
    if camada is None:
        return False
    if chave == "setores":  # projeto antigo, sem rótulo: põe o do número do setor (rótulo já feito não é mexido)
        if camada.labeling() is None or not camada.labelsEnabled():
            _rotulo_setor(camada)
            camada.triggerRepaint()
            return True
        return False
    if chave not in ("nos", "trechos"):
        return False
    esperado = set(CORES_NO if chave == "nos" else CORES_REDE)
    r = camada.renderer()
    tem = {c.value() for c in r.categories()} if hasattr(r, "categories") else set()
    rotulos = {c.label() for c in r.categories()} if hasattr(r, "categories") else set()
    faltam = esperado - tem
    if chave == "trechos" and (getattr(r, "classAttribute", lambda: "")() != EXPR_TRECHOS
                               or not _fora_do_setor_tracejado(r)):
        faltam = faltam | {FORA_DO_SETOR}
    rotulo_velho = any(ROTULOS.get(k, k) not in rotulos for k in esperado if k in tem)
    if not faltam and not rotulo_velho:
        return False
    nome = "tipo" if chave == "nos" else "rede"
    i = camada.fields().indexOf(nome)
    if i >= 0:
        camada.setEditorWidgetSetup(i, _lista(TIPOS_NO if chave == "nos" else REDES, DICAS.get(nome)))
    _estilo(camada, chave)
    camada.triggerRepaint()
    return True


def _ja_aberta(proj, caminho, chave):
    """Camada deste .gpkg e desta tabela que já está no projeto, ou None."""
    alvo = os.path.normcase(os.path.abspath(caminho))
    for c in proj.mapLayers().values():
        if not isinstance(c, QgsVectorLayer) or c.providerType() != "ogr":
            continue
        fonte, _, resto = c.source().partition("|")
        if os.path.normcase(os.path.abspath(fonte)) == alvo and resto.endswith(f"layername={chave}"):
            return c
    return None


def carregar(caminho):
    """Abre as camadas do .gpkg no projeto, num grupo IrriGIS, já configuradas."""
    proj = QgsProject.instance()
    raiz = proj.layerTreeRoot()
    grupo = raiz.findGroup("IrriGIS") or raiz.insertGroup(0, "IrriGIS")
    camadas = {}
    for chave in ORDEM_CAMADAS:
        ja = _ja_aberta(proj, caminho, chave)
        if ja is not None:  # abrir o mesmo .gpkg de novo não duplica a camada
            configurar_camada(ja, chave)
            camadas[chave] = ja
            continue
        c = QgsVectorLayer(f"{caminho}|layername={chave}", ESQUEMA[chave]["titulo"], "ogr")
        if not c.isValid():
            if chave in OBRIGATORIAS:
                return None, f"Não consegui abrir a camada {ESQUEMA[chave]['titulo']} em {caminho}."
            continue
        configurar_camada(c, chave)
        try:
            c.saveStyleToDatabase("IrriGIS", "Estilo e formulário do IrriGIS", True, "")
        except Exception:
            pass
        proj.addMapLayer(c, False)
        grupo.addLayer(c)
        camadas[chave] = c
    vincular_talhao(camadas.get("plantio"), camadas.get("talhoes"), camadas.get("setores"))
    return camadas, None


def expressao_talhao(id_camada_talhoes):
    """Expressão do valor padrão do campo talhao da linha de plantio: o id do talhão que contém o
    ponto do meio da linha. Recalculada ao desenhar e ao mexer na linha."""
    return ("array_first(aggregate(layer:='%s', aggregate:='array_agg', expression:=\"id\", "
            "filter:=intersects($geometry, line_interpolate_point(geometry(@parent), "
            "length(geometry(@parent)) / 2))))" % id_camada_talhoes)


def vincular_talhao(plantio, talhoes, setores=None):
    """Faz a linha de plantio pegar sozinha o talhão onde é desenhada. O setor não tem talhão
    (projetos da 0.9.0 tinham: o valor padrão é tirado)."""
    if talhoes is None:
        return
    if plantio is not None:
        i = plantio.fields().indexOf("talhao")
        if i >= 0:
            plantio.setDefaultValueDefinition(i, QgsDefaultValue(expressao_talhao(talhoes.id()), True))
    if setores is not None:
        i = setores.fields().indexOf("talhao")
        if i >= 0:
            setores.setDefaultValueDefinition(i, QgsDefaultValue())


def achar(chave):
    """Acha a camada do IrriGIS no projeto pelo papel gravado ou pelo nome da tabela no .gpkg."""
    candidatas = []
    for c in QgsProject.instance().mapLayers().values():
        if not isinstance(c, QgsVectorLayer):
            continue
        if c.customProperty(PAPEL) == chave:
            return c
        titulo = ESQUEMA[chave]["titulo"]
        if c.providerType() == "ogr" and (c.source().endswith(f"layername={chave}")
                                          or c.source().endswith(f"layername={titulo}")):
            candidatas.append(c)
    if candidatas:
        configurar_camada(candidatas[0], chave)
        return candidatas[0]
    return None
