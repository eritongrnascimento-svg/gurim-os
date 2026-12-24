#!/usr/bin/env bash
# Confere a sintaxe de todos os scripts do projeto (bash e Python) e procura BOM/CRLF.
# Uso: wsl -- bash tools/verificar-scripts.sh
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
cd "$P" || exit 1
falhas=0
bash_scripts=(build.sh hooks/*.sh tools/*.sh apps/progamer/build-deb.sh
              sistema/usr/bin/gurim-dock sistema/usr/bin/gurim-desempenho sistema/usr/lib/gurim/betterblur-guarda sistema/usr/lib/gurim/gurim-store-identidade
              sistema/etc/xdg/plasma-workspace/env/gurim-teclado.sh
              sistema/usr/bin/gurim-resolucao-vm sistema/usr/bin/gurim-tema sistema/usr/bin/gurim-converter sistema/usr/bin/gurim-papel-de-parede sistema/usr/libexec/gurim-update-instalar
              sistema/usr/libexec/gurim-welcome-instalar
              sistema/usr/bin/gurim-gpu sistema/usr/libexec/gurim-audio-efeitos
              sistema-live/usr/bin/gurim-instalar sistema-live/usr/lib/gurim/calamares/efi
              sistema-live/usr/lib/gurim/calamares/finalizar sistema/usr/sbin/gurim-atualizar-sistema)
for f in "${bash_scripts[@]}"; do
    bash -n "$f" || { echo "FALHA: $f"; falhas=$((falhas + 1)); }
done
for f in sistema/usr/bin/gurim-smart sistema/usr/lib/gurim/gurim_smart_servico.py sistema/usr/libexec/gurim-update-inicializacao sistema/usr/lib/gurim/gurim_drivers_aba.py sistema/usr/libexec/gurim-update-avisar sistema/usr/lib/gurim/gurim_boot.py sistema/usr/libexec/gurim-seguranca-boot sistema/usr/libexec/gurim-seguranca-boot-ler sistema/usr/bin/gurim-archive sistema/usr/lib/gurim/gurim_archive_motor.py sistema/usr/lib/gurim/gurim_archive_formatos.py sistema/usr/lib/gurim/gurim_archive_dialogos.py sistema/usr/bin/gurim-player sistema/usr/bin/gurim-monitor sistema/usr/lib/gurim/gurim-otimizador sistema/usr/lib/gurim/gurim_otimizador.py sistema/usr/lib/gurim/gurim_otimizador_sinais.py sistema/usr/lib/gurim/gurim_monitor_dados.py sistema/usr/lib/gurim/gurim_monitor_graficos.py sistema/usr/lib/gurim/gurim_monitor_ui.py sistema/usr/lib/gurim/gurim_monitor_otimizador.py sistema/usr/bin/gurim-pdf sistema/usr/lib/gurim/gurim_pdf_doc.py sistema/usr/lib/gurim/gurim_pdf_vista.py sistema/usr/bin/gurim-calculadora sistema/usr/lib/gurim/gurim_calculadora_avaliador.py sistema/usr/lib/gurim/gurim_calculadora_conversoes.py sistema/usr/lib/gurim/gurim_calculadora_financas.py sistema/usr/lib/gurim/gurim_calculadora_grafico.py sistema/usr/lib/gurim/gurim_calculadora_datas.py sistema/usr/lib/gurim/gurim_calculadora_estatistica.py sistema/usr/lib/gurim/gurim_calculadora_texto.py sistema/usr/lib/gurim/gurim_calculadora_mat.py sistema/usr/lib/gurim/gurim_calculadora_ui.py sistema/usr/lib/gurim/gurim_calculadora_paginas.py sistema/usr/bin/gurim-agenda sistema/usr/lib/gurim/gurim_agenda_dados.py sistema/usr/lib/gurim/gurim_agenda_servico.py sistema/usr/lib/gurim/gurim_agenda_ui.py sistema/usr/lib/gurim/gurim_agenda_calendario.py sistema/usr/lib/gurim/gurim_agenda_paginas.py sistema/usr/lib/gurim/gurim_limpeza_aba.py sistema/usr/libexec/gurim-update-limpeza sistema/usr/lib/gurim/gurim_player_servicos.py sistema/usr/bin/gurim-sobre sistema/usr/bin/gurim-update sistema/usr/bin/gurim-welcome tools/gerar-tema-glass.py tools/gerar-tema-plasma.py sistema/usr/bin/gurim-layout sistema/usr/lib/gurim/gurim_layout.py \
         sistema/usr/bin/gurim-jogos sistema/usr/lib/gurim/gurim-nucleos sistema/usr/lib/gurim/gurim_gaming.py sistema/usr/lib/gurim/gurim_proton_ntfs.py \
         sistema/usr/lib/gurim/corrigir-kirigami sistema/usr/bin/gurim-seguranca sistema/usr/lib/gurim/gurim_seguranca.py \
         sistema/usr/libexec/gurim-seguranca-auxiliar sistema/usr/lib/gurim/gurim-drawer-botao; do
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" "$f" \
        || { echo "FALHA: $f"; falhas=$((falhas + 1)); }
done
# Calamares: YAML válido em toda a configuração e no branding
python3 - <<'PYV' || falhas=$((falhas + 1))
import glob, sys, yaml
ruins = []
for f in glob.glob("sistema-live/etc/calamares/**/*.conf", recursive=True) + ["sistema-live/usr/share/calamares/branding/gurim/branding.desc"]:
    try:
        yaml.safe_load(open(f, encoding="utf-8"))
    except Exception as e:
        ruins.append(f"{f}: {e}")
print("\n".join(ruins) or "Calamares: YAML ok")
sys.exit(1 if ruins else 0)
PYV
for f in sistema/usr/share/gurim/update/apps.json sistema/usr/share/gurim/welcome/itens.json sistema/usr/share/plasma/layout-templates/org.gurim.desktop/metadata.json sistema/usr/share/plasma/plasmoids/org.gurim.menu/metadata.json; do
    python3 -c "import json,sys; json.load(open(sys.argv[1]))" "$f" || { echo "FALHA: $f"; falhas=$((falhas + 1)); }
done
grep -lrI $'\r' hooks config build.sh tools/*.sh sistema apps 2>/dev/null | grep -v '\.png$' | sed 's/^/AVISO CRLF: /'
for f in $(grep -rlI $'^\xEF\xBB\xBF' hooks config build.sh tools sistema apps 2>/dev/null); do
    echo "FALHA BOM: $f"; falhas=$((falhas + 1))
done
python3 -I tools/conferir-nomes-repetidos.py sistema sistema-live apps apps-colaborador || falhas=$((falhas + 1))
echo "verificação concluída: $falhas falha(s)"
exit $falhas
