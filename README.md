# Irrigis

Plugin do QGIS para o TCC (pós-graduação em Engenharia de Irrigação). "Irrigis" é um codinome de trabalho.

## Escopo

Serve **apenas** para desenhar a rede de irrigação no QGIS e registrar atributos:

- Linhas (trechos): tipo, diâmetro, material, vazão, comprimento (automático), observação.
- Pontos (válvulas, registros, filtros, emissores etc.): tipo, diâmetro, vazão, cota, observação.

**Fora do escopo:** qualquer cálculo hidráulico, dimensionamento ou classificação de rede. O plugin roda somente no QGIS, sem serviços externos.

## Uso

1. Copie a pasta `irrigis/` para o diretório de plugins do QGIS e ative em *Plugins > Gerenciar*.
2. *Irrigis: criar camadas* gera um GeoPackage com as camadas `irrigis_linhas` e `irrigis_pontos`.
3. *Desenhar linha* / *Desenhar ponto* ativa a camada e a ferramenta de digitalização; o formulário de atributos abre a cada feição.

## Estado

Versão 0.1.0, escrita sem teste dentro do QGIS. Precisa de uma rodada de teste (QGIS 3.22+).

## Dúvidas registradas

- Lista exata de atributos: usei diâmetro, vazão, comprimento, material, tipo; ajustar conforme o capítulo do TCC.
- Licença não definida.
