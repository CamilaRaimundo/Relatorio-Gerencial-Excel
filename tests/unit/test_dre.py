"""Testes do cálculo da DRE.

A fixture de quatro lançamentos tem números redondos de propósito: receita
1.000, dedução 200, custo 300, despesa 100. Dá para conferir a cascata de
cabeça, e quando o teste falha a diferença é óbvia em vez de ser um décimo
perdido em seis casas decimais.

Cascata esperada:
    Receita bruta           1.000
    Deduções                 -200
    Receita líquida           800
    Custo                    -300
    Lucro bruto               500
    Despesas com pessoal     -100
    Resultado operacional     400
"""

from __future__ import annotations

import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from relatorio_gerencial.domain.dre import (
    LinhaDaDre,
    aplicar_sinal,
    conferir_fechamento,
    consolidar_por_grupo,
    dre_para_dataframe,
    montar_dre,
    resumo_mensal,
)


class TestAplicarSinal:
    def test_receita_fica_positiva(self, tres_lancamentos):
        resultado = aplicar_sinal(tres_lancamentos)
        receita = resultado[resultado["codigo_conta"] == "3.01.001"]
        assert receita["valor_com_sinal"].iloc[0] == 1000.0

    def test_deducao_fica_negativa(self, tres_lancamentos):
        resultado = aplicar_sinal(tres_lancamentos)
        deducao = resultado[resultado["codigo_conta"] == "3.02.001"]
        assert deducao["valor_com_sinal"].iloc[0] == -200.0

    def test_custo_fica_negativo(self, tres_lancamentos):
        resultado = aplicar_sinal(tres_lancamentos)
        custo = resultado[resultado["codigo_conta"] == "4.01.001"]
        assert custo["valor_com_sinal"].iloc[0] == -300.0

    def test_despesa_fica_negativa(self, tres_lancamentos):
        resultado = aplicar_sinal(tres_lancamentos)
        despesa = resultado[resultado["codigo_conta"] == "5.01.001"]
        assert despesa["valor_com_sinal"].iloc[0] == -100.0

    def test_nao_altera_a_coluna_original(self, tres_lancamentos):
        resultado = aplicar_sinal(tres_lancamentos)
        assert resultado["valor"].tolist() == [1000.0, 200.0, 300.0, 100.0]

    def test_nao_modifica_a_entrada(self, tres_lancamentos):
        copia = tres_lancamentos.copy()
        aplicar_sinal(tres_lancamentos)
        pd.testing.assert_frame_equal(tres_lancamentos, copia)

    def test_conta_fora_do_plano_levanta_erro(self):
        invalido = pd.DataFrame(
            [{"competencia": "2025-01", "codigo_conta": "9.99.999", "valor": 1.0}]
        )
        with pytest.raises(KeyError, match="fora do plano"):
            aplicar_sinal(invalido)

    def test_coluna_faltando_levanta_erro_dizendo_qual(self):
        sem_valor = pd.DataFrame([{"competencia": "2025-01", "codigo_conta": "3.01.001"}])
        with pytest.raises(ValueError, match="valor"):
            aplicar_sinal(sem_valor)


class TestConsolidarPorGrupo:
    def test_uma_linha_por_grupo(self, tres_lancamentos):
        resultado = consolidar_por_grupo(tres_lancamentos)
        assert len(resultado) == 4  # receita, deduções, custo, pessoal

    def test_soma_lancamentos_do_mesmo_grupo(self):
        duas_vendas = pd.DataFrame(
            [
                {"competencia": "2025-01", "codigo_conta": "3.01.001", "valor": 600.0},
                {"competencia": "2025-01", "codigo_conta": "3.01.002", "valor": 400.0},
            ]
        )
        resultado = consolidar_por_grupo(duas_vendas)
        assert len(resultado) == 1
        assert resultado["valor_com_sinal"].iloc[0] == 1000.0

    def test_separa_competencias(self):
        dois_meses = pd.DataFrame(
            [
                {"competencia": "2025-01", "codigo_conta": "3.01.001", "valor": 100.0},
                {"competencia": "2025-02", "codigo_conta": "3.01.001", "valor": 200.0},
            ]
        )
        assert len(consolidar_por_grupo(dois_meses)) == 2

    def test_guarda_o_valor_bruto_tambem(self, tres_lancamentos):
        resultado = consolidar_por_grupo(tres_lancamentos)
        custo = resultado[resultado["grupo"] == "Custo"]
        assert custo["valor_bruto"].iloc[0] == 300.0
        assert custo["valor_com_sinal"].iloc[0] == -300.0


class TestMontarDre:
    @pytest.fixture
    def dre(self, tres_lancamentos, tres_orcados):
        return montar_dre(tres_lancamentos, tres_orcados, "2025-01")

    def test_tem_dez_linhas(self, dre):
        assert len(dre) == 10

    @pytest.mark.parametrize(
        ("descricao", "esperado"),
        [
            ("Receita bruta", 1000.0),
            ("Deducoes", -200.0),
            ("Receita liquida", 800.0),
            ("Custo", -300.0),
            ("Lucro bruto", 500.0),
            ("Despesas com pessoal", -100.0),
            ("Resultado operacional", 400.0),
        ],
    )
    def test_cada_linha_do_realizado(self, dre, descricao, esperado):
        """A cascata inteira, conferida valor por valor."""
        linha = next(linha for linha in dre if linha.descricao == descricao)
        assert linha.realizado == pytest.approx(esperado)

    @pytest.mark.parametrize(
        ("descricao", "esperado"),
        [
            ("Receita bruta", 1200.0),
            ("Receita liquida", 1000.0),
            ("Lucro bruto", 600.0),
            ("Resultado operacional", 500.0),
        ],
    )
    def test_cada_linha_do_orcado(self, dre, descricao, esperado):
        linha = next(linha for linha in dre if linha.descricao == descricao)
        assert linha.orcado == pytest.approx(esperado)

    def test_grupo_sem_lancamento_fica_zerado(self, dre):
        marketing = next(linha for linha in dre if linha.descricao == "Despesas comerciais")
        assert marketing.realizado == 0.0

    def test_competencia_inexistente_zera_tudo(self, tres_lancamentos, tres_orcados):
        dre = montar_dre(tres_lancamentos, tres_orcados, "2099-12")
        assert all(linha.realizado == 0.0 for linha in dre)

    def test_a_ordem_das_linhas_e_estavel(self, dre):
        assert [linha.ordem for linha in dre] == list(range(1, 11))


class TestLinhaDaDre:
    def test_variacao_e_realizado_menos_orcado(self):
        linha = LinhaDaDre(1, "x", "grupo", realizado=400.0, orcado=500.0)
        assert linha.variacao == -100.0

    def test_variacao_relativa(self):
        linha = LinhaDaDre(1, "x", "grupo", realizado=400.0, orcado=500.0)
        assert linha.variacao_relativa == pytest.approx(-0.2)

    def test_atingimento(self):
        linha = LinhaDaDre(1, "x", "grupo", realizado=400.0, orcado=500.0)
        assert linha.atingimento == pytest.approx(0.8)

    def test_orcado_zero_nao_quebra(self):
        """Grupo sem orçamento é caso real, não erro. Vazio e não infinito."""
        linha = LinhaDaDre(1, "x", "grupo", realizado=400.0, orcado=0.0)
        assert linha.variacao == 400.0
        assert linha.variacao_relativa is None
        assert linha.atingimento is None

    def test_exatamente_no_alvo_da_um(self):
        linha = LinhaDaDre(1, "x", "grupo", realizado=500.0, orcado=500.0)
        assert linha.atingimento == pytest.approx(1.0)
        assert linha.variacao == 0.0

    @given(
        st.floats(-1e6, 1e6, allow_nan=False),
        st.floats(-1e6, 1e6, allow_nan=False),
    )
    def test_variacao_sempre_fecha(self, realizado: float, orcado: float):
        linha = LinhaDaDre(1, "x", "grupo", realizado, orcado)
        assert linha.realizado - linha.orcado == pytest.approx(linha.variacao)


class TestConferirFechamento:
    def test_passa_quando_a_cascata_fecha(self, tres_lancamentos, tres_orcados):
        conferir_fechamento(montar_dre(tres_lancamentos, tres_orcados, "2025-01"))

    def test_acusa_quando_um_grupo_some(self):
        """O defeito que este teste pega: relatório continua bonito e não soma."""
        incompleta = [
            LinhaDaDre(1, "Receita bruta", "grupo", 1000.0, 1000.0),
            LinhaDaDre(2, "Custo", "grupo", -300.0, -300.0),
            LinhaDaDre(3, "Resultado operacional", "subtotal", 999.0, 999.0),
        ]
        with pytest.raises(ValueError, match="nao fecha"):
            conferir_fechamento(incompleta)

    def test_a_mensagem_mostra_os_dois_numeros(self):
        incompleta = [
            LinhaDaDre(1, "Receita bruta", "grupo", 1000.0, 0.0),
            LinhaDaDre(2, "Resultado operacional", "subtotal", 900.0, 0.0),
        ]
        with pytest.raises(ValueError, match=r"1000\.00.*900\.00"):
            conferir_fechamento(incompleta)

    def test_aceita_diferenca_de_um_centavo(self):
        """Ponto flutuante acumula resto em milhares de lançamentos."""
        quase = [
            LinhaDaDre(1, "Receita bruta", "grupo", 1000.0, 0.0),
            LinhaDaDre(2, "Resultado operacional", "subtotal", 1000.005, 0.0),
        ]
        conferir_fechamento(quase)

    def test_sem_linha_de_resultado_levanta_erro(self):
        with pytest.raises(ValueError, match="nao tem linha de resultado"):
            conferir_fechamento([LinhaDaDre(1, "Receita bruta", "grupo", 1.0, 1.0)])


class TestDreParaDataframe:
    def test_tem_uma_linha_por_linha_da_dre(self, tres_lancamentos, tres_orcados):
        dre = montar_dre(tres_lancamentos, tres_orcados, "2025-01")
        assert len(dre_para_dataframe(dre)) == 10

    def test_traz_as_colunas_que_o_excel_precisa(self, tres_lancamentos, tres_orcados):
        df = dre_para_dataframe(montar_dre(tres_lancamentos, tres_orcados, "2025-01"))
        esperadas = {
            "ordem",
            "descricao",
            "tipo",
            "realizado",
            "orcado",
            "variacao",
            "variacao_relativa",
            "atingimento",
        }
        assert esperadas <= set(df.columns)

    def test_mantem_a_ordem(self, tres_lancamentos, tres_orcados):
        df = dre_para_dataframe(montar_dre(tres_lancamentos, tres_orcados, "2025-01"))
        assert df["ordem"].tolist() == sorted(df["ordem"].tolist())


class TestResumoMensal:
    def test_uma_linha_por_competencia(self, tres_lancamentos, tres_orcados):
        assert len(resumo_mensal(tres_lancamentos, tres_orcados)) == 1

    def test_calcula_a_margem(self, tres_lancamentos, tres_orcados):
        # Resultado 400 sobre receita líquida 800 = 50%.
        resumo = resumo_mensal(tres_lancamentos, tres_orcados)
        assert resumo["margem"].iloc[0] == pytest.approx(0.5)

    def test_traz_os_subtotais(self, tres_lancamentos, tres_orcados):
        resumo = resumo_mensal(tres_lancamentos, tres_orcados).iloc[0]
        assert resumo["receita_bruta"] == pytest.approx(1000.0)
        assert resumo["receita_liquida"] == pytest.approx(800.0)
        assert resumo["lucro_bruto"] == pytest.approx(500.0)
        assert resumo["resultado"] == pytest.approx(400.0)

    def test_ordena_por_competencia(self):
        fora_de_ordem = pd.DataFrame(
            [
                {"competencia": "2025-03", "codigo_conta": "3.01.001", "valor": 100.0},
                {"competencia": "2025-01", "codigo_conta": "3.01.001", "valor": 100.0},
            ]
        )
        resumo = resumo_mensal(fora_de_ordem, fora_de_ordem)
        assert resumo["competencia"].tolist() == ["2025-01", "2025-03"]
