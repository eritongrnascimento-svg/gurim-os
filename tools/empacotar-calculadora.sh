#!/usr/bin/env bash
# Gurim OS — monta o .deb da Gurim Calculadora para o gurim-apt (pacotes-prontos/gurim-calculadora_<versão>_all.deb).
# Uso: bash tools/empacotar-calculadora.sh      (sem sudo; versão = VERSAO do gurim-calculadora)
# Monta em $XDG_RUNTIME_DIR (o disco D não guarda dono/permissões). As bibliotecas comuns
# gurim_aparencia.py e gurim_motor.py ficam fora do pacote: já vêm em todo Gurim OS e são usadas por outros apps.
# Não declara Provides/Conflicts com o gnome-calculator: os dois podem ficar instalados juntos.
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
S=$P/sistema
V=$(sed -nE 's/^VERSAO = "([^"]+)"/\1/p' "$S/usr/bin/gurim-calculadora")
[[ -n $V ]] || { echo "VERSAO não encontrada em gurim-calculadora" >&2; exit 1; }
T=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/gurim-calculadora.XXXX"); trap 'rm -rf "$T"' EXIT
R=$T/gurim-calculadora
for f in usr/bin/gurim-calculadora:755 \
         usr/lib/gurim/gurim_calculadora_avaliador.py:644 usr/lib/gurim/gurim_calculadora_conversoes.py:644 \
         usr/lib/gurim/gurim_calculadora_financas.py:644 usr/lib/gurim/gurim_calculadora_grafico.py:644 \
         usr/lib/gurim/gurim_calculadora_datas.py:644 usr/lib/gurim/gurim_calculadora_estatistica.py:644 \
         usr/lib/gurim/gurim_calculadora_texto.py:644 usr/lib/gurim/gurim_calculadora_mat.py:644 \
         usr/lib/gurim/gurim_calculadora_ui.py:644 usr/lib/gurim/gurim_calculadora_paginas.py:644 \
         usr/share/applications/io.github.gurim.Calculadora.desktop:644 \
         usr/share/icons/hicolor/scalable/apps/gurim-calculadora.svg:644; do
    install -Dm"${f##*:}" "$S/${f%:*}" "$R/${f%:*}"
done
mkdir -p "$R/DEBIAN"
cat > "$R/DEBIAN/control" <<CTL
Package: gurim-calculadora
Version: $V
Section: math
Priority: optional
Architecture: all
Maintainer: Gurim OS <contato@gurimos.cloud>
Depends: python3, python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-pango-1.0
Recommends: qalc, fonts-jetbrains-mono
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Homepage: https://gurimos.cloud
Description: Gurim Calculadora — calculadora do Gurim OS com 27 modos
 Abre sempre no modo Padrão; o menu suspenso da barra troca o modo.
 Calculadoras: Padrão, Científica, Programador (bases e bits) e Datas (diferença, dias úteis com
 feriados nacionais, prazos e idade). Conversores: Moeda (pelo qalc, funciona sem internet),
 Comprimento, Área, Volume, Massa, Temperatura, Velocidade, Tempo, Dados, Pressão, Energia,
 Potência e Ângulo. Avançados: Estatística (com regressão linear), Financeira (juros, taxas,
 VPL/TIR, meta, inflação), Empréstimos (Price e SAC), Equações (2º grau, polinômios, sistemas
 lineares, qualquer equação), Matrizes (exatas, em fração), Probabilidade, Gráfico, Frações,
 Geometria e Cálculo (derivada, integral, limite).
 Histórico editável com busca, memória, frações, até 100 algarismos, colar inteligente, atalhos
 de teclado, vírgula decimal e contas exatas em decimal (0,1 + 0,2 = 0,3).
CTL
cat > "$R/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qf /usr/share/icons/hicolor || true
PI
chmod 755 "$R/DEBIAN/postinst"
mkdir -p "$P/pacotes-prontos"
dpkg-deb --root-owner-group -Zxz --build "$R" "$P/pacotes-prontos/gurim-calculadora_${V}_all.deb" >/dev/null
echo "pacotes-prontos/gurim-calculadora_${V}_all.deb"
