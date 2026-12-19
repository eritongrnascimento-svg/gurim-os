#!/bin/bash
# Somente leitura. Roda dentro da raiz da imagem, sem servidor de áudio.
set -euo pipefail
falhar() { echo "ERRO de áudio: $*" >&2; exit 1; }
[[ $(dpkg-query -W -f='${db:Status-Status}' gurim-effects) == installed ]] || falhar "pacote ausente"
for pacote in easyeffects jamesdsp jdsp4linux; do
    [[ $(dpkg-query -W -f='${db:Status-Status}' "$pacote" 2>/dev/null || :) != installed ]] || falhar "$pacote instalado"
done
apps=$(flatpak list --system --app --columns=application)
for id in com.github.wwmm.easyeffects me.timschneeberger.jdsp4linux; do
    if grep -Fxq "$id" <<<"$apps"; then falhar "$id instalado"; fi
    [[ ! -e /etc/skel/.var/app/$id ]] || falhar "perfil antigo de $id"
done
for f in /etc/xdg/autostart/gurim-audio-efeitos.desktop /usr/libexec/gurim-audio-efeitos; do
    [[ ! -e $f ]] || falhar "arquivo antigo $f"
done
for cmd in gurim-effects pactl parec amixer pw-dump pw-loopback pw-cli; do
    command -v "$cmd" >/dev/null || falhar "falta $cmd"
done
test -s /usr/share/applications/io.github.gurim.Effects.desktop
cd /usr/lib/gurim-effects
test -x gurim-pipewire
test -s gurim-effects
python3 -B - <<'PY'
from pathlib import Path
import ctypes
from identidade import ICONE
from grafo import localizar, PLUGINS
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
import efeitos
assert ICONE.is_file()
for f in Path(".").glob("*.py"):
    compile(f.read_bytes(), str(f), "exec")
for lib in [Path("libgurim.so").resolve(), *(Path(localizar(n)) for n in PLUGINS)]:
    assert lib.is_relative_to(Path.cwd())
    if lib.name == "librnnoise.so":
        assert ctypes.CDLL(str(lib)).rnnoise_get_frame_size() == 480
        continue
    descriptor = ctypes.CDLL(str(lib)).ladspa_descriptor
    descriptor.restype = ctypes.c_void_p
    assert descriptor(0)
PY
echo "Gurim Effects conferido na imagem."
