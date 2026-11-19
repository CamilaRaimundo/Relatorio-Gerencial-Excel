"""Testes baseados em propriedades.

Teste de exemplo prova que funciona nos casos que eu pensei. Teste de
propriedade procura o caso que eu não pensei. No módulo compartilhado isso já
encontrou um defeito real: denominador subnormal estourando o KPI para
infinito.

Cada propriedade abaixo é uma afirmação que precisa valer para qualquer
entrada válida, não só para a fixture.
"""

from __future__ import annotations

import pandas as pd
import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from relatorio_gerencial.domain.dre import (
    LinhaDaDre,
    aplicar_sinal,
    conferir_fechamento,
    consolidar_por_grupo,
    montar_dre,
)
from relatorio_gerencial.domain.plano_de_contas import PLANO_DE_CONTAS, Natureza
from relatorio_gerencial.infrastructure.leitor import (
    converter_valor,
    e_linha_de_total,
    normalizar_texto,
)

CODIGOS = [conta.codigo for conta in PLANO_DE_CONTAS]
VALORES = st.floats(min_value=0, max_value=1_000_000, allow_nan=False, allow_infinity=False)


@st.composite
def lancamentos(draw: st.DrawFn, minimo: int = 1, maximo: int = 30) -> pd.DataFrame:
    """Gera uma tabela de lançamentos válida, com contas do plano real."""
    quantidade = draw(st.integers(min_value=minimo, max_value=maximo))
    return pd.DataFrame(
        {
            "competencia": ["2025-01"] * quantidade,
            "codigo_conta": draw(
                st.lists(st.sampled_from(CODIGOS), min_size=quantidade, max_size=quantidade)
            ),
            "valor": draw(st.lists(VALORES, min_size=quantidade, max_size=quantidade)),
        }
    )


class TestPropriedadesDoSinal:
    @given(lancamentos())
    def test_o_modulo_do_valor_nunca_muda(self, df: pd.DataFrame):
        """Aplicar sinal troca a direção, nunca a magnitude."""
        resultado = aplicar_sinal(df)
        assert (resultado["valor_com_sinal"].abs() == resultado["valor"].abs()).all()

    @given(lancamentos())
    def test_nenhuma_linha_se_perde(self, df: pd.DataFrame):
        assert len(aplicar_sinal(df)) == len(df)

    @given(lancamentos())
    def test_receita_nunca_fica_negativa(self, df: pd.DataFrame):
        resultado = aplicar_sinal(df)
        receitas = resultado[resultado["codigo_conta"].str.startswith("3.01")]
        assert (receitas["valor_com_sinal"] >= 0).all()

    @given(lancamentos())
    def test_custo_e_despesa_nunca_ficam_positivos(self, df: pd.DataFrame):
        resultado = aplicar_sinal(df)
        gastos = resultado[resultado["codigo_conta"].str.startswith(("4.", "5.", "3.02"))]
        assert (gastos["valor_com_sinal"] <= 0).all()


class TestPropriedadesDaConsolidacao:
    @given(lancamentos())
    def test_a_soma_com_sinal_se_conserva(self, df: pd.DataFrame):
        """Agrupar não pode criar nem destruir valor."""
        detalhe = aplicar_sinal(df)["valor_com_sinal"].sum()
        agrupado = consolidar_por_grupo(df)["valor_com_sinal"].sum()
        assert agrupado == pytest.approx(detalhe, rel=1e-9)

    @given(lancamentos())
    def test_nunca_sobra_mais_grupo_do_que_o_plano_tem(self, df: pd.DataFrame):
        grupos_possiveis = {conta.grupo for conta in PLANO_DE_CONTAS}
        assert set(consolidar_por_grupo(df)["grupo"]) <= grupos_possiveis

    @given(lancamentos())
    def test_cada_grupo_aparece_uma_vez_por_competencia(self, df: pd.DataFrame):
        agrupado = consolidar_por_grupo(df)
        assert not agrupado.duplicated(subset=["competencia", "grupo"]).any()


class TestPropriedadesDaDre:
    @given(lancamentos(), lancamentos())
    def test_a_cascata_sempre_fecha(self, realizado: pd.DataFrame, orcado: pd.DataFrame):
        """A propriedade central: soma dos grupos é igual ao resultado.

        Para qualquer combinação de lançamentos, não só para a fixture.
        """
        conferir_fechamento(montar_dre(realizado, orcado, "2025-01"))

    @given(lancamentos(), lancamentos())
    def test_sempre_dez_linhas(self, realizado: pd.DataFrame, orcado: pd.DataFrame):
        assert len(montar_dre(realizado, orcado, "2025-01")) == 10

    @given(lancamentos(), lancamentos())
    def test_a_receita_liquida_nunca_passa_da_bruta(
        self, realizado: pd.DataFrame, orcado: pd.DataFrame
    ):
        """Dedução é sempre negativa, então líquida não pode superar bruta."""
        dre = {linha.descricao: linha for linha in montar_dre(realizado, orcado, "2025-01")}
        assert dre["Receita liquida"].realizado <= dre["Receita bruta"].realizado + 1e-6

    @given(lancamentos(), lancamentos())
    def test_o_lucro_bruto_nunca_passa_da_receita_liquida(
        self, realizado: pd.DataFrame, orcado: pd.DataFrame
    ):
        dre = {linha.descricao: linha for linha in montar_dre(realizado, orcado, "2025-01")}
        assert dre["Lucro bruto"].realizado <= dre["Receita liquida"].realizado + 1e-6

    @given(lancamentos(), lancamentos())
    def test_o_resultado_nunca_passa_do_lucro_bruto(
        self, realizado: pd.DataFrame, orcado: pd.DataFrame
    ):
        """Despesa só pode reduzir. Resultado maior que lucro bruto seria
        sinal trocado em alguma conta de despesa."""
        dre = {linha.descricao: linha for linha in montar_dre(realizado, orcado, "2025-01")}
        assert dre["Resultado operacional"].realizado <= dre["Lucro bruto"].realizado + 1e-6

    @given(
        st.floats(-1e9, 1e9, allow_nan=False),
        st.floats(-1e9, 1e9, allow_nan=False),
    )
    def test_atingimento_e_coerente_com_a_variacao(self, realizado: float, orcado: float):
        """Se realizado passou do orçado, atingimento passa de 1."""
        assume(abs(orcado) > 1.0)
        linha = LinhaDaDre(1, "x", "grupo", realizado, orcado)
        atingimento = linha.atingimento
        assert atingimento is not None
        if orcado > 0:
            assert (linha.variacao > 0) == (atingimento > 1.0)


class TestPropriedadesDaConversao:
    @given(st.floats(min_value=-1e9, max_value=1e9, allow_nan=False, allow_infinity=False))
    def test_numero_com_virgula_volta_ao_valor_original(self, valor: float):
        """Ida e volta: formata em padrão brasileiro e converte de novo."""
        texto = f"{valor:.2f}".replace(".", ",")
        recuperado = converter_valor(pd.Series([texto])).iloc[0]
        assert recuperado == pytest.approx(round(valor, 2), abs=0.01)

    @given(st.floats(min_value=-1e9, max_value=1e9, allow_nan=False, allow_infinity=False))
    def test_numero_com_ponto_volta_ao_valor_original(self, valor: float):
        recuperado = converter_valor(pd.Series([f"{valor:.2f}"])).iloc[0]
        assert recuperado == pytest.approx(round(valor, 2), abs=0.01)

    @given(st.text(max_size=30))
    def test_conversao_nunca_levanta(self, texto: str):
        """Qualquer texto vira número ou vira nulo, nunca explode."""
        resultado = converter_valor(pd.Series([texto]))
        assert len(resultado) == 1

    @given(st.text(min_size=1, max_size=40))
    def test_normalizar_e_idempotente(self, texto: str):
        """Normalizar duas vezes dá o mesmo que normalizar uma."""
        uma = normalizar_texto(texto)
        assert normalizar_texto(uma) == uma

    @given(st.text(min_size=1, max_size=40))
    def test_normalizar_nunca_cresce(self, texto: str):
        assert len(normalizar_texto(texto)) <= len(texto)

    @given(st.text(min_size=1, max_size=40))
    def test_normalizar_nunca_deixa_espaco_nas_pontas(self, texto: str):
        resultado = normalizar_texto(texto)
        assert resultado == resultado.strip()

    @given(st.sampled_from(["total", "TOTAL", "Total", "subtotal", "SOMA"]), st.text(max_size=20))
    def test_qualquer_prefixo_de_total_e_detectado(self, prefixo: str, resto: str):
        assert e_linha_de_total(prefixo + resto) is True

    @given(st.sampled_from([c.nome for c in PLANO_DE_CONTAS]))
    def test_nenhuma_conta_real_e_confundida_com_total(self, nome: str):
        assert e_linha_de_total(nome) is False


class TestPropriedadesDaNatureza:
    @given(st.sampled_from(list(Natureza)), VALORES)
    def test_o_sinal_e_sempre_mais_um_ou_menos_um(self, natureza: Natureza, valor: float):
        assert natureza.sinal in (1, -1)

    @given(st.sampled_from(list(Natureza)), VALORES)
    def test_aplicar_duas_vezes_volta_ao_original(self, natureza: Natureza, valor: float):
        """Inverter o sinal duas vezes é a identidade."""
        assert valor * natureza.sinal * natureza.sinal == pytest.approx(valor)
