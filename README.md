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

Estrutura de dados própria do Irrigis: apenas atributos de entrada, sem cálculo nem classificação.

| Camada | Geometria | Atributos |
|---|---|---|
| `Nós` | ponto | id_ponto, tipo_dispositivo, diametro_mm, vazao_lh, cota_m, observacao |
| `Trechos` | linha | id_trecho, tipo, ref_tubo, diametro_mm, material, vazao_lh, comprimento_m (automático), observacao |
| `Talhões` | polígono | id_talhao, cultura, espac_linhas_m, espac_plantas_m, tipo_emissor, espac_emissores_m, vazao_nominal_lh, pressao_servico_mca, diametro_interno_mm, coef_k, expoente_x, area_ha (automático), observacao |
| `Linhas de plantio` | linha | id_linha, ref_talhao, cultura, espac_plantas_m, espac_linhas_m, comprimento_m (automático), observacao |

## Exportação CSV

*Irrigis: exportar CSV para planilha* gera três arquivos em uma pasta escolhida:

- `rede_trechos.csv`: **uma linha por trecho**, com ref_tubo, no_inicial, no_final (id do ponto na ponta do trecho, tolerância de 1 m), coordenadas das pontas, comprimento geodésico em metros, diâmetro, material, vazão e cotas inicial e final (vindas dos pontos).
- `rede_nos.csv`: uma linha por ponto.
- `plantio_linhas.csv`: uma linha por linha de plantio.

Formato: UTF-8 com BOM, separador `;` e decimal com vírgula (abre direto no Excel pt-BR; no Power Query use delimitador ponto e vírgula). Os CSV só trazem dados; diferença de cota, perda de carga etc. ficam para fórmulas da planilha.

## Folha ABNT

*Irrigis: plotar em folha ABNT* cria um layout do QGIS (A4, A3 ou A2, paisagem) com moldura de 0,7 mm, margem esquerda de 25 mm e demais de 10 mm, mapa, legenda, barra de escala e carimbo (título, autor, escala, data, folha) no canto inferior direito. As medidas seguem a NBR 10068/10582 como foram entendidas aqui; conferir com a norma e o orientador.

## Uso

1. Instale pelo ZIP da página de *Releases* (QGIS: *Plugins > Gerenciar e Instalar > Instalar a partir do ZIP*) ou copie a pasta `irrigis/` para o diretório de plugins e ative em *Plugins > Gerenciar*.
2. *Criar camadas* gera um GeoPackage com as quatro camadas. Use um CRS projetado (metros) no projeto.
3. Para retomar um trabalho, use *Abrir rede existente (.gpkg)*.
4. *Desenhar linha / ponto / linha de plantio* ativa a camada e a digitalização; o formulário de atributos abre a cada feição.
5. Exporte o CSV e plote a folha quando o desenho estiver pronto.

## Estado

Versão 0.3.0. Testada em QGIS 3.34 sem interface gráfica: criação das quatro camadas no GeoPackage, exportação dos três CSV a partir de feições de exemplo (nós ligados ao trecho, cotas, comprimento) e criação da folha ABNT. Ainda não testada com cliques na interface do QGIS (botões, formulário de atributos, ferramenta de digitalização).

## Dúvidas registradas

- Lista exata de atributos: ajustar conforme o capítulo do TCC e as colunas que a planilha de dimensionamento espera.
- Colunas do CSV: confirmar com a planilha real se falta algo (ex.: coeficiente de rugosidade, número de emissores).
- Dimensões do carimbo ABNT: conferir com a norma.
- Licença não definida.
