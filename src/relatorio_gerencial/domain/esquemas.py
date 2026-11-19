"""Esquemas de validacao das tabelas.

O que entra aqui e regra que, se quebrar, significa dado que nao deveria
existir. Nao e checagem de tipo por burocracia: cada regra abaixo existe
porque o erro correspondente aconteceria de verdade e passaria despercebido.

O pandera roda com ``lazy=True`` atraves de ``validar_separando``, entao ele
junta todas as falhas antes de levantar. Isso importa numa base com varios
tipos de problema: sem isso seriam varias rodadas para entender tudo.
"""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa
from pandera.typing import Series

from relatorio_gerencial.domain.plano_de_contas import POR_CODIGO

CODIGOS_VALIDOS = sorted(POR_CODIGO)

LANCAMENTO = pa.DataFrameSchema(
    {
        "data": pa.Column("datetime64[ns]", nullable=False),
        "competencia": pa.Column(
            str,
            # O formato AAAA-MM nao e detalhe: e ele que faz a competencia
            # ordenar certo como texto, sem precisar de coluna auxiliar.
            pa.Check.str_matches(r"^\d{4}-\d{2}$"),
            nullable=False,
        ),
        "codigo_conta": pa.Column(
            str,
            pa.Check.isin(CODIGOS_VALIDOS),
            nullable=False,
        ),
        "descricao_conta": pa.Column(str, nullable=False),
        "centro_custo": pa.Column(str, nullable=True),
        "valor": pa.Column(
            float,
            # Valor negativo existe na contabilidade, como estorno, mas nesta
            # base sintetica nao foi gerado nenhum. Se aparecer, e defeito de
            # conversao: provavelmente um sinal de menos que veio do arquivo.
            pa.Check.ge(0),
            nullable=False,
        ),
        "documento": pa.Column(str, nullable=True),
        "arquivo_origem": pa.Column(str, nullable=False),
    },
    strict=False,
    coerce=False,
    name="lancamento",
)

ORCAMENTO = pa.DataFrameSchema(
    {
        "competencia": pa.Column(str, pa.Check.str_matches(r"^\d{4}-\d{2}$")),
        "codigo_conta": pa.Column(str, pa.Check.isin(CODIGOS_VALIDOS)),
        "valor": pa.Column(float, pa.Check.ge(0), nullable=False),
    },
    strict=False,
    name="orcamento",
)

DRE = pa.DataFrameSchema(
    {
        "ordem": pa.Column(int, pa.Check.in_range(1, 10)),
        "descricao": pa.Column(str),
        "tipo": pa.Column(str, pa.Check.isin(["grupo", "subtotal"])),
        "realizado": pa.Column(float, nullable=False),
        "orcado": pa.Column(float, nullable=False),
        "variacao": pa.Column(float, nullable=False),
        # Estas duas sao nulas de proposito quando o orcado e zero. Marcar
        # nullable aqui e o que impede alguem "consertar" preenchendo zero,
        # que esconderia a diferenca entre "nao da para calcular" e "deu zero".
        "variacao_relativa": pa.Column(float, nullable=True),
        "atingimento": pa.Column(float, nullable=True),
    },
    strict=False,
    name="dre",
)


class ResumoMensal(pa.DataFrameModel):
    """Resumo por competencia, declarado como modelo tipado.

    Escrito como classe e nao como DataFrameSchema de proposito: o mypy
    consegue verificar o acesso as colunas, e e um formato que aparece em
    codigo de producao de equipes de dados.
    """

    competencia: Series[str] = pa.Field(str_matches=r"^\d{4}-\d{2}$")
    receita_bruta: Series[float] = pa.Field(gt=0)
    receita_liquida: Series[float] = pa.Field(gt=0)
    lucro_bruto: Series[float]
    resultado: Series[float]
    resultado_orcado: Series[float]
    margem: Series[float] = pa.Field(nullable=True)

    class Config:
        strict = False
        coerce = True

    @pa.check("receita_liquida", name="receita_liquida_positiva")
    @classmethod
    def receita_liquida_e_positiva(cls, serie: Series[float]) -> pd.Series:
        """Receita liquida negativa significaria deducao maior que a venda.

        E o tipo de erro que aparece quando a natureza de uma conta esta
        cadastrada errada no plano: a deducao entra somando e o sinal inverte.

        O retorno e anotado como pd.Series e nao como Series[bool] do pandera
        porque a comparacao devolve a Series do pandas, e o pandera aceita as
        duas em tempo de execucao.
        """
        return serie > 0
