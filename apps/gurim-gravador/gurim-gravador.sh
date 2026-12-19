#!/usr/bin/env bash
set -euo pipefail
pasta=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
exec /usr/bin/python3 -B "$pasta/gurim-gravador" "$@"
