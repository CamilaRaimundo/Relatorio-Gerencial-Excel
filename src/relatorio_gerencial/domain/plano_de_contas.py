"""Plano de contas e estrutura da DRE.

A DRE (Demonstracao do Resultado do Exercicio) e a forma como a area
financeira enxerga o mes: quanto entrou, quanto saiu em cada camada, e o que
sobrou. A ordem das linhas nao e decorativa, e uma cascata: cada subtotal
depende do anterior.

Receita bruta
  (-) Deducoes
  = Receita liquida
  (-) Custo da mercadoria vendida
  = Lucro bruto
  (-) Despesas operacionais
  = Resultado operacional

Modelar isso aqui, e nao no Excel, tem uma razao pratica: a planilha mostra o
numero, mas quem garante que o numero esta certo e um calculo independente.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Natureza(StrEnum):
    """Se a conta soma ou subtrai no resultado.

    StrEnum e nao Enum comum porque o valor precisa sobreviver a ida e volta
    para CSV: com Enum puro, gravar e ler de volta devolveria o texto
    "Natureza.RECEITA" em vez de "receita".
    """

    RECEITA = "receita"
    DEDUCAO = "deducao"
    CUSTO = "custo"
    DESPESA = "despesa"

    @property
    def sinal(self) -> int:
        """+1 para o que aumenta o resultado, -1 para o que diminui."""
        return 1 if self is Natureza.RECEITA else -1


@dataclass(frozen=True)
class Conta:
    """Uma linha do plano de contas."""

    codigo: str
    nome: str
    natureza: Natureza
    grupo: str

    def aplicar_sinal(self, valor: float) -> float:
        """Valor com o sinal que ele tem no resultado.

        Os arquivos de origem trazem despesa como numero positivo, que e como
        o pessoal de financas digita. Quem decide o sinal e a natureza da
        conta, nao quem preencheu a planilha.
        """
        return valor * self.natureza.sinal


# Plano enxuto de uma distribuidora ficticia. Enxuto de proposito: o projeto e
# sobre automatizar o fechamento, nao sobre contabilidade avancada.
PLANO_DE_CONTAS: tuple[Conta, ...] = (
    Conta("3.01.001", "Venda de produtos", Natureza.RECEITA, "Receita bruta"),
    Conta("3.01.002", "Venda de servicos", Natureza.RECEITA, "Receita bruta"),
    Conta("3.02.001", "Devolucoes de venda", Natureza.DEDUCAO, "Deducoes"),
    Conta("3.02.002", "Impostos sobre venda", Natureza.DEDUCAO, "Deducoes"),
    Conta("4.01.001", "Custo da mercadoria vendida", Natureza.CUSTO, "Custo"),
    Conta("4.01.002", "Frete sobre compra", Natureza.CUSTO, "Custo"),
    Conta("5.01.001", "Folha de pagamento", Natureza.DESPESA, "Despesas com pessoal"),
    Conta("5.01.002", "Beneficios", Natureza.DESPESA, "Despesas com pessoal"),
    Conta("5.02.001", "Aluguel", Natureza.DESPESA, "Despesas administrativas"),
    Conta("5.02.002", "Energia e agua", Natureza.DESPESA, "Despesas administrativas"),
    Conta("5.02.003", "Software e licencas", Natureza.DESPESA, "Despesas administrativas"),
    Conta("5.03.001", "Marketing", Natureza.DESPESA, "Despesas comerciais"),
    Conta("5.03.002", "Comissao de vendas", Natureza.DESPESA, "Despesas comerciais"),
    Conta("5.04.001", "Frete sobre venda", Natureza.DESPESA, "Despesas logisticas"),
)

POR_CODIGO: dict[str, Conta] = {c.codigo: c for c in PLANO_DE_CONTAS}


def conta_de(codigo: str) -> Conta:
    """Busca a conta pelo codigo.

    Levanta erro com a lista de codigos validos em vez de devolver None,
    porque um None aqui vira valor somado errado la na frente, sem aviso.
    """
    if codigo not in POR_CODIGO:
        validos = ", ".join(sorted(POR_CODIGO)[:5])
        raise KeyError(f"conta {codigo!r} nao existe no plano. Validos comecam em: {validos}...")
    return POR_CODIGO[codigo]


# Ordem em que as linhas aparecem na DRE, com os subtotais no lugar certo.
# Lista explicita e nao ordenacao por codigo: subtotal nao tem codigo de conta,
# e a posicao dele e uma decisao de leitura.
LINHAS_DA_DRE: tuple[tuple[str, str], ...] = (
    ("grupo", "Receita bruta"),
    ("grupo", "Deducoes"),
    ("subtotal", "Receita liquida"),
    ("grupo", "Custo"),
    ("subtotal", "Lucro bruto"),
    ("grupo", "Despesas com pessoal"),
    ("grupo", "Despesas administrativas"),
    ("grupo", "Despesas comerciais"),
    ("grupo", "Despesas logisticas"),
    ("subtotal", "Resultado operacional"),
)
