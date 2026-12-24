# Guia de estudo do Relatório Gerencial em Excel

Este arquivo é para você, Camila. Ele tem duas partes: o que precisa entender
para defender o projeto numa entrevista, e o que precisa fazer com as próprias
mãos no Excel, porque isso não dá para automatizar daqui.

A regra que vale para o portfólio inteiro: **você precisa conseguir explicar
cada linha**. Se tiver algo aqui que não ficou claro, é melhor refazer do que
deixar passar, porque numa entrevista técnica a pergunta vem.

## Parte 1. O que você precisa entender

### Por que existe uma implementação em Python se o entregável é Excel

Essa é a primeira pergunta que um gestor atento faz, e a resposta é o que
diferencia este projeto de um exercício de planilha.

O Excel não pode ser testado automaticamente: ele depende de Windows e de
interface gráfica. Então, se alguém perguntar "como você sabe que o número
está certo?", a resposta normal seria "conferi". Conferir à mão não escala e
não convence.

A saída aqui foi implementar a mesma lógica duas vezes, de formas
independentes: em Power Query dentro do Excel, e em Python fora dele. A versão
em Python é testada contra valores calculados à mão. Os números que ela produz
viram a tabela de conferência que a planilha tem que reproduzir.

Se os dois baterem, os dois estão certos, porque é muito improvável que duas
implementações diferentes errem igual.

**Como dizer isso numa entrevista:** "Implementei a consolidação duas vezes, em
M e em Python, e testei a de Python contra valores que calculei na mão. Uso a
de Python como referência para conferir a planilha."

### Os sete defeitos e por que cada um existe

Cada defeito da base foi escolhido porque acontece de verdade. Entenda o
mecanismo de cada um:

| Defeito | Por que acontece | O que quebra se não tratar |
| --- | --- | --- |
| Separador diferente | Exportação de sistema em inglês usa vírgula | O arquivo vem com uma coluna só, e o mês some do relatório |
| Nome da coluna de valor | Cada pessoa nomeia de um jeito | Empilhar gera duas colunas e metade dos meses fica nula |
| Formato de data | Exportação ISO contra digitação brasileira | 01/02 vira 2 de janeiro e um mês inteiro vai para a competência errada |
| Decimal vírgula ou ponto | Configuração regional do Windows | O valor vira texto e a soma dá zero |
| BOM no arquivo | Excel salvando em UTF-8 | A primeira coluna vem com caractere invisível e some |
| Linha de total no meio | Alguém somou na planilha antes de mandar | **Dobra o valor do mês** |
| Grafia do nome da conta | Digitação manual | O agrupamento cria quatro linhas de "Marketing" |

O mais perigoso é a linha de total, porque o resultado continua plausível.
Ninguém estranha um mês 100% maior se não conferir.

### Como a conversão de número decide o decimal

Este é um ponto que rende pergunta. `1.234,56` e `1,234.56` têm os mesmos dois
símbolos; só a posição diz qual é o decimal.

A regra usada: **o separador decimal é o que aparece por último.** É a mesma
regra que você usa olhando. Em `1.234,56` a vírgula vem depois, então ela é o
decimal. Em `1,234.56` o ponto vem depois.

### Por que a data não usa a detecção automática do pandas

Porque ela decide o formato olhando a coluna inteira. Se a maior parte das
datas for ambígua, ela pode resolver `01/02/2025` como 2 de janeiro em vez de
1 de fevereiro, e um mês inteiro vai para a competência errada sem erro
nenhum. O código tenta os formatos conhecidos em ordem, com formato fixo.

### A cascata da DRE

A ordem das linhas não é decorativa, é uma cascata acumulativa:

```
Receita bruta
(-) Deduções           devolução e imposto sobre venda
= Receita líquida      denominador de todas as margens
(-) Custo              CMV e frete de compra
= Lucro bruto          o que sobra para bancar a estrutura
(-) Despesas           pessoal, administrativas, comerciais, logísticas
= Resultado operacional
```

Repare que cada subtotal depende do anterior. E repare também: isso **para no
resultado operacional**, não chega no lucro líquido. Falta resultado
financeiro e imposto sobre o lucro. Então a margem que o painel mostra é
operacional, e comparar ela com a margem líquida de uma empresa de verdade é
erro de leitura.

### O sinal vem da natureza da conta

O arquivo traz despesa como número positivo, que é como o pessoal de finanças
digita. Quem decide se soma ou subtrai é a natureza da conta no plano, não o
sinal digitado. Se uma conta de despesa for cadastrada como receita, ela entra
somando e o resultado do mês inverte sem nada quebrar.

Tem um teste só para isso: ele confere que a classe do código contábil (3, 4
ou 5) combina com a natureza cadastrada.

## Parte 2. O que fazer no Excel

### Passo 1: gerar a base

```bash
uv run fechamento gerar
```

Isso cria `data/raw/realizado/` com doze CSVs e `data/raw/orcamento/`.
**Abra dois ou três no bloco de notas antes de continuar.** Veja com os
próprios olhos o separador diferente, a linha de total, a linha em branco.
Isso é o que você vai descrever na entrevista.

### Passo 2: gerar a tabela de conferência

```bash
uv run fechamento fechar
uv run fechamento conferir --competencia 2025-01
```

O segundo comando grava `docs/valores_esperados.csv`. São os números que a
planilha precisa reproduzir.

### Passo 3: montar a pasta de trabalho

1. Abra o Excel e salve como `.xlsm` (não `.xlsx`, senão a macro se perde).
2. **Dados > Obter Dados > De Arquivo > De Pasta**, aponte para
   `data/raw/realizado`.
3. No Editor do Power Query, **Exibir > Editor Avançado**, apague tudo e cole
   o conteúdo de `excel/power_query/01_Lancamentos.pq`.
4. Ajuste a primeira linha, `CaminhoDaPasta`, para o caminho real da sua
   máquina.
5. Repita criando consultas em branco para
   `02_PlanoDeContas.pq`, `03_Orcamento.pq` e `04_Calendario.pq`. Nomeie cada
   consulta exatamente como `PlanoDeContas`, `Orcamento` e `Calendario`,
   porque a consulta de lançamentos referencia `PlanoDeContas` pelo nome.
6. Em cada consulta, marque **Carregar Para > Somente Conexão** e
   **Adicionar ao Modelo de Dados**.

### Passo 4: modelo no Power Pivot

1. **Power Pivot > Gerenciar**.
2. Crie os relacionamentos:
   - `Lancamentos[codigo_conta]` → `PlanoDeContas[codigo]`
   - `Lancamentos[data]` → `Calendario[data]`
   - `Orcamento[codigo_conta]` → `PlanoDeContas[codigo]`
3. Marque `Calendario` como Tabela de Datas (aba Design).
4. Crie estas medidas:

```dax
Realizado = SUM(Lancamentos[valor_com_sinal])

Orcado = SUM(Orcamento[valor_com_sinal])

Variacao = [Realizado] - [Orcado]

Atingimento = DIVIDE([Realizado], [Orcado])

Margem Operacional = DIVIDE([Resultado Operacional], [Receita Liquida])
```

Repare no `DIVIDE` em vez da barra. O `DIVIDE` sem terceiro argumento devolve
vazio quando o denominador é zero, que é exatamente o que a implementação em
Python faz. Usar `/` devolveria erro ou infinito.

### Passo 5: conferir

Abra `docs/valores_esperados.csv` ao lado da planilha e compare linha a linha
para pelo menos três meses. **Se não bater, o erro está na planilha**, porque
a referência em Python tem 426 testes.

Os erros mais comuns nessa hora:
- esqueceu de marcar a tabela calendário como Tabela de Datas;
- relacionamento na direção errada;
- a consulta apontando para a pasta errada.

### Passo 6: macro

1. **Alt+F11**, depois **Arquivo > Importar Arquivo**, escolha
   `excel/vba/AtualizarEExportar.bas`.
2. Crie um botão na aba Painel e associe a `AtualizarTudoEExportar`.
3. Salve de novo como `.xlsm`.

### Passo 7: o que publicar

- Captura de tela do painel.
- Captura do diagrama do modelo no Power Pivot.
- O `.xlsm` no repositório (só tem dado simulado, então pode).
- Um vídeo de dois minutos mostrando o antes e o depois: a pasta com doze
  arquivos bagunçados, e o relatório pronto depois de um clique.

## Parte 3. Perguntas de entrevista que este projeto responde

**"Me mostre como você automatizaria um relatório manual."**
É literalmente este projeto. Comece pelo problema (doze arquivos em formatos
diferentes), mostre a pasta, depois o resultado.

**"Como você garante que o número está certo?"**
Duas implementações independentes e uma tabela de conferência. Essa resposta
é incomum em candidato júnior.

**"Você já usou Power Query? Para quê?"**
Obter dados de pasta, detecção de separador, normalização de nome de coluna,
conversão de data com formato fixo, remoção de linha que não é lançamento.

**"O que é uma tabela calendário e por que ela precisa estar marcada?"**
Sem ela marcada como Tabela de Datas, a inteligência de tempo do DAX não
funciona: comparar com o mesmo mês do ano anterior deixa de dar o resultado
certo quando falta um dia na base.

**"Qual a diferença entre DIVIDE e barra no DAX?"**
`DIVIDE` trata denominador zero devolvendo vazio. A barra devolve erro ou
infinito, que no painel aparece como indicador absurdo.

**"Essa base é real?"**
Não, e isso está dito em todo lugar. É sintética, gerada por semente fixa, e
calibrada contra demonstração pública do Grupo Mateus e do Assaí para que a
margem fique na faixa do setor. O documento de calibração mostra a conta.

## Parte 4. O que estudar depois deste projeto

1. **Power Query além do básico:** parâmetros, funções personalizadas e
   dobramento de consulta (query folding).
2. **DAX:** contexto de filtro e `CALCULATE`. É o conceito que separa quem usa
   Power BI de quem entende Power BI.
3. **Modelagem dimensional:** o capítulo 1 e 2 do Kimball. O MIS de Recuperação de Crédito usa modelo
   estrela de verdade e fica mais fácil depois disso.
