# Executado dentro do chroot, depois de instalados todos os apps (APT e Flatpak).
# Tema de ícones "Gurim Ícones" e "Gurim Ícones Claro" (pasta Gurim-Icones: /usr/share/icons/Gurim é o CURSOR): ícones de apps no desenho da Gurim Store (quadrado
# azul-marinho, símbolo amarelo). O Gurim Ícones Claro é o padrão da ISO
# (etc/xdg/kdeglobals e temas globais); troca em Configurações > Aparência > Ícones. Idempotente: o gerador refaz a pasta inteira.
set -e
# os serviços gurim-icones (sistema e usuário) executam este script direto: precisa do +x
chmod 755 /usr/lib/gurim/gurim-icones-atualizar
env -u DISPLAY -u WAYLAND_DISPLAY python3 /usr/lib/gurim/gurim-gerar-icones /usr/share/icons
for t in Gurim-Icones Gurim-Icones-Claro; do
    [[ -f /usr/share/icons/$t/index.theme ]] || { echo "ERRO: tema de ícones $t não gerado"; exit 1; }
    gtk-update-icon-cache -q -f "/usr/share/icons/$t" 2>/dev/null || true
done
# App instalado depois (APT, Flatpak do sistema ou do usuário): o tema se refaz sozinho
systemctl enable gurim-icones.path >/dev/null 2>&1 || { echo "ERRO: gurim-icones.path não ativou"; exit 1; }
systemctl --global enable gurim-icones-usuario.path gurim-icones-usuario.service >/dev/null 2>&1 \
    || { echo "ERRO: gurim-icones-usuario não ativou"; exit 1; }
# a assinatura da build: o primeiro boot não refaz à toa
/usr/lib/gurim/gurim-icones-atualizar || true
# trava: o cursor do Gurim (/usr/share/icons/Gurim, hook 55) tem que continuar inteiro
[[ -f /usr/share/icons/Gurim/cursors/left_ptr ]] || { echo "ERRO: o cursor Gurim sumiu"; exit 1; }
