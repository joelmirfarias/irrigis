---
title: "Nota técnica do IrriGIS: rotinas do plugin e formulação da planilha de dimensionamento"
subtitle: "Versão 0.11.2"
author:
  - Joelmir José Albuquerque de Farias (Universidade Federal de Sergipe)
  - Cleber Pereira Alves (Universidade Federal de Sergipe)
  - Allan Cunha Barros (Universidade Federal de Alagoas)
date: "Dezembro de 2026"
lang: pt-BR
---

# 1. Objetivo e escopo

Esta nota técnica documenta o funcionamento do IrriGIS, versão 0.11.2 (DOI: 10.5281/zenodo.25091086), e da planilha "IrriGIS - Cálculo hidráulico" que o acompanha. A nota descreve:

- as rotinas do plugin, que desenham a rede de irrigação no QGIS, ligam a rede (topologia), leem as cotas e exportam os dados em CSV;
- as equações e os critérios usados na planilha para calcular vazões, perdas de carga, pressões, altura manométrica total (AMT), potência da bomba e a lista de materiais.

O fluxo de trabalho tem duas partes. O plugin organiza a geometria e os atributos da rede e não executa cálculo hidráulico. A planilha recebe os CSV exportados e executa todo o dimensionamento. O sistema trata irrigação localizada por gotejamento, com um setor em operação por vez.

Versão formatada pela ABNT (NBR 10719), com capa, resumo, listas e sumário: [nota-tecnica-ABNT.pdf](nota-tecnica-ABNT.pdf).

# 2. Ambiente e linguagem

| Item | Descrição |
|---|---|
| Linguagem | Python 3, com a API PyQGIS (QGIS 3.22 ou superior; testado no 3.34 e aplicado no 3.44.8) |
| Armazenamento | Um arquivo GeoPackage (.gpkg) por projeto |
| Sistema de referência | Projetado, em metros (no caso de aplicação: SIRGAS 2000 / UTM 25S, EPSG:31985) |
| Medidas | Comprimentos e áreas elipsoidais (`QgsDistanceArea`, elipsoide do projeto) |
| Módulos sem dependência do QGIS | `rede.py` (topologia), `laterais.py` (geração de laterais), `setores.py` (regras de setor), `limpeza.py` (limpeza de nós), `exportar.py` (CSV); testados com `pytest` |
| Módulos com QGIS | `plugin.py` (interface e orquestração), `camadas.py` (camadas, formulários e estilos), `curvas.py` (curvas de nível, GDAL), `layout.py` (prancha ABNT) |
| Planilha | Google Sheets (também abre no Excel), com abas CONFIGURAÇÕES, TUBOS, LATERAIS, REDE, SETORES (cálculo), FILTRO, BOMBA, MODELOS BOMBA e MATERIAIS, e abas ocultas que recebem os CSV |
| Licença | GNU GPL v3.0 |
| Código | https://github.com/joelmirfarias/irrigis |

# 3. Estrutura de dados do plugin

O comando **Novo projeto** cria o GeoPackage com cinco camadas, formulários e simbologia. Os campos em itálico são preenchidos pelo plugin a partir da geometria.

| Camada | Geometria | Atributos |
|---|---|---|
| Nós | Ponto | identificador, tipo (Captação, Bomba, Cabeçal de controle, Válvula de setor, Junção, Passagem, Ponta, Registro, Filtro, Hidrante, Emissor, Outro), nome, vazão (L/h), cota (m), origem da cota (Digitada ou MDE), cota do nível da água (m, só na captação), *setor*, origem do nó (Desenhado ou Gerado), *trechos ligados*, observação |
| Trechos | Linha | identificador, rede (Sucção, Adutora, Principal, Secundária, Derivação, Linha lateral), código do tubo, material, diâmetro nominal (mm), PN, vazão própria (L/h), *setor*, *comprimento*, *nó de montante*, *nó de jusante*, *trecho de montante*, *distância na linha de montante*, *nível*, *ordem de cálculo*, *cotas de montante e de jusante*, observação |
| Setores | Polígono | número, nome, tipo de emissor, autocompensante (Sim/Não), faixa de compensação (pressões mínima e máxima, m.c.a.), espaçamento entre emissores (m), vazão nominal do emissor (L/h), pressão de serviço (m.c.a.), diâmetro interno da lateral (mm), coeficientes k e x do emissor, *área (ha)*, observação |
| Talhões | Polígono | identificador, nome, cultura, espaçamentos entre linhas e entre plantas (m), *área (ha)*, observação |
| Linhas de plantio | Linha | identificador, *talhão*, *comprimento*, observação |

O talhão guarda as informações agronômicas e o setor guarda as hidráulicas. Setor e talhão são independentes: um setor pode cobrir parte de um talhão ou partes de vários.

# 4. Rotinas do plugin

## 4.1 Desenho e formulários

Os botões de desenho abrem a ferramenta de digitalização do QGIS na camada correspondente. Ao fechar cada feição, abre o formulário de atributos. Comprimentos e áreas aparecem calculados por expressão (`$length` e `$area/10000`), as listas lembram a última escolha e alguns campos são condicionais (a faixa de compensação só aparece para gotejador autocompensante; a cota do nível da água, só para o nó Captação).

## 4.2 Gerar laterais

Cada linha de plantio é transformada em uma lateral (trecho da rede Linha lateral) ligada à derivação mais próxima, dentro de uma distância máxima escolhida pelo usuário:

1. Para cada linha de plantio, procura-se a derivação mais próxima; se nenhuma estiver a até a distância máxima, a linha fica sem lateral, com aviso.
2. Se a linha cruza a derivação no meio (arranjo em espinha de peixe), ela é dividida em duas laterais, uma de cada lado, que nascem no mesmo ponto (identificadores `L<id>` e `L<id>b`). Se apenas uma ponta está próxima, a lateral é estendida até a derivação.
3. Encontros a menos de 0,5 m um do outro, na mesma derivação, são unidos em um só ponto, e um encontro a menos de 0,5 m da ponta da derivação é levado para essa ponta.
4. Linhas que já viraram lateral são ignoradas, o que permite repetir o comando.

## 4.3 Ligar rede

A rotina lê apenas a geometria dos trechos e dos nós e monta o grafo da rede:

1. **Agrupamento das pontas.** Cada ponta de trecho é associada ao nó mais próximo a até a tolerância (padrão 0,5 m). Se não houver nó, cria-se um nó novo (origem Gerado). A ponta é deslocada para cima do nó, o que altera o comprimento no máximo pelo valor da tolerância.
2. **Laterais na derivação.** A derivação fica inteira: a lateral sai do meio dela por um nó de Junção, e o plugin registra a distância do ponto de saída ao início da derivação (campo *Distância na linha de montante*). Lateral que encosta em adutora, principal ou secundária não é ligada a ela.
3. **Orientação.** A rede é percorrida em largura a partir do nó Captação (sem captação, a partir da Bomba, com aviso). Cada trecho recebe nó de montante, nó de jusante, trecho de montante e nível (número de trechos desde a captação). Trechos desenhados no sentido contrário são marcados como invertidos.
4. **Tipos de nó automáticos.** Ponta (um trecho), Passagem (dois trechos), Junção (três ou mais, ou saída de lateral), e Válvula de setor (cavalete), onde uma secundária ou derivação sai da principal. Os tipos escolhidos pelo usuário (Captação, Bomba, Filtro, Registro etc.) não são alterados.
5. **Setores.** A derivação recebe o número do polígono de setor em que está; a lateral herda o setor da derivação; a secundária herda o setor da derivação que alimenta. Sucção, adutora e principal ficam sem setor, porque servem a todos.
6. **Cotas.** A cota de cada nó com origem MDE é lida no pixel do modelo digital de elevação que contém o nó (amostragem do valor do pixel, sem interpolação). A cota digitada pelo usuário nunca é substituída. As cotas de montante e de jusante de cada trecho vêm dos seus nós.
7. **Ordem de cálculo.** Os trechos são numerados em pós-ordem (cada trecho aparece antes do trecho que o alimenta: pontas primeiro, captação por último). Essa ordem permite à planilha acumular vazões sem referência circular.
8. **Verificações.** O plugin emite avisos, sem corrigir sozinho, para: trecho solto, anel (malha), ponta encostada no meio de outro trecho, nó sem trecho, falta de captação, bomba ou cabeçal de controle, e ordem quebrada da rede (por exemplo, sucção depois da bomba ou secundária saindo direto da adutora).

## 4.4 Atualizar projeto e limpeza de nós

O comando **Atualizar projeto** refaz o que vem do desenho (cortes de derivação nas laterais, talhão de cada linha de plantio, setor de nós e trechos, comprimentos e áreas) sem religar a rede nem mexer nas cotas.

A limpeza de nós remove nós gerados pelo plugin que ligam exatamente dois trechos da mesma rede, com mesmo material, diâmetro, PN e código do tubo, e une os dois trechos. Se o diâmetro ou o material muda, o nó fica (redução). Nós sem nenhum trecho aparecem como "Sem conexão".

## 4.5 Curvas de nível

A partir do MDE e de um intervalo (padrão 1 m), o plugin gera curvas de nível com o algoritmo `ContourGenerate` do GDAL, sobre o recorte do MDE que cobre os talhões (com margem de 3 pixels), e corta as curvas exatamente nos polígonos dos talhões. Uma curva mestra é destacada a cada cinco curvas.

## 4.6 Exportação

O comando **Exportar CSV** grava cinco arquivos: `irrigis_trechos.csv`, `irrigis_nos.csv`, `irrigis_setores.csv`, `irrigis_talhoes.csv` e `irrigis_plantio.csv`. O formato é UTF-8 com BOM, separador ponto e vírgula e vírgula decimal, com até seis casas decimais e sem arredondamento. O arquivo de trechos vem na ordem de cálculo, e o arquivo de setores informa, para cada setor, o nó do cavalete e a lista de trechos do cavalete até a captação (caminho percorrido no sentido contrário ao da água).

## 4.7 Prancha ABNT

O comando **Folha ABNT** cria um layout em A4, A3 ou A2 (paisagem) com moldura, mapa, legenda, escala e carimbo.

# 5. Formulação da planilha

## 5.1 Constantes e critérios (aba CONFIGURAÇÕES)

| Parâmetro | Valor adotado |
|---|---|
| Aceleração da gravidade, $g$ | 9,81 m s⁻² |
| Viscosidade cinemática da água, $\nu$ | 1,003 × 10⁻⁶ m² s⁻¹ |
| Coeficiente da equação de Blasius, $c$ | 0,32 (Barros, 2022, eq. 3.18) |
| Fator da perda na lateral (pressão no início) | 0,733 (Barros, 2022, eq. 8.37) |
| Fator do desnível na lateral | 0,5 (Barros, 2022, eq. 8.37) |
| Comprimento equivalente da inserção do emissor, $L_e$ | 0,23 m por emissor (emissor conectado na linha; Barros, 2022, eq. 3.25) |
| Variação de pressão admitida no setor | 20% da pressão de serviço (Barros, 2023) |
| Folga da bomba | 4% na AMT (até 125 m.c.a.; acima, +5 m.c.a.) e 5% na vazão (até 100 m³ h⁻¹; acima, 3%) (Netafim, 2014 *apud* Barros, 2022) |
| Velocidade máxima | 2,0 m s⁻¹ (lateral); 1,5 m s⁻¹ (derivação, secundária, principal, adutora); 1,0 m s⁻¹ (sucção) (Barros, 2022, item 8.6) |
| Perda localizada | 5% da AMT (Barros, 2022, eq. 8.43); na lateral, por comprimento equivalente. A planilha permite, como alternativa, uma porcentagem da perda contínua por trecho (adotada igual a zero) |

Os coeficientes seguem Barros (2022; 2023). Os valores são critérios de projeto e podem ser alterados pelo usuário. O tubo de cada trecho vem da aba TUBOS, uma lista de tubos com diâmetro interno e PN.

## 5.2 Equações hidráulicas básicas

As equações 1 a 4 seguem Barros (2023, cap. 3) e Barros (2022, cap. 3). Velocidade média no trecho, com $Q$ em L h⁻¹ e $D$ (diâmetro interno) em m:

$$V = \frac{Q / 3\,600\,000}{\pi D^2 / 4} \qquad (1)$$

Número de Reynolds:

$$Re = \frac{V D}{\nu} \qquad (2)$$

Fator de atrito de Blasius, para tubos lisos em regime turbulento, válido para $4\,000 < Re < 10^5$ (BARROS, 2022, eq. 3.18):

$$f = c \, Re^{-0{,}25}, \quad c = 0{,}32 \qquad (3)$$

Perda de carga contínua pela equação de Darcy-Weisbach, para um trecho de comprimento $L$:

$$h_f = f \, \frac{L}{D} \, \frac{V^2}{2g} \qquad (4)$$

Perda localizada, opcional por trecho, como porcentagem $k_\%$ da perda contínua (BARROS, 2023, cap. 3), e perda total. No projeto, adota-se $k_\% = 0$ nos trechos, e a perda localizada entra na AMT (equação 19):

$$h_l = h_f \, \frac{k_\%}{100}, \qquad h_t = h_f + h_l \qquad (5)$$

Desnível geométrico do trecho (positivo quando a jusante está mais alta):

$$\Delta z = z_{jus} - z_{mon} \qquad (6)$$

## 5.3 Linhas laterais (aba LATERAIS)

Número de emissores e vazão da lateral, com $L$ o comprimento da lateral, $S_e$ o espaçamento entre emissores e $q_e$ a vazão do emissor:

$$N = \left\lfloor \frac{L}{S_e} \right\rfloor, \qquad Q_{lat} = N \, q_e \qquad (7)$$

A perda de carga na lateral é calculada emissor a emissor, com o comprimento equivalente dos emissores somado ao espaçamento, conforme o conceito de perda unitária em tubulação com emissores, $J' = J\,(S_e + L_e)/S_e$ (BARROS, 2022, eq. 3.22 a 3.25 e 8.35). No segmento $i$ (contado da ponta para o início, $i = 1 \dots N$), a vazão é $i\,q_e$, e o comprimento de cada segmento é o espaçamento acrescido do comprimento equivalente da inserção do emissor:

$$h_{f,lat} = \sum_{i=1}^{N} f_i \, \frac{S_e + L_e}{D} \, \frac{V_i^2}{2g}, \qquad V_i = \frac{i\,q_e / 3\,600\,000}{\pi D^2/4}, \quad f_i = c\,\left(\frac{V_i D}{\nu}\right)^{-0{,}25} \qquad (8)$$

Pressão necessária no início da lateral, com $H_s$ a pressão de serviço do emissor (BARROS, 2022, eq. 8.37):

$$H_{in} = H_s + 0{,}733 \, h_{f,lat} + 0{,}5 \, \Delta z \qquad (9)$$

Pressão no fim da lateral:

$$H_{fim} = H_{in} - h_{f,lat} - \Delta z \qquad (10)$$

## 5.4 Rede (aba REDE)

**Vazão no trecho.** Os trechos de um setor (secundária e derivação) acumulam a vazão própria, a vazão das laterais que saem deles e a vazão dos trechos de jusante. Como o CSV vem na ordem de cálculo, a soma é feita sem referência circular:

$$Q_j = Q_{própria,j} + \sum_{lat \in j} Q_{lat} + \sum_{k:\, mon(k) = j} Q_k \qquad (11)$$

Nos trechos sem setor (principal, adutora e sucção), como um setor opera por vez, a vazão é a maior vazão entre os setores cujo caminho até a captação passa pelo trecho:

$$Q_j = \max_{s:\, j \in caminho(s)} Q_s \qquad (12)$$

**Perda em derivação com saídas distribuídas.** A derivação não é cortada nas laterais. As saídas (laterais e trechos de jusante) são ordenadas pela distância $p_k$ desde o início da derivação. Entre saídas consecutivas, o comprimento do sub-trecho é $\ell_k = p_k - p_{k-1}$ e a vazão é a soma das saídas a partir dele, $Q_k = \sum_{m \ge k} q_m$. A perda contínua é a soma das perdas dos sub-trechos:

$$h_{f,j} = \sum_k f_k \, \frac{\ell_k}{D} \, \frac{V_k^2}{2g} \qquad (13)$$

**Pressão no início de trecho de setor.** Para cada saída $k$, com pressão requerida $H_k$ e cota $z_k$, soma-se a perda acumulada até ela (com o acréscimo da perda localizada), e a pressão no início do trecho é a maior entre as saídas:

$$H_{in,j} = \max_k \left[ H_k + \left(1 + \frac{k_\%}{100}\right) \sum_{m \le k} h_{f,m} + z_k - z_{mon,j} \right] \qquad (14)$$

**Trechos sem setor.** A pressão na jusante é a maior pressão requerida pelos trechos que ele alimenta, e a pressão no início é:

$$H_{in,j} = H_{jus,j} + h_{t,j} + \Delta z_j \qquad (15)$$

**Escolha do tubo.** A conferência do PN segue Barros (2023, cap. 6). Quando o usuário não define o tubo, a planilha sugere, entre os tubos marcados na aba TUBOS, o de menor PN que suporta a pressão do trecho e, entre esses, o de menor diâmetro com $V \le V_{máx}$. O trecho é marcado como PROVISÓRIO quando falta tubo, falta a porcentagem de perda localizada, a velocidade passa do limite ou o PN é insuficiente.

## 5.5 Setores (aba SETORES (cálculo))

Vazão do setor, soma das vazões das laterais e das vazões próprias dos trechos do setor:

$$Q_s = \frac{1}{1000}\left(\sum_{j \in s} Q_{própria,j} + \sum_{lat \in s} Q_{lat}\right) \quad [\text{m}^3\,\text{h}^{-1}] \qquad (16)$$

A pressão no cavalete é a pressão no início do primeiro trecho do setor (equação 14). Dois critérios são verificados:

- variação de pressão entre os inícios das laterais: $\max H_{in} - \min H_{in} \le 0{,}20 \, H_s$ (BARROS, 2023);
- para gotejador autocompensante, as pressões no início e no fim de todas as laterais devem ficar dentro da faixa de compensação do emissor.

## 5.6 Filtro (aba FILTRO)

A perda no filtro usada na AMT é a do filtro sujo, no momento da limpeza:

$$h_{filtro} = h_{filtro,limpo} + \Delta H_{limpeza} \qquad (17)$$

A vazão de projeto do filtro é a maior vazão entre os setores, e a capacidade é o número de filtros em paralelo vezes a vazão máxima de cada um.

No caso de aplicação (Fazenda Piabinha), os dados do filtro vieram do catálogo do fabricante (Implebrás, 2026; filtro de disco 130 mícrons, modelo 912: filtro plástico em T, rosca macho de 3", área de filtragem de 1.805 cm²). A perda do filtro limpo foi estimada da curva de perda de carga do catálogo. Pelos pontos lidos na curva, ajustou-se a potência $\Delta P = k\,Q^x$, com $x \approx 2$ e $k \approx 2{,}0 \times 10^{-4}$ bar (Q em m³ h⁻¹), o que dá $h_{filtro,limpo} = 0{,}00204\,Q^2$ em m.c.a. Abaixo de 7 m³ h⁻¹, início da curva no catálogo, o valor é extrapolado. A vazão máxima do filtro é de 50 m³ h⁻¹, pela tabela de produtos do fabricante (o filtro opera com 12% da capacidade), e o diferencial de limpeza foi adotado em 5 m.c.a. (0,5 bar), como critério de projeto. Na vazão de projeto do filtro (5,81 m³ h⁻¹), a perda com o filtro sujo é de 5,07 m.c.a. O modelo em branco da planilha traz a aba FILTRO vazia.

## 5.7 Altura manométrica total e bomba (aba BOMBA)

A perda no caminho de cada setor é recalculada com a vazão do próprio setor em cada trecho do caminho do cavalete até a captação (equações 1 a 5):

$$h_{caminho,s} = \sum_{j \in caminho(s)} f_j \, \frac{L_j}{D_j}\,\frac{V_j^2}{2g}\left(1 + \frac{k_{\%,j}}{100}\right), \qquad V_j = \frac{Q_s/3600}{\pi D_j^2/4} \qquad (18)$$

A pressão no início da derivação segue $H_{ind} = H_{in,ll} + h_{f,der} \pm \Delta z_{der}$ (BARROS, 2022, eq. 8.42), aplicada a cada lateral pela equação 14.

AMT de cada setor, com $H_{cav}$ a pressão no cavalete (pressão no início da derivação), $z_{cav}$ a cota do cavalete, $NA$ o nível da água na captação e $p_{loc} = 5\%$ a perda localizada (BARROS, 2022, eq. 8.43):

$$AMT_s = \left[H_{cav,s} + h_{caminho,s} + (z_{cav,s} - NA) + h_{filtro}\right]\left(1 + \frac{p_{loc}}{100}\right) \qquad (19)$$

Essa forma corresponde à de Barros (2022, eq. 8.43): a perda nas linhas principal, de recalque e de sucção ($h_{caminho}$), a pressão no início da derivação, os desníveis geométricos da sucção e do recalque ($z_{cav} - NA$) e a perda nos filtros, com a perda localizada de 5% da altura manométrica.

O setor crítico é o de maior AMT. A AMT de projeto e a vazão de projeto da bomba aplicam as folgas do manual de projetos da Netafim (2014 *apud* Barros, 2022):

$$AMT_{proj} = \begin{cases} 1{,}04\,\max_s AMT_s, & \max_s AMT_s \le 125 \text{ m} \\ \max_s AMT_s + 5, & \text{caso contrário} \end{cases} \qquad (20)$$

$$Q_{proj} = \begin{cases} 1{,}05\,\max_s Q_s, & \max_s Q_s \le 100 \text{ m}^3\,\text{h}^{-1} \\ 1{,}03\,\max_s Q_s, & \text{caso contrário} \end{cases} \qquad (20a)$$

Com esses valores, a bomba é escolhida nas curvas dos catálogos, no ponto de isorrendimento, como recomenda Barros (2022). A planilha também estima, apenas como referência, a potência no eixo em cv, com $\eta$ o rendimento da bomba no ponto de operação (BERNARDO; SOARES; MANTOVANI, 2006):

$$P_s = \frac{1000 \, (Q_s/3600) \, AMT_s \, (1 + folga/100)}{75\,\eta} \qquad (21)$$

A potência em kW é $P \times 0{,}7355$. A aba também traz o gráfico vazão × AMT de cada setor (ponto de operação).

**Conferência da bomba.** A aba MODELOS BOMBA guarda as curvas (AMT × vazão do catálogo, com a AMT em ordem crescente) de até três bombas candidatas, com o modelo e a potência do motor. Na aba BOMBA, abaixo do gráfico, uma caixa de seleção para cada bomba define quais curvas aparecem no gráfico (até as três ao mesmo tempo), junto com os pontos de operação dos setores, e uma lista escolhe a bomba conferida. A escala do gráfico segue os pontos dos setores: a vazão vai de 0 a 1,3 vez a maior vazão de setor, e a AMT, de 0,8 vez a menor a 1,2 vez a maior AMT de setor, arredondadas. Cada curva é reamostrada por interpolação linear em 21 vazões igualmente espaçadas nessa faixa e desenhada como linha; os trechos fora da faixa de AMT não aparecem. Para a bomba conferida, a planilha interpola linearmente a curva: a AMT que a bomba fornece na vazão de projeto, $H_b(Q_{proj})$, e a vazão que ela fornece na AMT de projeto, $Q_b(AMT_{proj})$. A bomba atende quando $H_b(Q_{proj}) \ge AMT_{proj}$, $Q_b(AMT_{proj}) \ge Q_{proj}$, o ponto está na faixa do catálogo e a potência no eixo (equação 21) não passa a do motor. No caso da Fazenda Piabinha, a motobomba existente é a Thebe TH-16P, 3 cv, rotor de 159 mm, 3500 rpm (Thebe, [2015]): $H_b(6{,}10) = 43{,}31$ m.c.a. e $Q_b(42{,}21) = 6{,}90$ m³ h⁻¹, com rendimento de cerca de 40% lido nas curvas de isorrendimento e potência no eixo de 2,00 cv. A bomba atende, com folga de cerca de 1,1 m.c.a. No modelo em branco, a aba MODELOS BOMBA vem vazia.

## 5.8 Lista de materiais (aba MATERIAIS)

Para cada tubo usado na rede, soma-se o comprimento desenhado, aplica-se a folga de compra (opcional) e calcula-se o número de barras:

$$n_{barras} = \left\lceil \frac{L_{total}\,(1 + folga_{compra}/100)}{L_{barra}} \right\rceil, \quad L_{barra} = 6\text{ m} \qquad (22)$$

A aba identifica ainda as ligações entre tubos (mesmo tubo ou redução). Ainda não entram curvas, peças do cabeçal e da sucção, abraçadeiras e anéis de vedação.

# 6. Situação do resultado

Cada linha das abas de cálculo tem uma coluna "Situação". O resultado sai como PROVISÓRIO quando falta algum dado (por exemplo: setor sem diâmetro interno da lateral, trecho sem tubo, filtro sem dados, captação sem nível da água) ou quando um critério não é atendido (velocidade acima do limite, PN insuficiente, pressão fora da faixa de compensação, variação de pressão acima da admitida). A situação geral da aba BOMBA só fica OK quando todos os setores, o filtro e os critérios estão completos.

# 7. Limitações

- O plugin não executa cálculo hidráulico; todo o dimensionamento é feito na planilha.
- O sistema trata apenas gotejamento, com um setor em operação por vez, e não resolve redes em anel (malha).
- As perdas localizadas são estimadas como 5% da AMT (e, nas laterais, por comprimento equivalente), sem cálculo peça a peça.
- A equação de Blasius vale para tubos lisos em regime turbulento ($Re$ até cerca de 10⁵); a planilha não trata o regime laminar separadamente.
- As cotas lidas do MDE dependem da resolução e da exatidão vertical do modelo. Modelos globais, como o Copernicus GLO-30 (pixel de cerca de 30 m, exatidão vertical absoluta inferior a 4 m, LE90, e modelo de superfície), não são recomendados para projeto; em caso real, o MDE deve ser produzido a partir de levantamento topográfico de campo.
- A lista de materiais não inclui todas as conexões e peças.

# 8. Referências

BARROS, A. C. *Projetos de irrigação por gotejamento e microaspersão*. Arapiraca: Edição do autor, 2022. 198 p.

BARROS, A. C. *Hidráulica para projetos de irrigação*. Arapiraca: Edição do autor, 2023.

BERNARDO, S.; SOARES, A. A.; MANTOVANI, E. C. *Manual de irrigação*. 8. ed. Viçosa: Editora UFV, 2006.

EUROPEAN SPACE AGENCY. *Copernicus DEM*: global and European digital elevation model. [S. l.]: ESA, 2026. Disponível em: https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM. Acesso em: 11 dez. 2026.

FARIAS, J. J. A.; ALVES, C. P.; BARROS, A. C. *IrriGIS*: plugin para dimensionamento de projetos de irrigação. Versão 0.11.2. [S. l.]: Zenodo, 2026. DOI: https://doi.org/10.5281/zenodo.25091086.

IMPLEBRÁS. *Filtros de disco 130 mícron*: tabela de produtos e perda de carga. [S. l.]: Implebrás, 2026. Catálogo.

QGIS DEVELOPMENT TEAM. *QGIS Geographic Information System*. [S. l.]: Open Source Geospatial Foundation, 2026. Disponível em: https://qgis.org. Acesso em: 11 dez. 2026.

THEBE. *Série 16P*: bomba centrífuga monoestágio, 3500 rpm, 60 Hz. [S. l.]: Thebe Bombas Hidráulicas, [2015]. Catálogo.
