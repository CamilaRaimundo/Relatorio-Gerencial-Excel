# Relatório Gerencial em Excel

[![CI](https://github.com/CamilaRaimundo/Relatorio-Gerencial-Excel/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/CamilaRaimundo/Relatorio-Gerencial-Excel/actions/workflows/ci.yml)

Parte do [Portfólio de Ciência de Dados](https://github.com/CamilaRaimundo/Portfolio-Ciencia-de-Dados) de Camila Pereira Raimundo. Site do projeto: [relatorio-gerencial-excel.vercel.app](https://relatorio-gerencial-excel.vercel.app).

Como fechar o relatório mensal de uma empresa em minutos, quando os doze
arquivos chegam cada um de um jeito.

> **Dados simulados.** A Distribuidora Vale Verde não existe. A base é gerada
> por semente fixa e calibrada contra demonstração pública de companhia aberta
> do setor, como está em [docs/calibracao_da_base.md](docs/calibracao_da_base.md).

![O ano fechou 17,3% acima do orçado no resultado operacional.](docs/resultado.png)

## O problema

Um fechamento mensal não demora um dia porque somar é difícil. Demora porque
cada arquivo chega diferente: um mês vem com ponto e vírgula, outro com
vírgula; a data aparece em três formatos; alguém digitou "Marketing " com
espaço no fim; e tem uma linha de total no meio da planilha que, somada junto,
dobra o valor do mês.

Este projeto automatiza esse fechamento e, mais importante, **prova que o
resultado está certo**.

## Arquitetura

```mermaid
flowchart LR
    A[12 CSVs mensais<br/>formatos diferentes] --> B[Power Query<br/>no Excel]
    A --> C[Referência em Python<br/>mesma lógica]
    B --> D[Power Pivot<br/>DRE real x orçado]
    C --> E[Parquet + CSV]
    E --> F[VALORES_ESPERADOS.md]
    F -.conferência.-> D
    D --> G[Painel e PDF]

    style C fill:#e8f0fe
    style F fill:#fff4e5
```

O Excel não roda em teste automatizado: depende de Windows e de interface.
Então a estratégia é outra. A mesma lógica é implementada duas vezes, em
Power Query e em Python, e a implementação em Python é testada contra valores
calculados à mão. Os números que ela produz viram a tabela de conferência que
a planilha precisa reproduzir.

É assim que dá para afirmar que o Excel está certo sem abrir o Excel.

## Tecnologias

Excel com Power Query (M) e Power Pivot, VBA, Python 3.12, pandas, pandera,
Typer, pytest, Hypothesis.

## O que a base simula

Distribuidora fictícia, doze meses de 2025, catorze contas no plano, 257
lançamentos. Os defeitos são injetados de propósito e contados:

| Defeito | Quantidade | Onde aparece |
| --- | --- | --- |
| Linha de total no meio do arquivo | 12 | Um por mês |
| Linha em branco no fim | 12 | Um por mês |
| Grafia alternativa no nome da conta | 49 | Marketing, Aluguel, Energia |
| Nome diferente na coluna de valor | 4 | `valor`, `Valor`, `VALOR`, `value` |
| Separador fora do padrão | 3 | Vírgula e tabulação |
| Formato de data fora do padrão | 3 | ISO e com traço |
| Arquivo salvo com BOM | 2 | Maio e dezembro |

Cada um tem um teste provando que é detectado e corrigido. A prova mais direta
é a soma do mês limpo comparada com o valor que a própria linha de total
declara no arquivo: se ela tivesse entrado, daria o dobro.

## KPIs

| Indicador | Fórmula |
| --- | --- |
| Receita líquida | Receita bruta − Deduções |
| Lucro bruto | Receita líquida − Custo |
| Resultado operacional | Lucro bruto − Despesas |
| Margem operacional | Resultado operacional ÷ Receita líquida |
| Variação | Realizado − Orçado |
| Atingimento | Realizado ÷ Orçado (vazio quando o orçado é zero) |

Definição completa, com denominador, janela e limitação, em
[docs/dicionario_de_metricas.md](docs/dicionario_de_metricas.md).

## Três coisas que a base mostra

Números medidos na execução com a semente padrão, não estimados:

1. **A margem operacional fica entre 3,7% e 10,7%, com mediana de 6,4%.** É
   onde uma margem operacional de distribuidora deve cair: abaixo da margem
   EBITDA de 8,0% que o Grupo Mateus reportou no 3T25 e acima da margem
   líquida de 3,2% a 3,8% da mesma empresa.
2. **Dezembro fatura 1,64 vez o que fevereiro fatura.** A sazonalidade é o que
   faz a comparação mês a mês ser enganosa sem ajuste: uma queda em fevereiro
   é calendário, não desempenho.
3. **A razão entre custo e receita fica em 47,3% com desvio padrão de 0,010.**
   Isso prova que o custo acompanha a venda em vez de ser sorteado por conta
   própria, que era o defeito da primeira versão da base.

## Como rodar

```bash
uv sync --all-groups

uv run fechamento gerar                      # cria os 12 CSVs com a sujeira
uv run fechamento fechar                     # consolida, calcula a DRE e grava
uv run fechamento conferir --competencia 2025-03
```

A pasta `data/sample/` traz três meses versionados (10 KB) que cobrem todos os
tipos de defeito, para quem quiser rodar o teste sem gerar nada antes.

## Testes

**427 testes, 99% de cobertura de linha e de ramo.**

| Tipo | Quantidade | O que verifica |
| --- | --- | --- |
| Unitário | 205 | Cada regra do plano de contas, da DRE e da conversão |
| Propriedade (Hypothesis) | 23 | Invariantes com entrada sorteada, 100 exemplos cada |
| Qualidade de dados | 99 | Cada defeito injetado e o esquema pandera |
| Ponta a ponta | 76 | Caminho completo e plausibilidade financeira |
| CLI | 24 | Os três comandos, saída e arquivos gerados |

Os 23 testes de propriedade geram 100 exemplos cada, então uma execução
completa exercita cerca de 2.700 casos distintos.

```bash
uv run pytest
uv run pytest --cov=relatorio_gerencial
```

Dois defeitos reais foram encontrados por teste de propriedade e não por
leitura do código: a normalização de texto crescia em escrita não latina, e a
divisão estourava para infinito com denominador subnormal.

## O que fica para fazer à mão no Excel

Ver [GUIA_DE_ESTUDO.md](GUIA_DE_ESTUDO.md). Resumindo: montar a pasta de
trabalho com os scripts de `excel/power_query/`, importar a macro de
`excel/vba/`, conferir os números contra
[docs/VALORES_ESPERADOS.md](docs/VALORES_ESPERADOS.md) e gerar as capturas.

## Limitações

- O Excel em si não é testado automaticamente. O que é testado é a referência
  em Python e a correspondência entre as duas implementações.
- A base é sintética. Ela reproduz o comportamento do setor, não uma empresa.
- A DRE para no resultado operacional: não tem resultado financeiro nem
  imposto sobre o lucro, então a margem que ela mostra é operacional.
- VBA não tem teste automatizado. A lógica crítica dele, que é conferir se a
  DRE fecha, está duplicada em Python e testada lá.

## Autora

Camila Pereira Raimundo
[LinkedIn](https://www.linkedin.com/in/camila-pereira-raimundo) ·
[GitHub](https://github.com/CamilaRaimundo)
