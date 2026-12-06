# -*- coding: utf-8 -*-
"""Gera as laterais a partir das linhas de plantio: cada linha é esticada até a derivação mais
próxima e a derivação é dividida no ponto de encontro, para a rede poder ser ligada.

Python puro (sem QGIS), para poder ser testado fora do QGIS. Só desenho assistido:
nenhum cálculo hidráulico é feito aqui.
"""
import math
from dataclasses import dataclass, field


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def comprimento(linha):
    return sum(_dist(linha[i], linha[i + 1]) for i in range(len(linha) - 1))


def ponto_mais_proximo(linha, p):
    """(distância, ponto, distância ao longo da linha) do ponto da linha mais perto de p."""
    melhor = None
    acumulado = 0.0
    for i in range(len(linha) - 1):
        a, b = linha[i], linha[i + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
        q = (a[0] + t * dx, a[1] + t * dy)
        d = _dist(p, q)
        if melhor is None or d < melhor[0]:
            melhor = (d, q, acumulado + t * math.sqrt(L2))
        acumulado += math.sqrt(L2)
    return melhor


def _cruzamento(a1, a2, b1, b2):
    """Ponto onde os segmentos a1-a2 e b1-b2 se cruzam, ou None."""
    r = (a2[0] - a1[0], a2[1] - a1[1])
    q = (b2[0] - b1[0], b2[1] - b1[1])
    den = r[0] * q[1] - r[1] * q[0]
    if den == 0:
        return None
    t = ((b1[0] - a1[0]) * q[1] - (b1[1] - a1[1]) * q[0]) / den
    u = ((b1[0] - a1[0]) * r[1] - (b1[1] - a1[1]) * r[0]) / den
    if 0 <= t <= 1 and 0 <= u <= 1:
        return (a1[0] + t * r[0], a1[1] + t * r[1])
    return None


def aproximacao(linha, deriv):
    """Onde a linha chega mais perto da derivação: (distância, ponto da derivação, distância
    ao longo da derivação, distância ao longo da linha). Se as duas se cruzam, a distância é 0."""
    acum_a = 0.0
    for i in range(len(linha) - 1):
        acum_b = 0.0
        for j in range(len(deriv) - 1):
            x = _cruzamento(linha[i], linha[i + 1], deriv[j], deriv[j + 1])
            if x is not None:
                return (0.0, x, acum_b + _dist(deriv[j], x), acum_a + _dist(linha[i], x))
            acum_b += _dist(deriv[j], deriv[j + 1])
        acum_a += _dist(linha[i], linha[i + 1])
    melhor = None
    for fim in (0, -1):  # sem cruzamento, só as pontas da linha podem ser o ponto mais próximo
        d, q, s = ponto_mais_proximo(deriv, linha[fim])
        if melhor is None or d < melhor[0]:
            melhor = (d, q, s, 0.0 if fim == 0 else comprimento(linha))
    return melhor


def dividir(linha, cortes):
    """Divide a linha nas distâncias (ao longo dela) dadas, em ordem crescente.
    Devolve a lista de partes (cada uma, lista de vértices)."""
    partes, atual, acumulado = [], [linha[0]], 0.0
    cortes = list(cortes)
    for i in range(len(linha) - 1):
        a, b = linha[i], linha[i + 1]
        seg = _dist(a, b)
        while cortes and cortes[0] <= acumulado + seg + 1e-9:
            c = cortes.pop(0)
            t = 0.0 if seg == 0 else max(0.0, min(1.0, (c - acumulado) / seg))
            q = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
            if _dist(atual[-1], q) > 1e-9:
                atual.append(q)
            partes.append(atual)
            atual = [q]
        if _dist(atual[-1], b) > 1e-9:
            atual.append(b)
        acumulado += seg
    partes.append(atual)
    return [p for p in partes if len(p) >= 2]


@dataclass
class Resultado:
    laterais: list = field(default_factory=list)   # (id da lateral, id da linha de plantio, vértices)
    divisoes: dict = field(default_factory=dict)   # id da derivação -> partes (a 1ª fica com o id)
    avisos: list = field(default_factory=list)


def gerar(plantio, derivacoes, dist_max, tol_juncao):
    """plantio: lista de (id, vértices). derivacoes: dict id -> vértices.
    dist_max: distância máxima da linha de plantio até a derivação.
    A linha que cruza a derivação no meio (espinha de peixe) vira duas laterais, uma de cada lado,
    que nascem no mesmo ponto. A linha que só encosta com uma ponta vira uma lateral.
    tol_juncao: encontros mais próximos que isso, na mesma derivação, viram um só ponto, e um
    encontro a menos disso da ponta da derivação não divide nada."""
    r = Resultado()
    cortes = {tid: [] for tid in derivacoes}      # tid -> lista de [distância, ponto]
    pendentes = []                                # (id plantio, ponto de encontro, [pedaços da linha])
    for pid, linha in plantio:
        if len(linha) < 2:
            continue
        melhor = None
        for tid, geom in derivacoes.items():
            d, q, s, sl = aproximacao(linha, geom)
            if d <= dist_max and (melhor is None or d < melhor[0]):
                melhor = (d, tid, q, s, sl)
        if melhor is None:
            r.avisos.append(f"Linha de plantio {pid}: nenhuma derivação a até {dist_max:g} m. Ficou sem lateral.")
            continue
        _, tid, q, s, sl = melhor
        total = comprimento(derivacoes[tid])
        if s <= tol_juncao:
            s, q = 0.0, derivacoes[tid][0]
        elif total - s <= tol_juncao:
            s, q = total, derivacoes[tid][-1]
        else:
            for c in cortes[tid]:
                if abs(c[0] - s) <= tol_juncao:
                    s, q = c[0], c[1]
                    break
            else:
                cortes[tid].append([s, q])
        # a linha sai do ponto de encontro para cada lado (uma só se o encontro está numa ponta dela)
        L = comprimento(linha)
        pedacos = []
        if sl > tol_juncao:
            pedacos.append(dividir(linha, [sl])[0][::-1])
        if L - sl > tol_juncao:
            pedacos.append(dividir(linha, [sl])[-1])
        pendentes.append((pid, q, pedacos))

    for pid, q, pedacos in pendentes:
        for k, parte in enumerate(pedacos):
            # parte[0] é o ponto da linha no encontro; a lateral começa no ponto da derivação
            lat = [q] + (list(parte) if _dist(q, parte[0]) > 1e-6 else list(parte[1:]))
            r.laterais.append(("L" + str(pid) + ("" if k == 0 else "b"), pid, lat))
    for tid, lista in cortes.items():
        if lista:
            r.divisoes[tid] = dividir(derivacoes[tid], sorted(c[0] for c in lista))
    return r


def conexoes(laterais, derivacoes, tol):
    """Onde cada lateral toca uma derivação, a rede precisa de um nó.

    laterais e derivacoes: dict id -> vértices. Vale a ponta da lateral encostada (até tol) em
    qualquer ponto da derivação e o cruzamento no meio da lateral.
    Devolve (divisões das derivações, divisões das laterais): dict id -> partes, só para os
    trechos que precisam ser cortados (encontros a menos de tol da ponta do trecho não cortam)."""
    cortes_d = {tid: [] for tid in derivacoes}
    cortes_l = {lid: [] for lid in laterais}

    def anotar(lista, s, total):
        if s <= tol or total - s <= tol:
            return
        if all(abs(c - s) > tol for c in lista):
            lista.append(s)

    for lid, lat in laterais.items():
        if len(lat) < 2:
            continue
        L = comprimento(lat)
        for tid, der in derivacoes.items():
            if len(der) < 2:
                continue
            D = comprimento(der)
            # cruzamentos (inclui a ponta da lateral exatamente sobre a derivação)
            acum_a = 0.0
            for i in range(len(lat) - 1):
                acum_b = 0.0
                for j in range(len(der) - 1):
                    x = _cruzamento(lat[i], lat[i + 1], der[j], der[j + 1])
                    if x is not None:
                        anotar(cortes_d[tid], acum_b + _dist(der[j], x), D)
                        anotar(cortes_l[lid], acum_a + _dist(lat[i], x), L)
                    acum_b += _dist(der[j], der[j + 1])
                acum_a += _dist(lat[i], lat[i + 1])
            # ponta da lateral encostada na derivação (sem cruzar)
            for ponta in (lat[0], lat[-1]):
                d, _q, s = ponto_mais_proximo(der, ponta)
                if d <= tol:
                    anotar(cortes_d[tid], s, D)
    div_d = {t: dividir(derivacoes[t], sorted(c)) for t, c in cortes_d.items() if c}
    div_l = {l: dividir(laterais[l], sorted(c)) for l, c in cortes_l.items() if c}
    return div_d, div_l
