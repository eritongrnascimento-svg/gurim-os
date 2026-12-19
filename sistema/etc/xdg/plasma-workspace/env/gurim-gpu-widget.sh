# Gurim OS — antes do plasmashell subir:
#  * widgets de GPU que apontam para uma placa que não existe mais (o número gpu/gpuN segue
#    /sys/class/drm/cardN e muda com atualização ou kernel) passam para a placa que existe;
#  * painéis e áreas de trabalho presos numa tela que não existe (monitor desligado ou trocado)
#    voltam ao monitor principal; as regras do KWin do Gurim entram na lista do usuário.
if command -v gurim-layout >/dev/null 2>&1; then
    gurim-layout --consertar-gpu --consertar-monitores >/dev/null 2>&1 || true
fi
