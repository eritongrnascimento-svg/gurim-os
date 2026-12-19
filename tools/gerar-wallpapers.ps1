# Gera os wallpapers do Gurim OS em 3840x2160 em artwork/wallpapers/gerado/.
#   entardecer, vidro   cenas desenhadas (artwork/wallpapers/cenas.html, renderizadas pelo Edge)
#   foto                a foto do gaturamo ampliada com fundo desfocado (ImageMagick no WSL)
$projeto = Split-Path -Parent $PSScriptRoot
$edge = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
$html = "file:///" + ((Join-Path $projeto "artwork\wallpapers\cenas.html") -replace '\\','/')
$saida = Join-Path $projeto "artwork\wallpapers\gerado"
New-Item -ItemType Directory -Force $saida | Out-Null

$ErrorActionPreference = "Continue"   # o Edge escreve avisos no stderr
foreach ($v in "entardecer", "vidro") {
    $destino = Join-Path $saida "gurim-$v.png"
    Remove-Item $destino -ErrorAction SilentlyContinue
    & $edge --headless=new --hide-scrollbars --allow-file-access-from-files --force-device-scale-factor=1 `
        --virtual-time-budget=8000 --window-size=3840,2160 --screenshot="$destino" "$html`?v=$v" 2>$null | Out-Null
    Start-Sleep -Seconds 3
    if (-not (Test-Path $destino)) { throw "não gerou $destino" }
    Write-Host "gerado: gurim-$v.png"
}

# Foto: fundo = a própria foto ampliada e muito desfocada; pássaro ampliado com
# Lanczos + nitidez, recortado com máscara suave e colocado à direita.
$wsl = "/mnt/" + ($projeto.Substring(0,1).ToLower()) + ($projeto.Substring(2) -replace '\\','/')
wsl -- bash "$wsl/tools/gerar-wallpaper-foto.sh" "$wsl/artwork/fotos/gaturamo-foto.png" "$wsl/artwork/wallpapers/gerado/gurim-foto.png"
