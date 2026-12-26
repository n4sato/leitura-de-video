# Configura a chave grátis do Gemini só no seu usuário do Windows.
# Rode você mesmo, numa janela do PowerShell (não pelo chat):
#   powershell -ExecutionPolicy Bypass -File "CAMINHO\configurar-gemini.ps1"
# A chave não aparece na tela, não vai para o chat e não fica em nenhum arquivo da skill.

Write-Host ""
Write-Host "1. Abra https://aistudio.google.com/apikey e clique em 'Create API key'."
Write-Host "2. Copie a chave e cole aqui embaixo (ela fica escondida)."
Write-Host ""
$seguro = Read-Host "Cole sua chave do Gemini e aperte Enter" -AsSecureString
$ponteiro = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($seguro)
try {
    $chave = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ponteiro).Trim()
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ponteiro)
}
if (-not $chave) {
    Write-Host "Nada foi colado. Nada mudou."
    exit 1
}
[Environment]::SetEnvironmentVariable("GEMINI_API_KEY", $chave, "User")
$env:GEMINI_API_KEY = $chave
Remove-Variable chave
Write-Host "Chave salva no seu usuario do Windows. Testando..."

$script = Join-Path $PSScriptRoot "ler_video.py"
if (Get-Command py -ErrorAction SilentlyContinue) {
    py -3 $script testar-chave
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    python $script testar-chave
} else {
    Write-Host "Nao achei o Python para testar. A chave foi salva mesmo assim."
}
Write-Host ""
Write-Host "Feche e abra o terminal e o Claude Code para a chave valer."
