# -*- coding: utf-8 -*-
from irrigis.exportar import formatar, escrever_csv


def test_formatar():
    assert formatar(50.0) == "50"
    assert formatar(79.98999999999) == "79,99"
    assert formatar(0.1234567) == "0,123457"
    assert formatar(None) == ""
    assert formatar(3) == "3"
    assert formatar(True) == "sim"
    assert formatar(float("nan")) == ""
    assert formatar(-0.0000001) == "0"


def test_escrever_csv(tmp_path):
    p = tmp_path / "t.csv"
    escrever_csv(p, [("id", "Trecho"), ("c", "Comprimento (m)")], [{"id": "T1", "c": 50.5}, {"id": "T;2"}])
    texto = p.read_bytes().decode("utf-8-sig")
    assert texto.splitlines() == ["Trecho;Comprimento (m)", "T1;50,5", '"T;2";']
