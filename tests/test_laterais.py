# -*- coding: utf-8 -*-
from irrigis.laterais import comprimento, dividir, gerar, ponto_mais_proximo


def test_ponto_mais_proximo_e_dividir():
    linha = [(0, 0), (10, 0), (10, 10)]
    d, q, s = ponto_mais_proximo(linha, (10, 4))
    assert (d, q, s) == (0.0, (10.0, 4.0), 14.0)
    partes = dividir(linha, [4, 14])
    assert partes == [[(0, 0), (4.0, 0.0)], [(4.0, 0.0), (10, 0), (10.0, 4.0)], [(10.0, 4.0), (10, 10)]]
    assert abs(sum(comprimento(p) for p in partes) - 20) < 1e-9


def test_espinha_de_peixe_laterais_dos_dois_lados_dividem_uma_vez():
    deriv = {"D": [(0, 0), (100, 0)]}
    # duas linhas de plantio, uma de cada lado, com 0,3 m de diferença ao longo da derivação
    plantio = [("P1", [(40.0, 3.0), (40.0, 80.0)]), ("P2", [(40.3, -3.0), (40.3, -80.0)])]
    r = gerar(plantio, deriv, 5, 0.5)
    assert len(r.divisoes["D"]) == 2          # um corte só: duas partes
    (_, _, l1), (_, _, l2) = r.laterais
    assert l1[0] == l2[0] == (40.0, 0.0)      # as duas nascem no mesmo ponto
    assert l1[1] == (40.0, 3.0) and l1[-1] == (40.0, 80.0)
    assert l2[-1] == (40.3, -80.0)


def test_linha_desenhada_de_fora_para_dentro_e_ponta_da_derivacao():
    deriv = {"D": [(0, 0), (100, 0)]}
    plantio = [("P1", [(0.2, 50.0), (0.2, 1.0)]), ("P2", [(99.8, 1.0), (99.8, 50.0)])]
    r = gerar(plantio, deriv, 5, 0.5)
    assert r.divisoes == {}                    # encontros na ponta da derivação: sem divisão
    assert r.laterais[0][2][0] == (0, 0) and r.laterais[0][2][-1] == (0.2, 50.0)  # reorientada
    assert r.laterais[1][2][0] == (100, 0)


def test_sem_derivacao_perto_e_escolha_da_mais_proxima():
    deriv = {"A": [(0, 0), (100, 0)], "B": [(0, 20), (100, 20)]}
    r = gerar([("P1", [(50, 18), (50, 60)]), ("P2", [(50, 200), (50, 300)])], deriv, 5, 0.5)
    assert {x[1] for x in r.laterais} == {"P1"} and "B" in r.divisoes and "A" not in r.divisoes
    assert any("P2" in a for a in r.avisos)


def test_linha_que_cruza_a_derivacao_no_meio_vira_duas_laterais():
    # espinha de peixe como no projeto: a derivação atravessa as linhas de plantio de ~90 m
    deriv = {"D": [(0, 0), (50, 0), (60, 0)]}
    plantio = [("P1", [(20.0, -45.0), (20.0, 45.0)]), ("P2", [(25.0, 45.0), (25.0, -45.0)])]
    r = gerar(plantio, deriv, 5, 0.5)
    assert [x[0] for x in r.laterais] == ["LP1", "LP1b", "LP2", "LP2b"]
    assert all(lat[0][1] == 0 for _, _, lat in r.laterais)         # todas nascem na derivação
    assert comprimento(r.laterais[0][2]) == 45 and comprimento(r.laterais[1][2]) == 45
    assert sorted(lat[-1][1] for _, _, lat in r.laterais) == [-45.0, -45.0, 45.0, 45.0]
    assert len(r.divisoes["D"]) == 3                                # cortes em x=20 e x=25


def test_conexoes_ponta_no_meio_e_cruzamento():
    from irrigis.laterais import conexoes
    deriv = {"D": [(0.0, 0.0), (100.0, 0.0)]}
    laterais = {
        "A": [(30.0, 0.2), (30.0, 50.0)],      # ponta encostada no meio da derivação
        "B": [(60.0, -40.0), (60.0, 40.0)],    # cruza a derivação no meio da lateral
        "C": [(100.0, 0.1), (100.0, 50.0)],    # ponta na ponta da derivação: não corta nada
        "E": [(30.3, -0.1), (30.3, -50.0)],    # outro lado, a 0,3 m de A: o mesmo corte
    }
    dd, dl = conexoes(laterais, deriv, 0.5)
    partes = dd["D"]
    assert [round(p[-1][0], 6) for p in partes] == [30.0, 60.0, 100.0]
    assert list(dl) == ["B"]
    assert [round(p[-1][1], 6) for p in dl["B"]] == [0.0, 40.0]
