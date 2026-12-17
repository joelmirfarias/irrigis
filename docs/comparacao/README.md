# Comparação: IrriGIS × planilha de gotejamento (Fazenda Piabinha, 7 setores)

Esta pasta guarda o material da comparação feita no TCC entre o cálculo da rede desenhada no IrriGIS e uma planilha eletrônica de dimensionamento de gotejamento, de uso corrente em projetos.

## Arquivos

| Arquivo | O que é |
|---|---|
| `planilha_comparacao_piabinha_preenchida.xlsx` | Cópia da planilha preenchida com os dados do caso Piabinha (proposta de 7 setores). As abas de cálculo estão carregadas com o setor 1, o crítico. A aba **Comparação IrriGIS**, acrescentada ao final, traz a tabela dos 7 setores: vazão, pressão no cavalete (Pcav) e altura manométrica total (AMT) nos dois cálculos, além das variantes. |
| `README.md` | Este arquivo. |

## Como a comparação foi feita

- **Entradas idênticas.** Os dados de cada setor vêm da rede exportada pelo IrriGIS: comprimentos, cotas, diâmetros, emissor de 8 L/h a cada 1,5 m (DI 14,2 mm, Le 0,23 m), derivação em tubo 50 PN 40 (DI 48,1 mm), filtro sujo de 5,05 m.c.a. e altura de sucção de 0,39 m.
- **Um setor por vez.** A planilha dimensiona uma lateral típica, uma derivação e um caminho até a bomba de cada vez. Para cada setor foi usada a derivação crítica (a de maior pressão exigida no IrriGIS), com uma lateral de comprimento e desnível médios dessa derivação, a secundária que a alimenta e o caminho real até a captação.
- **Mesmas equações e constantes.** Darcy-Weisbach com Blasius (0,32) e viscosidade 1,003 × 10⁻⁶ m²/s nos dois. A planilha usa g = 9,8 m/s² e o IrriGIS 9,81 m/s² (efeito desprezível).
- **Cavalete e saída da bomba zerados.** A planilha prevê perdas peça a peça no cavalete e uma perda na saída da bomba (hfSD), que o IrriGIS não modela (ele cobre as perdas localizadas com 5% da AMT). No cenário base esses valores foram zerados, para comparar igual com igual. A coluna "AMT Planilha + cavalete e hfSD típicos" mostra o efeito de incluí-los (cerca de +2,15 m.c.a. em todos os setores).
- **Setor 7 só na aba de comparação.** A aba "Principal e BOMBEAMENTO" tem colunas para 6 setores. Os resultados do setor 7 foram obtidos da mesma forma e lançados apenas na aba "Comparação IrriGIS".

## Diferenças de método

1. **Lateral típica × laterais individuais.** O IrriGIS calcula todas as 115 laterais e fica com a pior pressão; a planilha usa uma lateral média por derivação. É a principal fonte da diferença de AMT, que ficou entre −0,41 e +0,49 m.c.a. por setor (até 1,3%) e em 0,20 m.c.a. no setor crítico.
2. **Pressão no início da derivação.** Em derivação em declive, a planilha adota a pressão do início da lateral; o IrriGIS soma perda e desnível ponto a ponto. A diferença aqui é pequena (perdas na derivação ≤ 0,18 m.c.a.).
3. **Emissor autocompensante.** A planilha trabalha com K e x do emissor, e x = 0 gera divisão por zero. Por isso foram fixadas a pressão de serviço (8 m.c.a.) e a mínima (5 m.c.a.), e dois critérios da aba "Dim. HiD NC I" mostram #VALUE! nesses casos.
4. **Comprimento equivalente do emissor (Le).** 0,23 m no IrriGIS e 0,075 m como padrão da planilha. A coluna "AMT Planilha com Le 0,075" mostra que isso muda a AMT em 0,02 a 0,10 m.c.a.
5. **Parte agronômica.** A aba "Dim. Agro Got" foi preenchida só com o que o caso define. A vazão de projeto da comparação vem das laterais, não da fórmula por área.

A vazão coincide exatamente nos 7 setores. A vazão de projeto (maior setor × 1,05) é 4,94 m³/h nos dois cálculos.

## Ressalvas sobre o arquivo

- O arquivo foi salvo pelo LibreOffice. Nesse processo perdeu-se uma figura em formato WMF e uma validação de dados avançada da planilha original. As fórmulas e os cálculos foram preservados.
- Para a publicação, foram retirados os caminhos de arquivos externos vinculados (substituídos por nomes genéricos) e uma validação de lista que já apontava para um arquivo inexistente (#REF!). Nenhuma fórmula de cálculo foi alterada.
- Os resultados servem para verificar o IrriGIS no caso testado. Não substituem o projeto assinado por responsável técnico.
