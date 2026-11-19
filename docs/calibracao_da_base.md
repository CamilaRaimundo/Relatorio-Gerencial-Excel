# Como os números da base simulada foram calibrados

**Dados simulados.** A Distribuidora Vale Verde não existe. O que este
documento registra é por que os números dela têm a ordem de grandeza que têm,
em vez de terem sido escolhidos no olho.

A razão de existir deste documento: um painel com dado inventado sem critério
é reconhecível na hora por quem trabalha com o setor. Se a margem oscila de
-24% a +21% entre meses, ou se a empresa perde dinheiro dez meses em doze,
qualquer pessoa de finanças percebe que o dado é ruído, e o projeto perde o
que ele tinha de mais valioso, que é parecer um caso real.

## O que foi medido contra fonte pública

Referência de setor, consultada em 16/10/2026:

| Empresa | Período | Indicador | Valor |
| --- | --- | --- | --- |
| Grupo Mateus (GMAT3) | 1T25 | Margem líquida | 3,8% (3,3% no 1T24) |
| Grupo Mateus (GMAT3) | 3T25 | Margem EBITDA ajustada | 8,0% |
| Grupo Mateus (GMAT3) | 4T25 | Margem líquida aproximada | 3,2% |
| Assaí (ASAI3) | 2025 | Margem líquida pré-IFRS 16 | 0,9% |
| Assaí (ASAI3) | 3T25 | Margem líquida aproximada | 1,0% |

Setor como um todo, pelo Ranking ABAD/NielsenIQ: faturamento de R$ 616,6
bilhões em 2025, crescimento nominal de 17,27% e real de 11%, com 55,9% de
participação no mercado mercearil. A ABAD publica faturamento e participação,
não margem, por isso a calibração usou demonstração de companhia aberta.

## Atenção a qual margem está sendo comparada

A DRE deste projeto para no **resultado operacional**. Ela não desce até o
lucro líquido, porque não tem resultado financeiro nem imposto sobre o lucro.
Então a margem que o painel mostra é **operacional**, e comparar ela com a
margem líquida das tabelas acima seria erro de leitura: a operacional é sempre
maior, porque vem antes de juros e de imposto.

A comparação correta é com a margem EBITDA de 8,0% do Grupo Mateus, que é o
indicador mais próximo. A margem operacional fica um pouco abaixo dela, porque
o EBITDA ainda não desconta depreciação.

**Resultado obtido na base gerada:** mediana de 6,7%, faixa de 3,3% a 10,7%,
nenhum mês no vermelho. Fica abaixo dos 8,0% de margem EBITDA e acima da
margem líquida de 3,2% a 3,8%, que é exatamente onde uma margem operacional
deveria cair.

## Como se chegou nos valores

A conta foi feita de trás para frente, partindo da margem desejada:

```
receita bruta                     450.000
(-) deduções 20,5%                -92.250
= receita líquida                 357.750
(-) CMV + frete de compra 47,2%  -212.400
= lucro bruto                     145.350
(-) despesa comercial variável     -28.350   (comissão 3,6% + frete venda 2,7%)
= sobra para a estrutura fixa      117.000
```

Para margem operacional de 3% a 5%, a despesa fixa precisa somar entre 99 mil
e 106 mil por mês. As faixas de folha, benefícios, aluguel, energia, software
e marketing foram ajustadas para somar cerca de 102 mil na média.

A primeira versão somava 152 mil de despesa fixa e a empresa fechava no
vermelho em dez dos doze meses. O erro não estava na aleatoriedade: estava em
ter escolhido cada faixa isoladamente, sem olhar se a conta fechava.

## Dois defeitos corrigidos no caminho

**1. Conta de custo não acompanhava a receita.** Na primeira versão toda conta
era sorteada numa faixa independente. Numa distribuidora isso não acontece: o
CMV é percentual do que foi vendido, e a comissão também. Agora seis contas
são proporcionais à receita bruta do mês e as outras oito têm faixa própria.

**2. A receita era sorteada duas vezes.** O código somava a receita num laço
para calcular as proporções e sorteava de novo no laço que gravava, com o
gerador já em outra posição. O CMV acabava proporcional a uma receita que não
era a que ia para o arquivo. A margem saía deslocada e o motivo não aparecia
em lugar nenhum do código. Agora a receita é gerada uma vez e guardada.

**3. Repartir um valor em vários lançamentos não fechava.** Dividir por `n` e
aplicar um desvio em cada parte faz a soma deixar de bater com o planejado. A
função `_repartir` normaliza os pesos, então a soma fecha sempre e as partes
continuam diferentes entre si.

## Sazonalidade

O multiplicador por mês vai de 0,82 em fevereiro a 1,25 em dezembro. É o
padrão de uma distribuidora: fevereiro é mês curto e com carnaval, novembro e
dezembro concentram compra de fim de ano. Sem isso a série fica plana e o
gráfico de tendência do painel não mostra nada.

## Fontes

- [Grupo Mateus, lucro e margem do 1T25 (E-Commerce Brasil)](https://www.ecommercebrasil.com.br/noticias/grupo-mateus-lucra-r-3186-milhoes-no-1o-trimestre-e-avanca-em-rentabilidade)
- [Grupo Mateus, resultado do 4T25 (SuperVarejo)](https://www.supervarejo.com.br/varejo/grupo-mateus-encerra-4t25-com-lucro-liquido-de-r-343-milhoes)
- [Grupo Mateus, divulgação de resultados 4T25 e 2025 (RI)](https://api.mziq.com/mzfilemanager/v2/d/ec14f0ab-c5d4-4b12-a413-b6cc7475ed98/8c5ea83a-f5fc-f241-2850-0b0e49b50600?origin=2)
- [Assaí, lucro do 3T25 (CNN Brasil)](https://www.cnnbrasil.com.br/economia/money/negocios/assai-tem-lucro-liquido-de-r-195-milhoes-no-3-trimestre/)
- [ABAD, faturamento do atacado distribuidor em 2025](https://abad.com.br/indicadores/atacado-distribuidor-chega-a-r-6166-bilhoes-de-faturamento-e-reforca-protagonismo-nacional/)

Consultadas em 16/10/2026. Os valores das companhias abertas são de
divulgação pública de resultados; os cálculos de margem marcados como
aproximados foram feitos a partir de lucro e receita divulgados.
