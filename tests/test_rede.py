# -*- coding: utf-8 -*-
import itertools

from irrigis.rede import No, Trecho, ligar, TIPO_CAPTACAO, TIPO_BOMBA, TIPO_CABECAL, TIPO_PONTA, TIPO_JUNCAO, TIPO_PASSAGEM


def _ids():
    c = itertools.count(1)
    return lambda: f"N{next(c)}"


def test_linha_simples_e_desenho_invertido():
    # entrada -> D1 (50 m) -> D2 (80 m); o segundo trecho foi desenhado ao contrário
    nos = [No("E", 0, 0, TIPO_CAPTACAO)]
    trechos = [Trecho("T1", (0, 0), (50, 0)), Trecho("T2", (130, 0), (50.05, 0))]
    r = ligar(nos, trechos, 0.1, _ids())
    t1, t2 = r.trechos["T1"], r.trechos["T2"]
    assert t1.no_montante == "E" and t1.trecho_montante is None and t1.nivel == 1
    assert t2.no_montante == t1.no_jusante and t2.trecho_montante == "T1" and t2.nivel == 2
    assert t2.invertido and not t1.invertido
    assert t2.ordem < t1.ordem  # ponta primeiro
    assert r.nos[t1.no_jusante].tipo == TIPO_PASSAGEM
    assert r.nos[t2.no_jusante].tipo == TIPO_PONTA
    assert r.avisos == []


def test_bifurcacao_tres_ramais():
    # como o nó cb6587e1 do Projeto Zero: três ramais saindo de uma junção
    nos = [No("E", 0, 0, TIPO_CAPTACAO)]
    trechos = [Trecho("A", (0, 0), (100, 0)),
               Trecho("R1", (100, 0), (100, 50)),
               Trecho("R2", (100, 0), (200, 0)),
               Trecho("R3", (100, -50), (100, 0))]
    r = ligar(nos, trechos, 0.5, _ids())
    j = r.trechos["A"].no_jusante
    assert r.nos[j].tipo == TIPO_JUNCAO
    for tid in ("R1", "R2", "R3"):
        assert r.trechos[tid].trecho_montante == "A"
        assert r.trechos[tid].no_montante == j
        assert r.trechos[tid].ordem < r.trechos["A"].ordem
    assert r.trechos["R3"].invertido
    assert sorted(t.ordem for t in r.trechos.values()) == [1, 2, 3, 4]


def test_tipo_escolhido_nao_e_sobrescrito_e_avisos():
    nos = [No("E", 0, 0, TIPO_CAPTACAO), No("V", 10, 0, "Válvula"), No("solto", 500, 500, "")]
    trechos = [Trecho("T1", (0, 0), (10, 0)), Trecho("T2", (10, 0), (20, 0)),
               Trecho("ilha", (300, 0), (310, 0))]
    r = ligar(nos, trechos, 0.1, _ids())
    assert r.nos["V"].tipo == "Válvula"
    texto = " ".join(r.avisos)
    assert "ilha não está ligado" in texto
    assert "solto não toca" in texto


def test_anel_e_meio_de_trecho_e_sem_entrada():
    nos = [No("E", 0, 0, TIPO_CAPTACAO)]
    trechos = [Trecho("a", (0, 0), (10, 0)), Trecho("b", (10, 0), (10, 10)),
               Trecho("c", (10, 10), (0, 0))]
    r = ligar(nos, trechos, 0.1, _ids())
    assert any("anel" in a for a in r.avisos)

    trechos = [Trecho("p", (0, 0), (100, 0)), Trecho("q", (50, 0), (50, 40))]
    r = ligar([No("E", 0, 0, TIPO_CAPTACAO)], trechos, 0.1, _ids())
    assert any("meio do trecho p" in a for a in r.avisos)

    r = ligar([], [Trecho("x", (0, 0), (1, 0))], 0.1, _ids())
    assert any("Nenhum nó do tipo Captação" in a for a in r.avisos)


def test_lateral_so_liga_em_derivacao():
    nos = [No("E", 0, 0, TIPO_CAPTACAO)]
    trechos = [Trecho("P1", (0, 0), (100, 0), rede="Principal"),
               Trecho("P2", (100, 0), (200, 0), rede="Principal"),
               Trecho("D1", (100, 0), (100, 50), rede="Derivação"),
               Trecho("LP", (200, 0), (200, 30), rede="Linha lateral"),   # na ponta da principal: não liga
               Trecho("LD", (100, 50), (130, 50), rede="Linha lateral")]  # na ponta da derivação: liga
    r = ligar(nos, trechos, 0.1, _ids())
    assert r.trechos["LD"].trecho_montante == "D1"
    assert r.trechos["LP"].no_montante is None
    assert any("Lateral LP toca a linha Principal" in a for a in r.avisos)


def test_lateral_com_uma_ponta_na_principal_fica_ligada_pela_derivacao():
    # caso da Piabinha: lateral sai da derivação e a outra ponta caiu num nó da principal
    nos = [No("E", 0, 0, TIPO_CAPTACAO)]
    trechos = [Trecho("P1", (0, 0), (100, 0), rede="Principal"),
               Trecho("P2", (100, 0), (200, 0), rede="Principal"),
               Trecho("D1", (200, 0), (200, 50), rede="Derivação"),
               Trecho("D2", (200, 50), (100, 50), rede="Derivação"),
               Trecho("L1", (100, 50), (100, 0.05), rede="Linha lateral")]
    r = ligar(nos, trechos, 0.1, _ids())
    l1 = r.trechos["L1"]
    assert l1.trecho_montante == "D2"
    assert l1.no_jusante not in (r.trechos["P1"].no_jusante, r.trechos["P2"].no_montante)
    assert not any("anel" in a for a in r.avisos)
    assert not any("encosta no meio" in a for a in r.avisos)
    assert any("ficou ligada só pela outra ponta" in a for a in r.avisos)


def test_topologia_captacao_bomba_cabecal():
    # captação -> sucção -> bomba -> adutora -> cabeçal -> principal -> cavalete -> derivação
    nos = [No("C", 0, 0, TIPO_CAPTACAO), No("B", 5, 0, TIPO_BOMBA), No("K", 50, 0, TIPO_CABECAL)]
    trechos = [Trecho("s", (0, 0), (5, 0), rede="Sucção"), Trecho("a", (5, 0), (50, 0), rede="Adutora"),
               Trecho("p", (50, 0), (90, 0), rede="Principal"), Trecho("d", (90, 0), (90, 30), rede="Derivação")]
    r = ligar(nos, trechos, 0.1, _ids())
    assert r.avisos == []
    assert r.trechos["s"].no_montante == "C" and r.trechos["a"].no_montante == "B"
    assert r.nos["C"].tipo == TIPO_CAPTACAO and r.nos["B"].tipo == TIPO_BOMBA and r.nos["K"].tipo == TIPO_CABECAL
    assert r.nos[r.trechos["d"].no_montante].tipo == "Válvula de setor"


def test_topologia_fora_de_ordem_avisa():
    # adutora antes da bomba, sem cabeçal, derivação direto na adutora
    nos = [No("C", 0, 0, TIPO_CAPTACAO), No("B", 20, 0, TIPO_BOMBA)]
    trechos = [Trecho("a1", (0, 0), (20, 0), rede="Adutora"), Trecho("s", (20, 0), (25, 0), rede="Sucção"),
               Trecho("a2", (25, 0), (60, 0), rede="Adutora"), Trecho("p", (60, 0), (90, 0), rede="Principal"),
               Trecho("d", (60, 0), (60, 30), rede="Derivação")]
    r = ligar(nos, trechos, 0.1, _ids())
    texto = " ".join(r.avisos)
    assert "a1 (Adutora) fica antes da bomba" in texto
    assert "s é Sucção, mas fica depois da bomba" in texto
    assert "não recebe sucção" in texto
    assert "Cabeçal de controle" in texto
    assert "sai direto da adutora" in texto


def test_sem_captacao_comeca_na_bomba():
    r = ligar([No("B", 0, 0, TIPO_BOMBA)], [Trecho("a", (0, 0), (10, 0), rede="Adutora")], 0.1, _ids())
    assert r.trechos["a"].no_montante == "B"
    assert any("orientada a partir da bomba" in a for a in r.avisos)


def test_lateral_no_meio_da_derivacao_inteira():
    # derivação inteira (Joelmir, 08/12/2026): laterais saem do meio dela, sem cortar
    nos = [No("E", 0, 0, TIPO_CAPTACAO), No("J1", 40, 0), No("J2", 70, 0)]
    trechos = [Trecho("D", (100, 0), (0, 0), rede="Derivação"),          # desenhada ao contrário
               Trecho("L1", (40, 0), (40, 30), rede="Linha lateral"),
               Trecho("L2", (40, -30), (40, 0), rede="Linha lateral"),
               Trecho("L3", (70, 0), (70, 30), rede="Linha lateral"),
               Trecho("L4", (100, 0), (100, 30), rede="Linha lateral")]
    r = ligar(nos, trechos, 0.1, _ids())
    d = r.trechos["D"]
    assert d.no_montante == "E" and d.invertido
    for tid, frac in (("L1", 0.4), ("L2", 0.4), ("L3", 0.7), ("L4", 1.0)):
        t = r.trechos[tid]
        assert t.trecho_montante == "D" and t.ordem < d.ordem
        assert abs(t.frac_montante - frac) < 1e-9
    assert r.trechos["L1"].no_montante == "J1" and not r.trechos["L1"].invertido
    assert r.trechos["L2"].no_montante == "J1" and r.trechos["L2"].invertido
    assert r.nos["J1"].tipo == TIPO_JUNCAO and r.nos["J2"].tipo == TIPO_JUNCAO
    assert d.frac_montante is None
    assert not any("meio do trecho" in a for a in r.avisos), r.avisos


def test_primeira_lateral_no_inicio_da_derivacao_sai_dela():
    nos = [No("E", 0, 0, TIPO_CAPTACAO)]
    trechos = [Trecho("S", (0, 0), (50, 0), rede="Secundária"),
               Trecho("D", (50, 0), (150, 0), rede="Derivação"),
               Trecho("L1", (50, 0), (50, 30), rede="Linha lateral"),
               Trecho("L2", (150, 0), (150, 30), rede="Linha lateral")]
    r = ligar(nos, trechos, 0.1, _ids())
    assert r.trechos["L1"].trecho_montante == "D" and r.trechos["L1"].frac_montante == 0.0
    assert r.trechos["L2"].trecho_montante == "D" and r.trechos["L2"].frac_montante == 1.0
    assert r.trechos["L1"].ordem < r.trechos["D"].ordem < r.trechos["S"].ordem


def test_lateral_no_meio_da_derivacao_nao_avisa_antes_da_bomba():
    nos = [No("C", 0, 0, TIPO_CAPTACAO), No("B", 10, 0, TIPO_BOMBA), No("J", 60, 0)]
    trechos = [Trecho("S", (0, 0), (10, 0), rede="Sucção"),
               Trecho("A", (10, 0), (20, 0), rede="Principal"),
               Trecho("D", (20, 0), (100, 0), rede="Derivação"),
               Trecho("L", (60, 0), (60, 30), rede="Linha lateral")]
    r = ligar(nos, trechos, 0.1, _ids())
    assert r.trechos["L"].trecho_montante == "D"
    assert not any("antes da bomba" in a for a in r.avisos), r.avisos
