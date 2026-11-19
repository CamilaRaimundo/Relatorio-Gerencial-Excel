// Tabela de dimensao do plano de contas.
//
// Escrita como tabela literal e nao lida de arquivo de proposito: o plano e
// pequeno, muda pouco, e deixa-lo aqui faz a pasta de trabalho funcionar sem
// depender de mais um arquivo externo.
//
// A ordem das colunas segue o mesmo nome do modulo em Python, para que a
// comparacao entre os dois seja direta.

let
    Fonte = Table.FromRows(
        {
            {"3.01.001", "Venda de produtos", "receita", "Receita bruta", 1},
            {"3.01.002", "Venda de servicos", "receita", "Receita bruta", 1},
            {"3.02.001", "Devolucoes de venda", "deducao", "Deducoes", 2},
            {"3.02.002", "Impostos sobre venda", "deducao", "Deducoes", 2},
            {"4.01.001", "Custo da mercadoria vendida", "custo", "Custo", 4},
            {"4.01.002", "Frete sobre compra", "custo", "Custo", 4},
            {"5.01.001", "Folha de pagamento", "despesa", "Despesas com pessoal", 6},
            {"5.01.002", "Beneficios", "despesa", "Despesas com pessoal", 6},
            {"5.02.001", "Aluguel", "despesa", "Despesas administrativas", 7},
            {"5.02.002", "Energia e agua", "despesa", "Despesas administrativas", 7},
            {"5.02.003", "Software e licencas", "despesa", "Despesas administrativas", 7},
            {"5.03.001", "Marketing", "despesa", "Despesas comerciais", 8},
            {"5.03.002", "Comissao de vendas", "despesa", "Despesas comerciais", 8},
            {"5.04.001", "Frete sobre venda", "despesa", "Despesas logisticas", 9}
        },
        type table [
            codigo = text,
            nome = text,
            natureza = text,
            grupo = text,
            ordem_na_dre = Int64.Type
        ]
    )
in
    Fonte
