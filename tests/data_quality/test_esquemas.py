"""Validação de esquema das tabelas produzidas.

Dois tipos de teste aqui. O primeiro confere que a base real passa no esquema.
O segundo, mais importante, confere que o esquema **reprova** dado ruim: um
esquema que aceita tudo dá uma falsa sensação de garantia, e é pior que não
ter esquema nenhum, porque ninguém mais olha.
"""

from __future__ import annotations

import pandas as pd
import pytest

from relatorio_gerencial.domain.esquemas import DRE, LANCAMENTO, ORCAMENTO, ResumoMensal
from shared.qualidade import validar_separando


class TestBaseRealPassa:
    def test_os_lancamentos_passam(self, fechamento):
        resultado = validar_separando(fechamento.lancamentos, LANCAMENTO, nome="lancamentos")
        assert len(resultado.rejeitados) == 0, resultado.rejeitados.head().to_dict()

    def test_o_orcamento_passa(self, fechamento):
        resultado = validar_separando(fechamento.orcamento, ORCAMENTO, nome="orcamento")
        assert len(resultado.rejeitados) == 0

    @pytest.mark.parametrize("competencia", [f"2025-{m:02d}" for m in range(1, 13)])
    def test_a_dre_de_cada_mes_passa(self, competencia, fechamento):
        resultado = validar_separando(fechamento.dre_do_mes(competencia), DRE)
        assert len(resultado.rejeitados) == 0

    def test_o_resumo_passa_no_modelo_tipado(self, fechamento):
        ResumoMensal.validate(fechamento.resumo, lazy=True)


class TestEsquemaReprovaDadoRuim:
    """Se o esquema aceita tudo, ele não serve para nada."""

    @pytest.fixture
    def lancamento_valido(self) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "data": pd.to_datetime(["2025-01-15"]),
                "competencia": ["2025-01"],
                "codigo_conta": ["3.01.001"],
                "descricao_conta": ["Venda de produtos"],
                "centro_custo": ["Matriz"],
                "valor": [1000.0],
                "documento": ["DOC-1"],
                "arquivo_origem": ["a.csv"],
            }
        )

    def test_o_valido_passa(self, lancamento_valido):
        assert len(validar_separando(lancamento_valido, LANCAMENTO).rejeitados) == 0

    def test_reprova_conta_fora_do_plano(self, lancamento_valido):
        ruim = lancamento_valido.copy()
        ruim["codigo_conta"] = ["9.99.999"]
        assert len(validar_separando(ruim, LANCAMENTO).rejeitados) == 1

    def test_reprova_valor_negativo(self, lancamento_valido):
        """Negativo aqui é sinal que veio do arquivo e não foi tratado."""
        ruim = lancamento_valido.copy()
        ruim["valor"] = [-500.0]
        assert len(validar_separando(ruim, LANCAMENTO).rejeitados) == 1

    @pytest.mark.parametrize("competencia_ruim", ["2025-1", "25-01", "janeiro", "2025/01", ""])
    def test_reprova_competencia_fora_do_formato(self, lancamento_valido, competencia_ruim):
        """O formato AAAA-MM é o que faz a competência ordenar certo."""
        ruim = lancamento_valido.copy()
        ruim["competencia"] = [competencia_ruim]
        assert len(validar_separando(ruim, LANCAMENTO).rejeitados) == 1

    def test_reprova_data_nula(self, lancamento_valido):
        ruim = lancamento_valido.copy()
        ruim["data"] = [pd.NaT]
        assert len(validar_separando(ruim, LANCAMENTO).rejeitados) == 1

    def test_o_motivo_diz_qual_coluna_falhou(self, lancamento_valido):
        ruim = lancamento_valido.copy()
        ruim["valor"] = [-1.0]
        rejeitados = validar_separando(ruim, LANCAMENTO).rejeitados
        assert "valor" in rejeitados["motivo_rejeicao"].iloc[0]

    def test_separa_boa_de_ruim_na_mesma_tabela(self, lancamento_valido):
        mista = pd.concat([lancamento_valido, lancamento_valido], ignore_index=True)
        mista.loc[1, "valor"] = -1.0
        resultado = validar_separando(mista, LANCAMENTO)
        assert len(resultado.aprovados) == 1
        assert len(resultado.rejeitados) == 1


class TestEsquemaDaDre:
    @pytest.fixture
    def linha_valida(self) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "ordem": [1],
                "descricao": ["Receita bruta"],
                "tipo": ["grupo"],
                "realizado": [1000.0],
                "orcado": [1100.0],
                "variacao": [-100.0],
                "variacao_relativa": [-0.0909],
                "atingimento": [0.909],
            }
        )

    def test_a_valida_passa(self, linha_valida):
        assert len(validar_separando(linha_valida, DRE).rejeitados) == 0

    def test_reprova_tipo_desconhecido(self, linha_valida):
        ruim = linha_valida.copy()
        ruim["tipo"] = ["cabecalho"]
        assert len(validar_separando(ruim, DRE).rejeitados) == 1

    def test_reprova_ordem_fora_da_faixa(self, linha_valida):
        ruim = linha_valida.copy()
        ruim["ordem"] = [99]
        assert len(validar_separando(ruim, DRE).rejeitados) == 1

    def test_aceita_atingimento_nulo(self, linha_valida):
        """Orçado zero devolve vazio de propósito: é diferente de zero."""
        com_nulo = linha_valida.copy()
        com_nulo["atingimento"] = [None]
        com_nulo["variacao_relativa"] = [None]
        assert len(validar_separando(com_nulo, DRE).rejeitados) == 0


class TestIntegridadeEntreTabelas:
    def test_toda_conta_do_lancamento_existe_no_orcamento(self, fechamento):
        do_lancamento = set(fechamento.lancamentos["codigo_conta"])
        do_orcamento = set(fechamento.orcamento["codigo_conta"])
        assert do_lancamento <= do_orcamento

    def test_toda_competencia_do_lancamento_tem_orcamento(self, fechamento):
        do_lancamento = set(fechamento.lancamentos["competencia"])
        do_orcamento = set(fechamento.orcamento["competencia"])
        assert do_lancamento <= do_orcamento

    def test_nao_ha_documento_repetido(self, fechamento):
        """Documento duplicado significaria lançamento contado duas vezes."""
        documentos = fechamento.lancamentos["documento"]
        duplicados = documentos[documentos.duplicated()]
        assert len(duplicados) == 0, duplicados.head().tolist()

    def test_a_data_cai_dentro_da_competencia(self, fechamento):
        """Data de fevereiro em competência de janeiro seria erro de conversão."""
        df = fechamento.lancamentos
        derivada = df["data"].dt.strftime("%Y-%m")
        assert (derivada == df["competencia"]).all()

    def test_toda_data_cai_em_2025(self, fechamento):
        assert (fechamento.lancamentos["data"].dt.year == 2025).all()

    def test_o_orcamento_cobre_as_catorze_contas_nos_doze_meses(self, fechamento):
        assert len(fechamento.orcamento) == 14 * 12
