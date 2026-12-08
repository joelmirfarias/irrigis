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

TIPO_CAPTACAO = "Captação"    # início da rede (Joelmir, 07/12/2026): a água sai daqui
TIPO_BOMBA = "Bomba"
TIPO_CABECAL = "Cabeçal de controle"
TIPO_ENTRADA = "Entrada"      # versões até 0.5.11; o plugin troca por Bomba
TIPO_PONTA = "Ponta"
TIPO_JUNCAO = "Junção"
TIPO_PASSAGEM = "Passagem"
REDE_LATERAL = "Linha lateral"
REDE_DERIVACAO = "Derivação"
REDE_PRINCIPAL = "Principal"
REDE_SECUNDARIA = "Secundária"
REDE_SUCCAO = "Sucção"
REDE_ADUTORA = "Adutora"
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
    rede: str = ""           # Sucção, Adutora, Principal, Secundária, Derivação, Linha lateral


@dataclass
class TrechoLigado:
    id: str
    no_montante: str = None
    no_jusante: str = None
    trecho_montante: str = None
    nivel: int = None        # número de trechos entre a entrada e este trecho (1 = sai da entrada)
    invertido: bool = False  # desenhado de jusante para montante
    ordem: int = None        # posição na lista de exportação (pontas primeiro, entrada por último)
    # onde este trecho sai do trecho de montante, em fração do comprimento dele contada a partir
    # do nó de montante (1 = na ponta de jusante; lateral no meio da derivação: entre 0 e 1)
    frac_montante: float = None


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


def _posicao(caminho, p):
    """(distância de p até a linha, distância ao longo da linha do ponto mais próximo, comprimento)."""
    melhor, s_melhor, acum = None, 0.0, 0.0
    for i in range(len(caminho) - 1):
        a, b = caminho[i], caminho[i + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (L * L)))
        d = _dist(p, (a[0] + t * dx, a[1] + t * dy))
        if melhor is None or d < melhor:
            melhor, s_melhor = d, acum + t * L
        acum += L
    return melhor, s_melhor, acum


def ligar(nos, trechos, tolerancia, gerar_id):
    """Liga a rede.

    nos: lista de No já desenhados (de preferência um Captação; sem ela, a rede começa na Bomba).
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

    # derivação inteira (Joelmir, 08/12/2026): a derivação não é cortada nas laterais. Nó onde só
    # chegam laterais e que fica sobre o meio de uma derivação é a junção da lateral com ela
    por_id = {t.id: t for t in trechos}
    anexos = {}       # nó -> (derivação, distância ao longo do desenho, comprimento)
    anexo_de = {}     # derivação -> [nós]
    for nid, redes in redes_no.items():
        if redes != {REDE_LATERAL}:
            continue
        n = todos[nid]
        p = (n.x, n.y)
        melhor = None
        for t in trechos:
            if t.rede != REDE_DERIVACAO or t.id not in pontas:
                continue
            d, s_, total = _posicao([t.inicio] + list(t.vertices) + [t.fim], p)
            if d <= tolerancia and (melhor is None or d < melhor[0]):
                melhor = (d, t.id, s_, total)
        if melhor is not None:
            anexos[nid] = melhor[1:]
            anexo_de.setdefault(melhor[1], []).append(nid)

    # ponta encostada no meio de outro trecho: não dividimos sozinhos, só avisamos
    for t in trechos:
        if t.id not in pontas:
            continue
        caminho = [t.inicio] + list(t.vertices) + [t.fim]
        for n in lista:
            if n.id in pontas[t.id] or anexos.get(n.id, (None,))[0] == t.id:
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

    # a rede começa na captação (Joelmir, 07/12/2026); sem captação, começa na bomba
    entradas = [n for n in lista if n.tipo == TIPO_CAPTACAO]
    if not entradas:
        entradas = [n for n in lista if n.tipo in (TIPO_BOMBA, TIPO_ENTRADA)]
        if entradas:
            avisos.append("Nenhum nó do tipo Captação: a rede foi orientada a partir da bomba. "
                          "Desenhe a captação e a sucção até a bomba.")
        else:
            avisos.append("Nenhum nó do tipo Captação. Marque o nó da captação como Captação "
                          "e o da bomba como Bomba.")
    elif len(entradas) > 1:
        avisos.append("Há mais de uma captação; a rede foi orientada a partir de cada uma, nesta ordem: "
                      + ", ".join(e.id for e in entradas) + ".")

    ligados = {t.id: TrechoLigado(t.id) for t in trechos}
    visitado_no = {}
    visitado_trecho = set()
    for e in entradas:
        if e.id in visitado_no:
            avisos.append(f"O nó {e.id} ({e.tipo}) já está ligado a outro início de rede.")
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
                # laterais que saem do meio desta derivação
                for a in anexo_de.get(tid, []):
                    if a in visitado_no:
                        continue
                    visitado_no[a] = tl.nivel
                    fila.append((a, tid))

    # lateral no nó onde a derivação começa (ex.: primeira lateral, logo depois da secundária):
    # ela sai da derivação, na distância zero, e não da linha que chega ao nó
    rede_t = {t.id: t.rede for t in trechos}
    comeca = {}
    for tl in ligados.values():
        if rede_t.get(tl.id) == REDE_DERIVACAO and tl.no_montante is not None:
            comeca.setdefault(tl.no_montante, tl.id)
    for tl in ligados.values():
        if (rede_t.get(tl.id) == REDE_LATERAL and tl.no_montante in comeca
                and rede_t.get(tl.trecho_montante) != REDE_DERIVACAO):
            tl.trecho_montante = comeca[tl.no_montante]
            tl.frac_montante = 0.0

    # onde cada trecho sai do trecho de montante (fração a partir do nó de montante dele)
    for tl in ligados.values():
        if tl.frac_montante is not None:
            continue
        if tl.no_montante is None or tl.trecho_montante is None:
            continue
        pai = ligados[tl.trecho_montante]
        if tl.no_montante in anexos and anexos[tl.no_montante][0] == pai.id:
            _d, s_, total = anexos[tl.no_montante]
            f = s_ / total if total > 0 else 1.0
            tl.frac_montante = 1.0 - f if pai.invertido else f
        else:
            tl.frac_montante = 1.0

    _conferir_ordem(lista, trechos, ligados, entradas, avisos)

    for tid in pontas:
        if tid not in visitado_trecho:
            avisos.append(f"Trecho {tid} não está ligado à entrada.")

    # tipo dos nós: Ponta, Passagem e Junção vêm da geometria e são refeitos a cada ligação;
    # os outros tipos (Captação, Bomba, Registro, Filtro...) foram escolhidos pelo usuário e ficam
    rede_de = {t.id: t.rede for t in trechos}
    automaticos = ("", TIPO_PONTA, TIPO_PASSAGEM, TIPO_JUNCAO)
    for n in lista:
        if n.tipo not in automaticos:
            continue
        grau = len(adj.get(n.id, []))
        redes = {rede_de[tid] for tid, _v in adj.get(n.id, [])}
        if n.id in anexos:
            n.tipo = TIPO_JUNCAO   # lateral saindo do meio da derivação
        elif REDE_LATERAL in redes and REDE_DERIVACAO in redes:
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

    # secundária ou derivação saindo direto da sucção ou da adutora: falta cabeçal e principal
    for n in lista:
        redes = {rede_de[tid] for tid, _v in adj.get(n.id, [])}
        if redes & {REDE_SUCCAO, REDE_ADUTORA} and redes & {REDE_SECUNDARIA, REDE_DERIVACAO}:
            avisos.append(f"No nó {n.id}, uma secundária ou derivação sai direto da "
                          f"{sorted(redes & {REDE_SUCCAO, REDE_ADUTORA})[0].lower()}. "
                          "O setor deve sair da principal, depois do cabeçal de controle.")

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


def _conferir_ordem(lista, trechos, ligados, entradas, avisos):
    """Ordem da água: captação -> sucção -> bomba -> adutora -> cabeçal -> principal.
    Só avisa; não muda nada."""
    if not entradas or entradas[0].tipo != TIPO_CAPTACAO:
        return
    tipo = {n.id: n.tipo for n in lista}
    rede_de = {t.id: t.rede for t in trechos}
    # depois_da_bomba[nó]: a água já passou por uma bomba ao chegar nesse nó
    depois = {e.id: False for e in entradas}
    passou_t = {}   # a água já passou pela bomba ao entrar no trecho
    for tl in sorted((t for t in ligados.values() if t.no_montante is not None), key=lambda t: t.nivel):
        # lateral no meio da derivação: o nó dela não é ponta de trecho; vale o da derivação
        passou = (depois.get(tl.no_montante, False) or passou_t.get(tl.trecho_montante, False)
                  or tipo.get(tl.no_montante) in (TIPO_BOMBA, TIPO_ENTRADA))
        passou_t[tl.id] = passou
        depois.setdefault(tl.no_jusante, passou)
        rede = rede_de.get(tl.id, "")
        if rede == REDE_SUCCAO and passou:
            avisos.append(f"Trecho {tl.id} é Sucção, mas fica depois da bomba.")
        elif rede and rede != REDE_SUCCAO and not passou:
            avisos.append(f"Trecho {tl.id} ({rede}) fica antes da bomba. Entre a captação e a bomba "
                          "só vai sucção; confira o tipo do trecho ou marque o nó da bomba.")
    bombas = [n for n in lista if n.tipo in (TIPO_BOMBA, TIPO_ENTRADA)]
    if not bombas and any(rede_de.values()):
        avisos.append("Nenhum nó do tipo Bomba. Marque o nó onde a sucção termina como Bomba.")
    for b in bombas:
        chega = [t for t in ligados.values() if t.no_jusante == b.id]
        if chega and all(rede_de.get(t.id) != REDE_SUCCAO for t in chega):
            avisos.append(f"A bomba {b.id} não recebe sucção da captação.")
    redes = set(rede_de.values())
    if REDE_ADUTORA in redes and REDE_PRINCIPAL in redes and not any(n.tipo == TIPO_CABECAL for n in lista):
        avisos.append("Nenhum nó do tipo Cabeçal de controle entre a adutora e a principal.")
