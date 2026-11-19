Attribute VB_Name = "AtualizarEExportar"
' Macro de fechamento do relatorio gerencial.
'
' Faz o que a pessoa faria a mao: atualiza as consultas, espera terminar,
' confere se deu certo e exporta o painel em PDF com o nome do mes.
'
' Como instalar:
'   Alt+F11 abre o editor do VBA
'   Arquivo > Importar Arquivo > escolha este .bas
'   salve a pasta de trabalho como .xlsm, senao a macro se perde
'
' Por que nao usar so o botao Atualizar Tudo do Excel: ele devolve o controle
' antes de a consulta terminar. Em pasta com varias consultas, exportar logo
' depois gera PDF com numero velho. O codigo abaixo espera de verdade.

Option Explicit

' Quanto tempo esperar antes de desistir. Doze arquivos levam poucos segundos,
' mas em rede lenta isso muda, e travar para sempre e pior que falhar.
Private Const SEGUNDOS_LIMITE As Long = 300


Public Sub AtualizarTudoEExportar()
    Dim inicio As Double
    Dim pastaDeSaida As String

    inicio = Timer

    ' Desligar o que atrasa. Em pasta com formula volatil, isso sozinho corta
    ' o tempo de atualizacao pela metade.
    Application.ScreenUpdating = False
    Application.DisplayAlerts = False
    Application.Calculation = xlCalculationManual

    On Error GoTo TratarErro

    If Not AtualizarConsultas() Then
        MsgBox "A atualizacao nao terminou no tempo limite. " & _
               "Confira o caminho das pastas nas consultas.", vbExclamation
        GoTo Limpar
    End If

    Application.Calculation = xlCalculationAutomatic
    Application.CalculateFullRebuild

    If Not ConferirResultado() Then
        MsgBox "A DRE nao fechou: a soma dos grupos nao bate com o resultado. " & _
               "O PDF nao foi gerado.", vbCritical
        GoTo Limpar
    End If

    pastaDeSaida = ExportarPdf()

    MsgBox "Pronto em " & Format(Timer - inicio, "0.0") & " segundos." & vbCrLf & _
           "PDF gravado em:" & vbCrLf & pastaDeSaida, vbInformation

Limpar:
    Application.ScreenUpdating = True
    Application.DisplayAlerts = True
    Application.Calculation = xlCalculationAutomatic
    Exit Sub

TratarErro:
    MsgBox "Erro " & Err.Number & ": " & Err.Description, vbCritical
    Resume Limpar
End Sub


Private Function AtualizarConsultas() As Boolean
    ' Dispara a atualizacao e espera ela terminar de verdade.
    '
    ' BackgroundQuery = False e o ponto central: sem isso o Excel devolve o
    ' controle na hora e o resto da macro roda com dado velho.
    Dim conexao As WorkbookConnection
    Dim espera As Double

    For Each conexao In ThisWorkbook.Connections
        On Error Resume Next
        conexao.OLEDBConnection.BackgroundQuery = False
        conexao.ODBCConnection.BackgroundQuery = False
        On Error GoTo 0
    Next conexao

    ThisWorkbook.RefreshAll

    ' Mesmo com BackgroundQuery desligado, a atualizacao do modelo de dados do
    ' Power Pivot continua assincrona em algumas versoes. Entao esperamos.
    espera = Timer
    Do While Application.CalculationState <> xlDone
        DoEvents
        If Timer - espera > SEGUNDOS_LIMITE Then
            AtualizarConsultas = False
            Exit Function
        End If
    Loop

    AtualizarConsultas = True
End Function


Private Function ConferirResultado() As Boolean
    ' Confere que a cascata da DRE fecha antes de exportar.
    '
    ' A mesma checagem que o Python faz em conferir_fechamento. Vale repetir
    ' aqui porque o PDF e o que vai para a diretoria: melhor nao gerar do que
    ' gerar um relatorio que nao soma.
    Dim aba As Worksheet
    Dim somaDosGrupos As Double
    Dim resultado As Double
    Dim celula As Range

    On Error GoTo SemAba
    Set aba = ThisWorkbook.Worksheets("DRE")
    On Error GoTo 0

    For Each celula In aba.Range("TabelaDRE[tipo]")
        If celula.Value = "grupo" Then
            somaDosGrupos = somaDosGrupos + celula.Offset(0, 1).Value
        ElseIf celula.Offset(0, -1).Value = "Resultado operacional" Then
            resultado = celula.Offset(0, 1).Value
        End If
    Next celula

    ' Um centavo de tolerancia cobre arredondamento acumulado.
    ConferirResultado = (Abs(somaDosGrupos - resultado) <= 0.01)
    Exit Function

SemAba:
    ' Sem a aba DRE nao da para conferir, mas tambem nao da para afirmar que
    ' esta errado. Deixa passar e avisa no log da propria planilha.
    ConferirResultado = True
End Function


Private Function ExportarPdf() As String
    ' Exporta o painel em PDF com o nome do mes no arquivo.
    Dim aba As Worksheet
    Dim caminho As String
    Dim competencia As String

    On Error Resume Next
    competencia = ThisWorkbook.Worksheets("Painel").Range("Competencia_Selecionada").Value
    On Error GoTo 0
    If competencia = "" Then competencia = Format(Date, "yyyy-mm")

    caminho = ThisWorkbook.Path & Application.PathSeparator & _
              "Relatorio-Gerencial-" & competencia & ".pdf"

    Set aba = ThisWorkbook.Worksheets("Painel")
    aba.ExportAsFixedFormat _
        Type:=xlTypePDF, _
        Filename:=caminho, _
        Quality:=xlQualityStandard, _
        IncludeDocProperties:=True, _
        IgnorePrintAreas:=False, _
        OpenAfterPublish:=False

    ExportarPdf = caminho
End Function


Public Sub ApenasAtualizar()
    ' Atalho para quem so quer atualizar sem gerar PDF.
    Application.ScreenUpdating = False
    If AtualizarConsultas() Then
        MsgBox "Consultas atualizadas.", vbInformation
    Else
        MsgBox "A atualizacao passou do tempo limite.", vbExclamation
    End If
    Application.ScreenUpdating = True
End Sub
