"""Fixtures do Relatório Gerencial em Excel.

A base de doze meses demora alguns segundos para gerar. Gerar uma vez por
sessao e reaproveitar deixa a suite rapida sem abrir mao de testar contra o
arquivo de verdade, que e o que importa aqui: o projeto e sobre ler arquivo
sujo, entao testar contra DataFrame montado na mao provaria pouco.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from hypothesis import HealthCheck, settings

from relatorio_gerencial.application.fechamento import executar
from relatorio_gerencial.infrastructure.gerador import gerar_tudo
from shared.semente import Semente

settings.register_profile(
    "portfolio",
    deadline=None,
    max_examples=100,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
    print_blob=True,
)
settings.load_profile("portfolio")

SEMENTE_DOS_TESTES = Semente(20261016)


@pytest.fixture(scope="session")
def base_gerada(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, list]:
    """Base completa de doze meses, gerada uma vez para a sessao."""
    pasta = tmp_path_factory.mktemp("base")
    _, defeitos = gerar_tudo(pasta, SEMENTE_DOS_TESTES)
    return pasta, defeitos


@pytest.fixture(scope="session")
def pasta_realizado(base_gerada: tuple[Path, list]) -> Path:
    return base_gerada[0] / "realizado"


@pytest.fixture(scope="session")
def caminho_orcamento(base_gerada: tuple[Path, list]) -> Path:
    return base_gerada[0] / "orcamento" / "orcamento-2025.csv"


@pytest.fixture(scope="session")
def defeitos_injetados(base_gerada: tuple[Path, list]) -> list:
    """O que o gerador sujou, para o teste conferir que a limpeza pegou."""
    return base_gerada[1]


@pytest.fixture(scope="session")
def fechamento(pasta_realizado: Path, caminho_orcamento: Path):
    """Fechamento completo dos doze meses."""
    return executar(pasta_realizado, caminho_orcamento)


@pytest.fixture
def tres_lancamentos() -> pd.DataFrame:
    """Fixture minima com valores calculados a mao.

    Receita 1.000, dedução 200, custo 300, despesa 100.
    Receita líquida = 800. Lucro bruto = 500. Resultado = 400.

    Os números são redondos de propósito: dá para conferir a cascata de
    cabeça, e quando o teste falha a diferença é óbvia.
    """
    return pd.DataFrame(
        [
            {"competencia": "2025-01", "codigo_conta": "3.01.001", "valor": 1000.0},
            {"competencia": "2025-01", "codigo_conta": "3.02.001", "valor": 200.0},
            {"competencia": "2025-01", "codigo_conta": "4.01.001", "valor": 300.0},
            {"competencia": "2025-01", "codigo_conta": "5.01.001", "valor": 100.0},
        ]
    )


@pytest.fixture
def tres_orcados() -> pd.DataFrame:
    """Orçado da mesma fixture: receita 1.200, dedução 200, custo 400, despesa 100.

    Receita líquida = 1.000. Lucro bruto = 600. Resultado = 500.
    """
    return pd.DataFrame(
        [
            {"competencia": "2025-01", "codigo_conta": "3.01.001", "valor": 1200.0},
            {"competencia": "2025-01", "codigo_conta": "3.02.001", "valor": 200.0},
            {"competencia": "2025-01", "codigo_conta": "4.01.001", "valor": 400.0},
            {"competencia": "2025-01", "codigo_conta": "5.01.001", "valor": 100.0},
        ]
    )
