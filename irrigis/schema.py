"""Definição dos campos de atributo. Apenas registro de dados: sem cálculo hidráulico."""
from qgis.PyQt.QtCore import QVariant

# (nome, tipo, valores permitidos ou None)
LINE_FIELDS = [
    ("id_trecho", QVariant.String, None),
    ("tipo", QVariant.String, ["principal", "derivacao", "secundaria", "lateral"]),
    ("ref_tubo", QVariant.String, None),  # código do tubo no catálogo da planilha
    ("diametro_mm", QVariant.Double, None),
    ("material", QVariant.String, ["PVC", "PEAD", "PEBD", "Aço", "Outro"]),
    ("vazao_lh", QVariant.Double, None),
    ("comprimento_m", QVariant.Double, None),  # preenchido por expressão $length
    ("observacao", QVariant.String, None),
]

POINT_FIELDS = [
    ("id_ponto", QVariant.String, None),
    ("tipo_dispositivo", QVariant.String, ["fonte", "valvula", "registro", "filtro", "hidrante", "emissor", "outro"]),
    ("diametro_mm", QVariant.Double, None),
    ("vazao_lh", QVariant.Double, None),
    ("cota_m", QVariant.Double, None),
    ("observacao", QVariant.String, None),
]

PLANTIO_FIELDS = [
    ("id_linha", QVariant.String, None),
    ("ref_talhao", QVariant.String, None),
    ("cultura", QVariant.String, None),
    ("espac_plantas_m", QVariant.Double, None),
    ("espac_linhas_m", QVariant.Double, None),
    ("comprimento_m", QVariant.Double, None),  # preenchido por expressão $length
    ("observacao", QVariant.String, None),
]

TALHAO_FIELDS = [
    ("id_talhao", QVariant.String, None),
    ("cultura", QVariant.String, None),
    ("espac_linhas_m", QVariant.Double, None),
    ("espac_plantas_m", QVariant.Double, None),
    # Dados do emissor: só registro; a planilha faz o cálculo.
    ("tipo_emissor", QVariant.String, ["gotejador", "microaspersor", "aspersor", "outro"]),
    ("espac_emissores_m", QVariant.Double, None),
    ("vazao_nominal_lh", QVariant.Double, None),
    ("pressao_servico_mca", QVariant.Double, None),
    ("diametro_interno_mm", QVariant.Double, None),
    ("coef_k", QVariant.Double, None),
    ("expoente_x", QVariant.Double, None),
    ("area_ha", QVariant.Double, None),  # preenchido por expressão $area
    ("observacao", QVariant.String, None),
]

# Nomes e organização inspirados nas camadas do DripNode (só estrutura de dados, sem regras de cálculo).
# chave -> (geometria, nome da camada no QGIS, campos)
LAYERS = {
    "nos": ("Point", "Nós", POINT_FIELDS),
    "trechos": ("LineString", "Trechos", LINE_FIELDS),
    "talhoes": ("Polygon", "Talhões", TALHAO_FIELDS),
    "plantio": ("LineString", "Linhas de plantio", PLANTIO_FIELDS),
}
