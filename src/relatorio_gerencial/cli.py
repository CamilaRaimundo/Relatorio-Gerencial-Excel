"""Linha de comando do Relatório Gerencial em Excel.

Tres comandos, na ordem em que sao usados:

    fechamento gerar      cria os CSVs de origem com a sujeira proposital
    fechamento fechar     consolida, calcula a DRE e grava as saidas
    fechamento conferir   imprime os valores que o Excel precisa mostrar

Este e o unico modulo onde imprimir na tela e certo: aqui tem uma pessoa
olhando. No resto do projeto a saida vai para o log.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from relatorio_gerencial.application.fechamento import (
    executar,
    gravar_saidas,
    valores_esperados,
)
from relatorio_gerencial.infrastructure.gerador import gerar_tudo
from shared.execucao import atual, medir
from shared.indicadores import formatar_reais
from shared.registro import configurar
from shared.semente import Semente

app = typer.Typer(
    help="Relatório gerencial automatizado. Dados simulados.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()

PASTA_PADRAO = Path("data/raw")
PASTA_SAIDA = Path("data/processado")


@app.callback()
def principal(
    verboso: Annotated[
        bool, typer.Option("--verboso", "-v", help="Mostra log de depuração")
    ] = False,
) -> None:
    configurar("DEBUG" if verboso else "INFO")


@app.command()
def gerar(
    pasta: Annotated[Path, typer.Option(help="Onde gravar os CSVs")] = PASTA_PADRAO,
    semente: Annotated[int, typer.Option(help="Semente da geração")] = 20261016,
) -> None:
    """Gera os doze meses de lançamentos e o orçamento."""
    arquivos, defeitos = gerar_tudo(pasta, Semente(semente))

    tabela = Table(title="Base gerada (dados simulados)")
    tabela.add_column("Tipo de defeito")
    tabela.add_column("Quantidade", justify="right")
    contagem: dict[str, int] = {}
    for defeito in defeitos:
        contagem[defeito.tipo] = contagem.get(defeito.tipo, 0) + 1
    for tipo, quantidade in sorted(contagem.items()):
        tabela.add_row(tipo, str(quantidade))

    console.print(f"[green]{len(arquivos)} arquivos gravados em {pasta}[/green]")
    console.print(tabela)


@app.command()
@medir("relatorio_excel", "fechar")
def fechar(
    pasta: Annotated[Path, typer.Option(help="Pasta com os CSVs mensais")] = PASTA_PADRAO,
    saida: Annotated[Path, typer.Option(help="Onde gravar o resultado")] = PASTA_SAIDA,
) -> None:
    """Consolida a pasta, calcula a DRE e grava Parquet e CSV."""
    resultado = executar(pasta / "realizado", pasta / "orcamento" / "orcamento-2025.csv")
    gerados = gravar_saidas(resultado, saida)

    relatorio = resultado.relatorio_de_leitura
    medicao = atual()
    medicao.contar("lidas", relatorio.linhas_brutas)
    medicao.rejeitar("data_invalida", relatorio.linhas_com_data_invalida)
    medicao.rejeitar("valor_invalido", relatorio.linhas_com_valor_invalido)
    console.print(f"[bold]Leitura:[/bold] {relatorio.resumir()}")
    console.print(f"[bold]Competências fechadas:[/bold] {len(resultado.competencias)}")
    for caminho in gerados:
        console.print(f"  gravado: {caminho}")


@app.command()
def conferir(
    pasta: Annotated[Path, typer.Option(help="Pasta com os CSVs mensais")] = PASTA_PADRAO,
    competencia: Annotated[str, typer.Option(help="Mês no formato AAAA-MM")] = "2025-01",
) -> None:
    """Imprime a DRE de um mês, para conferir contra o Excel."""
    resultado = executar(pasta / "realizado", pasta / "orcamento" / "orcamento-2025.csv")
    dre = resultado.dre_do_mes(competencia)

    tabela = Table(title=f"DRE {competencia} (dados simulados)")
    tabela.add_column("Linha")
    tabela.add_column("Realizado", justify="right")
    tabela.add_column("Orçado", justify="right")
    tabela.add_column("Variação", justify="right")

    for _, linha in dre.iterrows():
        estilo = "bold" if linha["tipo"] == "subtotal" else ""
        tabela.add_row(
            f"[{estilo}]{linha['descricao']}[/{estilo}]" if estilo else linha["descricao"],
            formatar_reais(linha["realizado"]),
            formatar_reais(linha["orcado"]),
            formatar_reais(linha["variacao"]),
        )
    console.print(tabela)

    esperados = valores_esperados(resultado)
    destino = Path("docs/valores_esperados.csv")
    destino.parent.mkdir(parents=True, exist_ok=True)
    esperados.to_csv(destino, sep=";", decimal=",", index=False, encoding="utf-8-sig")
    console.print(f"[green]Valores de conferência gravados em {destino}[/green]")


if __name__ == "__main__":
    app()
