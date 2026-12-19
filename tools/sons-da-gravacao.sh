#!/usr/bin/env bash
# Gurim OS — troca 6 sons do tema "gurim" (sintetizado por tools/gerar-sons.py) por recortes da
# gravação de canto em artwork/sons/canto-gurim-os.mp3: frases curtas e inteiras, bem isoladas
# (achadas por testes/sons/analisar.py), e 15 s de canto contínuo para o alarme.
# Uso: bash tools/sons-da-gravacao.sh   (rodar depois do gerar-sons.py, se ele for rodado de novo)
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
F=$P/artwork/sons/canto-gurim-os.mp3
D=$P/sistema/usr/share/sounds/gurim/stereo
curto() {   # nome início(s) duração(s): 80 ms antes, 250 ms de cauda, volume de som do sistema
    local fim; fim=$(python3 -c "print($3 + 0.33 - 0.14)")
    ffmpeg -v error -y -ss "$(python3 -c "print(max(0, $2 - 0.08))")" -t "$(python3 -c "print($3 + 0.33)")" -i "$F" \
        -af "highpass=f=400,afade=t=in:d=0.015,afade=t=out:st=$fim:d=0.14,loudnorm=I=-20:TP=-4:LRA=7,aresample=48000" \
        -ac 2 -c:a libvorbis -q:a 6 "$D/$1.oga"
}
curto message-new-instant 452.36 0.46     # assobio limpo: notificação
curto dialog-warning      551.22 0.40     # três piados rápidos: aviso
curto complete            325.76 1.02     # duas notas descendo: tarefa concluída
curto device-added        467.02 0.78     # duas notas subindo: dispositivo conectado
curto device-removed      443.92 0.44     # assobio curto: dispositivo removido
ffmpeg -v error -y -ss 7 -t 15 -i "$F" \
    -af "highpass=f=400,afade=t=in:d=0.3,afade=t=out:st=13.5:d=1.5,loudnorm=I=-18:TP=-3:LRA=9,aresample=48000" \
    -ac 2 -c:a libvorbis -q:a 6 "$D/alarm-clock-elapsed.oga"   # alarme: 15 s de canto contínuo
echo "Sons da gravação em $D"
