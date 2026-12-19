# Executado dentro do chroot. Boot do sistema instalado sem esperas inúteis.
# Desktop não precisa esperar a rede para mostrar a tela de login; o cups-browsed
# (impressoras na rede) só quando o usuário pedir; a indexação do locate roda ociosa.
systemctl disable NetworkManager-wait-online.service cups-browsed.service > /dev/null 2>&1 || true
mkdir -p /etc/systemd/system/plocate-updatedb.service.d
cat > /etc/systemd/system/plocate-updatedb.service.d/gurim.conf <<'EOT'
[Service]
# Gurim OS: indexação sem atrapalhar jogo nem boot
Nice=19
IOSchedulingClass=idle
CPUSchedulingPolicy=idle
EOT
echo "Boot: sem espera de rede, cups-browsed sob demanda, locate em prioridade ociosa."
