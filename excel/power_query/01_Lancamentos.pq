// Consulta principal: le a pasta inteira de lancamentos e devolve uma tabela
// limpa, pronta para o Power Pivot.
//
// Como usar no Excel:
//   Dados > Obter Dados > De Arquivo > De Pasta
//   depois Editor Avancado e cole este codigo
//   ajuste o caminho no parametro CaminhoDaPasta
//
// O que esta consulta resolve, na ordem:
//   1. separador diferente por mes (ponto e virgula, virgula, tabulacao)
//   2. nome da coluna de valor em cinco grafias
//   3. data em quatro formatos
//   4. numero com virgula ou com ponto decimal
//   5. linha de total no meio do arquivo
//   6. linha em branco no fim
//   7. grafia do nome da conta
//
// A ordem importa. Tirar a linha de total antes de converter evita erro de
// conversao em linha que nunca deveria ter sido convertida.

let
    // Ajuste este caminho. O Excel aceita caminho de rede tambem.
    CaminhoDaPasta = "C:\dados\p2\realizado",

    Fonte = Folder.Files(CaminhoDaPasta),

    // So CSV. A pasta costuma ter arquivo temporario do Excel comecando com
    // til, e ele quebraria a leitura.
    SomenteCsv = Table.SelectRows(
        Fonte,
        each [Extension] = ".csv" and not Text.StartsWith([Name], "~")
    ),

    // Detecta o separador olhando a primeira linha de cada arquivo.
    // O Power Query nao faz isso sozinho: ele usa o separador do primeiro
    // arquivo para todos, e os meses em virgula viriam numa coluna so.
    ComSeparador = Table.AddColumn(
        SomenteCsv,
        "Separador",
        each
            let
                PrimeiraLinha = Lines.FirstN(
                    Lines.FromBinary([Content], null, null, TextEncoding.Utf8), 1
                ){0},
                Candidatos = {";", ",", "#(tab)", "|"},
                Contagens = List.Transform(
                    Candidatos,
                    each List.Count(Text.Split(PrimeiraLinha, _)) - 1
                ),
                Maior = List.Max(Contagens),
                Posicao = List.PositionOf(Contagens, Maior)
            in
                Candidatos{Posicao},
        type text
    ),

    // Le cada arquivo com o separador que ele de fato usa.
    // TextEncoding.Utf8 trata o BOM: os meses salvos com ele nao vem com
    // caractere invisivel grudado no nome da primeira coluna.
    ComTabela = Table.AddColumn(
        ComSeparador,
        "Dados",
        each Csv.Document(
            [Content],
            [Delimiter = [Separador], Encoding = TextEncoding.Utf8, QuoteStyle = QuoteStyle.Csv]
        ),
        type table
    ),

    // Primeira linha vira cabecalho em cada arquivo, antes de empilhar.
    ComCabecalho = Table.AddColumn(
        ComTabela, "Promovida", each Table.PromoteHeaders([Dados], [PromoteAllScalars = true])
    ),

    // Padroniza o nome da coluna de valor. Sem isto, empilhar arquivos com
    // "valor" e "value" gera duas colunas e metade dos meses fica nula.
    Padronizada = Table.AddColumn(
        ComCabecalho,
        "Normalizada",
        each
            let
                Tabela = [Promovida],
                Colunas = Table.ColumnNames(Tabela),
                Mapa = List.Transform(
                    Colunas,
                    each
                        if List.Contains({"valor", "Valor", "VALOR", "value", "Value"}, _)
                        then {_, "valor"}
                        else {_, Text.Lower(Text.Trim(_))}
                ),
                Renomeada = Table.RenameColumns(Tabela, Mapa, MissingField.Ignore)
            in
                Renomeada,
        type table
    ),

    Empilhada = Table.Combine(Padronizada[Normalizada]),

    // Tira a linha de total ANTES de converter tipo. Ela nao tem data, e a
    // conversao falharia numa linha que nem deveria estar aqui.
    SemTotal = Table.SelectRows(
        Empilhada,
        each not Text.StartsWith(Text.Upper(Text.Trim([descricao_conta])), "TOTAL")
            and not Text.StartsWith(Text.Upper(Text.Trim([descricao_conta])), "SUBTOTAL")
            and not Text.StartsWith(Text.Upper(Text.Trim([descricao_conta])), "SOMA")
    ),

    SemVazias = Table.SelectRows(
        SemTotal, each Text.Trim([codigo_conta] ?? "") <> "" and Text.Trim([data] ?? "") <> ""
    ),

    // Converte a data tentando os formatos da base, em ordem.
    // Date.FromText com Culture fixa e nao conversao automatica: a automatica
    // resolve 01/02/2025 conforme o resto da coluna, e um mes inteiro pode ir
    // para o lugar errado sem aviso nenhum.
    ComData = Table.AddColumn(
        SemVazias,
        "data_convertida",
        each
            let
                Bruto = Text.Trim([data]),
                Tentativas = {
                    try Date.FromText(Bruto, [Format = "dd/MM/yyyy", Culture = "pt-BR"]),
                    try Date.FromText(Bruto, [Format = "yyyy-MM-dd", Culture = "pt-BR"]),
                    try Date.FromText(Bruto, [Format = "dd-MM-yyyy", Culture = "pt-BR"])
                },
                Validas = List.Select(Tentativas, each _[HasError] = false)
            in
                if List.Count(Validas) > 0 then Validas{0}[Value] else null,
        type date
    ),

    // Converte o numero. A regra e a mesma do olho humano: o separador
    // decimal e o que aparece por ultimo.
    ComValor = Table.AddColumn(
        ComData,
        "valor_convertido",
        each
            let
                Bruto = Text.Trim([valor]),
                TemVirgula = Text.Contains(Bruto, ","),
                TemPonto = Text.Contains(Bruto, "."),
                Limpo =
                    if TemVirgula and TemPonto then
                        if Text.PositionOf(Bruto, ",", Occurrence.Last)
                            > Text.PositionOf(Bruto, ".", Occurrence.Last)
                        then Text.Replace(Text.Replace(Bruto, ".", ""), ",", ".")
                        else Text.Replace(Bruto, ",", "")
                    else if TemVirgula then Text.Replace(Bruto, ",", ".")
                    else Bruto
            in
                try Number.FromText(Limpo, "en-US") otherwise null,
        type number
    ),

    SemConversaoFalha = Table.SelectRows(
        ComValor, each [data_convertida] <> null and [valor_convertido] <> null
    ),

    // Competencia derivada da data, nao do nome do arquivo. Se a conversao
    // tivesse errado o mes, isso apareceria na comparacao com o Python.
    ComCompetencia = Table.AddColumn(
        SemConversaoFalha,
        "competencia",
        each Date.ToText([data_convertida], [Format = "yyyy-MM"]),
        type text
    ),

    // O nome que vai para o relatorio vem do plano de contas, pela chave.
    // A grafia do arquivo serviu so para detectar o problema.
    ComPlano = Table.NestedJoin(
        ComCompetencia, {"codigo_conta"}, PlanoDeContas, {"codigo"}, "Plano", JoinKind.LeftOuter
    ),
    Expandida = Table.ExpandTableColumn(
        ComPlano, "Plano", {"nome", "natureza", "grupo"}, {"conta", "natureza", "grupo"}
    ),

    // Sinal contabil: receita soma, o resto subtrai.
    ComSinal = Table.AddColumn(
        Expandida,
        "valor_com_sinal",
        each if [natureza] = "receita" then [valor_convertido] else -[valor_convertido],
        type number
    ),

    Final = Table.SelectColumns(
        ComSinal,
        {
            "data_convertida", "competencia", "codigo_conta", "conta", "natureza",
            "grupo", "centro_custo", "valor_convertido", "valor_com_sinal", "documento"
        }
    ),

    Renomeada = Table.RenameColumns(
        Final, {{"data_convertida", "data"}, {"valor_convertido", "valor"}}
    ),

    Tipada = Table.TransformColumnTypes(
        Renomeada,
        {
            {"data", type date},
            {"competencia", type text},
            {"codigo_conta", type text},
            {"conta", type text},
            {"natureza", type text},
            {"grupo", type text},
            {"centro_custo", type text},
            {"valor", type number},
            {"valor_com_sinal", type number},
            {"documento", type text}
        }
    )
in
    Tipada
