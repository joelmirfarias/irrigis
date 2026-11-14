"""Definição dos campos de atributo. Apenas registro de dados: sem cálculo hidráulico."""
from qgis.PyQt.QtCore import QVariant

# (nome, tipo, valores permitidos ou None)
LINE_FIELDS = [
    ("id_trecho", QVariant.String, None),
    ("tipo", QVariant.String, ["principal", "derivacao", "secundaria", "lateral"]),
    ("diametro_mm", QVariant.Double, None),
    ("material", QVariant.String, ["PVC", "PEAD", "PEBD", "Aço", "Outro"]),
    ("vazao_lh", QVariant.Double, None),
    ("comprimento_m", QVariant.Double, None),  # preenchido por expressão $length
    ("observacao", QVariant.String, None),
]

POINT_FIELDS = [
    ("id_ponto", QVariant.String, None),
    ("tipo", QVariant.String, ["fonte", "valvula", "registro", "filtro", "hidrante", "emissor", "outro"]),
    ("diametro_mm", QVariant.Double, None),
    ("vazao_lh", QVariant.Double, None),
    ("cota_m", QVariant.Double, None),
    ("observacao", QVariant.String, None),
]

PLANTIO_FIELDS = [
    ("id_linha", QVariant.String, None),
    ("cultura", QVariant.String, None),
    ("espac_plantas_m", QVariant.Double, None),
    ("espac_linhas_m", QVariant.Double, None),
    ("comprimento_m", QVariant.Double, None),  # preenchido por expressão $length
    ("observacao", QVariant.String, None),
]
