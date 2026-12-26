#!/bin/bash
# testar.sh notepad|notes [claro|escuro]: janela real numa tela Broadway, com HOME falsa. Nunca rodar os .py direto.
T=$(dirname "$(readlink -f "$0")"); Q=$1; TEMA=${2:-claro}; D=$(mktemp -d /tmp/notes-notepad.XXXX); mkdir -p "$D"/{run,c/gtk-3.0,d/icons/hicolor/scalable/apps,k,s,bin,Documentos}; chmod 700 "$D/run"
cp -r "$HOME"/.config/gtk-3.0/{window_decorations.css,assets} "$D/c/gtk-3.0/" 2>/dev/null; echo "@import 'window_decorations.css';" > "$D/c/gtk-3.0/gtk.css"
export HOME=$D XDG_RUNTIME_DIR=$D/run XDG_CONFIG_HOME=$D/c XDG_DATA_HOME=$D/d XDG_CACHE_HOME=$D/k XDG_STATE_HOME=$D/s PULSE_SERVER=unix:/nada \
  GDK_BACKEND=broadway BROADWAY_DISPLAY=:94 NO_AT_BRIDGE=1 GTK_USE_PORTAL=0 GURIM_TEMA=$TEMA PORTA=8794 PYTHONDONTWRITEBYTECODE=1 \
  GURIM_NOTEPAD_PYTHON=/usr/lib/gurim-notepad/.venv/bin/python ADESIVAS_ARQUIVO=$D/adesivas.json
unset WAYLAND_DISPLAY DISPLAY PIPEWIRE_REMOTE DBUS_SESSION_BUS_ADDRESS
cp "$T"/gurim-*/usr/share/icons/hicolor/scalable/apps/*.svg "$D/d/icons/hicolor/scalable/apps/"
printf '[Settings]\ngtk-theme-name=Breeze\ngtk-icon-theme-name=Gurim-Icones\ngtk-font-name=Inter 10\ngtk-decoration-layout=:minimize,maximize,close\ngtk-xft-dpi=98304\n' > "$D/c/gtk-3.0/settings.ini"
printf '#!/bin/sh\nexit 0\n' > "$D/bin/notify-send"; printf '#!/bin/sh\nexec /usr/bin/python3 "%s/gurim-notes/usr/lib/gurim-notes/gurim-notes" "$@"\n' "$T" > "$D/bin/gurim-notes"; chmod 755 "$D"/bin/*
[ "$TEMA" = escuro ] && sed -i "s|=Breeze$|=Breeze-Dark|" "$D/c/gtk-3.0/settings.ini"
export PATH=$D/bin:$PATH
broadwayd :94 >/dev/null 2>&1 & B=$!; sleep 1
timeout -k 3 170 dbus-run-session -- python3 -B "$T/testar_$Q.py" "$T" "$D" "$TEMA" > "$D/log" 2>&1; c=$?
grep -v "WARNING\|dbus-daemon\|SpiRegistry\|^$\|fusermount" "$D/log" | tail -60
kill $B; for p in $(pgrep -f "$D|$T/gurim-note"); do grep -qz "HOME=$D" /proc/$p/environ 2>/dev/null && kill $p; done
sleep .5; rm -rf "$D"; exit $c
