# -*- coding: utf-8 -*-
"""Topologia da rede desenhada: liga as pontas dos trechos e orienta cada trecho
de montante para jusante a partir do nó de entrada.

Python puro (sem QGIS), para poder ser testado fora do QGIS.
Técnica genérica de SIG: agrupar pontas próximas e percorrer o grafo em largura.
Nenhum cálculo hidráulico é feito aqui.
"""
from collections import deque
from dataclasses import dataclass, field
import math

TIPO_ENTRADA = "Entrada"
TIPO_PONTA = "Ponta"
TIPO_JUNCAO = "Junção"
TIPO_PASSAGEM = "Passagem"
REDE_LATERAL = "Linha lateral"
REDE_DERIVACAO = "Derivação"
REDE_PRINCIPAL = "Principal"
REDE_SECUNDARIA = "Secundária"
TIPO_VALVULA = "Válvula de setor"   # cavalete


@dataclass
class No:
    id: str
    x: float
    y: float
    tipo: str = ""          # vazio = o plugin preenche
    novo: bool = False      # criado pelo plugin nesta ligação


@dataclass
class Trecho:
    id: str
    inicio: tuple            # (x, y) do primeiro vértice desenhado
    fim: tuple               # (x, y) do último vértice desenhado
    vertices: list = field(default_factory=list)  # vértices internos (para achar ponta encostada no meio)
    rede: str = ""           # Adutora, Principal, Secundária, Derivação, Linha lateral


@dataclass
class TrechoLigado:
    id: str
    no_montante: str = None
    no_jusante: str = None
    trecho_montante: str = None
    nivel: int = None        # número de trechos entre a entrada e este trecho (1 = sai da entrada)
    invertido: bool = False  # desenhado de jusante para montante
    ordem: int = None        # posição na lista de exportação (pontas primeiro, entrada por último)


@dataclass
class Resultado:
    nos: dict                 # id -> No (inclui os novos)
    trechos: dict             # id -> TrechoLigado
    avisos: list


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _dist_ponto_segmento(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return _dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return _dist(p, (ax + t * dx, ay + t * dy))


def ligar(nos, trechos, tolerancia, gerar_id):
    """Liga a rede.

    nos: lista de No já desenhados (pelo menos um com tipo Entrada).
    trechos: lista de Trecho.
    tolerancia: distância máxima (unidades do mapa) para considerar duas pontas no mesmo lugar.
    gerar_id: função sem argumentos que devolve um id novo para nó criado.
    """
    avisos = []
    todos = {n.id: n for n in nos}
    lista = list(nos)

    def no_em(p):
        melhor, dmin = None, None
        for n in lista:
            d = _dist(p, (n.x, n.y))
            if d <= tolerancia and (dmin is None or d < dmin):
                melhor, dmin = n, d
        if melhor is None:
            melhor = No(gerar_id(), p[0], p[1], "", True)
            lista.append(melhor)
            todos[melhor.id] = melhor
        return melhor

    pontas = {}
    for t in trechos:
        a = no_em(t.inicio)
        b = no_em(t.fim)
        if a.id == b.id:
            avisos.append(f"Trecho {t.id}: começa e termina no mesmo nó (trecho muito curto ou fechado). Ficou fora da rede.")
            continue
        pontas[t.id] = (a.id, b.id)

    # laterais só se ligam em derivação: lateral cuja ponta cai num nó de adutora, principal ou
    # secundária (sem derivação ali) fica fora da rede, com aviso
    redes_no = {}
    for t in trechos:
        if t.id in pontas:
            for nid in pontas[t.id]:
                redes_no.setdefault(nid, set()).add(t.rede)
    def ponta_ruim(nid):
        outras = redes_no[nid] - {REDE_LATERAL, REDE_DERIVACAO, ""}
        return sorted(outras)[0] if outras and REDE_DERIVACAO not in redes_no[nid] else None

    for t in trechos:
        if t.rede != REDE_LATERAL or t.id not in pontas:
            continue
        a, b = pontas[t.id]
        ra, rb = ponta_ruim(a), ponta_ruim(b)
        if not (ra or rb):
            continue
        outra = b if ra else a
        if (ra and rb) or REDE_DERIVACAO not in redes_no[outra]:
            avisos.append(f"Lateral {t.id} toca a linha {ra or rb}. Laterais só se ligam em "
                          "derivação; ela ficou fora da rede.")
            del pontas[t.id]
            continue
        # a outra ponta está ligada: a ponta que encosta na principal (adutora, secundária)
        # vira ponta livre da lateral, com nó próprio
        p = t.inicio if ra else t.fim
        livre = No(gerar_id(), p[0], p[1], "", True)
        lista.append(livre)
        todos[livre.id] = livre
        pontas[t.id] = (livre.id, b) if ra else (a, livre.id)
        redes_no.setdefault(livre.id, set()).add(REDE_LATERAL)
        avisos.append(f"Lateral {t.id} encosta na linha {ra or rb}, mas laterais só se ligam em derivação: "
                      "ela ficou ligada só pela outra ponta.")

    # ponta encostada no meio de outro trecho: não dividimos sozinhos, só avisamos
    for t in trechos:
        if t.id not in pontas:
            continue
        caminho = [t.inicio] + list(t.vertices) + [t.fim]
        for n in lista:
            if n.id in pontas[t.id]:
                continue
            p = (n.x, n.y)
            if _dist(p, t.inicio) <= tolerancia or _dist(p, t.fim) <= tolerancia:
                continue
            # ponta de lateral perto de linha que não é derivação: não é para ligar, sem aviso
            if redes_no.get(n.id) == {REDE_LATERAL} and t.rede != REDE_DERIVACAO:
                continue
            for i in range(len(caminho) - 1):
                if _dist_ponto_segmento(p, caminho[i], caminho[i + 1]) <= tolerancia:
                    avisos.append(f"Nó {n.id} encosta no meio do trecho {t.id}. Divida o trecho nesse ponto para ligar a rede.")
                    break

    adj = {}
    for tid, (a, b) in pontas.items():
        adj.setdefault(a, []).append((tid, b))
        adj.setdefault(b, []).append((tid, a))

    entradas = [n for n in lista if n.tipo == TIPO_ENTRADA]
    if not entradas:
        avisos.append("Nenhum nó do tipo Entrada. Marque o nó da bomba ou da captação como Entrada.")
    elif len(entradas) > 1:
        avisos.append("Há mais de um nó do tipo Entrada; a rede foi orientada a partir de cada um, nesta ordem: "
                      + ", ".join(e.id for e in entradas) + ".")

    ligados = {t.id: TrechoLigado(t.id) for t in trechos}
    visitado_no = {}
    visitado_trecho = set()
    for e in entradas:
        if e.id in visitado_no:
            avisos.append(f"Entrada {e.id} já está ligada a outra entrada pela rede.")
            continue
        visitado_no[e.id] = 0
        fila = deque([(e.id, None)])
        while fila:
            nid, tid_chegada = fila.popleft()
            for tid, viz in adj.get(nid, []):
                if tid in visitado_trecho:
                    continue
                visitado_trecho.add(tid)
                if viz in visitado_no:
                    avisos.append(f"Trecho {tid} fecha um anel (malha). A planilha não resolve anéis; "
                                  "ele foi orientado mas fica sem jusante própria.")
                tl = ligados[tid]
                tl.no_montante, tl.no_jusante = nid, viz
                tl.trecho_montante = tid_chegada
                tl.nivel = visitado_no[nid] + 1
                tl.invertido = pontas[tid][0] != nid
                if viz not in visitado_no:
                    visitado_no[viz] = tl.nivel
                    fila.append((viz, tid))

    for tid in pontas:
        if tid not in visitado_trecho:
            avisos.append(f"Trecho {tid} não está ligado à entrada.")

    # tipo dos nós: Ponta, Passagem e Junção vêm da geometria e são refeitos a cada ligação;
    # os outros tipos (Entrada, Registro, Filtro...) foram escolhidos pelo usuário e ficam
    rede_de = {t.id: t.rede for t in trechos}
    automaticos = ("", TIPO_PONTA, TIPO_PASSAGEM, TIPO_JUNCAO)
    for n in lista:
        if n.tipo not in automaticos:
            continue
        grau = len(adj.get(n.id, []))
        redes = {rede_de[tid] for tid, _v in adj.get(n.id, [])}
        if REDE_LATERAL in redes and REDE_DERIVACAO in redes:
            n.tipo = TIPO_JUNCAO   # lateral saindo da derivação, mesmo a última (só 2 trechos)
        elif grau == 1:
            n.tipo = TIPO_PONTA
        elif grau == 2:
            n.tipo = TIPO_PASSAGEM
        elif grau >= 3:
            n.tipo = TIPO_JUNCAO
        else:
            n.tipo = n.tipo or ""

    # cavalete: onde uma secundária ou derivação sai da principal (Joelmir, 06/12/2026).
    # Só troca tipo automático (Ponta, Passagem, Junção); tipo escolhido à mão fica.
    for n in lista:
        redes = {rede_de[tid] for tid, _v in adj.get(n.id, [])}
        if (REDE_PRINCIPAL in redes and redes & {REDE_SECUNDARIA, REDE_DERIVACAO}
                and n.tipo in ("", TIPO_PONTA, TIPO_PASSAGEM, TIPO_JUNCAO)):
            n.tipo = TIPO_VALVULA

    for n in lista:
        if not n.novo and n.id not in adj:
            avisos.append(f"Nó {n.id} não toca nenhum trecho.")

    # ordem de exportação: cada trecho aparece antes do trecho de montante dele
    # (pontas primeiro), o que facilita somar a vazão acumulada na planilha
    filhos = {}
    for tl in ligados.values():
        if tl.no_montante is not None:
            filhos.setdefault(tl.trecho_montante, []).append(tl.id)
    contador = [0]

    def pos_ordem(raiz):
        pilha = [(raiz, False)]
        while pilha:
            tid, pronto = pilha.pop()
            if pronto:
                if tid is not None:
                    contador[0] += 1
                    ligados[tid].ordem = contador[0]
                continue
            pilha.append((tid, True))
            for f in reversed(sorted(filhos.get(tid, []))):
                pilha.append((f, False))

    pos_ordem(None)
    return Resultado(todos, ligados, avisos)
