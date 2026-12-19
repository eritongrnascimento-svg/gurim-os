#!/bin/bash
# Gurim OS — remove os apps do Mint/Ubuntu que o Gurim já substituiu, sem quebrar o sistema.
#
# Uso (no terminal, na pasta onde o arquivo foi salvo):
#       sudo bash remover-apps-substituidos.sh              mostra a lista e pede confirmação
#       bash remover-apps-substituidos.sh --simular         só mostra o que faria (não precisa de senha)
#       sudo bash remover-apps-substituidos.sh --sim        remove sem perguntar
#
# Travas:
#  - um pacote só sai se o substituto do Gurim estiver instalado;
#  - antes de tudo, o apt simula a remoção: se tirar um pacote levaria junto qualquer outro que não está
#    na lista, aquele pacote FICA (e o motivo aparece);
#  - remoção comum (apt-get remove): nada de purge nem autoremove; as configurações ficam e dá para
#    voltar com "sudo apt install <pacote>";
#  - registro em /var/log/gurim-remover-substituidos.log.
set -u
export LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive

# pacote | substituto (pkg:<pacote> ou arq:<caminho>, todos precisam existir) | o que entra no lugar
TABELA='
mintupdate|pkg:gurim-update|Gurim Update
mintdrivers|pkg:gurim-update|Gurim Update (aba Drivers)
mintsources|pkg:gurim-update|Gurim Update (aba Fontes)
mint-mirrors|pkg:gurim-update|Gurim Update (aba Fontes)
mintsysadm|pkg:gurim-update arq:/etc/systemd/sleep.conf.d/90-gurim.conf|Gurim Update (aba Kernels)
mintinstall|pkg:gurim-store|Gurim Store
mintwelcome|arq:/usr/bin/gurim-welcome|Gurim Welcome
mintstick|pkg:gurim-pendrive|Gurim Pendrive
gnome-disk-utility|pkg:gurim-discos|Gurim Discos
xepub|pkg:gurim-leitor|Gurim Leitor
gwenview|pkg:gurim-fotos|Gurim Fotos
progamer|arq:/usr/bin/gurim-jogos|Gurim Jogos (modo jogo)
superlight|pkg:gurim-monitor|Gurim Monitor
clockenstein-clocks|pkg:gurim-agenda|Gurim Agenda
clockenstein-calendar|pkg:gurim-agenda|Gurim Agenda
clockenstein-notification-agent|pkg:gurim-agenda|Gurim Agenda
clockenstein-daemon|pkg:gurim-agenda|Gurim Agenda
'
# Nunca, mesmo que alguém ponha na tabela por engano
PROTEGIDOS=" plasma-desktop plasma-workspace kwin-wayland sddm dolphin konsole systemsettings apt dpkg sudo
 network-manager plasma-nm pipewire wireplumber linux-generic grub-efi-amd64 grub-pc shim-signed
 calamares live-installer mintsystem gurim-update gurim-store "

SIMULAR=0; PERGUNTAR=1
for a in "$@"; do
    case $a in
        --simular|-n) SIMULAR=1 ;;
        --sim|-y) PERGUNTAR=0 ;;
        -h|--help) sed -n '2,16p' "$0" 2>/dev/null | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Opção desconhecida: $a (use --simular ou --sim)"; exit 2 ;;
    esac
done
if [ "$SIMULAR" = 0 ] && [ "$(id -u)" -ne 0 ]; then
    echo "Rode com sudo (ou use --simular para só ver o que seria removido)."; exit 1
fi

LOG=/var/log/gurim-remover-substituidos.log
registrar() { [ "$SIMULAR" = 0 ] && echo "$(date '+%F %T') $*" >> "$LOG"; }
instalado() { [ "$(dpkg-query -W -f='${db:Status-Abbrev}' "$1" 2>/dev/null)" = "ii " ]; }

if [ -r /etc/os-release ]; then . /etc/os-release; fi
if [ "${ID:-}" != gurim ]; then
    echo "Este script é para o Gurim OS (este sistema é ${PRETTY_NAME:-desconhecido}). Nada foi feito."; exit 1
fi
if ! dpkg --audit >/dev/null 2>&1 || [ -n "$(dpkg --audit 2>/dev/null)" ]; then
    echo "O dpkg tem pacotes pela metade. Rode antes: sudo dpkg --configure -a"; exit 1
fi

# 1) Candidatos: instalados, com o substituto presente
candidatos=(); declare -A NO_LUGAR
pulados_sem_substituto=()
while IFS='|' read -r pac requisitos lugar; do
    [ -z "$pac" ] && continue
    instalado "$pac" || continue
    case " $PROTEGIDOS " in *" $pac "*) continue ;; esac
    ok=1
    for r in $requisitos; do
        case $r in
            pkg:*) instalado "${r#pkg:}" || ok=0 ;;
            arq:*) [ -e "${r#arq:}" ] || ok=0 ;;
        esac
    done
    if [ "$ok" = 1 ]; then candidatos+=("$pac"); NO_LUGAR[$pac]=$lugar
    else pulados_sem_substituto+=("$pac → falta o $lugar"); fi
done <<< "$TABELA"

if [ ${#candidatos[@]} -eq 0 ]; then
    echo "Nada a remover: os apps substituídos já saíram (ou o substituto ainda não está instalado)."
    for p in "${pulados_sem_substituto[@]}"; do echo "  fica: $p"; done
    exit 0
fi

# 2) Simulação: o que o apt removeria de fato
removidos_na_simulacao() {   # pacotes que o apt-get removeria (linhas "Remv nome ...")
    apt-get -s remove --no-auto-remove "$@" < /dev/null 2>/dev/null | sed -n 's/^Remv \([^ :]*\).*/\1/p' | sort -u
}
falhou_simulacao() { ! apt-get -s remove --no-auto-remove "$@" < /dev/null >/dev/null 2>&1; }

seguros=(); presos=()
for p in "${candidatos[@]}"; do
    if falhou_simulacao "$p"; then presos+=("$p (o apt não conseguiu simular)"); continue; fi
    extras=$(removidos_na_simulacao "$p" | grep -vx -e "$p" -e "$p:amd64" || true)
    # extras que também estão na lista podem sair juntos (ex.: as peças do Clockenstein)
    sobra=""
    for e in $extras; do
        dentro=0; for c in "${candidatos[@]}"; do [ "$e" = "$c" ] && dentro=1; done
        case " $PROTEGIDOS " in *" $e "*) dentro=0 ;; esac
        [ "$dentro" = 0 ] && sobra="$sobra $e"
    done
    if [ -n "$sobra" ]; then presos+=("$p (levaria junto:$sobra)"); else seguros+=("$p"); fi
done

if [ ${#seguros[@]} -gt 0 ]; then
    # conferência final com todos juntos
    total=$(removidos_na_simulacao "${seguros[@]}")
    for e in $total; do
        dentro=0; for c in "${seguros[@]}"; do [ "$e" = "$c" ] && dentro=1; done
        if [ "$dentro" = 0 ]; then
            echo "A simulação conjunta removeria também '$e', que não está na lista. Nada foi feito."
            registrar "abortado: $e fora da lista"; exit 1
        fi
    done
fi

echo "Apps do Mint/Ubuntu que o Gurim OS já substituiu:"
echo
for p in "${seguros[@]}"; do printf '  sai  %-34s → %s\n' "$p" "${NO_LUGAR[$p]}"; done
for p in "${presos[@]}"; do echo "  fica $p"; done
for p in "${pulados_sem_substituto[@]}"; do echo "  fica $p"; done
echo
if [ ${#seguros[@]} -eq 0 ]; then echo "Nada pode sair com segurança agora."; exit 0; fi
if [ "$SIMULAR" = 1 ]; then echo "(simulação: nada foi removido)"; exit 0; fi

if [ "$PERGUNTAR" = 1 ]; then
    resp=""
    if [ -r /dev/tty ]; then
        printf 'Remover os %d pacote(s) acima? As configurações ficam guardadas. [s/N] ' "${#seguros[@]}"
        read -r resp < /dev/tty
    fi
    case $resp in s|S|sim|Sim|SIM) ;; *) echo "Nada foi removido."; exit 0 ;; esac
fi

registrar "removendo: ${seguros[*]}"
if apt-get remove -y --no-auto-remove "${seguros[@]}" < /dev/null; then
    registrar "ok"
    echo
    echo "Pronto. Para voltar algum deles: sudo apt install <pacote>"
    command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
else
    registrar "erro do apt"; echo "O apt deu erro; nada além do que ele mostrou foi feito."; exit 1
fi
