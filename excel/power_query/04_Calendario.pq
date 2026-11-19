// Tabela calendario.
//
// O Power Pivot precisa de uma tabela de datas continua e marcada como tal
// para a inteligencia de tempo funcionar. Sem ela, comparar com o mesmo mes
// do ano anterior nao funciona e as formulas de acumulado dao erro silencioso
// quando falta um dia na base.

let
    DataInicial = #date(2025, 1, 1),
    DataFinal = #date(2025, 12, 31),
    QuantidadeDeDias = Duration.Days(DataFinal - DataInicial) + 1,

    Lista = List.Dates(DataInicial, QuantidadeDeDias, #duration(1, 0, 0, 0)),
    Tabela = Table.FromList(Lista, Splitter.SplitByNothing(), {"data"}),
    ComTipo = Table.TransformColumnTypes(Tabela, {{"data", type date}}),

    ComAno = Table.AddColumn(ComTipo, "ano", each Date.Year([data]), Int64.Type),
    ComMes = Table.AddColumn(ComAno, "mes", each Date.Month([data]), Int64.Type),
    ComCompetencia = Table.AddColumn(
        ComMes, "competencia", each Date.ToText([data], [Format = "yyyy-MM"]), type text
    ),
    ComTrimestre = Table.AddColumn(
        ComCompetencia, "trimestre", each Date.QuarterOfYear([data]), Int64.Type
    ),
    ComNomeDoMes = Table.AddColumn(
        ComTrimestre,
        "nome_do_mes",
        each Date.ToText([data], [Format = "MMMM", Culture = "pt-BR"]),
        type text
    ),
    ComDiaDaSemana = Table.AddColumn(
        ComNomeDoMes, "dia_da_semana", each Date.DayOfWeek([data], Day.Monday), Int64.Type
    ),
    ComFimDeSemana = Table.AddColumn(
        ComDiaDaSemana, "fim_de_semana", each [dia_da_semana] >= 5, type logical
    )
in
    ComFimDeSemana
