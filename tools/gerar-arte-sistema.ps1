# Renderiza as artes do sistema (fundo transparente) para artwork/sistema/gerado/.
# Depois rode tools/gerar-arte-sistema.sh no WSL (ícones, animação de boot).
$projeto = Split-Path -Parent $PSScriptRoot
$edge = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
$html = "file:///" + ((Join-Path $projeto "artwork\sistema\marca.html") -replace '\\','/')
$saida = Join-Path $projeto "artwork\sistema\gerado"
New-Item -ItemType Directory -Force $saida | Out-Null

$alvos = @(
    @{ V = "plymouth"; Tam = "400,300";  Arq = "plymouth-marca.png" },
    @{ V = "greeter";  Tam = "420,110";  Arq = "greeter-logo.png" },
    @{ V = "logo";     Tam = "512,512";  Arq = "logo-512.png" }
)
foreach ($a in $alvos) {
    $destino = Join-Path $saida $a.Arq
    Remove-Item $destino -ErrorAction SilentlyContinue
    & $edge --headless=new --disable-gpu --hide-scrollbars --allow-file-access-from-files `
        --default-background-color=00000000 --virtual-time-budget=3000 `
        --window-size=$($a.Tam) --screenshot="$destino" "$html`?v=$($a.V)" 2>$null | Out-Null
    Start-Sleep -Seconds 2
    if (-not (Test-Path $destino)) { throw "não gerou $destino" }
    Write-Host "gerado: $($a.Arq)"
}
