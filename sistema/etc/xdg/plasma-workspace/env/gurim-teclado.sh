# Gurim OS — na primeira sessão Plasma, o teclado segue o escolhido no
# instalador (/etc/default/keyboard; ABNT2 na sessão live). Depois disso vale
# o que o usuário configurar em Configurações > Teclado.
_gurim_kxkb=${XDG_CONFIG_HOME:-$HOME/.config}/kxkbrc
if [ ! -e "$_gurim_kxkb" ] && [ -r /etc/default/keyboard ] && command -v kwriteconfig6 >/dev/null; then
    . /etc/default/keyboard
    kwriteconfig6 --file kxkbrc --group Layout --key Use true
    kwriteconfig6 --file kxkbrc --group Layout --key LayoutList "${XKBLAYOUT:-br}"
    kwriteconfig6 --file kxkbrc --group Layout --key VariantList "${XKBVARIANT:-}"
    kwriteconfig6 --file kxkbrc --group Layout --key Model "${XKBMODEL:-abnt2}"
    [ -n "${XKBOPTIONS:-}" ] && kwriteconfig6 --file kxkbrc --group Layout --key Options "$XKBOPTIONS"
    unset XKBMODEL XKBLAYOUT XKBVARIANT XKBOPTIONS BACKSPACE
fi
unset _gurim_kxkb
