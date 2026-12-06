"""Confere, sem QGIS, que o estilo cobre todos os valores das listas (senão o valor aparece como 'Sem tipo')."""
import ast
import os

ARQ = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "irrigis", "camadas.py")


def _constantes():
    out = {}
    for n in ast.parse(open(ARQ, encoding="utf-8").read()).body:
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
            try:
                out[n.targets[0].id] = ast.literal_eval(n.value)
            except ValueError:
                pass
    return out


def test_estilo_de_nos_cobre_todos_os_tipos():
    c = _constantes()
    assert set(c["TIPOS_NO"]) == set(c["CORES_NO"])


def test_estilo_de_trechos_cobre_todas_as_redes():
    c = _constantes()
    assert set(c["REDES"]) == set(c["CORES_REDE"])
