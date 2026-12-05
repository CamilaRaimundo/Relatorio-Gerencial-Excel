"""Testes da linha de comando.

A CLI é o que a Camila vai rodar de verdade, e é a parte que mais quebra sem
ninguém perceber: o código interno continua funcionando e o comando para de
aceitar um parâmetro, ou grava no lugar errado.

O CliRunner do Typer executa o comando no processo, então dá para conferir o
código de saída, o texto impresso e os arquivos gerados.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from relatorio_gerencial.cli import app

runner = CliRunner()

# No GitHub Actions o Typer força cor na ajuda, e o código de cor entra no
# meio do texto ("--help" vira "-" + cor + "-help"). Compara sem a cor.
_COR = re.compile(r"\[[0-9;]*m")


def _texto(saida: str) -> str:
    return _COR.sub("", saida)


@pytest.fixture
def pasta_de_trabalho(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Roda o comando dentro de uma pasta descartável.

    Os comandos gravam em caminho relativo, então sem isto o teste sujaria a
    pasta do projeto.
    """
    monkeypatch.chdir(tmp_path)
    return tmp_path


class TestComandoGerar:
    def test_termina_com_sucesso(self, pasta_de_trabalho):
        resultado = runner.invoke(app, ["gerar"])
        assert resultado.exit_code == 0, resultado.output

    def test_grava_os_doze_meses_e_o_orcamento(self, pasta_de_trabalho):
        runner.invoke(app, ["gerar"])
        realizado = list((pasta_de_trabalho / "data" / "raw" / "realizado").glob("*.csv"))
        assert len(realizado) == 12
        assert (pasta_de_trabalho / "data" / "raw" / "orcamento" / "orcamento-2025.csv").exists()

    def test_mostra_a_contagem_de_defeitos(self, pasta_de_trabalho):
        resultado = runner.invoke(app, ["gerar"])
        assert "linha_de_total" in resultado.output
        assert "separador" in resultado.output

    def test_avisa_que_os_dados_sao_simulados(self, pasta_de_trabalho):
        """Exigência de ética: o carimbo aparece onde a pessoa olha."""
        resultado = runner.invoke(app, ["gerar"])
        assert "simulados" in _texto(resultado.output).lower()

    def test_aceita_pasta_de_destino(self, pasta_de_trabalho):
        runner.invoke(app, ["gerar", "--pasta", "outra"])
        assert (pasta_de_trabalho / "outra" / "realizado").exists()

    def test_a_semente_muda_o_conteudo(self, pasta_de_trabalho):
        runner.invoke(app, ["gerar", "--pasta", "a", "--semente", "1"])
        runner.invoke(app, ["gerar", "--pasta", "b", "--semente", "2"])
        primeiro = (pasta_de_trabalho / "a" / "realizado" / "lancamentos-2025-01.csv").read_text(
            encoding="utf-8"
        )
        segundo = (pasta_de_trabalho / "b" / "realizado" / "lancamentos-2025-01.csv").read_text(
            encoding="utf-8"
        )
        assert primeiro != segundo

    def test_a_mesma_semente_gera_o_mesmo_arquivo(self, pasta_de_trabalho):
        runner.invoke(app, ["gerar", "--pasta", "a", "--semente", "7"])
        runner.invoke(app, ["gerar", "--pasta", "b", "--semente", "7"])
        primeiro = (pasta_de_trabalho / "a" / "realizado" / "lancamentos-2025-06.csv").read_bytes()
        segundo = (pasta_de_trabalho / "b" / "realizado" / "lancamentos-2025-06.csv").read_bytes()
        assert primeiro == segundo


class TestComandoFechar:
    @pytest.fixture
    def com_base(self, pasta_de_trabalho: Path) -> Path:
        runner.invoke(app, ["gerar"])
        return pasta_de_trabalho

    def test_termina_com_sucesso(self, com_base):
        resultado = runner.invoke(app, ["fechar"])
        assert resultado.exit_code == 0, resultado.output

    def test_grava_os_cinco_arquivos(self, com_base):
        runner.invoke(app, ["fechar"])
        saida = com_base / "data" / "processado"
        for nome in (
            "lancamentos.parquet",
            "orcamento.parquet",
            "resumo_mensal.parquet",
            "dre.parquet",
            "dre.csv",
        ):
            assert (saida / nome).exists(), nome

    def test_mostra_o_resumo_da_leitura(self, com_base):
        resultado = runner.invoke(app, ["fechar"])
        assert "12 arquivos" in resultado.output

    def test_fecha_as_doze_competencias(self, com_base):
        runner.invoke(app, ["fechar"])
        dre = pd.read_parquet(com_base / "data" / "processado" / "dre.parquet")
        assert dre["competencia"].nunique() == 12

    def test_falha_com_recado_claro_sem_base(self, pasta_de_trabalho):
        resultado = runner.invoke(app, ["fechar"])
        assert resultado.exit_code != 0


class TestComandoConferir:
    @pytest.fixture
    def com_base(self, pasta_de_trabalho: Path) -> Path:
        runner.invoke(app, ["gerar"])
        return pasta_de_trabalho

    def test_termina_com_sucesso(self, com_base):
        resultado = runner.invoke(app, ["conferir"])
        assert resultado.exit_code == 0, resultado.output

    def test_mostra_as_linhas_da_dre(self, com_base):
        resultado = runner.invoke(app, ["conferir"])
        for linha in ("Receita bruta", "Lucro bruto", "Resultado operacional"):
            assert linha in resultado.output

    def test_os_valores_saem_em_reais(self, com_base):
        resultado = runner.invoke(app, ["conferir"])
        assert "R$" in resultado.output

    def test_grava_a_tabela_de_conferencia(self, com_base):
        """O arquivo que a Camila usa para comparar com o Excel."""
        runner.invoke(app, ["conferir"])
        destino = com_base / "docs" / "valores_esperados.csv"
        assert destino.exists()
        tabela = pd.read_csv(destino, sep=";", decimal=",")
        assert len(tabela) == 12 * 10

    def test_aceita_outra_competencia(self, com_base):
        resultado = runner.invoke(app, ["conferir", "--competencia", "2025-07"])
        assert resultado.exit_code == 0
        assert "2025-07" in resultado.output

    def test_competencia_inexistente_falha(self, com_base):
        resultado = runner.invoke(app, ["conferir", "--competencia", "2099-01"])
        assert resultado.exit_code != 0


class TestAjudaEOpcoesGerais:
    def test_sem_argumento_mostra_a_ajuda(self):
        resultado = runner.invoke(app, [])
        assert "gerar" in resultado.output
        assert "fechar" in resultado.output
        assert "conferir" in resultado.output

    def test_a_ajuda_avisa_que_os_dados_sao_simulados(self):
        resultado = runner.invoke(app, ["--help"])
        assert "simulados" in _texto(resultado.output).lower()

    def test_a_opcao_verbosa_e_aceita(self, pasta_de_trabalho):
        resultado = runner.invoke(app, ["--verboso", "gerar"])
        assert resultado.exit_code == 0

    @pytest.mark.parametrize("comando", ["gerar", "fechar", "conferir"])
    def test_cada_comando_tem_ajuda(self, comando):
        resultado = runner.invoke(app, [comando, "--help"])
        assert resultado.exit_code == 0
        assert "--help" in _texto(resultado.output)
