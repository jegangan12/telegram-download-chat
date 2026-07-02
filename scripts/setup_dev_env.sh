#!/usr/bin/env bash
# Reproducible dev environment for TgArchive.
#
# The project can live under a non-ASCII path (e.g. Cyrillic folder names),
# which breaks CPython's editable-install ``.pth`` handling: the recorded
# ``src`` directory silently fails to get added to ``sys.path`` and
# ``import telegram_download_chat`` fails. We create the venv with uv and drop a
# ``sitecustomize.py`` shim that recomputes ``src`` from its own location, so the
# package imports without any PYTHONPATH juggling.
#
# Usage:  bash scripts/setup_dev_env.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PY_VERSION="${TGARCHIVE_PY:-3.13}"
VENV="$ROOT/.venv"

echo ">> Creating venv at .venv (Python $PY_VERSION) via uv"
uv venv "$VENV" --python "$PY_VERSION" --clear

echo ">> Installing package with extras + test deps"
uv pip install --python "$VENV/bin/python" -e ".[gui,web,export,proxy]"
uv pip install --python "$VENV/bin/python" "pytest>=6.0" "pytest-asyncio>=0.21" black isort

SITE_PACKAGES="$("$VENV/bin/python" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
SHIM="$SITE_PACKAGES/sitecustomize.py"
echo ">> Writing editable-path shim: $SHIM"
cat > "$SHIM" <<'PY'
"""Dev-venv shim: make the editable ``src`` package importable under a
non-ASCII project path (see scripts/setup_dev_env.sh)."""

import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.abspath(os.path.join(_here, os.pardir, os.pardir, os.pardir, os.pardir))
_src = os.path.join(_root, "src")
if os.path.isdir(os.path.join(_src, "telegram_download_chat")) and _src not in sys.path:
    sys.path.insert(0, _src)
PY

echo ">> Verifying import"
"$VENV/bin/python" -c "import telegram_download_chat; print('OK: telegram_download_chat importable')"

echo ">> Done. Run the CLI with: .venv/bin/python -m telegram_download_chat --help"
