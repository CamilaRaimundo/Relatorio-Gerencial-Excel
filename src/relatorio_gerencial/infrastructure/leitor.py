"""Le a pasta inteira e devolve uma tabela limpa.

Esta e a implementacao de referencia do que o Power Query faz no Excel. Os
dois precisam chegar ao mesmo numero, e o teste de paridade compara.

A ordem das etapas importa e nao e arbitraria:

1. detectar o formato antes de ler, porque ler com o separador errado devolve
   uma coluna so e nenhum erro;
2. padronizar o nome das colunas, porque "valor", "Valor", "VALOR" e "value"
   sao a mesma coisa;
3. tirar as linhas que nao sao lancamento (total e vazia) antes de converter,
   para nao poluir o relatorio de conversao com falha esperada;
4. converter data e numero por ultimo, ja sabendo o formato.

Inverter 3 e 4 e o erro mais comum: a linha de total nao tem data, a conversao
falha, e quem le o log acha que tem problema de qualidade onde nao tem.
"""

from __future__ import annotations

import csv
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from shared.registro import obter

_log = obter("relatorio_excel.leitor")

# Nomes que aparecem na coluna de valor nos doze meses. Mapa explicito em vez
# de "tudo que contem valor": assim um nome novo falha alto em vez de ser
# aceito por engano.
NOMES_DA_COLUNA_VALOR = {"valor", "Valor", "VALOR", "value", "Value"}

# Texto que marca linha que nao e lancamento.
MARCADORES_DE_TOTAL = ("total", "subtotal", "soma")

SEPARADORES_POSSIVEIS = (";", ",", "\t", "|")


@dataclass
class RelatorioDeLeitura:
    """O que aconteceu na leitura, para virar log e teste.

    Sem isto a limpeza seria uma caixa preta: entram 500 linhas, saem 480, e
    ninguem sabe quais 20 foram embora nem por que.
    """

    arquivos_lidos: int = 0
    linhas_brutas: int = 0
    linhas_de_total_removidas: int = 0
    linhas_vazias_removidas: int = 0
    linhas_com_data_invalida: int = 0
    linhas_com_valor_invalido: int = 0
    grafias_normalizadas: int = 0
    separadores_detectados: dict[str, str] = field(default_factory=dict)

    @property
    def linhas_aproveitadas(self) -> int:
        return (
            self.linhas_brutas
            - self.linhas_de_total_removidas
            - self.linhas_vazias_removidas
            - self.linhas_com_data_invalida
            - self.linhas_com_valor_invalido
        )

    def resumir(self) -> str:
        return (
            f"{self.arquivos_lidos} arquivos, {self.linhas_brutas} linhas brutas, "
            f"{self.linhas_aproveitadas} aproveitadas "
            f"({self.linhas_de_total_removidas} totais, "
            f"{self.linhas_vazias_removidas} vazias removidas)"
        )


def detectar_separador(caminho: Path) -> str:
    """Descobre o separador olhando o cabecalho.

    O Sniffer da biblioteca padrao erra em arquivo com virgula dentro de
    texto, entao a decisao aqui e mais simples e mais previsivel: vence o
    candidato que aparece mais vezes na primeira linha. Em CSV de cabecalho
    conhecido isso acerta sempre, e quando empata o ponto e virgula ganha,
    porque e o padrao do Excel em portugues.
    """
    with caminho.open("r", encoding="utf-8-sig") as arquivo:
        cabecalho = arquivo.readline()
    contagens = {sep: cabecalho.count(sep) for sep in SEPARADORES_POSSIVEIS}
    melhor = max(contagens, key=lambda s: (contagens[s], s == ";"))
    if contagens[melhor] == 0:
        raise ValueError(f"{caminho.name}: nenhum separador conhecido no cabecalho {cabecalho!r}")
    return melhor


def normalizar_texto(valor: str) -> str:
    """Tira acento, espaco das pontas e deixa minusculo.

    Usada para comparar grafias, nunca para gravar: o nome que vai para o
    relatorio e o do plano de contas, nao o que estava digitado no arquivo.

    O NFC no fim nao e detalhe de estilo. O NFD decompoe cada caractere nas
    suas partes, e remover a categoria Mn tira so as marcas de acento. Em
    escritas que nao sao latinas isso deixa o texto decomposto e mais longo
    que o original: um caractere coreano vira dois. O caso foi encontrado por
    teste de propriedade, nao por leitura do codigo, e nao apareceria nunca
    numa base de nome de conta em portugues. Ainda assim a funcao fica
    correta, porque e usada para comparar texto e nao da para garantir que
    nunca vai receber outra coisa.
    """
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", valor) if unicodedata.category(c) != "Mn"
    )
    recomposto = unicodedata.normalize("NFC", sem_acento)
    return " ".join(recomposto.lower().split())


def padronizar_colunas(df: pd.DataFrame) -> pd.DataFrame:
    """Deixa os nomes de coluna no padrao do resto do projeto."""
    renomear: dict[str, str] = {}
    for coluna in df.columns:
        limpo = coluna.strip().lstrip("﻿")  # BOM sobrevive em alguns leitores
        if limpo in NOMES_DA_COLUNA_VALOR:
            renomear[coluna] = "valor"
        else:
            renomear[coluna] = normalizar_texto(limpo).replace(" ", "_")
    return df.rename(columns=renomear)


def e_linha_de_total(descricao: object) -> bool:
    """Diz se a linha e um total que nao pode ser somado de novo."""
    if not isinstance(descricao, str):
        return False
    normalizado = normalizar_texto(descricao)
    return any(normalizado.startswith(marca) for marca in MARCADORES_DE_TOTAL)


def converter_data(serie: pd.Series) -> pd.Series:
    """Converte data em qualquer um dos formatos que aparecem na base.

    Tenta os formatos conhecidos em ordem, do mais comum para o menos. Nao usa
    inferencia automatica do pandas de proposito: ela resolve 01/02/2025 como
    janeiro ou fevereiro dependendo do resto da coluna, e um mes inteiro pode
    ir para o lugar errado sem nenhum aviso.
    """
    formatos = ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y")
    resultado = pd.Series(pd.NaT, index=serie.index, dtype="datetime64[ns]")
    pendentes = serie.notna() & (serie.astype(str).str.strip() != "")

    for formato in formatos:
        if not pendentes.any():
            break
        tentativa = pd.to_datetime(serie[pendentes], format=formato, errors="coerce")
        convertidas = tentativa.notna()
        resultado.loc[tentativa[convertidas].index] = tentativa[convertidas]
        pendentes.loc[tentativa[convertidas].index] = False

    return resultado


def converter_valor(serie: pd.Series, decimal: str | None = None) -> pd.Series:
    """Converte texto em numero, aceitando vírgula ou ponto decimal.

    O caso traicoeiro e "1.234,56" contra "1,234.56": os dois tem ponto e
    virgula, e so a posicao relativa diz qual e o decimal. A regra usada e a
    mesma que uma pessoa usa ao bater o olho: o separador decimal e o que
    aparece por ultimo.
    """
    texto = serie.astype(str).str.strip()

    def _converter(bruto: str) -> float | None:
        if not bruto or bruto.lower() in {"nan", "none", ""}:
            return None
        tem_virgula = "," in bruto
        tem_ponto = "." in bruto
        if tem_virgula and tem_ponto:
            if bruto.rfind(",") > bruto.rfind("."):
                limpo = bruto.replace(".", "").replace(",", ".")
            else:
                limpo = bruto.replace(",", "")
        elif tem_virgula:
            limpo = bruto.replace(",", ".")
        else:
            limpo = bruto
        try:
            return float(limpo)
        except ValueError:
            return None

    if decimal == ".":
        return pd.to_numeric(texto, errors="coerce")
    return pd.Series([_converter(v) for v in texto], index=serie.index, dtype="float64")


def ler_um_arquivo(caminho: Path, relatorio: RelatorioDeLeitura) -> pd.DataFrame:
    """Le um CSV mensal e devolve as linhas que sao lancamento de verdade."""
    separador = detectar_separador(caminho)
    relatorio.separadores_detectados[caminho.name] = separador

    # utf-8-sig remove o BOM quando existe e nao atrapalha quando nao existe,
    # entao serve para os dois casos sem precisar detectar antes.
    bruto = pd.read_csv(
        caminho,
        sep=separador,
        encoding="utf-8-sig",
        dtype=str,
        keep_default_na=False,
        quoting=csv.QUOTE_MINIMAL,
    )
    relatorio.linhas_brutas += len(bruto)
    relatorio.arquivos_lidos += 1

    df = padronizar_colunas(bruto)

    antes = len(df)
    vazias = df.apply(lambda linha: all(str(v).strip() == "" for v in linha), axis=1)
    df = df[~vazias]
    relatorio.linhas_vazias_removidas += antes - len(df)

    antes = len(df)
    df = df[~df["descricao_conta"].map(e_linha_de_total)]
    relatorio.linhas_de_total_removidas += antes - len(df)

    df = df.copy()
    df["data"] = converter_data(df["data"])
    datas_ruins = int(df["data"].isna().sum())
    relatorio.linhas_com_data_invalida += datas_ruins

    df["valor"] = converter_valor(df["valor"])
    valores_ruins = int(df["valor"].isna().sum())
    relatorio.linhas_com_valor_invalido += valores_ruins

    df = df[df["data"].notna() & df["valor"].notna()].copy()
    df["competencia"] = df["data"].dt.strftime("%Y-%m")
    df["arquivo_origem"] = caminho.name
    return df.reset_index(drop=True)


def consolidar_pasta(pasta: Path) -> tuple[pd.DataFrame, RelatorioDeLeitura]:
    """Le todos os CSVs da pasta e empilha num DataFrame so.

    Esta funcao e o equivalente em Python do "obter dados de pasta" do Power
    Query, que e o recurso que transforma um dia de trabalho em um clique.
    """
    relatorio = RelatorioDeLeitura()
    arquivos = sorted(pasta.glob("*.csv"))
    if not arquivos:
        raise FileNotFoundError(f"nenhum CSV em {pasta}. Rode a geracao da base antes.")

    partes = [ler_um_arquivo(caminho, relatorio) for caminho in arquivos]
    consolidado = pd.concat(partes, ignore_index=True)

    # A grafia do arquivo serve para detectar o problema; o nome que vai para
    # o relatorio vem do plano de contas, pela chave que nao varia.
    from relatorio_gerencial.domain.plano_de_contas import POR_CODIGO

    grafias_originais = consolidado["descricao_conta"].copy()
    consolidado["descricao_conta"] = consolidado["codigo_conta"].map(
        lambda c: POR_CODIGO[c].nome if c in POR_CODIGO else "conta desconhecida"
    )
    relatorio.grafias_normalizadas = int(
        (grafias_originais != consolidado["descricao_conta"]).sum()
    )

    _log.info(relatorio.resumir(), extra={"pasta": str(pasta)})
    return consolidado, relatorio


def ler_orcamento(caminho: Path) -> pd.DataFrame:
    """Le o arquivo de orcamento, que vem limpo e num formato so."""
    df = pd.read_csv(caminho, sep=";", encoding="utf-8", dtype=str)
    df = padronizar_colunas(df)
    df["valor"] = converter_valor(df["valor"])
    return df[["competencia", "codigo_conta", "valor"]].copy()
