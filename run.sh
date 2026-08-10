#!/usr/bin/env bash
# Launch dislocker-gui from a source checkout.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="${ROOT}/src${PYTHONPATH:+:$PYTHONPATH}"
exec "${PYTHON:-python3}" -m dislocker_gui "$@"
