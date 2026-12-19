#!/bin/sh
set -eu

# Resolve o local do app mesmo se o lançador for chamado de outra pasta.
lancador=$(realpath -- "$0")
pasta=${lancador%/*}

exec /usr/bin/python3 -B "$pasta/gurim-effects" "$@"
