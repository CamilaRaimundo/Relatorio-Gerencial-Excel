// Orcamento anual.
//
// Vem limpo e num formato so, porque e assim na vida real: ele sai do sistema
// de planejamento uma vez por ano. Nao e ele que da trabalho no fechamento.

let
    CaminhoDoArquivo = "C:\dados\p2\orcamento\orcamento-2025.csv",

    Fonte = Csv.Document(
        File.Contents(CaminhoDoArquivo),
        [Delimiter = ";", Encoding = TextEncoding.Utf8, QuoteStyle = QuoteStyle.Csv]
    ),
    Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),

    // Mesmo tratamento de decimal dos lancamentos, para os dois baterem.
    ComValor = Table.AddColumn(
        Cabecalho,
        "valor_convertido",
        each
            try Number.FromText(Text.Replace(Text.Trim([valor]), ",", "."), "en-US")
            otherwise null,
        type number
    ),

    ComPlano = Table.NestedJoin(
        ComValor, {"codigo_conta"}, PlanoDeContas, {"codigo"}, "Plano", JoinKind.LeftOuter
    ),
    Expandida = Table.ExpandTableColumn(
        ComPlano, "Plano", {"natureza", "grupo"}, {"natureza", "grupo"}
    ),

    ComSinal = Table.AddColumn(
        Expandida,
        "valor_com_sinal",
        each if [natureza] = "receita" then [valor_convertido] else -[valor_convertido],
        type number
    ),

    Final = Table.SelectColumns(
        ComSinal, {"competencia", "codigo_conta", "grupo", "natureza", "valor_convertido", "valor_com_sinal"}
    ),
    Renomeada = Table.RenameColumns(Final, {{"valor_convertido", "valor_orcado"}})
in
    Renomeada
