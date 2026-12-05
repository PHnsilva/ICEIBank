param([Parameter(Mandatory=$true)][string]$Estado, [Parameter(Mandatory=$true)][string]$Titulo)
$Host.UI.RawUI.WindowTitle = $Titulo
$Host.UI.RawUI.BackgroundColor = 'Black'
$Host.UI.RawUI.ForegroundColor = 'White'
try {
    $buffer=$Host.UI.RawUI.BufferSize
    $buffer.Width=150; $buffer.Height=1000
    $Host.UI.RawUI.BufferSize=$buffer
    $janela=$Host.UI.RawUI.WindowSize
    $janela.Width=150; $janela.Height=42
    $Host.UI.RawUI.WindowSize=$janela
} catch {}
$anterior=''
while ($true) {
    if(Test-Path -LiteralPath $Estado) {
        $atual=Get-Content -LiteralPath $Estado -Raw -Encoding UTF8
        if($atual -ne $anterior) {
            Clear-Host
            Write-Host 'ICEIBank - Sprint 4 - execucao real em Docker' -ForegroundColor Cyan
            Write-Host 'PowerShell > Get-Date'
            Get-Date
            Write-Host $atual
            $anterior=$atual
        }
    }
    Start-Sleep -Milliseconds 150
}
