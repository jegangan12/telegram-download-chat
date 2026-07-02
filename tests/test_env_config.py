"""Tests for loading Telegram API credentials from environment / .env files.

Credentials may be supplied via real environment variables or a ``.env`` file
(in the current working directory or the app directory) instead of writing them
into ``config.yml``. Real environment variables take precedence over ``.env``
files, and a ``.env`` in the current directory overrides one in the app dir.
"""

from __future__ import annotations

from telegram_download_chat.core.env_config import parse_dotenv, resolve_credentials


def test_parse_dotenv_basic_pairs():
    text = "TG_API_ID=12345\nTG_API_HASH=abcdef\n"
    assert parse_dotenv(text) == {"TG_API_ID": "12345", "TG_API_HASH": "abcdef"}


def test_parse_dotenv_ignores_comments_and_blanks():
    text = "# comment\n\n  \nTG_API_ID=12345\n# TG_API_HASH=should_be_ignored\n"
    assert parse_dotenv(text) == {"TG_API_ID": "12345"}


def test_parse_dotenv_strips_quotes_and_export_prefix():
    text = "export TG_API_HASH=\"quoted-hash\"\nTG_API_ID='678'\n"
    assert parse_dotenv(text) == {"TG_API_HASH": "quoted-hash", "TG_API_ID": "678"}


def test_resolve_credentials_from_real_environment():
    environ = {"TG_API_ID": "111", "TG_API_HASH": "deadbeef"}
    creds = resolve_credentials(environ=environ, search_paths=[])
    assert creds == {"api_id": "111", "api_hash": "deadbeef"}


def test_resolve_credentials_from_dotenv_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("TG_API_ID=222\nTG_API_HASH=cafef00d\n", encoding="utf-8")
    creds = resolve_credentials(environ={}, search_paths=[env_file])
    assert creds == {"api_id": "222", "api_hash": "cafef00d"}


def test_real_environment_overrides_dotenv(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("TG_API_ID=from_file\n", encoding="utf-8")
    creds = resolve_credentials(
        environ={"TG_API_ID": "from_env"}, search_paths=[env_file]
    )
    assert creds["api_id"] == "from_env"


def test_earlier_search_path_overrides_later(tmp_path):
    cwd_env = tmp_path / "cwd.env"
    app_env = tmp_path / "app.env"
    cwd_env.write_text("TG_API_HASH=cwd_value\n", encoding="utf-8")
    app_env.write_text("TG_API_HASH=app_value\n", encoding="utf-8")
    # search order = [cwd, app]; cwd wins
    creds = resolve_credentials(environ={}, search_paths=[cwd_env, app_env])
    assert creds["api_hash"] == "cwd_value"


def test_resolve_credentials_empty_when_nothing_set(tmp_path):
    missing = tmp_path / "nope.env"
    assert resolve_credentials(environ={}, search_paths=[missing]) == {}


def test_resolve_credentials_includes_proxy_and_phone():
    environ = {"TG_PROXY_URL": "socks5://host:1080", "TG_PHONE": "+100"}
    creds = resolve_credentials(environ=environ, search_paths=[])
    assert creds == {"proxy_url": "socks5://host:1080", "phone": "+100"}


def test_auth_overlays_env_over_config(monkeypatch):
    """Env credentials override placeholder values from config.yml."""
    from telegram_download_chat.core.auth import AuthMixin

    obj = AuthMixin()
    obj.config = {"settings": {"api_id": "YOUR_API_ID", "api_hash": "YOUR_API_HASH"}}
    monkeypatch.setenv("TG_API_ID", "999")
    monkeypatch.setenv("TG_API_HASH", "realhash")

    api_id, api_hash, phone, proxy_url = obj._resolve_api_credentials()
    assert api_id == "999"
    assert api_hash == "realhash"


def test_auth_falls_back_to_config_without_env(monkeypatch):
    """Without env / .env, config.yml values are used unchanged."""
    import telegram_download_chat.core.env_config as ec
    from telegram_download_chat.core.auth import AuthMixin

    monkeypatch.delenv("TG_API_ID", raising=False)
    monkeypatch.delenv("TG_API_HASH", raising=False)
    monkeypatch.setattr(ec, "dotenv_search_paths", lambda: [])

    obj = AuthMixin()
    obj.config = {"settings": {"api_id": "555", "api_hash": "confighash"}}
    api_id, api_hash, phone, proxy_url = obj._resolve_api_credentials()
    assert (api_id, api_hash) == ("555", "confighash")
