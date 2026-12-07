# -*- coding: utf-8 -*-
"""Regras de setor e de ligação entre redes. Python puro (sem QGIS).

Regras (Joelmir, 06/12/2026; o IrriGIS só trata gotejamento):
- A derivação pega o setor do polígono de setor onde está.
- A lateral herda o setor da derivação onde está ligada.
- A secundária herda o setor da derivação que ela alimenta, não o do polígono.
- Onde uma secundária ou uma derivação encosta numa principal, a principal é cortada ali; esse
  nó é o cavalete (válvula de setor). Derivação que encosta no meio de uma secundária também a corta.
- A derivação que passa da última lateral do setor é aparada nessa lateral.
"""
from .laterais import dividir, ponto_mais_proximo, comprimento

LATERAL = "Linha lateral"
DERIVACAO = "Derivação"
SECUNDARIA = "Secundária"
PRINCIPAL = "Principal"


def _toca(ponto, linha, tol):
    return len(linha) >= 2 and ponto_mais_proximo(linha, ponto)[0] <= tol


def _ligadas(a, b, tol):
    """Duas linhas se ligam se a ponta de uma encosta em qualquer ponto da outra."""
    return any(_toca(p, b, tol) for p in (a[0], a[-1])) or any(_toca(p, a, tol) for p in (b[0], b[-1]))


def cortes_por_pontas(trechos, tol):
    """trechos: dict id -> (vértices, rede). Onde a ponta de uma secundária ou derivação encosta
    no meio de uma principal (ou a ponta de uma derivação no meio de uma secundária), a linha
    que recebe é cortada. Devolve dict id -> partes, só dos trechos que precisam ser cortados."""
    recebe = {SECUNDARIA: (PRINCIPAL,), DERIVACAO: (PRINCIPAL, SECUNDARIA)}
    cortes = {}
    for tid, (v, rede) in trechos.items():
        if rede not in recebe or len(v) < 2:
            continue
        for aid, (alvo, rede_alvo) in trechos.items():
            if aid == tid or rede_alvo not in recebe[rede] or len(alvo) < 2:
                continue
            total = comprimento(alvo)
            for ponta in (v[0], v[-1]):
                d, _q, s = ponto_mais_proximo(alvo, ponta)
                if d > tol or s <= tol or total - s <= tol:
                    continue
                lista = cortes.setdefault(aid, [])
                if all(abs(c - s) > tol for c in lista):
                    lista.append(s)
    return {aid: dividir(trechos[aid][0], sorted(c)) for aid, c in cortes.items()}


def _grupos(ids, linhas, tol):
    """Componentes ligados entre as linhas dadas (ids)."""
    ids = list(ids)
    grupo = {}
    for i in ids:
        if i in grupo:
            continue
        grupo[i] = i
        pilha = [i]
        while pilha:
            a = pilha.pop()
            for b in ids:
                if b not in grupo and _ligadas(linhas[a], linhas[b], tol):
                    grupo[b] = i
                    pilha.append(b)
    out = {}
    for i, g in grupo.items():
        out.setdefault(g, []).append(i)
    return list(out.values())


def aparar(trechos, tol):
    """trechos: dict id -> (vértices, rede). Devolve os ids das derivações a apagar: pedaços de
    derivação depois da última lateral (a ponta solta não toca nada e não tem lateral).
    Só vale para derivação já ligada a principal ou secundária e com pelo menos uma lateral."""
    linhas = {t: v for t, (v, _r) in trechos.items() if len(v) >= 2}
    rede = {t: r for t, (_v, r) in trechos.items()}
    der = [t for t in linhas if rede[t] == DERIVACAO]
    apagar = set()
    for g in _grupos(der, linhas, tol):
        outras = [t for t in linhas if t not in g]
        tem_lat = any(rede[t] == LATERAL and _ligadas(linhas[t], linhas[d], tol) for t in outras for d in g)
        alimentada = any(rede[t] in (PRINCIPAL, SECUNDARIA, "Adutora") and _ligadas(linhas[t], linhas[d], tol)
                         for t in outras for d in g)
        if not (tem_lat and alimentada):
            continue
        vivos = set(g)
        mudou = True
        while mudou:
            mudou = False
            for d in sorted(vivos):
                v = linhas[d]
                for ponta in (v[0], v[-1]):
                    solta = not any(_toca(ponta, linhas[t], tol)
                                    for t in linhas if t != d and (t not in g or t in vivos))
                    if solta:
                        vivos.discard(d)
                        apagar.add(d)
                        mudou = True
                        break
                if mudou:
                    break
    return sorted(apagar)


def herdar(trechos, tol):
    """trechos: dict id -> (vértices, rede, setor do polígono). Devolve ({id: setor}, avisos).
    Derivação: setor do polígono. Lateral: setor da derivação onde se liga. Secundária: setor da
    derivação que ela alimenta (pelas secundárias ligadas entre si); se alimenta mais de um setor,
    fica sem setor e sai um aviso. As outras redes ficam com o setor do polígono."""
    linhas = {t: v for t, (v, _r, _s) in trechos.items() if len(v) >= 2}
    rede = {t: r for t, (_v, r, _s) in trechos.items()}
    poligono = {t: s for t, (_v, _r, s) in trechos.items()}
    der = [t for t in linhas if rede[t] == DERIVACAO]
    setor = {t: poligono[t] for t in trechos}
    avisos = []
    for t in linhas:
        if rede[t] != LATERAL:
            continue
        v = linhas[t]
        achou = [poligono[d] for d in der if any(_toca(p, linhas[d], tol) for p in (v[0], v[-1]))]
        achou = [s for s in achou if s is not None]
        setor[t] = achou[0] if achou else None
    sec = [t for t in linhas if rede[t] == SECUNDARIA]
    for g in _grupos(sec, linhas, tol):
        setores = sorted({poligono[d] for d in der for s in g
                          if poligono[d] is not None and _ligadas(linhas[s], linhas[d], tol)}, key=str)
        valor = setores[0] if len(setores) == 1 else None
        if len(setores) > 1:
            avisos.append("A secundária " + ", ".join(sorted(g)) + " leva água a mais de um setor ("
                          + ", ".join(str(s) for s in setores) + "); ficou sem setor.")
        for s in g:
            setor[s] = valor
    return setor, avisos
