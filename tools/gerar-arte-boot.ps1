# Gera as imagens de boot do Gurim OS a partir de artwork/boot/fundo-boot.html
#   - iso-overlay/boot/grub/themes/gurim/fundo.png  (1920x1080, GRUB)
#   - iso-overlay/isolinux/splash.png               (640x480, isolinux/BIOS)
# Depois rode tools/gerar-tema-grub.sh no WSL para fontes e peças do tema.
$ErrorActionPreference = "Stop"
$projeto = Split-Path -Parent $PSScriptRoot
$edge = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
$html = "file:///" + ((Join-Path $projeto "artwork\boot\fundo-boot.html") -replace '\\','/')

$alvos = @(
    @{ Saida = "iso-overlay\boot\grub\themes\gurim\fundo.png"; Tam = "1920,1080" },
    @{ Saida = "iso-overlay\isolinux\splash.png";              Tam = "640,480" }
)
foreach ($a in $alvos) {
    $destino = Join-Path $projeto $a.Saida
    New-Item -ItemType Directory -Force (Split-Path $destino) | Out-Null
    # O Edge escreve avisos inofensivos no stderr; não são erro
    $ErrorActionPreference = "Continue"
    & $edge --headless=new --disable-gpu --hide-scrollbars --allow-file-access-from-files `
        --virtual-time-budget=3000 --window-size=$($a.Tam) --screenshot="$destino" $html 2>$null | Out-Null
    Start-Sleep -Seconds 2
    $ErrorActionPreference = "Stop"
    if (-not (Test-Path $destino)) { throw "não gerou $destino" }
    Write-Host "gerado: $($a.Saida)"
}
