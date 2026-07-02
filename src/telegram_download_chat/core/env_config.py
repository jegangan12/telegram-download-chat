"""Load Telegram API credentials from environment variables or ``.env`` files.

Credentials can be supplied without ever writing them into ``config.yml``:
set environment variables or drop a ``.env`` file next to the project or in
the app directory. These are overlaid onto the config only at connection time
(see :mod:`telegram_download_chat.core.auth`) and are never persisted back to
disk.

Precedence, highest first:

1. real process environment (``os.environ``)
2. ``.env`` in the current working directory
3. ``.env`` in the app directory
4. ``config.yml`` (handled by the caller, not here)
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Iterable, Mapping, Optional

from ..paths import get_app_dir

# Environment variable -> ``settings`` key used across the codebase.
ENV_KEYS = {
    "TG_API_ID": "api_id",
    "TG_API_HASH": "api_hash",
    "TG_PROXY_URL": "proxy_url",
    "TG_PHONE": "phone",
}


def parse_dotenv(text: str) -> Dict[str, str]:
    """Parse ``.env`` text into a dict.

    Supports ``KEY=VALUE`` per line, an optional leading ``export``, ``#``
    comments, blank lines, and surrounding single/double quotes on the value.
    """
    result: Dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            result[key] = value
    return result


def _load_dotenv_file(path: Path) -> Dict[str, str]:
    try:
        return parse_dotenv(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return {}


def dotenv_search_paths() -> list[Path]:
    """Default ``.env`` locations, highest precedence first."""
    return [Path.cwd() / ".env", get_app_dir() / ".env"]


def resolve_credentials(
    environ: Optional[Mapping[str, str]] = None,
    search_paths: Optional[Iterable[Path]] = None,
) -> Dict[str, str]:
    """Return credential ``settings`` overrides found in env / ``.env`` files.

    Only keys that are actually set (non-empty) are included, so the result can
    be safely overlaid onto config with ``config_value or creds.get(key)``.

    Args:
        environ: mapping to read real environment variables from; defaults to
            ``os.environ``. Injectable for tests.
        search_paths: ``.env`` file paths, highest precedence first; defaults to
            :func:`dotenv_search_paths`. Injectable for tests.
    """
    environ = os.environ if environ is None else environ
    paths = dotenv_search_paths() if search_paths is None else list(search_paths)

    # Merge .env files so that an earlier path overrides a later one.
    dotenv_values: Dict[str, str] = {}
    for path in reversed(paths):
        dotenv_values.update(_load_dotenv_file(Path(path)))

    creds: Dict[str, str] = {}
    for env_key, cfg_key in ENV_KEYS.items():
        value = environ.get(env_key) or dotenv_values.get(env_key)
        if value:
            creds[cfg_key] = value
    return creds
