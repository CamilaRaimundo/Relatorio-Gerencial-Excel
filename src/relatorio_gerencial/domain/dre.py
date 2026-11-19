"""Calculo da DRE e comparacao com o orcado.

Esta e a implementacao de referencia: os numeros que o Excel precisa mostrar
sao os que saem daqui. O teste compara os dois, e e isso que permite afirmar
que a planilha esta certa sem abrir o Excel.

Nenhuma funcao deste modulo le arquivo ou toca em banco. Entra DataFrame, sai
DataFrame, e por isso da para testar cada regra com uma fixture de tres linhas
calculada a mao.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from relatorio_gerencial.domain.plano_de_contas import (
    LINHAS_DA_DRE,
    POR_CODIGO,
    Natureza,
)
from shared.indicadores import dividir

COLUNAS_OBRIGATORIAS = ("competencia", "codigo_conta", "valor")


@dataclass(frozen=True)
class LinhaDaDre:
    """Uma linha pronta para o relatorio."""

    ordem: int
    descricao: str
    tipo: str  # "grupo" ou "subtotal"
    realizado: float
    orcado: float

    @property
    def variacao(self) -> float:
        """Realizado menos orcado, em reais.

        Positivo e bom em receita e ruim em despesa. Quem interpreta o sinal e
        a leitura do relatorio, nao o calculo: inverter aqui esconderia o
        numero bruto de quem precisa conferir.
        """
        return self.realizado - self.orcado

    @property
    def variacao_relativa(self) -> float | None:
        """Variacao sobre o orcado. Orcado zero devolve vazio, nao infinito."""
        return dividir(self.variacao, self.orcado)

    @property
    def atingimento(self) -> float | None:
        """Realizado sobre orcado. 1.0 e exatamente no alvo."""
        return dividir(self.realizado, self.orcado)


def _conferir_colunas(df: pd.DataFrame, origem: str) -> None:
    faltando = [c for c in COLUNAS_OBRIGATORIAS if c not in df.columns]
    if faltando:
        raise ValueError(f"{origem}: faltam as colunas {faltando}. Veio: {list(df.columns)}")


def aplicar_sinal(df: pd.DataFrame) -> pd.DataFrame:
    """Converte o valor digitado em valor com sinal contabil.

    Os arquivos trazem despesa como numero positivo, que e como o pessoal de
    financas preenche. Quem decide o sinal e a natureza da conta.
    """
    _conferir_colunas(df, "aplicar_sinal")
    resultado = df.copy()
    desconhecidas = set(resultado["codigo_conta"]) - set(POR_CODIGO)
    if desconhecidas:
        raise KeyError(f"códigos fora do plano de contas: {sorted(desconhecidas)}")
    sinais = resultado["codigo_conta"].map(lambda c: POR_CODIGO[c].natureza.sinal)
    resultado["valor_com_sinal"] = resultado["valor"] * sinais
    return resultado


def consolidar_por_grupo(df: pd.DataFrame) -> pd.DataFrame:
    """Soma os lancamentos por competencia e grupo contabil.

    Mantem o valor em modulo tambem, porque a DRE mostra despesa como numero
    positivo na coluna e o sinal fica implicito na posicao da linha. Guardar os
    dois evita que alguem precise lembrar de inverter na hora de formatar.
    """
    com_sinal = aplicar_sinal(df)
    com_sinal["grupo"] = com_sinal["codigo_conta"].map(lambda c: POR_CODIGO[c].grupo)
    agrupado = (
        com_sinal.groupby(["competencia", "grupo"], as_index=False)
        .agg(valor_com_sinal=("valor_com_sinal", "sum"), valor_bruto=("valor", "sum"))
        .sort_values(["competencia", "grupo"])
        .reset_index(drop=True)
    )
    return agrupado


def _total_do_grupo(consolidado: pd.DataFrame, competencia: str, grupo: str) -> float:
    linha = consolidado[
        (consolidado["competencia"] == competencia) & (consolidado["grupo"] == grupo)
    ]
    if linha.empty:
        return 0.0
    return float(linha["valor_com_sinal"].sum())


def montar_dre(
    realizado: pd.DataFrame,
    orcado: pd.DataFrame,
    competencia: str,
) -> list[LinhaDaDre]:
    """Monta a cascata da DRE de uma competencia.

    A cascata e acumulativa: receita liquida ja inclui as deducoes, lucro
    bruto ja inclui o custo, e assim por diante. Calcular cada subtotal do
    zero, em vez de somar o anterior, seria mais lento e abriria espaco para
    dois subtotais discordarem entre si.
    """
    cons_real = consolidar_por_grupo(realizado)
    cons_orc = consolidar_por_grupo(orcado)

    linhas: list[LinhaDaDre] = []
    acumulado_real = 0.0
    acumulado_orc = 0.0

    for ordem, (tipo, descricao) in enumerate(LINHAS_DA_DRE, start=1):
        if tipo == "grupo":
            valor_real = _total_do_grupo(cons_real, competencia, descricao)
            valor_orc = _total_do_grupo(cons_orc, competencia, descricao)
            acumulado_real += valor_real
            acumulado_orc += valor_orc
            linhas.append(LinhaDaDre(ordem, descricao, "grupo", valor_real, valor_orc))
        else:
            linhas.append(LinhaDaDre(ordem, descricao, "subtotal", acumulado_real, acumulado_orc))
    return linhas


def dre_para_dataframe(linhas: list[LinhaDaDre]) -> pd.DataFrame:
    """Formato de tabela, para gravar e comparar com o Excel."""
    return pd.DataFrame(
        [
            {
                "ordem": linha.ordem,
                "descricao": linha.descricao,
                "tipo": linha.tipo,
                "realizado": linha.realizado,
                "orcado": linha.orcado,
                "variacao": linha.variacao,
                "variacao_relativa": linha.variacao_relativa,
                "atingimento": linha.atingimento,
            }
            for linha in linhas
        ]
    )


def conferir_fechamento(linhas: list[LinhaDaDre], tolerancia: float = 0.01) -> None:
    """Verifica que a cascata fecha.

    A regra: o resultado operacional tem que ser igual a soma de todos os
    grupos. Se nao bate, ou um grupo ficou de fora da lista de linhas, ou um
    subtotal foi calculado por outro caminho. Um centavo de tolerancia cobre
    arredondamento de ponto flutuante acumulado em milhares de lancamentos.
    """
    soma_dos_grupos = sum(linha.realizado for linha in linhas if linha.tipo == "grupo")
    resultado = next(
        (linha for linha in linhas if linha.descricao == "Resultado operacional"), None
    )
    if resultado is None:
        raise ValueError("a DRE nao tem linha de resultado operacional")
    diferenca = abs(soma_dos_grupos - resultado.realizado)
    if diferenca > tolerancia:
        raise ValueError(
            f"a DRE nao fecha: soma dos grupos {soma_dos_grupos:.2f} "
            f"contra resultado {resultado.realizado:.2f} "
            f"(diferença de {diferenca:.2f})"
        )


def resumo_mensal(realizado: pd.DataFrame, orcado: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por competencia, para o grafico de tendencia do painel."""
    competencias = sorted(set(realizado["competencia"]) | set(orcado["competencia"]))
    registros = []
    for competencia in competencias:
        linhas = montar_dre(realizado, orcado, competencia)
        por_nome = {linha.descricao: linha for linha in linhas}
        registros.append(
            {
                "competencia": competencia,
                "receita_bruta": por_nome["Receita bruta"].realizado,
                "receita_liquida": por_nome["Receita liquida"].realizado,
                "lucro_bruto": por_nome["Lucro bruto"].realizado,
                "resultado": por_nome["Resultado operacional"].realizado,
                "resultado_orcado": por_nome["Resultado operacional"].orcado,
                "margem": dividir(
                    por_nome["Resultado operacional"].realizado,
                    por_nome["Receita liquida"].realizado,
                ),
            }
        )
    return pd.DataFrame(registros)


def naturezas_em_uso() -> set[Natureza]:
    """Naturezas presentes no plano. Usada pelo teste de completude."""
    return {conta.natureza for conta in POR_CODIGO.values()}
