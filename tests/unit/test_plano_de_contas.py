"""Testes do plano de contas.

Parece a parte trivial do projeto, e e onde mora o erro mais caro: se uma
conta tiver a natureza errada, ela entra na DRE com o sinal trocado e o
resultado do mes muda de sinal sem que nada quebre.
"""

from __future__ import annotations

import pytest

from relatorio_gerencial.domain.plano_de_contas import (
    LINHAS_DA_DRE,
    PLANO_DE_CONTAS,
    POR_CODIGO,
    Conta,
    Natureza,
    conta_de,
)


class TestNatureza:
    def test_receita_soma(self):
        assert Natureza.RECEITA.sinal == 1

    @pytest.mark.parametrize("natureza", [Natureza.DEDUCAO, Natureza.CUSTO, Natureza.DESPESA])
    def test_o_resto_subtrai(self, natureza):
        assert natureza.sinal == -1

    def test_sobrevive_a_ida_e_volta_para_texto(self):
        """StrEnum e o que permite gravar em CSV e ler de volta.

        Com Enum comum, formatar daria "Natureza.RECEITA" e o valor gravado no
        arquivo nao voltaria. Com StrEnum, formatar da o proprio valor, entao
        a ida e a volta sao simetricas.
        """
        assert Natureza("receita") is Natureza.RECEITA
        assert f"{Natureza.RECEITA}" == "receita"
        assert Natureza.RECEITA.value == "receita"
        assert Natureza(f"{Natureza.DESPESA}") is Natureza.DESPESA

    def test_comparacao_direta_com_texto_funciona(self):
        """Usado no Power Query e no SQL, que comparam com a string crua."""
        assert Natureza.RECEITA == "receita"

    def test_sao_quatro_naturezas(self):
        assert len(list(Natureza)) == 4


class TestConta:
    def test_receita_mantem_o_sinal(self):
        conta = Conta("3.01.001", "Venda", Natureza.RECEITA, "Receita bruta")
        assert conta.aplicar_sinal(1000.0) == 1000.0

    @pytest.mark.parametrize("natureza", [Natureza.DEDUCAO, Natureza.CUSTO, Natureza.DESPESA])
    def test_o_resto_inverte(self, natureza):
        conta = Conta("x", "x", natureza, "x")
        assert conta.aplicar_sinal(1000.0) == -1000.0

    def test_valor_negativo_na_origem_tambem_inverte(self):
        # Estorno lancado como negativo numa conta de despesa vira positivo no
        # resultado, que e o comportamento certo: estorno de despesa melhora
        # o resultado.
        conta = Conta("x", "x", Natureza.DESPESA, "x")
        assert conta.aplicar_sinal(-500.0) == 500.0

    def test_zero_continua_zero(self):
        assert Conta("x", "x", Natureza.DESPESA, "x").aplicar_sinal(0.0) == 0.0

    def test_e_imutavel(self):
        conta = Conta("x", "x", Natureza.RECEITA, "x")
        with pytest.raises(Exception):  # noqa: B017 - frozen dataclass
            conta.nome = "outro"  # type: ignore[misc]


class TestPlanoDeContas:
    def test_tem_catorze_contas(self):
        assert len(PLANO_DE_CONTAS) == 14

    def test_nenhum_codigo_repetido(self):
        codigos = [conta.codigo for conta in PLANO_DE_CONTAS]
        assert len(codigos) == len(set(codigos))

    def test_nenhum_nome_repetido(self):
        nomes = [conta.nome for conta in PLANO_DE_CONTAS]
        assert len(nomes) == len(set(nomes))

    def test_o_indice_cobre_o_plano_inteiro(self):
        assert len(POR_CODIGO) == len(PLANO_DE_CONTAS)

    @pytest.mark.parametrize("conta", PLANO_DE_CONTAS, ids=lambda c: c.codigo)
    def test_codigo_segue_o_padrao_contabil(self, conta):
        """Formato grupo.subgrupo.conta, com o primeiro digito indicando a classe."""
        partes = conta.codigo.split(".")
        assert len(partes) == 3, conta.codigo
        assert all(parte.isdigit() for parte in partes), conta.codigo

    @pytest.mark.parametrize("conta", PLANO_DE_CONTAS, ids=lambda c: c.codigo)
    def test_a_classe_do_codigo_combina_com_a_natureza(self, conta):
        """Na contabilidade a classe 3 e resultado de receita, 4 e custo, 5 e despesa.

        Este e o teste que pega o erro caro: conta de despesa cadastrada como
        receita entra somando e inverte o resultado do mes.
        """
        classe = conta.codigo[0]
        esperado = {
            "3": {Natureza.RECEITA, Natureza.DEDUCAO},
            "4": {Natureza.CUSTO},
            "5": {Natureza.DESPESA},
        }
        assert conta.natureza in esperado[classe], f"{conta.codigo} {conta.natureza}"

    @pytest.mark.parametrize("conta", PLANO_DE_CONTAS, ids=lambda c: c.codigo)
    def test_toda_conta_tem_nome_e_grupo(self, conta):
        assert len(conta.nome) >= 5
        assert len(conta.grupo) >= 5

    def test_tem_pelo_menos_uma_conta_de_cada_natureza(self):
        presentes = {conta.natureza for conta in PLANO_DE_CONTAS}
        assert presentes == set(Natureza)

    def test_todo_grupo_aparece_na_dre(self):
        """Grupo sem linha na DRE significa valor que some do relatório."""
        grupos_do_plano = {conta.grupo for conta in PLANO_DE_CONTAS}
        grupos_da_dre = {nome for tipo, nome in LINHAS_DA_DRE if tipo == "grupo"}
        assert grupos_do_plano == grupos_da_dre


class TestContaDe:
    def test_encontra_pelo_codigo(self):
        assert conta_de("3.01.001").nome == "Venda de produtos"

    def test_codigo_inexistente_levanta_erro_util(self):
        # Devolver None aqui viraria valor somado errado lá na frente, sem aviso.
        with pytest.raises(KeyError, match="nao existe no plano"):
            conta_de("9.99.999")

    def test_a_mensagem_mostra_códigos_válidos(self):
        with pytest.raises(KeyError, match=r"3\.01\.001"):
            conta_de("9.99.999")

    @pytest.mark.parametrize("conta", PLANO_DE_CONTAS, ids=lambda c: c.codigo)
    def test_toda_conta_do_plano_é_encontrável(self, conta):
        assert conta_de(conta.codigo) is conta


class TestLinhasDaDre:
    def test_tem_dez_linhas(self):
        assert len(LINHAS_DA_DRE) == 10

    def test_os_subtotais_estao_na_ordem_certa(self):
        subtotais = [nome for tipo, nome in LINHAS_DA_DRE if tipo == "subtotal"]
        assert subtotais == ["Receita liquida", "Lucro bruto", "Resultado operacional"]

    def test_comeca_com_receita_bruta(self):
        assert LINHAS_DA_DRE[0] == ("grupo", "Receita bruta")

    def test_termina_com_resultado_operacional(self):
        assert LINHAS_DA_DRE[-1] == ("subtotal", "Resultado operacional")

    def test_receita_liquida_vem_depois_de_receita_e_deducoes(self):
        nomes = [nome for _, nome in LINHAS_DA_DRE]
        assert nomes.index("Receita bruta") < nomes.index("Receita liquida")
        assert nomes.index("Deducoes") < nomes.index("Receita liquida")

    def test_lucro_bruto_vem_depois_do_custo(self):
        nomes = [nome for _, nome in LINHAS_DA_DRE]
        assert nomes.index("Custo") < nomes.index("Lucro bruto")

    def test_toda_despesa_vem_antes_do_resultado(self):
        nomes = [nome for _, nome in LINHAS_DA_DRE]
        posicao_resultado = nomes.index("Resultado operacional")
        for i, nome in enumerate(nomes):
            if nome.startswith("Despesas"):
                assert i < posicao_resultado, nome

    @pytest.mark.parametrize("tipo,nome", LINHAS_DA_DRE, ids=lambda x: str(x))
    def test_tipo_é_grupo_ou_subtotal(self, tipo, nome):
        assert tipo in {"grupo", "subtotal"}, (tipo, nome)
