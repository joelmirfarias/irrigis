# Irrigis

Plugin do QGIS para o TCC (pós-graduação em Engenharia de Irrigação). "Irrigis" é um codinome de trabalho.

## Escopo

O plugin faz quatro coisas, todas dentro do QGIS:

1. **Desenhar** a rede (linhas e pontos) e as linhas de plantio.
2. **Registrar atributos** nas feições.
3. **Exportar CSV** estruturado para o dimensionamento hidráulico **somente em planilha** (Excel ou Google Sheets, sem código; no máximo Power Query).
4. **Plotar** o desenho em folha no padrão ABNT.

**Fora do escopo:** qualquer cálculo hidráulico, dimensionamento ou classificação de rede. Todo o cálculo é feito na planilha. O plugin não usa serviços externos.

## Camadas e atributos

| Camada | Atributos |
|---|---|
| `irrigis_linhas` (trechos) | id_trecho, tipo, diametro_mm, material, vazao_lh, comprimento_m (automático), observacao |
| `irrigis_pontos` (nós) | id_ponto, tipo, diametro_mm, vazao_lh, cota_m, observacao |
| `irrigis_plantio` | id_linha, cultura, espac_plantas_m, espac_linhas_m, comprimento_m (automático), observacao |

## Exportação CSV

*Irrigis: exportar CSV para planilha* gera três arquivos em uma pasta escolhida:

- `rede_trechos.csv`: **uma linha por trecho**, com no_inicial, no_final (id do ponto na ponta do trecho, tolerância de 1 m), coordenadas das pontas, comprimento geodésico em metros, diâmetro, material, vazão e cotas inicial e final (vindas dos pontos).
- `rede_nos.csv`: uma linha por ponto.
- `plantio_linhas.csv`: uma linha por linha de plantio.

Formato: UTF-8 com BOM, separador `;` e decimal com vírgula (abre direto no Excel pt-BR; no Power Query use delimitador ponto e vírgula). Os CSV só trazem dados; diferença de cota, perda de carga etc. ficam para fórmulas da planilha.

## Folha ABNT

*Irrigis: plotar em folha ABNT* cria um layout do QGIS (A4, A3 ou A2, paisagem) com moldura de 0,7 mm, margem esquerda de 25 mm e demais de 10 mm, mapa, legenda, barra de escala e carimbo (título, autor, escala, data, folha) no canto inferior direito. As medidas seguem a NBR 10068/10582 como foram entendidas aqui; conferir com a norma e o orientador.

## Uso

1. Copie a pasta `irrigis/` para o diretório de plugins do QGIS e ative em *Plugins > Gerenciar*.
2. *Criar camadas* gera um GeoPackage com as três camadas. Use um CRS projetado (metros) no projeto.
3. *Desenhar linha / ponto / linha de plantio* ativa a camada e a digitalização; o formulário de atributos abre a cada feição.
4. Exporte o CSV e plote a folha quando o desenho estiver pronto.

## Estado

Versão 0.2.0, escrita sem teste dentro do QGIS (só verificação de sintaxe). Precisa de uma rodada de teste (QGIS 3.22+).

## Dúvidas registradas

- Lista exata de atributos: ajustar conforme o capítulo do TCC e as colunas que a planilha de dimensionamento espera.
- Colunas do CSV: confirmar com a planilha real se falta algo (ex.: coeficiente de rugosidade, número de emissores).
- Dimensões do carimbo ABNT: conferir com a norma.
- Licença não definida.
