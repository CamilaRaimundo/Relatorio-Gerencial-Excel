"""Caso de uso: fechar o mes.

Junta as pecas na ordem em que uma pessoa faria: le a pasta, le o orcamento,
monta a DRE, confere que fecha e grava os resultados. Nenhuma regra de calculo
mora aqui; isto e so a coreografia.

A separacao tem um efeito pratico: da para testar toda a regra de DRE com
tres linhas em memoria, sem tocar em disco, e deixar o teste lento de ponta a
ponta so para o caminho completo.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from relatorio_gerencial.domain.dre import (
    conferir_fechamento,
    dre_para_dataframe,
    montar_dre,
    resumo_mensal,
)
from relatorio_gerencial.infrastructure.leitor import (
    RelatorioDeLeitura,
    consolidar_pasta,
    ler_orcamento,
)
from shared.arquivos import gravar_parquet
from shared.registro import obter

_log = obter("relatorio_excel.fechamento")


@dataclass(frozen=True)
class ResultadoDoFechamento:
    """Tudo que o fechamento produz, para o teste conferir de uma vez."""

    lancamentos: pd.DataFrame
    orcamento: pd.DataFrame
    dre_por_competencia: dict[str, pd.DataFrame]
    resumo: pd.DataFrame
    relatorio_de_leitura: RelatorioDeLeitura

    @property
    def competencias(self) -> list[str]:
        return sorted(self.dre_por_competencia)

    def dre_do_mes(self, competencia: str) -> pd.DataFrame:
        if competencia not in self.dre_por_competencia:
            disponiveis = ", ".join(self.competencias)
            raise KeyError(f"competência {competencia} não existe. Há: {disponiveis}")
        return self.dre_por_competencia[competencia]


def executar(
    pasta_realizado: Path,
    caminho_orcamento: Path,
    *,
    competencias: list[str] | None = None,
) -> ResultadoDoFechamento:
    """Roda o fechamento completo.

    ``competencias=None`` processa todos os meses encontrados. Passar uma
    lista serve para o teste rodar rapido com tres meses em vez de doze.
    """
    lancamentos, relatorio = consolidar_pasta(pasta_realizado)
    orcamento = ler_orcamento(caminho_orcamento)

    meses = competencias or sorted(lancamentos["competencia"].unique())
    por_competencia: dict[str, pd.DataFrame] = {}
    for competencia in meses:
        linhas = montar_dre(lancamentos, orcamento, competencia)
        # Falha aqui e falha de calculo, nao de dado. Melhor estourar no
        # fechamento do que publicar um relatorio que nao soma.
        conferir_fechamento(linhas)
        por_competencia[competencia] = dre_para_dataframe(linhas)

    resumo = resumo_mensal(
        lancamentos[lancamentos["competencia"].isin(meses)],
        orcamento[orcamento["competencia"].isin(meses)],
    )

    _log.info(
        "fechamento concluido",
        extra={"competencias": len(por_competencia), "lancamentos": len(lancamentos)},
    )
    return ResultadoDoFechamento(
        lancamentos=lancamentos,
        orcamento=orcamento,
        dre_por_competencia=por_competencia,
        resumo=resumo,
        relatorio_de_leitura=relatorio,
    )


def gravar_saidas(resultado: ResultadoDoFechamento, pasta: Path) -> list[Path]:
    """Grava o que o Power BI e o Excel vao consumir.

    Parquet e nao CSV: preserva tipo, ocupa menos e o Power Query le os dois.
    O unico CSV que sobra e o da DRE consolidada, porque e o arquivo que
    alguem pode querer abrir no proprio Excel para conferir.
    """
    pasta.mkdir(parents=True, exist_ok=True)
    gerados: list[Path] = []

    gerados.append(gravar_parquet(resultado.lancamentos, pasta / "lancamentos.parquet"))
    gerados.append(gravar_parquet(resultado.orcamento, pasta / "orcamento.parquet"))
    gerados.append(gravar_parquet(resultado.resumo, pasta / "resumo_mensal.parquet"))

    todas = pd.concat(
        [
            df.assign(competencia=competencia)
            for competencia, df in sorted(resultado.dre_por_competencia.items())
        ],
        ignore_index=True,
    )
    gerados.append(gravar_parquet(todas, pasta / "dre.parquet"))

    caminho_csv = pasta / "dre.csv"
    todas.to_csv(caminho_csv, sep=";", decimal=",", index=False, encoding="utf-8-sig")
    gerados.append(caminho_csv)

    return gerados


def valores_esperados(resultado: ResultadoDoFechamento) -> pd.DataFrame:
    """Tabela que a Camila usa para conferir o Excel.

    Esta e a ponte entre o que roda em teste e o que ela monta a mao: ela abre
    a planilha, olha estes numeros e compara. Se bater, a planilha esta certa;
    se nao bater, o erro esta na planilha, nao na duvida.
    """
    linhas = []
    for competencia in resultado.competencias:
        dre = resultado.dre_do_mes(competencia)
        for _, linha in dre.iterrows():
            linhas.append(
                {
                    "competencia": competencia,
                    "linha_da_dre": linha["descricao"],
                    "realizado": round(float(linha["realizado"]), 2),
                    "orcado": round(float(linha["orcado"]), 2),
                    "variacao": round(float(linha["variacao"]), 2),
                }
            )
    return pd.DataFrame(linhas)
