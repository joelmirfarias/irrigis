# -*- coding: utf-8 -*-
from irrigis.setores import aparar, cortes_por_pontas, herdar
from irrigis.rede import No, Trecho, ligar, TIPO_CAPTACAO


def _rede():
    # principal em y=0; secundária sobe em x=100 até y=50; derivação em y=50 de x=100 a x=200,
    # com laterais em x=120, 140 e 160 (a derivação passa da última até x=200)
    return {
        "P": ([(0, 0), (300, 0)], "Principal"),
        "S": ([(100, 0), (100, 50)], "Secundária"),
        "D1": ([(100, 50), (120, 50)], "Derivação"),
        "D2": ([(120, 50), (140, 50)], "Derivação"),
        "D3": ([(140, 50), (160, 50)], "Derivação"),
        "D4": ([(160, 50), (200, 50)], "Derivação"),
        "L1": ([(120, 50), (120, 90)], "Linha lateral"),
        "L2": ([(140, 50), (140, 90)], "Linha lateral"),
        "L3": ([(160, 50), (160, 90)], "Linha lateral"),
    }


def test_principal_cortada_onde_a_secundaria_encosta():
    div = cortes_por_pontas(_rede(), 0.1)
    assert list(div) == ["P"]
    assert div["P"][0][-1] == (100, 0) and div["P"][1][0] == (100, 0)


def test_derivacao_aparada_na_ultima_lateral():
    assert aparar(_rede(), 0.1) == ["D4"]


def test_sem_lateral_ou_sem_alimentacao_nao_apara():
    r = {k: v for k, v in _rede().items() if not k.startswith("L")}
    assert aparar(r, 0.1) == []
    r = {k: v for k, v in _rede().items() if k != "S"}
    assert aparar(r, 0.1) == []


def test_lateral_e_secundaria_herdam_o_setor_da_derivacao():
    poli = {"D1": 2, "D2": 2, "D3": 2, "D4": 2, "L1": 5, "L2": None, "S": 7, "P": None, "L3": 2}
    dados = {k: (v, r, poli.get(k)) for k, (v, r) in _rede().items()}
    setor, avisos = herdar(dados, 0.1)
    assert setor["L1"] == 2 and setor["L2"] == 2 and setor["S"] == 2 and setor["P"] is None
    assert avisos == []


def test_secundaria_com_dois_setores_fica_sem_setor():
    dados = {k: (v, r, 1 if k in ("D1", "D2") else 3) for k, (v, r) in _rede().items()}
    dados["DX"] = ([(100, 50), (60, 50)], "Derivação", 9)
    setor, avisos = herdar(dados, 0.1)
    assert setor["S"] is None and "mais de um setor" in avisos[0]


def test_no_da_secundaria_na_principal_vira_cavalete():
    nos = [No("E", 0, 0, TIPO_CAPTACAO)]
    trechos = [Trecho("P1", (0, 0), (100, 0), rede="Principal"),
               Trecho("P2", (100, 0), (300, 0), rede="Principal"),
               Trecho("S", (100, 0), (100, 50), rede="Secundária")]
    c = iter(range(100))
    r = ligar(nos, trechos, 0.1, lambda: f"N{next(c)}")
    assert r.nos[r.trechos["S"].no_montante].tipo == "Válvula de setor"


def test_tronco_de_secundaria_para_dois_setores():
    # principal -> S1 (tronco) -> ponto (100,50); dali S2 vai ao setor 3 e a derivação D do setor 2
    dados = {
        "P": ([(0, 0), (300, 0)], "Principal", None),
        "S1": ([(100, 0), (100, 50)], "Secundária", 9),
        "S2": ([(100, 50), (100, 100)], "Secundária", 9),
        "D2": ([(100, 50), (150, 50)], "Derivação", 2),
        "D3": ([(100, 100), (150, 100)], "Derivação", 3),
    }
    setor, avisos = herdar(dados, 0.1)
    assert setor["S2"] == 3 and setor["S1"] is None
    assert "(2, 3)" in avisos[0]


def test_secundarias_paralelas_lado_a_lado_nao_se_misturam():
    # duas secundárias a 0,4 m uma da outra, cada uma para o seu setor (caso da Piabinha)
    dados = {
        "P": ([(0, 0), (300, 0)], "Principal", None),
        "SA": ([(100, 0), (100, 50)], "Secundária", None),
        "SB": ([(100.4, 0), (100.4, 60)], "Secundária", None),
        "DA": ([(100, 50), (150, 50)], "Derivação", 2),
        "DB": ([(100.4, 60), (150, 60)], "Derivação", 3),
    }
    setor, avisos = herdar(dados, 0.5)
    assert setor["SA"] == 2 and setor["SB"] == 3 and avisos == []
    assert set(cortes_por_pontas({k: (v, r) for k, (v, r, _s) in dados.items()}, 0.5)) == {"P"}


def test_trecho_entre_cavalete_e_derivacao_vira_secundaria():
    from irrigis.setores import virar_secundaria
    r = {
        "P": ([(0, 0), (300, 0)], "Principal"),
        "D0a": ([(100, 0), (100, 30)], "Derivação"),     # do cavalete subindo, sem lateral
        "D0b": ([(100, 30), (100, 50)], "Derivação"),
        "D1": ([(100, 50), (120, 50)], "Derivação"),
        "D2": ([(120, 50), (140, 50)], "Derivação"),
        "L0": ([(100, 50), (100, 90)], "Linha lateral"),  # primeira lateral no fim do trecho que sobe
        "L1": ([(120, 50), (120, 90)], "Linha lateral"),
        "L2": ([(140, 50), (140, 90)], "Linha lateral"),
    }
    assert virar_secundaria(r, 0.1) == ["D0a", "D0b"]
    sem_lat = {k: v for k, v in r.items() if not k.startswith("L")}
    assert virar_secundaria(sem_lat, 0.1) == []


def test_ultima_lateral_na_ponta_da_derivacao_e_juncao():
    nos = [No("E", 0, 0, TIPO_CAPTACAO)]
    trechos = [Trecho("P", (0, 0), (100, 0), rede="Principal"),
               Trecho("D", (100, 0), (100, 50), rede="Derivação"),
               Trecho("L", (100, 50), (150, 50), rede="Linha lateral")]
    c = iter(range(100))
    r = ligar(nos, trechos, 0.1, lambda: f"N{next(c)}")
    assert r.nos[r.trechos["L"].no_montante].tipo == "Junção"


def test_derivacao_fora_do_setor_avisa():
    dados = {k: (v, r, None if k == "D4" else 2) for k, (v, r) in _rede().items()}
    _setor, avisos = herdar(dados, 0.1)
    assert any("1 trecho(s) de derivação fora do setor" in a for a in avisos)


def test_no_desenhado_no_meio_corta_o_trecho():
    from irrigis.setores import cortes_por_nos
    trechos = {"a": ([(0, 0), (1, 0), (2, 0), (4, 0)], "Adutora"),
               "l": ([(0, 5), (10, 5)], "Linha lateral")}
    pontos = [(1, 0), (2, 0.001), (3.9, 0), (5, 5), (0, 3)]
    c = cortes_por_nos(trechos, pontos, 0.5)
    assert list(c) == ["a"]                      # lateral não é cortada
    assert [p[-1] for p in c["a"]] == [(1, 0), (2.0, 0), (4, 0)]  # perto da ponta (3,9) não corta


def test_caminho_do_cavalete_ate_a_captacao():
    from irrigis.setores import caminhos
    T = [  # na ordem do CSV (pontas primeiro)
        {"id": "L1", "rede": "Linha lateral", "setor": 1, "trecho_montante": "D1", "no_montante": "n3"},
        {"id": "D1", "rede": "Derivação", "setor": 1, "trecho_montante": "S1", "no_montante": "n2"},
        {"id": "S1", "rede": "Secundária", "setor": 1, "trecho_montante": "P2", "no_montante": "CAV1"},
        {"id": "D2", "rede": "Derivação", "setor": 2, "trecho_montante": "P1", "no_montante": "CAV2"},
        {"id": "P2", "rede": "Principal", "setor": None, "trecho_montante": "P1", "no_montante": "CAV2"},
        {"id": "P1", "rede": "Principal", "setor": None, "trecho_montante": "A", "no_montante": "K"},
        {"id": "A", "rede": "Adutora", "setor": None, "trecho_montante": "SU", "no_montante": "B"},
        {"id": "SU", "rede": "Sucção", "setor": None, "trecho_montante": None, "no_montante": "C"},
    ]
    c = caminhos(T)
    assert c[1] == ("CAV1", ["P2", "P1", "A", "SU"], None)
    assert c[2] == ("CAV2", ["P1", "A", "SU"], None)


def test_setor_dos_nos():
    from irrigis.setores import setor_dos_nos
    nos = {"CAV": ("Válvula de setor", 1), "J": ("Junção", 2), "S1": ("Passagem", None),
           "P": ("Passagem", None)}
    trechos = [("Principal", None, "X", "CAV"), ("Secundária", 3, "CAV", "S1"),
               ("Principal", None, "CAV", "P")]
    r = setor_dos_nos(nos, trechos)
    assert r == {"CAV": None, "J": 2, "S1": 3, "P": None}
