# IrriGIS

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25091086.svg)](https://doi.org/10.5281/zenodo.25091086)

Plugin do QGIS para o TCC (pós-graduação em Engenharia de Irrigação).

O IrriGIS **desenha** a rede de irrigação, os setores, os talhões e as linhas de plantio, **liga a rede** (o que alimenta o quê), **exporta CSV** para o dimensionamento em planilha e **monta a prancha** em folha ABNT.

**Fora do escopo:** qualquer cálculo hidráulico ou dimensionamento. Todo o cálculo é feito na planilha (Excel ou Google Sheets). O plugin não usa serviços externos.

## Instalar
1. No QGIS: *Complementos > Gerenciar e instalar complementos > Instalar a partir do ZIP*.
2. Escolha o `irrigis.zip` e clique em *Instalar complemento*. Baixe-o na seção *Assets* do [último release](https://github.com/joelmirfarias/irrigis/releases/latest). **Não use** o *Source code (zip)* do release nem o arquivo do DOI do Zenodo: eles trazem o repositório inteiro e o QGIS acusa "Arquivo de metadados faltando".
3. Aparece a barra **IrriGIS**. O menu *Complementos > IrriGIS* tem também os atalhos de desenho.

## Botões
Na barra: Novo projeto, Ligar rede, Atualizar projeto, os cinco botões de desenho (trecho, nó, setor, talhão e linha de plantio, com ícones próprios do IrriGIS), Gerar laterais e Exportar CSV. Só no menu IrriGIS: Abrir projeto, Curvas de nível e Folha ABNT.

| Botão | O que faz |
|---|---|
| **Novo projeto** | Cria o `.gpkg` com as camadas, formulários e cores. Se o projeto estiver em graus, pede um sistema em metros (ex.: SIRGAS 2000 / UTM 25S). |
| **Abrir projeto** | Abre um `.gpkg` do IrriGIS já existente. |
| **Ligar rede** | Junta as pontas a menos da distância escolhida (padrão 0,5 m) e orienta cada trecho da entrada para as pontas. Cria os nós de ponta e junção que faltam e preenche montante, jusante, trecho de montante, nível e ordem de cálculo. Também preenche comprimentos, áreas, cotas (MDE opcional), o setor de nós e trechos e o talhão das linhas de plantio. |
| **Atualizar projeto** | Recalcula o que vem do desenho, sem ligar a rede nem mexer em cotas: corta a derivação onde uma lateral encosta nela (na ponta ou no meio), o talhão de cada linha de plantio, o setor de nós e trechos, comprimentos e áreas. Use, por exemplo, depois de desenhar um talhão por cima de linhas de plantio que já existiam. |
| **Gerar laterais** | Transforma cada linha de plantio em lateral (rede *Linha lateral*) e **divide a derivação** no ponto de encontro, para o *Ligar rede* conseguir ligar. Linha que **cruza** a derivação no meio (espinha de peixe) vira duas laterais, uma de cada lado, ids `L<id>` e `L<id>b`; linha que só tem uma ponta perto é esticada até a derivação. A distância máxima é da linha até a derivação. Encontros a menos de 0,5 m um do outro dividem a derivação uma só vez. Linhas que já viraram lateral são puladas. Use antes do *Ligar rede*. |
| **Exportar CSV** | Grava um CSV por camada na pasta escolhida. |
| **Folha ABNT** | Cria um layout (A4, A3 ou A2, paisagem) com moldura, mapa, legenda, escala e carimbo. |

**Ordem da rede** (desde 0.6.0). A água sai da **Captação** (nó; digite nele a cota do nível da água, no campo próprio ou na própria Cota (m)), passa pela **Sucção** (trecho) até a **Bomba** (nó), segue pela **Adutora** até o **Cabeçal de controle** (nó), pela **Principal** até os cavaletes, e daí pela Secundária, Derivação e Linha lateral. Ligar rede orienta tudo a partir da captação; sem captação, a partir da bomba (com aviso). Ele só avisa, sem mudar nada, quando a ordem é quebrada: trecho que não é sucção antes da bomba, sucção depois da bomba, bomba sem sucção, falta de bomba, falta de cabeçal entre adutora e principal, ou secundária/derivação saindo direto da sucção ou da adutora. Sucção, adutora e principal ficam sem setor. Nó desenhado à mão com tipo escolhido (bomba, filtro, registro, cabeçal...) em cima do meio de um trecho corta o trecho ali (Ligar rede e Atualizar projeto), e a peça fica ligada entre os dois pedaços; laterais não são cortadas. Projetos antigos: o nó *Entrada* vira *Bomba* sozinho ao rodar Ligar rede ou Atualizar projeto.

**Laterais só se ligam em derivação.** **A derivação fica inteira** (desde 0.10.0): a lateral sai do meio dela por um nó de Junção, sem cortar a derivação. Ligar rede e Atualizar projeto ainda cortam a derivação nas laterais por um instante, para aplicar as regras de secundária e de aparar, e logo unem os pedaços de novo (projetos antigos, com a derivação já cortada, também são unidos); se a lateral cruza a derivação, a lateral é cortada em duas. O CSV de trechos traz a *Distância na linha de montante (m)*: onde cada lateral sai da derivação, medida do início dela; a planilha calcula a perda da derivação lateral a lateral com essas distâncias. A lateral que sai do nó onde a derivação começa pertence à derivação (distância zero). Lateral que encosta em adutora, principal ou secundária não se liga nela: se a outra ponta está numa derivação, a lateral fica ligada só por essa ponta; se não, fica fora da rede, com aviso. A limpeza de nós também ignora a ponta de lateral parada num nó da principal, e o trecho da principal cortado ali é unido de novo. Gerar laterais só usa trechos de Derivação.

**Setores e cavaletes** (Ligar rede e Atualizar projeto; o IrriGIS trata só gotejamento). A derivação pega o setor do polígono de setor onde está. A lateral herda o setor da derivação onde está ligada, e a secundária herda o setor da derivação que ela alimenta, a jusante (não o do polígono); trecho de secundária que alimenta mais de um setor fica sem setor, com aviso. Principal e adutora ficam sem setor, porque servem a todos. Onde uma secundária ou derivação encosta numa principal, a principal é cortada ali, e no Ligar rede esse nó vira *Cavalete (válvula de setor)*; derivação que encosta no meio de uma secundária também a corta. O trecho de derivação sem lateral que vai do cavalete até a primeira lateral passa sozinho a Secundária. Derivação fora de todo polígono de setor fica em vermelho tracejado (*Derivação fora do setor*; o vermelho contínuo é a adutora), com aviso. O polígono de setor mostra o número do setor em laranja translúcido (projeto antigo sem rótulo ganha esse rótulo ao abrir; rótulo já feito não é trocado). O nó onde uma lateral sai da derivação é Junção, mesmo o da última lateral (Ponta, Passagem e Junção são refeitos a cada Ligar rede; os outros tipos de nó ficam como você escolheu). A derivação que passa da última lateral do setor é aparada nessa lateral (só quando já está ligada a principal ou secundária e tem laterais). Ponta encostada no meio de outra linha só conta até um décimo da tolerância (o snap põe a ponta exatamente na linha); assim, linhas paralelas desenhadas lado a lado não se ligam por engano.

**Limpeza de nós** (Ligar rede e Atualizar projeto). Nó criado pelo plugin (campo *Origem* = Gerado) com exatamente dois trechos da mesma rede e com o mesmo material, diâmetro, PN e código do tubo é tirado, e os dois trechos viram um só; diâmetro ou material diferente é redução e o nó fica. Nó em que nenhum trecho começa ou termina (mesmo com uma linha passando por cima, como a ponta antiga de uma lateral que foi esticada) aparece como círculo vermelho *Sem conexão*: o gerado pode ser apagado (o plugin pergunta uma vez), o desenhado à mão só recebe aviso. Em projetos antigos, sem o campo Origem, conta como gerado o nó Ponta, Passagem ou Junção sem nome nem observação.

Quando Ligar rede liga uma ponta a um nó que está a até a tolerância dela, a ponta é levada para cima do nó, para o desenho mostrar a ligação (o comprimento muda no máximo a tolerância).

Ligar rede avisa, sem corrigir sozinho, quando encontra: trecho solto, anel (malha), ponta encostada no meio de outro trecho (divida o trecho nesse ponto), nó sem trecho ou falta do nó Captação.
A cota digitada à mão nunca é trocada pelo MDE, e o tipo de nó escolhido pelo usuário nunca é trocado.

**Formulários** (desde 0.9.0). Listas começam com uma dica ("Selecione o tipo", "Selecione a rede"...) e lembram a última escolha ao desenhar em sequência; a origem da cota começa em MDE. Caixas vazias aparecem vazias, sem a palavra NULL (o plugin muda essa opção do QGIS). Cotas aparecem com 3 casas. No setor (desde 0.11.0), escolhido o emissor Gotejador aparece a pergunta *Autocompensante*; se for Sim, aparece a faixa de compensação (pressão mínima e máxima, m.c.a.); a *Pressão de serviço* é a pressão pretendida para operar o sistema, e a planilha confere a pressão das laterais contra a faixa.

**Curvas de nível** (menu IrriGIS). Pede o raster do MDE e o intervalo entre as curvas (1 m por padrão) e gera as curvas só dentro dos talhões; sem talhão desenhado, dá erro. As curvas vão para a camada *Curvas de nível* (tabela curvas_nivel do .gpkg), com uma curva mestra mais grossa e com rótulo a cada 5 curvas, e substituem as anteriores a cada vez. As linhas são suavizadas de leve, para tirar o degrau dos pixels. Com MDE de satélite (pixel de 10 a 30 m), intervalo menor que 1 m costuma mostrar ruído, e o plugin avisa.

## Camadas
| Camada | Geometria | Atributos (os em *itálico* o plugin preenche) |
|---|---|---|
| Nós | ponto | id, tipo (Captação, Bomba, Cabeçal de controle, Válvula de setor, Junção, Passagem, Ponta, Registro, Filtro, Hidrante, Emissor, Outro), nome, vazão (L/h), cota (m), origem da cota (começa em MDE), cota do nível da água (m; o campo só aparece quando o tipo é Captação), *setor* (o do polígono de setor onde o nó está ou, fora dele, o da secundária ligada; o cavalete fica sem setor, porque pertence à principal), observação |
| Trechos | linha | id, rede (Sucção, Adutora, Principal, Secundária, Derivação, Linha lateral), código do tubo, material, diâmetro (mm), PN, vazão própria (L/h), *setor*, *comprimento*, *nó de montante*, *nó de jusante*, *trecho de montante*, *distância na linha de montante*, *nível*, *ordem de cálculo*, *cotas de montante e jusante*, observação |
| Setores | polígono | número, nome, dados hidráulicos (tipo de emissor, espaçamento entre emissores, vazão nominal, pressão de serviço, diâmetro interno da lateral, k, x), *área (ha)*, observação |
| Talhões | polígono | id, nome, cultura, espaçamentos entre linhas e entre plantas, *área (ha)*, observação |
| Linhas de plantio | linha | id, *talhão* (pego sozinho ao desenhar a linha sobre um talhão), *comprimento*, observação. Cultura e espaçamentos ficam no talhão; o CSV da linha traz os do talhão dela. |

## Os CSV na planilha
Talhão guarda informações agronômicas e setor guarda as hidráulicas (desde 0.9.0). A linha de plantio é filha de um talhão e a lateral é filha de um setor; setor e talhão são independentes (um setor pode cobrir parte de um talhão ou pedaços de vários); a planilha busca os dados do emissor no setor da lateral. Projetos até a 0.8 tinham o emissor no talhão: ao abrir, o plugin copia esses dados para cada setor que ainda não tem nenhum. O CSV de setores traz o *cavalete* de cada setor e os *trechos do cavalete até a captação* (ids separados por espaço), para a planilha somar a perda da principal, adutora e sucção com a vazão do setor que está operando.

Arquivos: `irrigis_trechos.csv`, `irrigis_nos.csv`, `irrigis_setores.csv`, `irrigis_talhoes.csv` e `irrigis_plantio.csv`.
Formato: UTF-8 com BOM, separador `;` e vírgula decimal (abre direto no Excel pt-BR; no Power Query use ponto e vírgula).

- `irrigis_trechos.csv` vem na **ordem de cálculo**: cada trecho aparece antes do trecho que o alimenta (pontas primeiro, entrada por último).
- **Vazão acumulada** sem recursão: na linha de cada trecho,
  `Q_trecho = Q_própria + SOMASE(coluna "Trecho de montante"; id deste trecho; coluna Q_trecho)`.
  Como os trechos de jusante vêm antes, a fórmula não fica circular.
- Os números não são arredondados (até 6 casas). Arredonde só na apresentação.

## Desenvolvimento
- `irrigis/rede.py` (topologia) e `irrigis/exportar.py` (CSV) são Python puro: `python3 -m pytest tests`.
- `tests/integracao_qgis.py` roda o plugin inteiro com o QGIS sem tela (Linux: `python3 tests/integracao_qgis.py`): cria o projeto, desenha uma rede de exemplo, liga, exporta e monta a folha.

## Estado
Versão 0.11.2. Testada em QGIS 3.34 sem interface gráfica. Ainda não testada com cliques na interface do QGIS.

## Dúvidas registradas
- Colunas do CSV: confirmar com a planilha real se falta algo (ex.: coeficiente de rugosidade, número de emissores).
- Dimensões do carimbo ABNT: conferir com a norma (NBR 10068/10582) e o orientador.

## Nota técnica
As rotinas do plugin e todas as fórmulas da planilha estão descritas em [`docs/nota-tecnica.md`](docs/nota-tecnica.md). A versão formatada em ABNT (PDF e Word, referente à versão 0.11.2) está em [`docs/nota-tecnica/`](docs/nota-tecnica/).

## Licença
GNU General Public License v3.0 (veja o arquivo `LICENSE`), licença compatível com o QGIS.

## Como citar
FARIAS, J. J. A.; ALVES, C. P.; BARROS, A. C. IrriGIS: plugin para dimensionamento de projetos de irrigação. Versão 0.11.2. 2026. DOI: https://doi.org/10.5281/zenodo.25091086. Disponível em: https://github.com/joelmirfarias/irrigis. (Trabalho de conclusão da Especialização em Engenharia de Irrigação, UFS.)

## Planilha de cálculo
O dimensionamento hidráulico é feito na planilha "IrriGIS - Cálculo hidráulico", que lê os CSV exportados pelo plugin. Modelo em branco para copiar: https://docs.google.com/spreadsheets/d/10092pfAHnhaMTyU4J3YaxG7Er3h1XyGtCiHeBtXia7A/copy (depois, cole na aba FONTE DE DADOS os links dos CSV exportados, compartilhados com "qualquer pessoa com o link").
