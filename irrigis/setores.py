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
import math

from .laterais import dividir, ponto_mais_proximo, comprimento

LATERAL = "Linha lateral"
DERIVACAO = "Derivação"
SECUNDARIA = "Secundária"
PRINCIPAL = "Principal"


# Ponta com ponta: vale a tolerância. Ponta no meio de outra linha: só um décimo dela, porque
# com o snap a ponta cai exatamente na linha, e duas linhas paralelas desenhadas lado a lado
# (ex.: duas secundárias a 40 cm uma da outra) não podem virar uma ligação.
MEIO = 0.1


def _toca(ponto, linha, tol):
    """O ponto está numa ponta da linha (até tol) ou sobre a linha (até tol × MEIO)."""
    if len(linha) < 2:
        return False
    if any(math.hypot(p[0] - ponto[0], p[1] - ponto[1]) <= tol for p in (linha[0], linha[-1])):
        return True
    return ponto_mais_proximo(linha, ponto)[0] <= tol * MEIO


_encosta = _toca


def _ligadas(a, b, tol):
    """Duas linhas se ligam se a ponta de uma encosta em qualquer ponto da outra."""
    return any(_toca(p, b, tol) for p in (a[0], a[-1])) or any(_toca(p, a, tol) for p in (b[0], b[-1]))


def cortes_por_pontas(trechos, tol):
    """trechos: dict id -> (vértices, rede). Onde a ponta de uma secundária ou derivação encosta
    no meio de uma principal, a ponta de uma derivação no meio de uma secundária ou a ponta de
    uma secundária no meio de uma derivação, a linha que recebe é cortada. Devolve dict id -> partes, só dos trechos que precisam ser cortados."""
    recebe = {SECUNDARIA: (PRINCIPAL, DERIVACAO), DERIVACAO: (PRINCIPAL, SECUNDARIA)}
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
                if d > tol * MEIO or s <= tol or total - s <= tol:
                    continue
                lista = cortes.setdefault(aid, [])
                if all(abs(c - s) > tol for c in lista):
                    lista.append(s)
    return {aid: dividir(trechos[aid][0], sorted(c)) for aid, c in cortes.items()}


def cortes_por_nos(trechos, pontos, tol):
    """trechos: dict id -> (vértices, rede); pontos: lista de (x, y) dos nós desenhados à mão com
    tipo escolhido (bomba, filtro, registro...). Nó sobre o meio de um trecho (até tol × MEIO)
    corta o trecho ali, para a peça ficar ligada entre os dois pedaços. Laterais não são cortadas.
    Devolve dict id -> partes, só dos trechos que precisam ser cortados."""
    cortes = {}
    for tid, (v, rede) in trechos.items():
        if rede == LATERAL or len(v) < 2:
            continue
        total = comprimento(v)
        for p in pontos:
            d, _q, s = ponto_mais_proximo(v, p)
            if d > tol * MEIO or s <= tol or total - s <= tol:
                continue
            lista = cortes.setdefault(tid, [])
            if all(abs(c - s) > tol for c in lista):
                lista.append(s)
    return {tid: dividir(trechos[tid][0], sorted(c)) for tid, c in cortes.items()}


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


def virar_secundaria(trechos, tol):
    """trechos: dict id -> (vértices, rede). Devolve os ids das derivações que são, na verdade,
    o trecho entre o cavalete e a derivação: pedaços de derivação sem nenhuma lateral, do ponto
    onde saem da principal (ou de uma secundária) até a primeira lateral (Joelmir, 07/12/2026).
    Só vale para derivação que já tem laterais."""
    linhas = {t: v for t, (v, _r) in trechos.items() if len(v) >= 2}
    rede = {t: r for t, (_v, r) in trechos.items()}
    der = [t for t in linhas if rede[t] == DERIVACAO]
    lat = [t for t in linhas if rede[t] == LATERAL]
    virar = set()
    for g in _grupos(der, linhas, tol):
        if not any(_ligadas(linhas[l], linhas[d], tol) for l in lat for d in g):
            continue

        def lateral_em(p):
            return any(_toca(p, linhas[l], tol) for l in lat)

        mudou = True
        while mudou:
            mudou = False
            for d in sorted(set(g) - virar):
                v = linhas[d]
                for a, b in ((v[0], v[-1]), (v[-1], v[0])):
                    # uma ponta na principal / secundária (ou num pedaço que já virou secundária),
                    # a outra seguindo para a derivação
                    alimenta = any(_toca(a, linhas[t], tol) for t in linhas
                                   if t != d and (rede[t] in (PRINCIPAL, SECUNDARIA, "Adutora") or t in virar))
                    segue = any(_toca(b, linhas[t], tol) for t in g if t != d and t not in virar)
                    # na ponta de montante não pode sair lateral (aí já é derivação); na de jusante
                    # pode: é a primeira lateral
                    if alimenta and segue and not lateral_em(a):
                        virar.add(d)
                        mudou = True
                        break
    return sorted(virar, key=str)


def herdar(trechos, tol):
    """trechos: dict id -> (vértices, rede, setor do polígono). Devolve ({id: setor}, avisos).
    Derivação: setor do polígono. Lateral: setor da derivação onde se liga. Secundária: setor da
    derivação que fica a jusante dela (do lado oposto à principal); trecho que alimenta mais de um
    setor (tronco) fica sem setor e sai um aviso. Principal, adutora e sucção ficam sem setor (servem a todos)."""
    linhas = {t: v for t, (v, _r, _s) in trechos.items() if len(v) >= 2}
    rede = {t: r for t, (_v, r, _s) in trechos.items()}
    poligono = {t: s for t, (_v, _r, s) in trechos.items()}
    der = [t for t in linhas if rede[t] == DERIVACAO]
    # principal e adutora servem a todos os setores: ficam sem setor
    setor = {t: (None if rede[t] in (PRINCIPAL, "Adutora", "Sucção") else poligono[t]) for t in trechos}
    avisos = []
    for t in linhas:
        if rede[t] != LATERAL:
            continue
        v = linhas[t]
        achou = [poligono[d] for d in der if any(_toca(p, linhas[d], tol) for p in (v[0], v[-1]))]
        achou = [s for s in achou if s is not None]
        setor[t] = achou[0] if achou else None
    # secundária: setor das derivações que ficam a jusante dela (do lado oposto à principal)
    sec = [t for t in linhas if rede[t] == SECUNDARIA]
    principal = [t for t in linhas if rede[t] in (PRINCIPAL, "Adutora")]

    def lado(s, ponta):
        """Secundárias alcançadas a partir de uma ponta de s, sem passar por s."""
        vistos, pilha = set(), [t for t in sec if t != s and _encosta(ponta, linhas[t], tol)]
        while pilha:
            a = pilha.pop()
            if a in vistos:
                continue
            vistos.add(a)
            pilha.extend(b for b in sec if b != s and b not in vistos and _ligadas(linhas[a], linhas[b], tol))
        return vistos

    def toca_principal(ponta, grupo):
        return (any(_toca(ponta, linhas[p], tol) for p in principal)
                or any(_ligadas(linhas[g], linhas[p], tol) for g in grupo for p in principal))

    def derivacoes(ponta, grupo):
        return {poligono[d] for d in der if poligono[d] is not None
                and (_encosta(ponta, linhas[d], tol) or any(_ligadas(linhas[g], linhas[d], tol) for g in grupo))}

    multiplos = set()
    for s in sec:
        a, b = linhas[s][0], linhas[s][-1]
        ga, gb = lado(s, a), lado(s, b)
        pa, pb = toca_principal(a, ga), toca_principal(b, gb)
        if pa and not pb:
            setores = derivacoes(b, gb)
        elif pb and not pa:
            setores = derivacoes(a, ga)
        else:  # sem principal (ou dos dois lados): todas as derivações ligadas
            setores = derivacoes(a, ga) | derivacoes(b, gb)
        setores = sorted(setores, key=str)
        setor[s] = setores[0] if len(setores) == 1 else None
        if len(setores) > 1:
            multiplos.add(tuple(setores))
    for setores in sorted(multiplos):
        avisos.append("Um trecho de secundária leva água a mais de um setor ("
                      + ", ".join(str(x) for x in setores) + "); ficou sem setor.")
    fora = sum(1 for t in der if setor.get(t) is None)
    if fora:
        avisos.append(f"{fora} trecho(s) de derivação fora do setor: estão fora de todo polígono de setor "
                      "(em vermelho no mapa). Ajuste o polígono do setor ou a derivação.")
    return setor, avisos


def caminhos(trechos):
    """trechos: lista de dicts com id, rede, setor, trecho_montante, no_montante (como no CSV).
    Para cada setor: o cavalete (nó de onde sai o primeiro trecho do setor) e a lista dos trechos
    sem setor do cavalete até o início da rede (principal, adutora, sucção), na ordem da água
    voltando: do cavalete para a captação. Devolve {setor: (cavalete, [ids], aviso ou None)}."""
    por_id = {t["id"]: t for t in trechos}
    out = {}
    for t in trechos:
        s = t.get("setor")
        if s is None:
            continue
        m = por_id.get(t.get("trecho_montante"))
        if m is not None and m.get("setor") == s:
            continue          # não é o primeiro trecho do setor
        ids, vistos = [], set()
        while m is not None and m["id"] not in vistos:
            vistos.add(m["id"])
            ids.append(m["id"])
            m = por_id.get(m.get("trecho_montante"))
        atual = out.get(s)
        if atual is None:
            out[s] = (t.get("no_montante"), ids, None)
        elif atual[0] != t.get("no_montante"):
            out[s] = (atual[0], atual[1], "O setor recebe água por mais de um cavalete; "
                      "a planilha usa o primeiro.")
    return out


def setor_dos_nos(nos, trechos):
    """Setor de cada nó (Joelmir, 08/12/2026).

    nos: dict id -> (tipo, setor do polígono onde o nó está ou None).
    trechos: lista de (rede, setor, nó de montante, nó de jusante).
    - O cavalete (válvula de setor) pertence à principal: fica sem setor.
    - Nó dentro de um polígono de setor herda esse setor.
    - Nó fora dos polígonos, ligado a uma secundária (ou derivação) com setor, herda o setor dela.
    Devolve dict id -> setor (ou None)."""
    da_linha = {}
    for rede, setor, a, b in trechos:
        if rede not in (SECUNDARIA, DERIVACAO) or setor is None:
            continue
        for n in (a, b):
            if n:
                da_linha.setdefault(n, setor)
    out = {}
    for nid, (tipo, do_poligono) in nos.items():
        if tipo == "Válvula de setor":
            out[nid] = None
        elif do_poligono is not None:
            out[nid] = do_poligono
        else:
            out[nid] = da_linha.get(nid)
    return out
