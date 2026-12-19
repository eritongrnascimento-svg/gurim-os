# Executado dentro do chroot. Gurim Teclado (substitui o OnLed).
#  - Serviço root que mantém a luz do teclado (LED do Scroll Lock) acesa, sem sudoers.
#    Padrão "seguir" (comportamento normal); o usuário liga "sempre acesa" nas boas-vindas
#    ou no Gurim Teclado (sem senha: polkit io.github.gurim.teclado).
#  - Atalhos gamer globais (kglobalaccel) e trava da tecla Windows durante jogos.
chmod 755 /usr/bin/gurim-teclado /usr/lib/gurim/gurim-teclado-led /usr/libexec/gurim-teclado-aplicar
chmod 644 /etc/gurim/teclado.json /etc/systemd/system/gurim-teclado.service \
          /usr/share/polkit-1/actions/io.github.gurim.teclado.policy /usr/share/kglobalaccel/gurim-teclado.desktop
systemctl enable gurim-teclado.service >/dev/null 2>&1
# Nada do OnLed antigo (sudoers com curinga inválido gera aviso a cada sudo)
rm -f /etc/sudoers.d/onled-teclado /etc/systemd/system/keyboard-led.service
echo "Gurim Teclado pronto"
