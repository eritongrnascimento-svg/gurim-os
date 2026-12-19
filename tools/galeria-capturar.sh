#!/usr/bin/env bash
# Gurim OS — fotografa a sessão live da VM de tools/galeria-vm.sh (sem root).
# O print é tirado dentro da VM (Spectacle) e copiado pelo qemu-guest-agent.
#
# Uso: bash tools/galeria-capturar.sh [nome...]   (sem nomes: a galeria inteira)
# Saída: dist/testes/galeria/<nome>.png
set -uo pipefail
PROJETO=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
TMP=$PROJETO/dist/testes/galeria-tmp
SAIDA=$PROJETO/dist/testes/galeria
QGA=$TMP/qga.sock; MON=$TMP/monitor.sock
mkdir -p "$SAIDA"

sessao() { python3 -I "$PROJETO/tools/qga.py" "$QGA" sessao "$1"; }
mon() { echo "$1" | socat - "UNIX-CONNECT:$MON" >/dev/null; }
tecla() { mon "sendkey $1"; sleep 0.2; }
abrir() { python3 -I "$PROJETO/tools/qga.py" "$QGA" iniciar "$1" >/dev/null; }
fechar() { sessao "pkill -f '$1'" >/dev/null; sleep 2; }
# foto <nome> [tecla]: com tecla, o print espera 3 s para a tecla abrir o menu antes
foto() {
    local atraso=0
    [[ -n ${2:-} ]] && atraso=3000
    sessao "rm -f /tmp/g.png" >/dev/null
    sessao "spectacle -b -n -f -d $atraso -o /tmp/g.png >/dev/null 2>&1" >/dev/null &
    if [[ -n ${2:-} ]]; then sleep 1; tecla "$2"; fi
    wait
    if python3 -I "$PROJETO/tools/qga.py" "$QGA" baixar /tmp/g.png "$SAIDA/$1.png" >/dev/null 2>&1 && [[ -s $SAIDA/$1.png ]]; then
        echo "captura: $1.png"
    else
        echo "sem captura: $1"
    fi
    [[ -n ${2:-} ]] && { tecla esc; sleep 1; }
}

preparar() {
    sessao "pkill -f gurim-welcome; kscreen-doctor output.Virtual-1.mode.1920x1080@60; mkdir -p ~/.config/gurim; touch ~/.config/gurim/forcar-efeitos; gurim-desempenho" >/dev/null
    sleep 8
}

cena() {
    case $1 in
        area-de-trabalho) foto "$1" ;;
        menu)             foto "$1" meta_l ;;
        dolphin)          abrir dolphin; sleep 10; foto "$1"; fechar dolphin ;;
        boas-vindas)      abrir gurim-welcome; sleep 10; foto "$1"; fechar gurim-welcome ;;
        loja)             abrir lume-store; sleep 25; foto "$1"; fechar lume-store ;;
        gurim-update)     abrir gurim-update; sleep 20; foto "$1"; fechar gurim-update ;;
        gurim-player)     abrir gurim-player; sleep 10; foto "$1"; fechar gurim-player ;;
        gurim-jogos)      abrir gurim-jogos; sleep 10; foto "$1"; fechar gurim-jogos ;;
        gurim-seguranca)  abrir gurim-seguranca; sleep 12; foto "$1"; fechar gurim-seguranca ;;
        sobre)            abrir gurim-sobre; sleep 8; foto "$1"; fechar gurim-sobre ;;
        terminal)         abrir "konsole -e bash -c 'fastfetch; exec bash'"; sleep 8; foto "$1"; fechar konsole ;;
        tema-claro)       sessao "gurim-tema claro" >/dev/null; sleep 12; foto "$1"
                          abrir dolphin; sleep 10; foto dolphin-claro; fechar dolphin
                          sessao "gurim-tema escuro" >/dev/null; sleep 10 ;;
        icones-gurim)     sessao "/usr/lib/x86_64-linux-gnu/libexec/plasma-changeicons Gurim-Icones" >/dev/null; sleep 6
                          foto icones-gurim-menu meta_l
                          abrir dolphin; sleep 10; foto icones-gurim-dolphin; fechar dolphin
                          sessao "/usr/lib/x86_64-linux-gnu/libexec/plasma-changeicons MacTahoe-dark" >/dev/null; sleep 4 ;;
        layout-gurim-11)  sessao "gurim-layout 11" >/dev/null; sleep 10; foto "$1"
                          sessao "gurim-layout mac" >/dev/null; sleep 8 ;;
        *) echo "cena desconhecida: $1" ;;
    esac
}

TODAS=(area-de-trabalho menu dolphin boas-vindas loja gurim-update gurim-player gurim-jogos gurim-seguranca
       sobre terminal tema-claro icones-gurim layout-gurim-11)
[[ -S $QGA ]] || { echo "VM não está rodando (sudo bash tools/galeria-vm.sh)"; exit 1; }
preparar
for c in "${@:-${TODAS[@]}}"; do cena "$c"; done
