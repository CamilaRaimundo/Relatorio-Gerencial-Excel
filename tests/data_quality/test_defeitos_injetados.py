"""Cada defeito injetado é detectado e corrigido.

Este é o arquivo que dá autoridade ao projeto. Sem ele, "limpei os dados" é
uma afirmação sem prova: ninguém sabe o que estava sujo nem o que foi feito
com cada caso.

O gerador devolve a lista exata do que sujou. Os testes abaixo comparam essa
lista com o que a leitura encontrou, um tipo de defeito por vez. Quando um
número não bate, o teste diz qual defeito ficou de fora.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pandas as pd
import pytest

from relatorio_gerencial.infrastructure.gerador import (
    COMPETENCIAS,
    FORMATOS,
    GRAFIAS_ALTERNATIVAS,
)
from relatorio_gerencial.infrastructure.leitor import (
    consolidar_pasta,
    detectar_separador,
)


@pytest.fixture(scope="module")
def consolidado(pasta_realizado: Path):
    return consolidar_pasta(pasta_realizado)


@pytest.fixture(scope="module")
def por_tipo(defeitos_injetados: list) -> Counter:
    """Quantos defeitos de cada tipo o gerador injetou."""
    return Counter(defeito.tipo for defeito in defeitos_injetados)


class TestLinhaDeTotal:
    """O defeito mais caro: somada junto, dobra o valor do mês."""

    def test_foi_injetada_uma_por_mes(self, por_tipo):
        assert por_tipo["linha_de_total"] == 12

    def test_todas_foram_removidas(self, consolidado, por_tipo):
        _, relatorio = consolidado
        assert relatorio.linhas_de_total_removidas == por_tipo["linha_de_total"]

    def test_nenhuma_sobrou_no_resultado(self, consolidado):
        df, _ = consolidado
        assert not df["descricao_conta"].str.upper().str.contains("TOTAL").any()

    def test_o_total_do_mes_nao_foi_dobrado(self, consolidado, pasta_realizado):
        """A prova direta: soma do mês limpo contra soma do arquivo bruto.

        Se a linha de total tivesse entrado, a soma daria o dobro. Este teste
        compara com o valor que o próprio arquivo declara na linha de total,
        que é a soma correta.
        """
        df, _ = consolidado
        janeiro = df[df["competencia"] == "2025-01"]
        soma_limpa = janeiro["valor"].sum()

        bruto = pd.read_csv(
            pasta_realizado / "lancamentos-2025-01.csv",
            sep=";",
            encoding="utf-8-sig",
            dtype=str,
        )
        linha_total = bruto[bruto["descricao_conta"] == "TOTAL DO PERIODO"]
        declarado = float(str(linha_total["valor"].iloc[0]).replace(",", "."))

        assert soma_limpa == pytest.approx(declarado, rel=1e-6)


class TestLinhaEmBranco:
    def test_foi_injetada_uma_por_mes(self, por_tipo):
        assert por_tipo["linha_em_branco"] == 12

    def test_todas_foram_removidas(self, consolidado, por_tipo):
        _, relatorio = consolidado
        assert relatorio.linhas_vazias_removidas == por_tipo["linha_em_branco"]

    def test_nao_sobrou_linha_sem_conta(self, consolidado):
        df, _ = consolidado
        assert df["codigo_conta"].notna().all()
        assert (df["codigo_conta"].str.strip() != "").all()


class TestSeparadorVariavel:
    def test_tres_meses_fogem_do_padrao(self, por_tipo):
        assert por_tipo["separador"] == 3

    @pytest.mark.parametrize("competencia", COMPETENCIAS)
    def test_o_separador_de_cada_mes_e_detectado(self, competencia, pasta_realizado):
        esperado = FORMATOS[competencia].separador
        arquivo = pasta_realizado / f"lancamentos-{competencia}.csv"
        assert detectar_separador(arquivo) == esperado

    def test_todos_os_doze_meses_foram_lidos(self, consolidado):
        df, relatorio = consolidado
        assert relatorio.arquivos_lidos == 12
        assert df["competencia"].nunique() == 12

    def test_o_mes_com_tabulacao_tem_linhas(self, consolidado):
        """2025-07 usa tabulação. Lido com o separador errado, viria uma coluna só."""
        df, _ = consolidado
        assert len(df[df["competencia"] == "2025-07"]) > 10


class TestFormatoDeData:
    def test_tres_meses_fogem_do_padrao(self, por_tipo):
        assert por_tipo["formato_de_data"] == 3

    def test_nenhuma_data_ficou_invalida(self, consolidado):
        _, relatorio = consolidado
        assert relatorio.linhas_com_data_invalida == 0

    @pytest.mark.parametrize("competencia", COMPETENCIAS)
    def test_a_competencia_derivada_bate_com_o_arquivo(self, competencia, consolidado):
        """A data foi lida no formato certo, então o mês não escorregou.

        Este é o teste que pegaria o erro de 01/02 virar 2 de janeiro: a
        competência derivada da data não bateria com o nome do arquivo.
        """
        df, _ = consolidado
        do_mes = df[df["arquivo_origem"] == f"lancamentos-{competencia}.csv"]
        assert set(do_mes["competencia"]) == {competencia}


class TestNomeDaColunaDeValor:
    def test_quatro_meses_fogem_do_padrao(self, por_tipo):
        assert por_tipo["nome_de_coluna"] == 4

    def test_nenhum_valor_ficou_invalido(self, consolidado):
        _, relatorio = consolidado
        assert relatorio.linhas_com_valor_invalido == 0

    @pytest.mark.parametrize("competencia", COMPETENCIAS)
    def test_todo_mes_tem_valor_somavel(self, competencia, consolidado):
        df, _ = consolidado
        do_mes = df[df["competencia"] == competencia]
        assert do_mes["valor"].notna().all()
        assert do_mes["valor"].sum() > 0


class TestArquivoComBom:
    def test_dois_meses_tem_bom(self, por_tipo):
        assert por_tipo["bom"] == 2

    def test_a_primeira_coluna_nao_veio_suja(self, consolidado):
        """Sem tratar o BOM, a coluna viria como "﻿data" e sumiria."""
        df, _ = consolidado
        assert all(not coluna.startswith("﻿") for coluna in df.columns)
        assert "data" in df.columns

    @pytest.mark.parametrize("competencia", ["2025-05", "2025-12"])
    def test_os_meses_com_bom_foram_lidos(self, competencia, consolidado):
        df, _ = consolidado
        assert len(df[df["competencia"] == competencia]) > 10


class TestGrafiaAlternativa:
    def test_muitas_grafias_foram_injetadas(self, por_tipo):
        # A quantidade varia com o sorteio, então o teste checa a faixa e não
        # um número fixo, que quebraria a cada ajuste no gerador.
        assert 20 <= por_tipo["grafia"] <= 100

    def test_o_nome_final_vem_sempre_do_plano_de_contas(self, consolidado):
        """A grafia do arquivo serve para detectar; o nome vem da chave."""
        from relatorio_gerencial.domain.plano_de_contas import POR_CODIGO

        df, _ = consolidado
        nomes_validos = {conta.nome for conta in POR_CODIGO.values()}
        assert set(df["descricao_conta"]) <= nomes_validos

    def test_nenhuma_variante_sobrou(self, consolidado):
        df, _ = consolidado
        presentes = set(df["descricao_conta"])
        for canonico, variantes in GRAFIAS_ALTERNATIVAS.items():
            for variante in variantes:
                if variante != canonico:
                    assert variante not in presentes, variante

    def test_marketing_tem_um_nome_so(self, consolidado):
        df, _ = consolidado
        marketing = df[df["codigo_conta"] == "5.03.001"]
        assert set(marketing["descricao_conta"]) == {"Marketing"}

    def test_o_relatorio_contou_as_normalizacoes(self, consolidado):
        _, relatorio = consolidado
        assert relatorio.grafias_normalizadas > 0


class TestContagemGeral:
    def test_a_soma_fecha(self, consolidado):
        """brutas = aproveitadas + removidas. Nada some em silêncio."""
        _, r = consolidado
        assert r.linhas_brutas == (
            r.linhas_aproveitadas
            + r.linhas_de_total_removidas
            + r.linhas_vazias_removidas
            + r.linhas_com_data_invalida
            + r.linhas_com_valor_invalido
        )

    def test_so_as_linhas_sujas_foram_removidas(self, consolidado, por_tipo):
        _, r = consolidado
        removidas = r.linhas_brutas - r.linhas_aproveitadas
        esperado = por_tipo["linha_de_total"] + por_tipo["linha_em_branco"]
        assert removidas == esperado

    def test_sobrou_lancamento_suficiente_para_a_dre(self, consolidado):
        df, _ = consolidado
        # Catorze contas, doze meses, e despesa com até três lançamentos.
        assert len(df) >= 12 * 14

    def test_todas_as_contas_do_plano_aparecem(self, consolidado):
        from relatorio_gerencial.domain.plano_de_contas import POR_CODIGO

        df, _ = consolidado
        assert set(df["codigo_conta"]) == set(POR_CODIGO)
