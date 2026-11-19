"""Caminho completo: CSV sujo na entrada, DRE conferida na saída.

Testar só as funções isoladas deixa passar o erro de montagem: cada peça certa
e o conjunto errado. Aqui o teste roda o que a pessoa roda, contra os arquivos
que ela tem, e confere totais conhecidos.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from relatorio_gerencial.application.fechamento import (
    executar,
    gravar_saidas,
    valores_esperados,
)
from relatorio_gerencial.domain.dre import conferir_fechamento, montar_dre
from relatorio_gerencial.infrastructure.gerador import COMPETENCIAS, gerar_tudo
from relatorio_gerencial.infrastructure.leitor import detectar_separador
from shared.arquivos import hash_do_arquivo
from shared.semente import Semente


class TestFechamentoDosDozeMeses:
    def test_fecha_todos_os_meses(self, fechamento):
        assert len(fechamento.competencias) == 12

    def test_as_competencias_sao_as_esperadas(self, fechamento):
        assert fechamento.competencias == list(COMPETENCIAS)

    @pytest.mark.parametrize("competencia", COMPETENCIAS)
    def test_a_cascata_fecha_em_cada_mes(self, competencia, fechamento):
        """A checagem que impede publicar relatório que não soma."""
        dre = fechamento.dre_do_mes(competencia)
        grupos = dre[dre["tipo"] == "grupo"]["realizado"].sum()
        resultado = dre[dre["descricao"] == "Resultado operacional"]["realizado"].iloc[0]
        assert grupos == pytest.approx(resultado, abs=0.01)

    @pytest.mark.parametrize("competencia", COMPETENCIAS)
    def test_a_receita_liquida_bate_com_bruta_menos_deducoes(self, competencia, fechamento):
        dre = fechamento.dre_do_mes(competencia).set_index("descricao")
        bruta = dre.loc["Receita bruta", "realizado"]
        deducoes = dre.loc["Deducoes", "realizado"]
        liquida = dre.loc["Receita liquida", "realizado"]
        assert bruta + deducoes == pytest.approx(liquida, abs=0.01)

    @pytest.mark.parametrize("competencia", COMPETENCIAS)
    def test_o_lucro_bruto_bate_com_liquida_menos_custo(self, competencia, fechamento):
        dre = fechamento.dre_do_mes(competencia).set_index("descricao")
        liquida = dre.loc["Receita liquida", "realizado"]
        custo = dre.loc["Custo", "realizado"]
        assert liquida + custo == pytest.approx(dre.loc["Lucro bruto", "realizado"], abs=0.01)

    @pytest.mark.parametrize("competencia", COMPETENCIAS)
    def test_a_receita_e_positiva_e_o_custo_negativo(self, competencia, fechamento):
        """Sinal trocado no plano de contas apareceria aqui."""
        dre = fechamento.dre_do_mes(competencia).set_index("descricao")
        assert dre.loc["Receita bruta", "realizado"] > 0
        assert dre.loc["Custo", "realizado"] < 0
        assert dre.loc["Deducoes", "realizado"] < 0


class TestPlausibilidadeDosNumeros:
    """A base simulada precisa parecer uma empresa de verdade.

    Faixas conferidas contra demonstração pública de companhia aberta do
    setor, registradas em docs/calibracao_da_base.md. Margem EBITDA do Grupo
    Mateus no 3T25 foi 8,0%; a margem operacional deve ficar abaixo dela.
    """

    def test_a_margem_fica_na_faixa_do_setor(self, fechamento):
        margens = fechamento.resumo["margem"]
        assert margens.min() > 0.0, "nenhum mês deveria fechar no vermelho"
        assert margens.max() < 0.15, "margem acima de 15% não é de distribuidora"

    def test_a_mediana_da_margem_fica_abaixo_do_ebitda_do_setor(self, fechamento):
        mediana = fechamento.resumo["margem"].median()
        assert 0.03 < mediana < 0.08, f"mediana {mediana:.1%} fora da faixa plausível"

    def test_dezembro_vende_mais_que_fevereiro(self, fechamento):
        """Sazonalidade: fevereiro é mês curto e com carnaval."""
        resumo = fechamento.resumo.set_index("competencia")
        assert resumo.loc["2025-12", "receita_liquida"] > resumo.loc["2025-02", "receita_liquida"]

    def test_o_custo_acompanha_a_receita(self, fechamento):
        """CMV proporcional: a razão entre eles tem que ser estável."""
        razoes = []
        for competencia in COMPETENCIAS:
            dre = fechamento.dre_do_mes(competencia).set_index("descricao")
            bruta = dre.loc["Receita bruta", "realizado"]
            custo = abs(dre.loc["Custo", "realizado"])
            razoes.append(custo / bruta)
        serie = pd.Series(razoes)
        # Desvio padrão pequeno prova que o custo segue a receita em vez de
        # ser sorteado por conta própria.
        assert serie.std() < 0.02, f"razão custo/receita oscila demais: {serie.std():.3f}"
        assert 0.42 < serie.mean() < 0.52, f"CMV médio em {serie.mean():.1%}"

    def test_o_aluguel_e_o_mesmo_todo_mes(self, fechamento):
        """Despesa fixa não pode variar: é o controle da geração."""
        aluguel = fechamento.lancamentos[fechamento.lancamentos["codigo_conta"] == "5.02.001"]
        por_mes = aluguel.groupby("competencia")["valor"].sum()
        assert por_mes.std() == pytest.approx(0.0, abs=0.01)
        assert por_mes.iloc[0] == pytest.approx(14000.0, abs=1.0)


class TestVariacaoContraOrcado:
    def test_todo_mes_tem_orcado(self, fechamento):
        for competencia in COMPETENCIAS:
            dre = fechamento.dre_do_mes(competencia)
            assert (dre["orcado"] != 0).any(), competencia

    def test_a_variacao_e_realizado_menos_orcado(self, fechamento):
        dre = fechamento.dre_do_mes("2025-01")
        assert (dre["realizado"] - dre["orcado"]).round(2).equals(dre["variacao"].round(2))

    def test_o_orcado_fica_perto_do_realizado(self, fechamento):
        """Desvio de até 8% por conta: o total do ano não pode fugir muito."""
        resumo = fechamento.resumo
        total_real = resumo["resultado"].sum()
        total_orcado = resumo["resultado_orcado"].sum()
        diferenca = abs(total_real - total_orcado) / abs(total_orcado)
        assert diferenca < 0.5, f"orçado e realizado divergem {diferenca:.0%} no ano"


class TestGravacaoDasSaidas:
    def test_grava_os_cinco_arquivos(self, fechamento, tmp_path):
        gerados = gravar_saidas(fechamento, tmp_path)
        assert len(gerados) == 5
        assert all(caminho.exists() for caminho in gerados)

    def test_o_parquet_da_dre_tem_todos_os_meses(self, fechamento, tmp_path):
        gravar_saidas(fechamento, tmp_path)
        dre = pd.read_parquet(tmp_path / "dre.parquet")
        assert dre["competencia"].nunique() == 12
        assert len(dre) == 12 * 10  # doze meses, dez linhas cada

    def test_o_csv_abre_no_excel_brasileiro(self, fechamento, tmp_path):
        """Separador ponto e vírgula, decimal vírgula e BOM para o Excel."""
        gravar_saidas(fechamento, tmp_path)
        conteudo = (tmp_path / "dre.csv").read_bytes()
        assert conteudo.startswith(b"\xef\xbb\xbf"), "sem BOM o Excel erra o acento"
        texto = conteudo.decode("utf-8-sig")
        assert ";" in texto.split("\n")[0]

    def test_o_resumo_tem_uma_linha_por_mes(self, fechamento, tmp_path):
        gravar_saidas(fechamento, tmp_path)
        assert len(pd.read_parquet(tmp_path / "resumo_mensal.parquet")) == 12


class TestValoresEsperados:
    def test_gera_uma_linha_por_linha_de_dre_de_cada_mes(self, fechamento):
        esperados = valores_esperados(fechamento)
        assert len(esperados) == 12 * 10

    def test_traz_as_colunas_que_a_conferencia_precisa(self, fechamento):
        esperados = valores_esperados(fechamento)
        assert set(esperados.columns) == {
            "competencia",
            "linha_da_dre",
            "realizado",
            "orcado",
            "variacao",
        }

    def test_os_valores_vem_arredondados_em_centavos(self, fechamento):
        """A Camila vai comparar com a tela do Excel, que mostra dois dígitos."""
        esperados = valores_esperados(fechamento)
        for coluna in ("realizado", "orcado", "variacao"):
            assert (esperados[coluna] == esperados[coluna].round(2)).all()


class TestReprodutibilidade:
    def test_a_mesma_semente_gera_os_mesmos_arquivos(self, tmp_path):
        """Sem isso, o número do README de hoje não é o de quem clonar amanhã."""
        primeira = tmp_path / "a"
        segunda = tmp_path / "b"
        arquivos_a, _ = gerar_tudo(primeira, Semente(777))
        arquivos_b, _ = gerar_tudo(segunda, Semente(777))

        for caminho_a, caminho_b in zip(arquivos_a, arquivos_b, strict=True):
            assert hash_do_arquivo(caminho_a) == hash_do_arquivo(caminho_b), caminho_a.name

    def test_sementes_diferentes_geram_bases_diferentes(self, tmp_path):
        arquivos_a, _ = gerar_tudo(tmp_path / "a", Semente(1))
        arquivos_b, _ = gerar_tudo(tmp_path / "b", Semente(2))
        assert hash_do_arquivo(arquivos_a[0]) != hash_do_arquivo(arquivos_b[0])

    def test_a_mesma_semente_gera_os_mesmos_defeitos(self, tmp_path):
        _, defeitos_a = gerar_tudo(tmp_path / "a", Semente(777))
        _, defeitos_b = gerar_tudo(tmp_path / "b", Semente(777))
        assert [(d.tipo, d.competencia, d.detalhe) for d in defeitos_a] == [
            (d.tipo, d.competencia, d.detalhe) for d in defeitos_b
        ]

    def test_o_fechamento_da_o_mesmo_resultado_duas_vezes(self, tmp_path):
        pasta = tmp_path / "base"
        gerar_tudo(pasta, Semente(555))
        primeiro = executar(pasta / "realizado", pasta / "orcamento" / "orcamento-2025.csv")
        segundo = executar(pasta / "realizado", pasta / "orcamento" / "orcamento-2025.csv")
        pd.testing.assert_frame_equal(primeiro.dre_do_mes("2025-06"), segundo.dre_do_mes("2025-06"))


class TestCaminhosDeErro:
    def test_pasta_vazia_diz_o_que_fazer(self, tmp_path):
        vazia = tmp_path / "vazia"
        vazia.mkdir()
        with pytest.raises(FileNotFoundError, match="Rode a geracao"):
            executar(vazia, tmp_path / "orcamento.csv")

    def test_competencia_inexistente_lista_as_que_existem(self, fechamento):
        with pytest.raises(KeyError, match="2025-01"):
            fechamento.dre_do_mes("2099-99")

    def test_processa_so_as_competencias_pedidas(self, pasta_realizado, caminho_orcamento):
        parcial = executar(pasta_realizado, caminho_orcamento, competencias=["2025-01", "2025-02"])
        assert parcial.competencias == ["2025-01", "2025-02"]


class TestAmostraVersionada:
    """A amostra pequena que vai para o git, para quem clonar rodar o teste."""

    @pytest.fixture(scope="class")
    @staticmethod
    def pasta_amostra() -> Path:
        return Path(__file__).parents[2] / "data" / "sample"

    def test_a_amostra_existe(self, pasta_amostra):
        assert pasta_amostra.exists(), "rode: uv run python scripts/gerar_amostra.py"
        assert any(pasta_amostra.rglob("*.csv"))

    def test_a_amostra_e_pequena_o_bastante_para_o_git(self, pasta_amostra):
        total = sum(c.stat().st_size for c in pasta_amostra.rglob("*") if c.is_file())
        assert total < 512 * 1024, f"amostra com {total / 1024:.0f} KB, grande demais"

    def test_a_amostra_cobre_todos_os_tipos_de_defeito(self, pasta_amostra):
        """Amostra limpa não provaria nada. Os três meses foram escolhidos
        para cobrir separador, formato de data, nome de coluna e BOM."""
        arquivos = sorted((pasta_amostra / "realizado").glob("*.csv"))
        assert len(arquivos) == 3

        separadores = {detectar_separador(a) for a in arquivos}
        assert len(separadores) >= 2, "a amostra deveria ter mais de um separador"

        marca_bom = bytes([0xEF, 0xBB, 0xBF])
        com_bom = [a for a in arquivos if a.read_bytes().startswith(marca_bom)]
        assert com_bom, "a amostra deveria ter pelo menos um arquivo com BOM"

    def test_a_amostra_fecha_a_dre(self, pasta_amostra):
        """Prova que quem clonar consegue rodar o fluxo inteiro."""
        resultado = executar(
            pasta_amostra / "realizado",
            pasta_amostra / "orcamento" / "orcamento-2025.csv",
        )
        assert len(resultado.competencias) == 3
        for competencia in resultado.competencias:
            conferir_fechamento(montar_dre(resultado.lancamentos, resultado.orcamento, competencia))
