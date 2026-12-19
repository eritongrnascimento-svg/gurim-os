#!/usr/bin/env bash
# Gurim OS — sons de notificação a partir dos piados do site (Site Oficial Gurim OS/assets/sons):
# só lê de lá (o site não é tocado) e grava no tema de sons "gurim" em .oga (o libcanberra não toca mp3).
#   piado-1          message-new-instant   mensagem nova (GurimZap, Telegram, Discord…)
#   piado-2          dialog-information    notificações do Plasma e dos apps
#   piado-3          message-highlight     menção / mensagem importante (e message-attention)
#   passarinho-canto phone-incoming-call   chamada recebida (15 s de canto)
# Uso: bash tools/sons-de-notificacao.sh   (rodar depois do gerar-sons.py e do sons-da-gravacao.sh)
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
S=$P/Site\ Oficial\ Gurim\ OS/assets/sons
D=$P/sistema/usr/share/sounds/gurim/stereo
converter() {   # origem destino volume(LUFS): cauda suave, volume de som do sistema, 48 kHz estéreo
    local dur; dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$S/$1")
    ffmpeg -v error -y -i "$S/$1" \
        -af "afade=t=in:d=0.01,afade=t=out:st=$(python3 -c "print(max(0, $dur - 0.12))"):d=0.12,loudnorm=I=$3:TP=-4:LRA=7,aresample=48000" \
        -ac 2 -c:a libvorbis -q:a 6 "$D/$2.oga"
}
converter piado-1.mp3 message-new-instant -20
converter piado-2.mp3 dialog-information -21
converter piado-3.mp3 message-highlight -20
cp "$D/message-highlight.oga" "$D/message-attention.oga"
converter passarinho-canto.mp3 phone-incoming-call -18
echo "Sons de notificação em $D"
