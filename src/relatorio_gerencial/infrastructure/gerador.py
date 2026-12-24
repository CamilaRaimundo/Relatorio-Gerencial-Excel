"""Gera os CSVs de origem, com sujeira de proposito.

A graca do projeto esta aqui. Um relatorio mensal demora um dia nao porque
somar e dificil, mas porque os arquivos chegam cada mes de um jeito: um vem
com ponto e virgula, outro com virgula; a data vem em tres formatos; alguem
digitou "Marketing " com espaco no fim; e tem uma linha de total no meio da
planilha que, se somada junto, dobra o valor do mes.

Cada defeito abaixo foi escolhido porque acontece de verdade, e cada um tem um
teste provando que a consolidacao detecta e corrige.

Base ficticia: distribuidora Vale Verde, que nao existe.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

from relatorio_gerencial.domain.plano_de_contas import PLANO_DE_CONTAS
from shared.registro import obter
from shared.semente import Semente

if TYPE_CHECKING:
    import numpy as np

_log = obter("relatorio_excel.gerador")

EMPRESA_FICTICIA = "Distribuidora Vale Verde (empresa ficticia)"

# Os doze meses do exercicio simulado.
COMPETENCIAS = tuple(f"2025-{mes:02d}" for mes in range(1, 13))


class Lancamento(TypedDict):
    """Um lancamento antes de virar linha de CSV.

    TypedDict e nao dict[str, object] porque o segundo obriga a converter com
    float() e str() em todo acesso, e cada conversao dessas e um lugar onde o
    mypy perde o tipo e um defeito pode entrar sem ser notado.
    """

    data: str
    codigo_conta: str
    descricao_conta: str
    centro_custo: str
    valor: float
    documento: str


class LinhaDeOrcamento(TypedDict):
    competencia: str
    codigo_conta: str
    valor: float


@dataclass(frozen=True)
class DefeitoInjetado:
    """Registro do que foi sujado, para o teste conferir.

    Sem isto o teste viraria adivinhacao: ele saberia que existe sujeira, mas
    nao quanta nem onde. Com o registro, da para afirmar "foram injetadas 12
    linhas de total e a consolidacao removeu exatamente 12".
    """

    tipo: str
    competencia: str
    detalhe: str


@dataclass(frozen=True)
class FormatoDoArquivo:
    """Como cada mes foi salvo.

    Variar isso e o ponto do exercicio: o Power Query precisa detectar o
    separador e o decimal, e nao supor que todo mes vem igual.
    """

    separador: str
    decimal: str
    formato_de_data: str
    com_bom: bool
    nome_da_coluna_valor: str


FORMATOS: dict[str, FormatoDoArquivo] = {
    # Padrao brasileiro do Excel: ponto e virgula e virgula decimal.
    "2025-01": FormatoDoArquivo(";", ",", "%d/%m/%Y", False, "valor"),
    "2025-02": FormatoDoArquivo(";", ",", "%d/%m/%Y", False, "valor"),
    # Mes em que alguem exportou de um sistema configurado em ingles.
    "2025-03": FormatoDoArquivo(",", ".", "%Y-%m-%d", False, "value"),
    "2025-04": FormatoDoArquivo(";", ",", "%d/%m/%Y", False, "valor"),
    # Arquivo salvo pelo Excel com BOM, que faz a primeira coluna vir com
    # caracteres invisiveis na frente se o leitor nao tratar.
    "2025-05": FormatoDoArquivo(";", ",", "%d/%m/%Y", True, "valor"),
    "2025-06": FormatoDoArquivo(";", ",", "%d-%m-%Y", False, "Valor"),
    "2025-07": FormatoDoArquivo("\t", ",", "%d/%m/%Y", False, "valor"),
    "2025-08": FormatoDoArquivo(";", ",", "%d/%m/%Y", False, "valor"),
    "2025-09": FormatoDoArquivo(",", ".", "%Y-%m-%d", False, "value"),
    "2025-10": FormatoDoArquivo(";", ",", "%d/%m/%Y", False, "VALOR"),
    "2025-11": FormatoDoArquivo(";", ",", "%d/%m/%Y", False, "valor"),
    "2025-12": FormatoDoArquivo(";", ",", "%d/%m/%Y", True, "valor"),
}

# Grafias alternativas que aparecem quando o nome e digitado a mao.
GRAFIAS_ALTERNATIVAS: dict[str, tuple[str, ...]] = {
    "Marketing": ("Marketing", "marketing", "MARKETING", "Marketing "),
    "Aluguel": ("Aluguel", "aluguel", " Aluguel"),
    "Energia e agua": ("Energia e agua", "Energia e água", "ENERGIA E AGUA"),
}

# Como cada conta se comporta.
#
# A primeira versao sorteava toda conta numa faixa independente, e a margem
# saiu oscilando de -24% a +21% entre os meses. Numa distribuidora isso nao
# acontece: quem entende de financas bate o olho e ve que o dado e aleatorio.
#
# O que faltava e o que acontece de verdade: boa parte do custo acompanha a
# receita. O CMV e um percentual do que foi vendido, a comissao idem, o frete
# sobre venda tambem. Despesa fixa, como aluguel, nao acompanha.
#
# Entao agora cada conta e de um de tres tipos:
#   fixa         valor quase igual todo mes
#   proporcional percentual da receita bruta do mes
#   variavel     faixa propria, para o que de fato varia por decisao
# Os valores de despesa fixa foram calibrados com a conta feita na mao, e nao
# escolhidos no olho. Partindo de receita bruta de 450 mil, deducao de 20,5% e
# CMV mais frete de compra em 47,2%, sobram cerca de 117 mil para bancar a
# estrutura. Para a margem liquida cair na faixa de 3% a 5%, que e o que uma
# distribuidora entrega, a despesa fixa precisa somar perto de 102 mil por mes.
# A primeira versao somava 152 mil e a empresa fechava no vermelho em dez dos
# doze meses, o que ninguem da area de financas acharia plausivel.
FAIXAS_POR_CONTA: dict[str, tuple[int, int]] = {
    "3.01.001": (380_000, 520_000),  # venda de produtos: o motor da receita
    "3.01.002": (40_000, 80_000),  # venda de servicos
    "5.01.001": (48_000, 56_000),  # folha: cresce devagar, nao com a venda
    "5.01.002": (9_000, 12_000),  # beneficios
    "5.02.001": (14_000, 14_000),  # aluguel e fixo, de proposito
    "5.02.002": (3_500, 5_500),  # energia e agua
    "5.02.003": (2_800, 3_800),  # software
    "5.03.001": (15_000, 21_000),  # marketing: decisao da diretoria
}

# Conta cujo valor e um percentual da receita bruta do mes.
# Os percentuais sao de ordem de grandeza tipica de distribuicao: CMV perto de
# 45%, imposto sobre venda em torno de 18% e devolucao em 3%.
PERCENTUAL_DA_RECEITA: dict[str, tuple[float, float]] = {
    "3.02.001": (0.025, 0.040),  # devolucoes de venda
    "3.02.002": (0.170, 0.185),  # impostos sobre venda
    "4.01.001": (0.430, 0.470),  # custo da mercadoria vendida
    "4.01.002": (0.018, 0.026),  # frete sobre compra
    "5.03.002": (0.030, 0.042),  # comissao de vendas
    "5.04.001": (0.022, 0.032),  # frete sobre venda
}

# Uma distribuidora vende mais no fim do ano e menos em fevereiro. Sem isso a
# serie fica plana e o grafico de tendencia do painel nao mostra nada.
SAZONALIDADE: dict[int, float] = {
    1: 0.88,
    2: 0.82,
    3: 0.95,
    4: 0.98,
    5: 1.02,
    6: 1.00,
    7: 1.03,
    8: 1.05,
    9: 1.04,
    10: 1.08,
    11: 1.18,
    12: 1.25,
}

# Conta que nao acompanha a sazonalidade. Aluguel e software sao contrato: o
# valor e o mesmo em fevereiro e em dezembro. Aplicar o fator aqui foi um
# defeito da primeira versao, pego pelo teste que verifica se a despesa fixa
# e mesmo fixa.
NAO_SAZONAIS = frozenset({"5.02.001", "5.02.003"})

# Quanto o orcamento erra em cada conta.
#
# O desvio nao pode ser igual para todas. Receita e CMV sao numeros grandes, e
# errar 8% neles move o resultado inteiro: com alavancagem operacional, um erro
# de 8% na receita vira 60% de erro no resultado, que seria um orcamento
# incompetente. Em conta grande o planejamento erra pouco, porque ha historico;
# em conta pequena e discricionaria, como marketing, erra mais.
DESVIO_DO_ORCAMENTO: dict[str, tuple[float, float]] = {
    "3.01.001": (0.97, 1.03),  # venda de produtos
    "3.01.002": (0.95, 1.05),  # venda de servicos
    "3.02.001": (0.95, 1.05),
    "3.02.002": (0.98, 1.02),  # imposto: aliquota conhecida, erra pouco
    "4.01.001": (0.97, 1.03),  # CMV
    "4.01.002": (0.94, 1.06),
    "5.01.001": (0.98, 1.02),  # folha: previsivel
    "5.01.002": (0.95, 1.05),
    "5.02.001": (1.00, 1.00),  # aluguel: contrato, nao se erra
    "5.02.002": (0.92, 1.08),
    "5.02.003": (0.98, 1.02),
    "5.03.001": (0.85, 1.15),  # marketing: decisao, erra mais
    "5.03.002": (0.95, 1.05),
    "5.04.001": (0.93, 1.07),
}


def valor_base_da_conta(codigo: str, rng: np.random.Generator, receita_bruta: float = 0.0) -> float:
    """Valor mensal da conta, antes da sazonalidade.

    Conta proporcional precisa da receita do mes, por isso o terceiro
    argumento. Conta com faixa propria ignora ele.
    """
    if codigo in PERCENTUAL_DA_RECEITA:
        piso, teto = PERCENTUAL_DA_RECEITA[codigo]
        return receita_bruta * float(rng.uniform(piso, teto))
    piso_reais, teto_reais = FAIXAS_POR_CONTA[codigo]
    if piso_reais == teto_reais:
        return float(piso_reais)
    return float(rng.uniform(piso_reais, teto_reais))


def sazonalidade(competencia: str) -> float:
    """Multiplicador do mes, no formato AAAA-MM."""
    return SAZONALIDADE[int(competencia.split("-")[1])]


def gerar_lancamentos(competencia: str, semente: Semente) -> list[Lancamento]:
    """Lancamentos limpos de um mes, antes de qualquer sujeira.

    A receita e calculada primeiro porque metade das contas depende dela. Essa
    ordem e o que mantem a margem dentro de uma faixa plausivel em vez de
    oscilar de -24% a +21% entre meses, que foi o que a primeira versao fez.
    """
    rng = semente.derivar(competencia).numpy()
    fator = sazonalidade(competencia)
    ano, mes = competencia.split("-")

    # Primeiro a receita, uma vez so. A tentativa anterior sorteava a receita
    # num laco para somar e sorteava de novo no laco que gravava, com o
    # gerador ja em outra posicao: o CMV acabava proporcional a uma receita
    # que nao era a que ia para o arquivo. A margem saia deslocada e o motivo
    # nao aparecia em lugar nenhum.
    valores: dict[str, float] = {}
    for conta in PLANO_DE_CONTAS:
        if conta.codigo.startswith("3.01"):
            valores[conta.codigo] = valor_base_da_conta(conta.codigo, rng) * fator
    receita_bruta = sum(valores.values())

    # Agora o resto, ja sabendo a receita que de fato foi gerada.
    for conta in PLANO_DE_CONTAS:
        if conta.codigo in valores:
            continue
        bruto = valor_base_da_conta(conta.codigo, rng, receita_bruta)
        # Conta proporcional ja nasce com a sazonalidade embutida na receita;
        # aplicar o fator de novo dobraria o efeito. Conta de contrato nao
        # tem sazonalidade nenhuma: aluguel nao muda porque vendeu mais.
        sem_fator = conta.codigo in PERCENTUAL_DA_RECEITA or conta.codigo in NAO_SAZONAIS
        valores[conta.codigo] = bruto if sem_fator else bruto * fator

    linhas: list[Lancamento] = []
    for conta in PLANO_DE_CONTAS:
        # Conta de despesa costuma ter mais de um lancamento no mes, como
        # acontece de verdade: tres notas de frete, duas de marketing. O valor
        # do mes e repartido entre eles, entao a soma nao muda.
        quantidade = int(rng.integers(1, 4)) if conta.codigo.startswith("5") else 1
        partes = _repartir(valores[conta.codigo], quantidade, rng)
        for i, parte in enumerate(partes):
            dia = int(rng.integers(1, 29))
            linhas.append(
                {
                    "data": f"{ano}-{mes}-{dia:02d}",
                    "codigo_conta": conta.codigo,
                    "descricao_conta": conta.nome,
                    "centro_custo": "Matriz" if i % 2 == 0 else "Filial Bauru",
                    "valor": round(parte, 2),
                    "documento": f"DOC-{competencia.replace('-', '')}-{len(linhas) + 1:04d}",
                }
            )
    return linhas


def _repartir(total: float, quantidade: int, rng: np.random.Generator) -> list[float]:
    """Divide um valor em n lancamentos desiguais que somam o total.

    Dividir por n e aplicar um desvio em cada parte faria a soma deixar de
    bater com o total planejado, e e assim que a margem comeca a escorregar
    sem motivo aparente. Aqui os pesos sao normalizados, entao a soma fecha
    sempre e as partes continuam diferentes entre si.
    """
    if quantidade == 1:
        return [total]
    pesos = rng.uniform(0.7, 1.3, size=quantidade)
    return [float(total * peso / pesos.sum()) for peso in pesos]


def formatar_data(iso: str, formato: str) -> str:
    """Converte AAAA-MM-DD para o formato daquele mes."""
    return datetime.strptime(iso, "%Y-%m-%d").strftime(formato)


def formatar_valor(valor: float, decimal: str) -> str:
    """Decimal com virgula ou com ponto, conforme o arquivo."""
    texto = f"{valor:.2f}"
    return texto.replace(".", ",") if decimal == "," else texto


def escrever_mes(
    competencia: str,
    linhas: list[Lancamento],
    destino: Path,
    semente: Semente,
) -> list[DefeitoInjetado]:
    """Grava o CSV do mes no formato daquele mes, com a sujeira acordada.

    Devolve a lista do que foi sujado. E essa lista que o teste usa para
    conferir que a limpeza pegou tudo, em vez de confiar em contagem fixa
    escrita a mao, que envelhece mal.
    """
    formato = FORMATOS[competencia]
    rng = semente.derivar(f"sujeira-{competencia}").numpy()
    defeitos: list[DefeitoInjetado] = []
    registros: list[dict[str, str]] = []

    for linha in linhas:
        descricao = linha["descricao_conta"]
        # Defeito: grafia alternativa no nome da conta.
        if descricao in GRAFIAS_ALTERNATIVAS:
            opcoes = GRAFIAS_ALTERNATIVAS[descricao]
            escolhida = opcoes[int(rng.integers(0, len(opcoes)))]
            if escolhida != descricao:
                defeitos.append(
                    DefeitoInjetado("grafia", competencia, f"{descricao} virou {escolhida!r}")
                )
            descricao = escolhida

        registros.append(
            {
                "data": formatar_data(linha["data"], formato.formato_de_data),
                "codigo_conta": linha["codigo_conta"],
                "descricao_conta": descricao,
                "centro_custo": linha["centro_custo"],
                formato.nome_da_coluna_valor: formatar_valor(linha["valor"], formato.decimal),
                "documento": linha["documento"],
            }
        )

    # Defeito: linha de total no meio do arquivo. Somada junto, dobra o mes.
    total = sum(linha["valor"] for linha in linhas)
    posicao = len(registros) // 2
    registros.insert(
        posicao,
        {
            "data": "",
            "codigo_conta": "",
            "descricao_conta": "TOTAL DO PERIODO",
            "centro_custo": "",
            formato.nome_da_coluna_valor: formatar_valor(total, formato.decimal),
            "documento": "",
        },
    )
    defeitos.append(
        DefeitoInjetado("linha_de_total", competencia, f"posicao {posicao}, valor {total:.2f}")
    )

    # Defeito: linha em branco, que o Excel deixa ao apagar conteudo.
    registros.append(dict.fromkeys(registros[0], ""))
    defeitos.append(DefeitoInjetado("linha_em_branco", competencia, "ultima linha"))

    destino.parent.mkdir(parents=True, exist_ok=True)
    codificacao = "utf-8-sig" if formato.com_bom else "utf-8"
    with destino.open("w", encoding=codificacao, newline="") as arquivo:
        escritor = csv.DictWriter(
            arquivo, fieldnames=list(registros[0]), delimiter=formato.separador
        )
        escritor.writeheader()
        escritor.writerows(registros)

    if formato.com_bom:
        defeitos.append(DefeitoInjetado("bom", competencia, "arquivo salvo com BOM"))
    if formato.separador != ";":
        defeitos.append(
            DefeitoInjetado("separador", competencia, f"separador {formato.separador!r}")
        )
    if formato.nome_da_coluna_valor != "valor":
        defeitos.append(
            DefeitoInjetado(
                "nome_de_coluna", competencia, f"coluna {formato.nome_da_coluna_valor!r}"
            )
        )
    if formato.formato_de_data != "%d/%m/%Y":
        defeitos.append(DefeitoInjetado("formato_de_data", competencia, formato.formato_de_data))
    return defeitos


def gerar_orcamento(semente: Semente) -> list[LinhaDeOrcamento]:
    """Orcamento anual por conta e competencia.

    Parte do realizado e aplica um desvio por conta, definido em
    DESVIO_DO_ORCAMENTO. O desvio nao e igual para todas: em conta grande o
    planejamento erra pouco porque ha historico, e em conta discricionaria,
    como marketing, erra mais.
    """
    rng = semente.derivar("orcamento").numpy()
    linhas: list[LinhaDeOrcamento] = []
    for competencia in COMPETENCIAS:
        # Parte dos mesmos lancamentos do realizado e aplica um desvio. E assim
        # que um orcamento se comporta: ele foi feito olhando a mesma operacao,
        # entao a diferenca vem do erro de previsao, nao de dois sorteios sem
        # relacao nenhuma entre si.
        realizado = gerar_lancamentos(competencia, semente)
        por_conta: dict[str, float] = {}
        for lancamento in realizado:
            codigo = lancamento["codigo_conta"]
            por_conta[codigo] = por_conta.get(codigo, 0.0) + lancamento["valor"]

        for conta in PLANO_DE_CONTAS:
            piso, teto = DESVIO_DO_ORCAMENTO[conta.codigo]
            desvio = float(rng.uniform(piso, teto))
            linhas.append(
                {
                    "competencia": competencia,
                    "codigo_conta": conta.codigo,
                    "valor": round(por_conta.get(conta.codigo, 0.0) * desvio, 2),
                }
            )
    return linhas


def gerar_tudo(
    pasta: Path, semente: Semente | None = None
) -> tuple[list[Path], list[DefeitoInjetado]]:
    """Gera os doze meses de realizado e o arquivo de orcamento.

    O orcamento sai limpo e no formato padrao de proposito: na vida real ele
    vem do sistema de planejamento uma vez por ano, e nao e ele que da
    trabalho no fechamento mensal.
    """
    semente = semente or Semente()
    arquivos: list[Path] = []
    defeitos: list[DefeitoInjetado] = []

    for competencia in COMPETENCIAS:
        linhas = gerar_lancamentos(competencia, semente)
        destino = pasta / "realizado" / f"lancamentos-{competencia}.csv"
        defeitos.extend(escrever_mes(competencia, linhas, destino, semente))
        arquivos.append(destino)

    caminho_orcado = pasta / "orcamento" / "orcamento-2025.csv"
    caminho_orcado.parent.mkdir(parents=True, exist_ok=True)
    with caminho_orcado.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(
            arquivo, fieldnames=["competencia", "codigo_conta", "valor"], delimiter=";"
        )
        escritor.writeheader()
        for linha in gerar_orcamento(semente):
            escritor.writerow(
                {
                    "competencia": linha["competencia"],
                    "codigo_conta": linha["codigo_conta"],
                    "valor": formatar_valor(linha["valor"], ","),
                }
            )
    arquivos.append(caminho_orcado)

    _log.info("base gerada", extra={"arquivos": len(arquivos), "defeitos": len(defeitos)})
    return arquivos, defeitos
