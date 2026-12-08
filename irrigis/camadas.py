# -*- coding: utf-8 -*-
"""Camadas do IrriGIS: estrutura do GeoPackage, formulários, aliases e estilo."""
import os

from qgis.core import (QgsCategorizedSymbolRenderer, QgsDefaultValue, QgsEditorWidgetSetup,
                       QgsField, QgsFieldConstraints, QgsFields, QgsLineSymbol, QgsMarkerSymbol,
                       QgsFillSymbol, QgsProject, QgsRendererCategory, QgsSingleSymbolRenderer, QgsVectorFileWriter,
                       QgsVectorLayer, QgsWkbTypes)
from qgis.PyQt.QtCore import QVariant

PAPEL = "irrigis/papel"

TIPOS_NO = ["Captação", "Bomba", "Cabeçal de controle", "Válvula de setor", "Junção", "Passagem", "Ponta", "Registro", "Filtro", "Hidrante",
            "Emissor", "Outro"]
REDES = ["Sucção", "Adutora", "Principal", "Secundária", "Derivação", "Linha lateral"]
EMISSORES = ["Gotejador", "Microaspersor", "Aspersor", "Outro"]
MATERIAIS = ["PVC", "PEAD", "PEBD", "Aço galvanizado", "Outro"]
ORIGEM_COTA = ["Digitada", "MDE"]
ORIGEM_NO = ["Desenhado", "Gerado"]
SEM_CONEXAO = "Sem conexão"
FORA_DO_SETOR = "Fora do setor"
# derivação sem setor (fora de todo polígono de setor) aparece em vermelho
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

# (nome técnico, tipo, alias, opções)  opções: lista = lista de valores; "ro" = somente leitura; "oculto"
ESQUEMA = {
    "nos": {
        "titulo": "Nós", "geom": QgsWkbTypes.Point,
        "campos": [
            ("id", QVariant.String, "Identificador", "id"),
            ("tipo", QVariant.String, "Tipo", TIPOS_NO),
            ("nome", QVariant.String, "Nome", None),
            ("diametro_mm", QVariant.Double, "Diâmetro (mm)", None),
            ("vazao_lh", QVariant.Double, "Vazão (L/h)", None),
            ("cota_m", QVariant.Double, "Cota (m)", None),
            ("cota_origem", QVariant.String, "Origem da cota", ORIGEM_COTA),
            ("nivel_agua_m", QVariant.Double, "Cota do nível da água (m) - só captação, se diferente da cota", None),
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
            ("talhao", QVariant.String, "Talhão (só lateral)", "ro"),
            ("comprimento_m", QVariant.Double, "Comprimento (m)", "len"),
            ("no_montante", QVariant.String, "Nó de montante", "ro"),
            ("no_jusante", QVariant.String, "Nó de jusante", "ro"),
            ("trecho_montante", QVariant.String, "Trecho de montante", "ro"),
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
            ("vazao_m3h", QVariant.Double, "Vazão do setor (m³/h)", None),
            ("pressao_mca", QVariant.Double, "Pressão de serviço (m.c.a.)", None),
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
            ("tipo_emissor", QVariant.String, "Tipo de emissor", EMISSORES),
            ("espac_emissores_m", QVariant.Double, "Espaçamento entre emissores (m)", None),
            ("vazao_nominal_lh", QVariant.Double, "Vazão nominal do emissor (L/h)", None),
            ("pressao_servico_mca", QVariant.Double, "Pressão de serviço (m.c.a.)", None),
            ("diametro_interno_mm", QVariant.Double, "Diâmetro interno da lateral (mm)", None),
            ("coef_k", QVariant.Double, "Coeficiente k do emissor", None),
            ("expoente_x", QVariant.Double, "Expoente x do emissor", None),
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


def _lista(valores):
    return QgsEditorWidgetSetup("ValueMap", {"map": [{ROTULOS.get(v, v): v} for v in valores]})


def configurar_camada(camada, chave):
    """Aliases, formulário, valores padrão e estilo."""
    camada.setCustomProperty(PAPEL, chave)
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
            camada.setEditorWidgetSetup(i, _lista(op))
        elif op == "ro":
            camada.setEditorWidgetSetup(i, QgsEditorWidgetSetup("TextEdit", {}))
            cfg = camada.editFormConfig()
            cfg.setReadOnly(i, True)
            camada.setEditFormConfig(cfg)
        elif op in ("len", "area"):
            # atualiza sozinho ao desenhar ou editar a geometria (sem arredondar)
            expr = "$length" if op == "len" else "$area / 10000"
            camada.setDefaultValueDefinition(i, QgsDefaultValue(expr, True))
            # o valor fica gravado sem arredondar; o formulário mostra 3 casas (área: 4)
            camada.setEditorWidgetSetup(i, QgsEditorWidgetSetup("Range", {
                "Style": "SpinBox", "Precision": 3 if op == "len" else 4, "Min": 0.0, "Max": 1e12,
                "Step": 0.001, "AllowNull": True}))
            cfg = camada.editFormConfig()
            cfg.setReadOnly(i, True)
            camada.setEditFormConfig(cfg)
        elif op == "id":
            camada.setDefaultValueDefinition(i, QgsDefaultValue("substr(uuid(), 2, 8)"))
            cfg = camada.editFormConfig()
            cfg.setReadOnly(i, True)
            camada.setEditFormConfig(cfg)
        elif op == "num":
            camada.setDefaultValueDefinition(i, QgsDefaultValue('coalesce(maximum("num_setor"), 0) + 1'))
            camada.setConstraintExpression(i, '"num_setor" >= 1', "O número do setor começa em 1.")
            camada.setFieldConstraint(i, QgsFieldConstraints.ConstraintNotNull)
            camada.setFieldConstraint(i, QgsFieldConstraints.ConstraintUnique)
    if chave == "nos":
        i = camada.fields().indexOf("cota_origem")
        camada.setDefaultValueDefinition(i, QgsDefaultValue("'Digitada'"))
        i = camada.fields().indexOf("origem")
        if i >= 0:  # o que o usuário desenha é "Desenhado"; o plugin grava "Gerado" nos nós que cria
            camada.setDefaultValueDefinition(i, QgsDefaultValue("'Desenhado'"))
    if chave == "trechos":
        # repete a última rede, material e diâmetro escolhidos: menos cliques ao desenhar
        cfg = camada.editFormConfig()
        for nome in ("rede", "material", "diametro_mm", "pn", "ref_tubo"):
            cfg.setReuseLastValue(camada.fields().indexOf(nome), True)
        camada.setEditFormConfig(cfg)
    _estilo(camada, chave)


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
            {"line_color": "#d50000", "line_width": "1.0"}), "Derivação fora do setor"))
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


def formulario_em_dia(camada, chave):
    """Projeto aberto com formulário de versão antiga: esconde o fid e mostra comprimento com
    3 casas (área com 4), sem mexer no resto."""
    if camada is None or chave not in ESQUEMA:
        return
    garantir_campos(camada, chave)
    for nome, _t, alias, _op in ESQUEMA[chave]["campos"]:
        i = camada.fields().indexOf(nome)
        if i >= 0 and not camada.attributeAlias(i):
            camada.setFieldAlias(i, alias)
    i = camada.fields().indexOf("fid")
    if i >= 0 and camada.editorWidgetSetup(i).type() != "Hidden":
        camada.setEditorWidgetSetup(i, QgsEditorWidgetSetup("Hidden", {}))
    for nome, _t, _a, op in ESQUEMA[chave]["campos"]:
        i = camada.fields().indexOf(nome)
        if i >= 0 and op in ("len", "area") and camada.editorWidgetSetup(i).type() != "Range":
            camada.setEditorWidgetSetup(i, QgsEditorWidgetSetup("Range", {
                "Style": "SpinBox", "Precision": 3 if op == "len" else 4, "Min": 0.0, "Max": 1e12,
                "Step": 0.001, "AllowNull": True}))


def estilo_em_dia(camada, chave):
    """Projeto aberto com estilo de versão antiga (ex.: sem a categoria Secundária, que caía em
    "Sem rede", cinza tracejado): refaz o estilo. Estilo já completo não é mexido."""
    if camada is None or chave not in ("nos", "trechos"):
        return False
    esperado = set(CORES_NO if chave == "nos" else CORES_REDE)
    r = camada.renderer()
    tem = {c.value() for c in r.categories()} if hasattr(r, "categories") else set()
    rotulos = {c.label() for c in r.categories()} if hasattr(r, "categories") else set()
    faltam = esperado - tem
    if chave == "trechos" and getattr(r, "classAttribute", lambda: "")() != EXPR_TRECHOS:
        faltam = faltam | {FORA_DO_SETOR}
    rotulo_velho = any(ROTULOS.get(k, k) not in rotulos for k in esperado if k in tem)
    if not faltam and not rotulo_velho:
        return False
    i = camada.fields().indexOf("tipo" if chave == "nos" else "rede")
    if i >= 0:
        camada.setEditorWidgetSetup(i, _lista(TIPOS_NO if chave == "nos" else REDES))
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
    vincular_talhao(camadas.get("plantio"), camadas.get("talhoes"))
    return camadas, None


def expressao_talhao(id_camada_talhoes):
    """Expressão do valor padrão do campo talhao da linha de plantio: o id do talhão que contém o
    ponto do meio da linha. Recalculada ao desenhar e ao mexer na linha."""
    return ("array_first(aggregate(layer:='%s', aggregate:='array_agg', expression:=\"id\", "
            "filter:=intersects($geometry, line_interpolate_point(geometry(@parent), "
            "length(geometry(@parent)) / 2))))" % id_camada_talhoes)


def vincular_talhao(plantio, talhoes):
    """Faz a linha de plantio pegar sozinha o talhão onde é desenhada."""
    if plantio is None or talhoes is None:
        return
    i = plantio.fields().indexOf("talhao")
    if i >= 0:
        plantio.setDefaultValueDefinition(i, QgsDefaultValue(expressao_talhao(talhoes.id()), True))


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
