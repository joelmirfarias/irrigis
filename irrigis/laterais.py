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
    laterais: list = field(default_factory=list)   # (id da linha de plantio, vértices da lateral)
    divisoes: dict = field(default_factory=dict)   # id da derivação -> partes (a 1ª fica com o id)
    avisos: list = field(default_factory=list)


def gerar(plantio, derivacoes, dist_max, tol_juncao):
    """plantio: lista de (id, vértices). derivacoes: dict id -> vértices.
    dist_max: distância máxima da ponta da linha de plantio até a derivação.
    tol_juncao: pontos de encontro mais próximos que isso, na mesma derivação, viram um só
    (laterais dos dois lados da derivação, em espinha de peixe) e pontos a menos disso da ponta
    da derivação não dividem nada."""
    r = Resultado()
    cortes = {tid: [] for tid in derivacoes}      # tid -> lista de [distância, ponto]
    pendentes = []                                # (id plantio, tid, índice do corte, vértices da linha, ponta)
    for pid, linha in plantio:
        if len(linha) < 2:
            continue
        melhor = None
        for tid, geom in derivacoes.items():
            for fim in (0, -1):
                d, q, s = ponto_mais_proximo(geom, linha[fim])
                if d <= dist_max and (melhor is None or d < melhor[0]):
                    melhor = (d, tid, q, s, fim)
        if melhor is None:
            r.avisos.append(f"Linha de plantio {pid}: nenhuma derivação a até {dist_max:g} m das pontas. Ficou sem lateral.")
            continue
        _, tid, q, s, fim = melhor
        total = comprimento(derivacoes[tid])
        if s <= tol_juncao:
            s, q = 0.0, derivacoes[tid][0]
        elif total - s <= tol_juncao:
            s, q = total, derivacoes[tid][-1]
        elif s > 0:
            for c in cortes[tid]:
                if abs(c[0] - s) <= tol_juncao:
                    s, q = c[0], c[1]
                    break
            else:
                cortes[tid].append([s, q])
        pendentes.append((pid, q, linha if fim == 0 else linha[::-1]))

    for pid, q, linha in pendentes:
        lat = [q] + list(linha) if _dist(q, linha[0]) > 1e-6 else [q] + list(linha[1:])
        r.laterais.append((pid, lat))
    for tid, lista in cortes.items():
        if lista:
            r.divisoes[tid] = dividir(derivacoes[tid], sorted(c[0] for c in lista))
    return r
