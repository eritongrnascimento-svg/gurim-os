#!/usr/bin/env bash
# Gurim OS — tema de sons "gurim" só com sons do Gurim (07/12): todo evento vem da gravação do canto
# (artwork/sons/canto-gurim-os.mp3) ou dos piados do site (Site Oficial Gurim OS/assets/sons, só leitura).
# Cobre também os eventos que o tema não tinha (vinham do "ocean" do Plasma) e tira a herança do ocean.
# Substitui o resultado do gerar-sons.py + sons-da-gravacao.sh + sons-de-notificacao.sh (os 6 recortes
# e os 4 sons do site continuam os mesmos).
# Uso: bash tools/sons-so-do-gurim.sh [pasta-do-tema]   (padrão: sistema/usr/share/sounds/gurim)
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
G=$P/artwork/sons/canto-gurim-os.mp3
S=$P/Site\ Oficial\ Gurim\ OS/assets/sons
T=${1:-$P/sistema/usr/share/sounds/gurim}
D=$T/stereo
mkdir -p "$D"

# recorte da gravação: nome início(s) duração(s) [volume LUFS]
canto() {
    local fim; fim=$(python3 -c "print($3 + 0.33 - 0.14)")
    ffmpeg -v error -y -ss "$(python3 -c "print(max(0, $2 - 0.08))")" -t "$(python3 -c "print($3 + 0.33)")" -i "$G" \
        -af "highpass=f=400,afade=t=in:d=0.015,afade=t=out:st=$fim:d=0.14,loudnorm=I=${4:--20}:TP=-4:LRA=7,aresample=48000" \
        -ac 2 -c:a libvorbis -q:a 6 "$D/$1.oga"
}
# som do site: arquivo nome volume [duração máxima]
site() {
    local dur; dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$S/$1")
    [[ -n ${4:-} ]] && dur=$(python3 -c "print(min($dur, $4))")
    ffmpeg -v error -y -t "$dur" -i "$S/$1" \
        -af "afade=t=in:d=0.01,afade=t=out:st=$(python3 -c "print(max(0, $dur - 0.12))"):d=0.12,loudnorm=I=$3:TP=-4:LRA=7,aresample=48000" \
        -ac 2 -c:a libvorbis -q:a 6 "$D/$2.oga"
}
igual() { local o=$1; shift; for n in "$@"; do cp "$D/$o.oga" "$D/$n.oga"; done; }

# --- sons do site (os mesmos de antes)
site piado-1.mp3          message-new-instant -20
site piado-2.mp3          dialog-information  -21
site piado-3.mp3          message-highlight   -20
site passarinho-canto.mp3 phone-incoming-call -18
site passarinho-canto.mp3 theme-demo          -20 6
site passarinho-canto.mp3 phone-outgoing-calling -22 4
igual message-highlight message-attention window-attention
igual dialog-information message audio-test-signal \
    audio-channel-front-center audio-channel-front-left audio-channel-front-right audio-channel-mono \
    audio-channel-rear-center audio-channel-rear-left audio-channel-rear-right \
    audio-channel-side-left audio-channel-side-right

# --- recortes da gravação que já existiam
canto dialog-warning      551.22 0.40
canto complete            325.76 1.02
canto device-added        467.02 0.78
canto device-removed      443.92 0.44
ffmpeg -v error -y -ss 7 -t 15 -i "$G" \
    -af "highpass=f=400,afade=t=in:d=0.3,afade=t=out:st=13.5:d=1.5,loudnorm=I=-18:TP=-3:LRA=9,aresample=48000" \
    -ac 2 -c:a libvorbis -q:a 6 "$D/alarm-clock-elapsed.oga"

# --- novos: frases bem isoladas da gravação (testes/sons/analisar.py) no lugar dos sons sintetizados
canto desktop-login            2.94 0.80
canto desktop-logout         438.74 0.90
canto dialog-question        449.78 0.86
canto dialog-error           472.48 0.46
canto dialog-error-serious   462.50 0.42
canto dialog-error-critical  432.18 0.88 -19
canto dialog-warning-auth    435.62 0.48
canto message-new-email      281.28 0.64
canto message-contact-in     464.36 0.44 -22
canto message-contact-out    460.26 0.46 -22
canto message-sent-instant   457.04 0.54 -22
canto bell-window-system     514.46 0.44 -22
canto battery-low            269.54 0.66
canto battery-caution        475.26 0.82 -19
canto battery-full           442.44 0.42
canto power-plug             447.64 0.48 -22
canto power-unplug           445.60 0.42 -22
canto network-connectivity-established 1.04 0.64 -22
canto network-connectivity-lost        478.04 0.44 -22
canto trash-empty            559.06 0.38 -22
canto screen-capture         464.36 0.20 -24
# cliques (volume, teclas): o começo de um piado curto, baixinho
canto audio-volume-change    442.44 0.12 -27
canto button-pressed         445.60 0.10 -28
canto button-pressed-modifier 447.64 0.10 -28

igual desktop-login   service-login
igual desktop-logout  service-logout
igual dialog-question window-question media-insert-request
igual dialog-error    suspend-error completion-fail outcome-failure complete-media-error game-over-loser
igual complete        completion-success outcome-success complete-media-burn game-over-winner \
                      completion-partial completion-rotation
igual dialog-warning  phone-outgoing-busy
igual bell-window-system bell
igual screen-capture  camera-shutter
igual button-pressed  onboard-key-feedback

cat > "$T/index.theme" <<'EOF'
[Sound Theme]
Name=Gurim
Name[pt_BR]=Gurim
Comment=Gurim OS sound theme: the gaturamo's song, recorded
Comment[pt_BR]=Sons do Gurim OS: o canto do gaturamo, gravado
Inherits=freedesktop
Directories=stereo
Example=theme-demo

[stereo]
OutputProfile=stereo
EOF
echo "Tema de sons do Gurim em $T ($(ls "$D" | wc -l) sons)"
