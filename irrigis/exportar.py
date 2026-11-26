# -*- coding: utf-8 -*-
"""Escrita dos CSV no formato que o Excel e o LibreOffice em português abrem direto:
separador ponto e vírgula, vírgula decimal e UTF-8 com BOM (acentos certos no Excel).
Python puro (sem QGIS)."""
import csv


def formatar(valor):
    """Número com vírgula decimal, sem arredondar além do ruído de ponto flutuante."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "sim" if valor else "não"
    if isinstance(valor, int):
        return str(valor)
    if isinstance(valor, float):
        if valor != valor:  # NaN
            return ""
        texto = f"{valor:.6f}".rstrip("0").rstrip(".")
        if texto in ("-0", ""):
            texto = "0"
        return texto.replace(".", ",")
    return str(valor)


def escrever_csv(caminho, colunas, linhas):
    """colunas: lista de (chave, título). linhas: lista de dicionários."""
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow([titulo for _, titulo in colunas])
        for linha in linhas:
            w.writerow([formatar(linha.get(chave)) for chave, _ in colunas])
