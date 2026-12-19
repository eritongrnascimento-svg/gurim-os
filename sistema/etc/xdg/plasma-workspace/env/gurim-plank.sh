# Gurim OS — o Plank só funciona na sessão X11. Na Wayland ele some da grade de apps e do menu
# (cópia do atalho com NoDisplay=true em ~/.local/share/applications); na X11 a cópia sai e ele aparece.
_gurim_plank=${XDG_DATA_HOME:-$HOME/.local/share}/applications/plank.desktop
if [ "$XDG_SESSION_TYPE" = wayland ] && [ -r /usr/share/applications/plank.desktop ]; then
    if [ ! -e "$_gurim_plank" ] || grep -q '^X-Gurim-Plank-Oculto=true' "$_gurim_plank"; then
        mkdir -p "${_gurim_plank%/*}"
        sed '/^NoDisplay=/d; /^\[Desktop Entry\]/a NoDisplay=true\nX-Gurim-Plank-Oculto=true' \
            /usr/share/applications/plank.desktop > "$_gurim_plank"
    fi
elif [ -e "$_gurim_plank" ] && grep -q '^X-Gurim-Plank-Oculto=true' "$_gurim_plank"; then
    rm -f "$_gurim_plank"
fi
unset _gurim_plank
