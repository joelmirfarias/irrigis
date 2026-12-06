# -*- coding: utf-8 -*-
from irrigis.limpeza import NoInfo, limpar

PVC75 = ("Principal", "PVC", 75.0, "PN40", None)


def test_une_principal_cortada_e_mantem_reducao_e_juncao():
    nos = [NoInfo("n1", 100, 0, True),   # passagem gerada entre dois trechos iguais: sai
           NoInfo("n2", 200, 0, True),   # idem, encadeado
           NoInfo("n3", 300, 0, True),   # redução 75 -> 50: fica
           NoInfo("n4", 400, 0, True),   # junção com derivação: fica
           NoInfo("n5", 0, 0, False)]
    trechos = {
        "P1": ([(0, 0), (100, 0)], PVC75),
        "P2": ([(200, 0), (100, 0)], PVC75),          # desenhado ao contrário
        "P3": ([(200, 0), (300, 0)], PVC75),
        "P4": ([(300, 0), (400, 0)], ("Principal", "PVC", 50.0, "PN40", None)),
        "P5": ([(400, 0), (500, 0)], ("Principal", "PVC", 50.0, "PN40", None)),
        "D1": ([(400, 0), (400, 50)], ("Derivação", "PEBD", 32.0, None, None)),
    }
    r = limpar(nos, trechos, 0.1)
    assert len(r.unir) == 1
    fica, verts, apagados, nos_fora = r.unir[0]
    assert fica == "P1" and sorted(apagados) == ["P2", "P3"] and sorted(nos_fora) == ["n1", "n2"]
    assert verts[0] == (0, 0) and verts[-1] == (300, 0)
    assert r.conexoes["n3"] == 2 and r.conexoes["n4"] == 3


def test_linha_cruzando_no_meio_segura_o_no_e_soltos():
    nos = [NoInfo("n1", 100, 0, True), NoInfo("g", 900, 900, True), NoInfo("d", 800, 800, False)]
    trechos = {
        "P1": ([(0, 0), (100, 0)], PVC75),
        "P2": ([(100, 0), (200, 0)], PVC75),
        "D1": ([(100, -30), (100, 30)], ("Derivação", "PVC", 50.0, None, None)),  # cruza no nó
    }
    r = limpar(nos, trechos, 0.1)
    assert r.unir == []
    assert r.soltos_gerados == ["g"] and r.soltos_desenhados == ["d"]


def test_no_no_meio_da_linha_sem_ponta_esta_sem_conexao():
    # ponta antiga de uma lateral que foi esticada: a linha passa por cima, mas nada termina ali
    nos = [NoInfo("velho", 50, 0, True), NoInfo("mao", 70, 0, False)]
    trechos = {"L1": ([(0, 0), (100, 0)], ("Linha lateral", "PEBD", 16.0, None, None))}
    r = limpar(nos, trechos, 0.5)
    assert r.soltos_gerados == ["velho"] and r.soltos_desenhados == ["mao"]
    assert r.conexoes == {"velho": 0, "mao": 0}


def test_ponta_de_lateral_na_principal_nao_segura_o_no():
    nos = [NoInfo("n38", 100, 0, True)]
    trechos = {
        "P1": ([(0, 0), (100, 0)], PVC75),
        "P2": ([(100, 0), (200, 0)], PVC75),
        "L1": ([(100, 50), (100, 0.05)], ("Linha lateral", None, None, None, None)),
    }
    r = limpar(nos, trechos, 0.1)
    assert len(r.unir) == 1 and r.unir[0][3] == ["n38"]


def test_lateral_em_juncao_com_derivacao_segura_o_no():
    nos = [NoInfo("j", 100, 0, True)]
    trechos = {
        "D1": ([(0, 0), (100, 0)], ("Derivação", "PVC", 50.0, None, None)),
        "D2": ([(100, 0), (200, 0)], ("Derivação", "PVC", 50.0, None, None)),
        "L1": ([(100, 0), (100, 30)], ("Linha lateral", None, None, None, None)),
    }
    assert limpar(nos, trechos, 0.1).unir == []
