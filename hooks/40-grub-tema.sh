# Executado dentro do chroot. Tema e menu do GRUB do sistema INSTALADO.
# (O menu da ISO live fica em iso-overlay/boot/grub/grub.cfg.)
ORIGEM=/tmp/gurim/iso-overlay/boot/grub/themes/gurim
DESTINO=/boot/grub/themes/gurim

mkdir -p "$DESTINO"
cp "$ORIGEM"/*.png "$ORIGEM"/*.pf2 "$ORIGEM"/theme.txt "$DESTINO/"
sed -i 's/\r$//' "$DESTINO/theme.txt"
chmod 644 "$DESTINO"/*

# Menu visível por 5 s: com NVIDIA, poder escolher outro kernel ou o modo
# de recuperação sem precisar adivinhar a tecla certa salva o usuário.
cat > /etc/default/grub.d/60_gurim.cfg <<'EOF'
# Gurim OS — identidade do GRUB (gerado pelo build; não editar à mão)
GRUB_THEME=/boot/grub/themes/gurim/theme.txt
GRUB_TIMEOUT_STYLE=menu
GRUB_TIMEOUT=5
# fundo atrás do terminal: evita o retângulo preto enquanto o kernel carrega
GRUB_BACKGROUND=/boot/grub/themes/gurim/fundo.png
# resolução nativa do monitor; em máquina virtual, 1280x720 (1366 distorce na passagem ao kernel)
GRUB_GFXMODE=auto
if systemd-detect-virt -q --vm 2>/dev/null; then
    GRUB_GFXMODE=1280x720,1280x800,1024x768,auto
fi
EOF
echo "Tema GRUB instalado em $DESTINO"

# Boot rápido e limpo no sistema instalado: não espera TPM 2.0 sem driver e não mostra
# avisos de Secure Boot/certificados na tela (ficam no journalctl).
sed -i '/^GRUB_CMDLINE_LINUX_DEFAULT=/d' /etc/default/grub.d/60_gurim.cfg   # não duplica ao rodar sobre uma ISO Gurim
cat >> /etc/default/grub.d/60_gurim.cfg <<'EOT'
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash systemd.tpm2_wait=0 loglevel=3 rd.udev.log_level=3 systemd.show_status=auto vt.global_cursor_default=0"
EOT
