# Dicionário de métricas

**Dados simulados.** A Distribuidora Vale Verde não existe.

Este documento existe porque indicador sem definição escrita vira discussão na
reunião. Quando duas áreas calculam "margem" de jeitos diferentes, o problema
não é de planilha: é de não ter um lugar onde está escrito qual é a fórmula,
qual é o denominador e qual é a janela de tempo.

## Como ler a tabela

Cada linha traz a fórmula, o denominador explícito e o que o número **não**
diz. Essa última coluna costuma faltar nos dicionários, e é a que evita a
leitura errada.

## Linhas da DRE

| Linha | Fórmula | O que observar |
| --- | --- | --- |
| Receita bruta | Soma das contas 3.01.x | Antes de qualquer dedução. Não é o que entrou no caixa: é o que foi faturado na competência. |
| Deduções | Soma das contas 3.02.x, com sinal negativo | Devolução e imposto sobre venda. Cresce junto com a receita, então olhar o valor absoluto engana; olhe o percentual. |
| Receita líquida | Receita bruta + Deduções | É o denominador de todas as margens deste projeto. |
| Custo | Soma das contas 4.01.x, com sinal negativo | CMV e frete de compra. Proporcional à venda. |
| Lucro bruto | Receita líquida + Custo | O que sobra para bancar a estrutura. |
| Despesas com pessoal | Contas 5.01.x | Folha e benefícios. Fixa no curto prazo. |
| Despesas administrativas | Contas 5.02.x | Aluguel, energia, software. Aluguel e software são contrato e não variam no ano. |
| Despesas comerciais | Contas 5.03.x | Marketing é decisão; comissão é proporcional à venda. Misturar os dois numa análise de variação leva à conclusão errada. |
| Despesas logísticas | Conta 5.04.x | Frete sobre venda, proporcional. |
| Resultado operacional | Lucro bruto + todas as despesas | **Não é lucro líquido.** Não desce até resultado financeiro nem imposto sobre o lucro. |

## Indicadores derivados

| Indicador | Fórmula | Denominador | Janela | Limitação |
| --- | --- | --- | --- | --- |
| Margem operacional | Resultado operacional ÷ Receita líquida | Receita líquida da mesma competência | Mês | Comparar com margem líquida de outra empresa é erro: a operacional vem antes de juros e imposto, então é sempre maior. |
| Variação | Realizado − Orçado | não se aplica | Mês | Em reais. Positivo é bom em receita e ruim em despesa; o sinal sozinho não diz se foi bom. |
| Variação relativa | (Realizado − Orçado) ÷ Orçado | Orçado da mesma linha | Mês | **Vazio quando o orçado é zero**, nunca zero. Vazio significa que não dá para calcular; zero significaria que ficou no alvo. |
| Atingimento | Realizado ÷ Orçado | Orçado da mesma linha | Mês | 1,0 é exatamente no alvo. Em linha de despesa, acima de 1,0 é ruim. |
| CMV sobre receita | \|Custo\| ÷ Receita bruta | Receita bruta | Mês | Usa a bruta e não a líquida de propósito: é sobre o faturado que a margem comercial é negociada. |

## Regras que valem para todos

**Denominador zero devolve vazio, não zero.** Um zero no lugar de "não dá para
calcular" faz uma linha sem orçamento parecer desempenho péssimo, e alguém
decide em cima disso.

**Pontos percentuais não é por cento.** Margem que vai de 6% para 8% subiu 2
pontos percentuais, ou 33% em termos relativos. São números diferentes e o
relatório precisa dizer qual está usando.

**A competência vem da data do lançamento**, não do nome do arquivo. Se a
conversão de data errar, a diferença aparece na comparação entre as duas, e
há um teste que verifica isso em todos os doze meses.

## Dono de cada indicador

Num projeto de portfólio isso é fictício, mas a coluna existe porque todo
dicionário de métricas real precisa dela: sem dono, ninguém atualiza a
definição quando a regra de negócio muda.

| Indicador | Dono fictício |
| --- | --- |
| Linhas da DRE | Controladoria |
| Margem operacional | Controladoria |
| Variação contra orçado | Planejamento financeiro |
| CMV sobre receita | Comercial |
