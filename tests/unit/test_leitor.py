"""Testes da leitura e da limpeza.

Cada defeito que o gerador injeta tem um teste aqui provando que a leitura
detecta e corrige. Essa correspondência um para um é o que separa "limpei os
dados" de "sei exatamente o que estava sujo e o que fiz com cada caso".
"""

from __future__ import annotations

import pandas as pd
import pytest

from relatorio_gerencial.infrastructure.leitor import (
    RelatorioDeLeitura,
    converter_data,
    converter_valor,
    detectar_separador,
    e_linha_de_total,
    normalizar_texto,
    padronizar_colunas,
)


class TestDetectarSeparador:
    @pytest.mark.parametrize(
        ("cabecalho", "esperado"),
        [
            ("a;b;c;d", ";"),
            ("a,b,c,d", ","),
            ("a\tb\tc\td", "\t"),
            ("a|b|c|d", "|"),
        ],
    )
    def test_cada_separador(self, cabecalho, esperado, tmp_path):
        arquivo = tmp_path / "t.csv"
        arquivo.write_text(f"{cabecalho}\n1{esperado}2{esperado}3{esperado}4\n")
        assert detectar_separador(arquivo) == esperado

    def test_ponto_e_virgula_ganha_no_empate(self, tmp_path):
        """Padrão do Excel em português, então é o desempate certo."""
        arquivo = tmp_path / "t.csv"
        arquivo.write_text("a;b,c\n1;2,3\n")
        assert detectar_separador(arquivo) == ";"

    def test_arquivo_com_bom(self, tmp_path):
        arquivo = tmp_path / "t.csv"
        arquivo.write_text("a;b;c\n1;2;3\n", encoding="utf-8-sig")
        assert detectar_separador(arquivo) == ";"

    def test_sem_separador_conhecido_levanta_erro(self, tmp_path):
        arquivo = tmp_path / "t.csv"
        arquivo.write_text("colunaunica\nvalor\n")
        with pytest.raises(ValueError, match="nenhum separador conhecido"):
            detectar_separador(arquivo)

    def test_a_mensagem_mostra_o_cabecalho(self, tmp_path):
        arquivo = tmp_path / "t.csv"
        arquivo.write_text("abcdef\n1\n")
        with pytest.raises(ValueError, match="abcdef"):
            detectar_separador(arquivo)


class TestNormalizarTexto:
    @pytest.mark.parametrize(
        ("entrada", "esperado"),
        [
            ("Marketing", "marketing"),
            ("MARKETING", "marketing"),
            ("Marketing ", "marketing"),
            (" Aluguel", "aluguel"),
            ("Energia e água", "energia e agua"),
            ("ENERGIA E AGUA", "energia e agua"),
            ("  espaço   duplo  ", "espaco duplo"),
            ("Devoluções", "devolucoes"),
            ("ação", "acao"),
        ],
    )
    def test_grafias_que_aparecem_na_base(self, entrada, esperado):
        assert normalizar_texto(entrada) == esperado

    def test_todas_as_variantes_de_marketing_viram_a_mesma_coisa(self):
        variantes = ["Marketing", "marketing", "MARKETING", "Marketing "]
        assert len({normalizar_texto(v) for v in variantes}) == 1

    def test_texto_vazio(self):
        assert normalizar_texto("") == ""


class TestPadronizarColunas:
    @pytest.mark.parametrize("nome", ["valor", "Valor", "VALOR", "value", "Value"])
    def test_todos_os_nomes_da_coluna_de_valor(self, nome):
        df = pd.DataFrame({nome: [1]})
        assert "valor" in padronizar_colunas(df).columns

    def test_tira_o_bom_do_primeiro_nome(self):
        df = pd.DataFrame({"﻿data": [1]})
        assert "data" in padronizar_colunas(df).columns

    def test_tira_acento_e_troca_espaco_por_sublinhado(self):
        df = pd.DataFrame({"Centro de Custo": [1]})
        assert "centro_de_custo" in padronizar_colunas(df).columns

    def test_nao_perde_coluna(self):
        df = pd.DataFrame({"a": [1], "B": [2], "VALOR": [3]})
        assert len(padronizar_colunas(df).columns) == 3


class TestELinhaDeTotal:
    @pytest.mark.parametrize(
        "descricao",
        ["TOTAL DO PERIODO", "Total", "total geral", "SUBTOTAL", "Soma do mês"],
    )
    def test_reconhece_linha_de_total(self, descricao):
        assert e_linha_de_total(descricao) is True

    @pytest.mark.parametrize(
        "descricao",
        ["Venda de produtos", "Marketing", "Aluguel", "Frete sobre venda"],
    )
    def test_nao_confunde_com_conta_de_verdade(self, descricao):
        assert e_linha_de_total(descricao) is False

    def test_nao_quebra_com_valor_nulo(self):
        assert e_linha_de_total(None) is False
        assert e_linha_de_total(float("nan")) is False

    def test_string_vazia(self):
        assert e_linha_de_total("") is False


class TestConverterData:
    @pytest.mark.parametrize(
        ("entrada", "ano", "mes", "dia"),
        [
            ("15/03/2025", 2025, 3, 15),
            ("2025-03-15", 2025, 3, 15),
            ("15-03-2025", 2025, 3, 15),
            ("01/12/2025", 2025, 12, 1),
            ("31/01/2025", 2025, 1, 31),
        ],
    )
    def test_cada_formato_da_base(self, entrada, ano, mes, dia):
        resultado = converter_data(pd.Series([entrada])).iloc[0]
        assert (resultado.year, resultado.month, resultado.day) == (ano, mes, dia)

    def test_dia_antes_do_mes_no_formato_brasileiro(self):
        """O caso que a inferência automática do pandas erra.

        01/02/2025 é 1 de fevereiro no Brasil. Se o pandas decidir que é 2 de
        janeiro, um mês inteiro vai para a competência errada sem nenhum aviso.
        """
        resultado = converter_data(pd.Series(["01/02/2025"])).iloc[0]
        assert resultado.month == 2
        assert resultado.day == 1

    def test_mistura_de_formatos_na_mesma_coluna(self):
        serie = pd.Series(["15/03/2025", "2025-03-16", "17-03-2025"])
        resultado = converter_data(serie)
        assert resultado.notna().all()
        assert resultado.dt.day.tolist() == [15, 16, 17]

    def test_vazio_vira_nulo(self):
        assert pd.isna(converter_data(pd.Series([""])).iloc[0])

    def test_texto_invalido_vira_nulo(self):
        assert pd.isna(converter_data(pd.Series(["não é data"])).iloc[0])

    def test_serie_vazia(self):
        assert len(converter_data(pd.Series([], dtype=str))) == 0


class TestConverterValor:
    @pytest.mark.parametrize(
        ("entrada", "esperado"),
        [
            ("1234.56", 1234.56),
            ("1234,56", 1234.56),
            ("1.234,56", 1234.56),
            ("1,234.56", 1234.56),
            ("1.234.567,89", 1234567.89),
            ("1,234,567.89", 1234567.89),
            ("0", 0.0),
            ("-500,25", -500.25),
            ("100", 100.0),
        ],
    )
    def test_cada_formato_de_numero(self, entrada, esperado):
        """O caso traiçoeiro é 1.234,56 contra 1,234.56.

        Os dois têm ponto e vírgula, e só a posição relativa diz qual é o
        decimal. A regra usada é a mesma que uma pessoa usa ao bater o olho:
        o separador decimal é o que aparece por último.
        """
        assert converter_valor(pd.Series([entrada])).iloc[0] == pytest.approx(esperado)

    def test_vazio_vira_nulo(self):
        assert pd.isna(converter_valor(pd.Series([""])).iloc[0])

    def test_texto_invalido_vira_nulo(self):
        assert pd.isna(converter_valor(pd.Series(["abc"])).iloc[0])

    def test_espaco_nas_pontas_nao_atrapalha(self):
        assert converter_valor(pd.Series(["  1234,56  "])).iloc[0] == pytest.approx(1234.56)

    def test_coluna_inteira_de_uma_vez(self):
        serie = pd.Series(["1.000,00", "2.000,50", "3.000,99"])
        assert converter_valor(serie).sum() == pytest.approx(6001.49)


class TestRelatorioDeLeitura:
    def test_linhas_aproveitadas_e_o_que_sobra(self):
        relatorio = RelatorioDeLeitura(
            linhas_brutas=100,
            linhas_de_total_removidas=5,
            linhas_vazias_removidas=3,
            linhas_com_data_invalida=2,
            linhas_com_valor_invalido=1,
        )
        assert relatorio.linhas_aproveitadas == 89

    def test_relatorio_vazio(self):
        assert RelatorioDeLeitura().linhas_aproveitadas == 0

    def test_resumo_cita_os_numeros(self):
        texto = RelatorioDeLeitura(
            arquivos_lidos=12, linhas_brutas=276, linhas_de_total_removidas=12
        ).resumir()
        assert "12 arquivos" in texto
        assert "276 linhas brutas" in texto
