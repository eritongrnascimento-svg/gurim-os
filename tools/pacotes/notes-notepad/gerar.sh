#!/bin/bash
# Gera os três .deb duas vezes e compara. Sem root. Uso: gerar.sh SAIDA   (fontes em apps/, ou na pasta de cima)
# As bibliotecas Python do NotePad vêm do ambiente do Bloco 0.2.6, já publicado, conferido pelo SHA-256.
set -euo pipefail; umask 022; export LC_ALL=C.UTF-8 SOURCE_DATE_EPOCH=1798300800
P=$(cd "$(dirname "$0")" && pwd); F=$(cd "$P/../../../apps" 2>/dev/null && pwd || true); [[ -d $F/gurim-notepad ]] || F=$(cd "$P/.." && pwd)
O=$(realpath -m "$1"); mkdir -p "$O"; cd "$O"; rm -rf r1 r2 fim
D=${GURIM_BLOCO_DEB:-$O/gurim-bloco_0.2.6_amd64.deb}
[[ -f $D ]] || curl -fsS -o "$D" https://eritongrnascimento-svg.github.io/gurim-apt/pool/main/g/gurim-bloco/gurim-bloco_0.2.6_amd64.deb
echo "935d813f090294c67949e2b3488b60fe9ab73f1292a4c13ac306f8c4d49d12a2  $D" | sha256sum -c --quiet
for r in 1 2; do mkdir -p r$r/{f,bruto,final}; for n in gurim-notepad gurim-notes gurim-bloco; do cp -r "$F/$n" r$r/f/; done; rm -f r$r/f/*/bibliotecas.lock; dpkg-deb -x "$D" r$r/b
  V=r$r/f/gurim-notepad/usr/lib/gurim-notepad/.venv; S=lib/python3.14/site-packages; mkdir -p $V/bin $V/$S
  cp -a r$r/b/usr/lib/gurim-bloco/.venv/pyvenv.cfg $V/; for p in python python3 python3.14; do cp -a r$r/b/usr/lib/gurim-bloco/.venv/bin/$p $V/bin/; done
  python3 -I -B "$P/bibliotecas.py" r$r/b/usr/lib/gurim-bloco/.venv/$S $V/$S
  find r$r/f -name __pycache__ -prune -exec rm -rf {} +
  chmod 755 r$r/f/*/DEBIAN; for f in r$r/f/*/DEBIAN/{preinst,postinst,prerm,postrm}; do [[ ! -f $f ]] || chmod 755 "$f"; done
  for n in gurim-notepad gurim-notes gurim-bloco; do dpkg-deb --root-owner-group -b r$r/f/$n r$r/bruto >/dev/null; bash "$P/acabar.sh" r$r/bruto/${n}_*.deb r$r/final; done
  (cd r$r/final; sha256sum *.deb > SHA256SUMS); done
for d in r1/final/*.deb; do n=$(basename "$d"); cmp "$d" "r2/final/$n" && echo "IDENTICO $n"; done > reproduzivel.txt; [[ $(wc -l < reproduzivel.txt) == 3 ]]
cp -r r1/final fim; rm -rf r1 r2; cat reproduzivel.txt fim/SHA256SUMS; lintian fim/*.deb || true; echo FIM_GERAR
