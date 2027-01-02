# Gurim OS — antes de a Ilha abrir: os ajustes dela no Plasma são os do Plasma, e não os do Gurim Desktop.
[ -x /usr/lib/gurim/gurim-ilha-por-desktop ] && /usr/lib/gurim/gurim-ilha-por-desktop plasma >/dev/null 2>&1 || true
