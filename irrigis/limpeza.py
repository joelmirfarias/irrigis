# -*- coding: utf-8 -*-
"""Limpeza de nós que sobraram na rede. Python puro (sem QGIS).

Regras (Joelmir, 06/12/2026):
- Nó gerado pelo plugin com exatamente dois trechos ligados, da mesma rede e com o mesmo
  material, diâmetro, PN e código do tubo, não representa nada no campo: o nó sai e os dois
  trechos viram um só. Diâmetro ou material diferente é redução: o nó fica.
- Derivação inteira (Joelmir, 08/12/2026): onde só laterais saem de um nó entre dois pedaços
  iguais de derivação, os pedaços viram um só e o nó fica (é a junção da lateral). A derivação
  não é mais seccionada nas laterais; a planilha calcula a perda lateral a lateral.
- Nó sem nenhuma ponta de trecho fica "sem conexão", mesmo que uma linha passe por cima dele. O gerado pode ser apagado (o plugin pergunta);
  o desenhado à mão só recebe aviso.
"""
import math
from dataclasses import dataclass, field


REDE_LATERAL = "Linha lateral"
REDE_DERIVACAO = "Derivação"


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _dist_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return _dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return _dist(p, (a[0] + t * dx, a[1] + t * dy))


@dataclass
class NoInfo:
    id: str
    x: float
    y: float
    gerado: bool


@dataclass
class Resultado:
    unir: list = field(default_factory=list)        # (id que fica, vértices novos, [ids apagados], id do nó)
    soltos_gerados: list = field(default_factory=list)
    soltos_desenhados: list = field(default_factory=list)
    conexoes: dict = field(default_factory=dict)    # id do nó -> nº de trechos ligados (depois de unir)
    derivacoes_unidas: int = 0                      # junções de lateral onde a derivação foi unida


def limpar(nos, trechos, tol):
    """nos: lista de NoInfo. trechos: dict id -> (vértices, chave) onde chave = (rede, material,
    diâmetro, PN, código do tubo): só se unem trechos de chave igual."""
    geo = {t: list(v) for t, (v, _k) in trechos.items()}
    chave = {t: k for t, (_v, k) in trechos.items()}
    r = Resultado()
    ordem = {}  # id que fica -> posição em r.unir
    juncoes = []  # nós que ficam (lateral saindo da derivação unida)

    def pontas_em(n):
        p = (n.x, n.y)
        return [(t, 0 if _dist(v[0], p) <= tol else -1) for t, v in geo.items()
                if _dist(v[0], p) <= tol or _dist(v[-1], p) <= tol]

    # junção de lateral ainda sem nó (derivação acabou de ser cortada nesta ligação): ponto virtual
    virtuais = set()
    for t, v in list(geo.items()):
        if chave[t][0] != REDE_DERIVACAO:
            continue
        for p in (v[0], v[-1]):
            if any(_dist(p, (n.x, n.y)) <= tol for n in nos):
                continue
            nv = NoInfo(f"_virtual{len(virtuais)}", p[0], p[1], True)
            nos = nos + [nv]
            virtuais.add(nv.id)

    mudou = True
    while mudou:
        mudou = False
        for n in nos:
            if not n.gerado:
                continue
            ps = pontas_em(n)
            todas = {t for t, _e in ps}
            # laterais só se ligam em derivação: ponta de lateral num nó da principal (adutora,
            # secundária) sem derivação ali não conta, e a principal pode ser unida de novo
            redes = {chave[t][0] for t, _e in ps}
            if REDE_LATERAL in redes and REDE_DERIVACAO not in redes and redes - {REDE_LATERAL, None, ""}:
                ps = [(t, e) for t, e in ps if chave[t][0] != REDE_LATERAL]
            # junção de lateral entre dois pedaços de derivação: a derivação é unida e o nó fica
            fica = False
            if redes == {REDE_LATERAL, REDE_DERIVACAO}:
                der = [(t, e) for t, e in ps if chave[t][0] == REDE_DERIVACAO]
                if len(der) == 2:
                    ps, fica = der, True
            if n.id in virtuais and not fica:
                continue
            if len(ps) != 2 or ps[0][0] == ps[1][0]:
                continue
            (ta, ea), (tb, eb) = ps
            if chave[ta] != chave[tb]:
                continue
            # algo encostado no meio de um dos dois (lateral saindo dali): o nó fica
            p = (n.x, n.y)
            if any(t not in todas and any(_dist_seg(p, v[i], v[i + 1]) <= tol for i in range(len(v) - 1))
                   for t, v in geo.items()):
                continue
            a = geo[ta] if ea == -1 else geo[ta][::-1]   # a termina no nó
            b = geo[tb] if eb == 0 else geo[tb][::-1]    # b começa no nó
            geo[ta] = a + b[1:]
            del geo[tb]
            if ta in ordem:
                r.unir[ordem[ta]][1] = geo[ta]
            else:
                ordem[ta] = len(r.unir)
                r.unir.append([ta, geo[ta], [], []])
            r.unir[ordem[ta]][2].append(tb)
            if fica:
                if n.id not in virtuais:
                    juncoes.append(n)
                r.derivacoes_unidas += 1
            else:
                r.unir[ordem[ta]][3].append(n.id)
            if tb in ordem:  # tb já tinha absorvido outros: passam para ta
                antigo = r.unir[ordem.pop(tb)]
                r.unir[ordem[ta]][2].extend(antigo[2])
                r.unir[ordem[ta]][3].extend(antigo[3])
                antigo[0] = None
            nos = [m for m in nos if m.id != n.id]
            mudou = True
            break
    r.unir = [tuple(u) for u in r.unir if u[0] is not None]

    for n in juncoes:
        r.conexoes[n.id] = len(pontas_em(n)) + 2   # laterais + a derivação que passa
    for n in nos:
        if n.id in virtuais:
            continue
        p = (n.x, n.y)
        # só conta ponta de trecho: nó que fica no meio de uma linha, sem nenhuma ponta ali
        # (ex.: ponta antiga de uma lateral que foi esticada), não liga nada e está sem conexão
        k = len(pontas_em(n))
        r.conexoes[n.id] = k
        if k == 0:
            (r.soltos_gerados if n.gerado else r.soltos_desenhados).append(n.id)
    return r
