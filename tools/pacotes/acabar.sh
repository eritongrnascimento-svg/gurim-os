#!/usr/bin/env bash
# Acabamento igual para todos os .deb: copyright, changelog, md5sums e dependência do gurim-comum.
# Uso: acabar.sh PACOTE.deb SAIDA   (não altera o pacote de entrada)
set -euo pipefail
P=$(cd "$(dirname "$(readlink -f "$0")")" && pwd); D=$1; O=$2
n=$(dpkg-deb -f "$D" Package); v=$(dpkg-deb -f "$D" Version); a=$(dpkg-deb -f "$D" Architecture)
T=$(mktemp -d); trap 'rm -rf "${T:?}"' EXIT; R=$T/r; dpkg-deb -R "$D" "$R"; doc=$R/usr/share/doc/$n; mkdir -p "$doc"
if [[ -f $P/$n.changelog ]]; then
    head -1 "$P/$n.changelog" | grep -qF "$n ($v)" || { echo "$n: changelog não é da versão $v" >&2; exit 1; }
    rm -f "$doc"/changelog*; l=changelog.gz; [[ $v != *-* ]] || l=changelog.Debian.gz   # com revisão, o nome é outro
    gzip -9nc "$P/$n.changelog" > "$doc/$l"
fi
c=$P/$n.copyright; [[ -f $c ]] && cp "$c" "$doc/copyright"
[[ -f $doc/copyright ]] || sed "s/@NOME@/$n/" "$P/padrao.copyright" > "$doc/copyright"
if [[ $n != gurim-comum && $n != gurim-update ]] && grep -rqlE "gurim_aparencia|gurim_motor" "$R/usr" && ! grep -q "gurim-comum" "$R/DEBIAN/control"; then
    sed -i '/^Depends: /s/$/, gurim-comum/' "$R/DEBIAN/control"
    # Depends em mais de uma linha: põe no começo
    grep -qE '^Depends: .*, , gurim-comum' "$R/DEBIAN/control" && sed -i 's/^\(Depends: \)\(.*\), , gurim-comum$/\1gurim-comum, \2,/' "$R/DEBIAN/control"
    grep -qE '^Depends: .*,, gurim-comum' "$R/DEBIAN/control" && sed -i 's/^\(Depends: \)\(.*\),, gurim-comum$/\1gurim-comum, \2,/' "$R/DEBIAN/control"
fi
python3 - "$R/DEBIAN/control" <<'Y'
# campos numa linha só e descrição com até 79 colunas (lintian)
import sys, re, textwrap
p = sys.argv[1]; s = open(p, encoding="utf-8").read().rstrip("\n")
s = re.sub(r"(?m)^((?:Depends|Recommends|Suggests): .*(?:\n[ \t].*)+)", lambda m: re.sub(r"\n[ \t]+", " ", m[1]), s)
cab, sep, desc = s.partition("\nDescription: ")
l = desc.split("\n"); out = [l[0]]
for x in l[1:]:
    out += [x] if len(x) <= 79 else textwrap.wrap(x.strip(), 77, initial_indent=" ", subsequent_indent=" ")
open(p, "w", encoding="utf-8").write(cab + sep + "\n".join(out) + "\n")
Y
[[ ! -f $P/$n.lintian ]] || install -Dm644 "$P/$n.lintian" "$R/usr/share/lintian/overrides/$n"
rm -f "$R/usr/lib/$n/.venv/.gitignore"
for f in "$R"/usr/share/kio/servicemenus/*.desktop; do [[ ! -f $f ]] || chmod 755 "$f"; done   # o KIO exige o +x aqui
find "$R" -name __pycache__ -type d -prune -exec rm -rf {} +
find "$R" -path "$R/DEBIAN" -prune -o -type d -exec chmod 755 {} +; find "$R" -path "$R/DEBIAN" -prune -o -type f -exec chmod go-w {} +
chmod 644 "$doc/copyright" "$doc"/changelog*.gz 2>/dev/null || true
tam=$(find "$R" -path "$R/DEBIAN" -prune -o -type f -printf '%s\n' | awk '{t += int(($1 + 1023) / 1024)} END {print t + 0}')   # não depende do disco
sed -i '/^Installed-Size:/d' "$R/DEBIAN/control"; sed -i "/^Architecture:/a Installed-Size: $tam" "$R/DEBIAN/control"
(cd "$R"; find . -path ./DEBIAN -prune -o -type f -printf '%P\n' | LC_ALL=C sort | grep -vxFf <(sed 's|^/||' DEBIAN/conffiles 2>/dev/null; echo /) | tr '\n' '\0' | xargs -0 md5sum) > "$T/m"; mv "$T/m" "$R/DEBIAN/md5sums"; chmod 644 "$R/DEBIAN/md5sums" "$R/DEBIAN/control"
# A data é a da primeira entrada do changelog: a mesma fonte gera o mesmo arquivo, sem depender de quem chama.
if [[ -f $P/$n.changelog ]]; then q=$(sed -n 's/^ -- .*>  //p' "$P/$n.changelog" | head -1); [[ -n $q ]]; SOURCE_DATE_EPOCH=$(date -d "$q" +%s); fi
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-1797915600}; find "$R" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +   # mesma fonte, mesmo arquivo
dpkg-deb --root-owner-group -Zxz --build "$R" "$O/${n}_${v}_${a}.deb" >/dev/null; echo "${n}_${v}_${a}.deb"
