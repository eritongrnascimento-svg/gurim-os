#!/usr/bin/env bash
# Monta a entrada da build da ISO, no servidor, a partir de commits fixos do GitHub e dos pacotes aprovados.
#   montar-entrada.sh PASTA COMMIT_OS COMMIT_ILHA COMMIT_GPU VERSAO "NOME"
# O commit é o identificador completo (40 letras): o Git só aceita o conteúdo que bate com ele.
# Fora do Git e conferidos por SHA-256: ~/iso-insumos (INSUMOS.sha256) e os pacotes finais (SHA256SUMS).
set -euo pipefail
J=$(realpath -m -- "${1:?pasta}"); OS=${2:?commit gurim-os}; ILHA=${3:?commit gurim-shell}; GPU=${4:?commit GPU-PRO}; V=${5:?versão}; NOME=${6:?nome}
[[ $J == "$HOME"/build-iso/?* && ! -e $J/entrada ]] || { echo "use uma pasta nova em ~/build-iso/" >&2; exit 1; }
[[ $V =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "versão inválida" >&2; exit 1; }
INSUMOS=${INSUMOS:-$HOME/iso-insumos}; FINAIS=${FINAIS:-$HOME/pacotes-2212/final}; E=$J/entrada
(cd "$INSUMOS" && sha256sum -c --quiet INSUMOS.sha256)
(cd "$FINAIS" && sha256sum -c --quiet SHA256SUMS && [[ $(ls ./*.deb | wc -l) == $(wc -l < SHA256SUMS) ]])
mkdir -p "$E"
fonte() {   # fonte PASTA REPOSITORIO COMMIT
    [[ $3 =~ ^[0-9a-f]{40}$ ]] || { echo "$2: informe o commit completo" >&2; exit 1; }
    git init -q "$J/git-$1"; git -C "$J/git-$1" fetch -q --depth 1 "https://github.com/eritongrnascimento-svg/$2.git" "$3"
    [[ $(git -C "$J/git-$1" rev-parse FETCH_HEAD) == "$3" ]] || { echo "$2: commit diferente" >&2; exit 1; }
    mkdir "$E/$1"; git -C "$J/git-$1" archive "$3" | tar -x -C "$E/$1"; echo "$2 $3" >> "$J/FONTES.txt"
}
fonte os gurim-os "$OS"; fonte ilha gurim-shell "$ILHA"; fonte gpu-pro GPU-PRO "$GPU"
for d in temas/base terceiros pacotes-prontos; do
    [[ ! -e $E/os/$d ]] || { echo "$d já veio do Git" >&2; exit 1; }
    mkdir -p "$E/os/$(dirname "$d")"; cp -a "$INSUMOS/$d" "$E/os/$d"
done
cp "$FINAIS"/*.deb "$E/os/pacotes-prontos/"
repetidos=$(for d in "$E"/os/pacotes-prontos/*.deb; do dpkg-deb -f "$d" Package; done | sort | uniq -d)
[[ -z $repetidos ]] || { echo "pacote em duas versões: $repetidos" >&2; exit 1; }
printf '%s\n' "$V" > "$E/os/VERSION"; printf '%s\n' "$NOME" > "$E/os/NOME"; cp "$J/FONTES.txt" "$E/os/FONTES.txt"
(cd "$E" && find . -type f ! -name ENTRADA.sha256 -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > ENTRADA.sha256)
cat "$J/FONTES.txt"; echo "pacotes: $(ls "$E"/os/pacotes-prontos/*.deb | wc -l); arquivos: $(wc -l < "$E/ENTRADA.sha256"); $(du -sh "$E" | cut -f1)"
