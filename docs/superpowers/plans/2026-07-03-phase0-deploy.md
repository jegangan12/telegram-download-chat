# Фаза 0: Развёртывание TgArchive на Mac - Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Развернуть существующий `telegram-download-chat` на MacBook пользователя в изолированном окружении, залогиниться в Telegram и подтвердить, что выгрузка одного приватного канала в JSON/TXT работает, а веб-интерфейс запускается.

**Architecture:** Изолированный venv на Python 3.13 через `uv` (система не трогается). Учётные данные и сессия живут в OS app-каталоге (`~/Library/Application Support/telegram-download-chat/`), вне репозитория. Git уже привязан к `origin/master`, работа в ветке `feature/tgarchive-search-safety`.

**Tech Stack:** Python 3.13, uv, Telethon, Streamlit, PySide6, PyYAML.

## Global Constraints

- ОС: macOS (Apple Silicon), Homebrew в `/opt/homebrew`.
- Python: 3.13 (НЕ 3.14 - нет колёс у PySide6/части зависимостей; НЕ трогаем системный Python).
- Секреты (`api_id`/`api_hash`, файл сессии) НИКОГДА не коммитятся; хранятся в OS app-каталоге вне репозитория.
- Git-личность: `jegangan12` / `jegangan12@users.noreply.github.com`.
- Трейлер коммитов: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.
- Некоторые шаги - human-in-the-loop (помечены **[ЧЕЛОВЕК]**): пользователь вводит `api_id`/`api_hash`, телефон, код, 2FA. Их нельзя автоматизировать.
- Рабочая директория: `/Users/evgenyganimar/Documents/ПРОГРАММИРОВАНИЕ (разработки)/telegram-download-chat-master`.

---

### Task 1: Изолированный venv на Python 3.13 + зависимости

**Files:**
- Create: `.venv/` (uv-managed, gitignored)

**Interfaces:**
- Produces: рабочий `.venv` с установленным пакетом `telegram_download_chat` в editable-режиме и всеми extras (`gui,web,export,proxy`); импорт `telethon`, `streamlit`, `PySide6` без ошибок.

> **Автоматизация:** всё Task 1 сворачивается в `bash scripts/setup_dev_env.sh`
> (создаёт venv на 3.13 через uv, ставит extras + pytest/black/isort и пишет
> `sitecustomize.py`-shim). Shim обязателен: проект лежит под кириллическим путём,
> из-за чего `site` не подхватывает editable-`.pth` и `import telegram_download_chat`
> падает; shim вычисляет `src` от своего `__file__` и добавляет в `sys.path`.
> Ниже - ручные шаги для понимания/отладки.

- [ ] **Step 1: Создать venv на Python 3.13 (uv сам скачает интерпретатор при отсутствии)**

Run:
```bash
cd "/Users/evgenyganimar/Documents/ПРОГРАММИРОВАНИЕ (разработки)/telegram-download-chat-master"
uv venv .venv --python 3.13
```
Expected: `Using CPython 3.13.x` + `Creating virtual environment at: .venv`. Если uv не смог скачать 3.13 - fallback: `uv venv .venv --python 3.11` (3.11.15 уже установлен).

- [ ] **Step 2: Установить пакет в editable-режиме со всеми extras**

Run:
```bash
uv pip install --python .venv/bin/python -e ".[gui,web,export,proxy]"
```
Expected: успешная сборка, в конце список установленных пакетов (telethon, streamlit, PySide6-Essentials, jinja2, reportlab, python-socks, PyYAML, qasync, psutil).

- [ ] **Step 3: Проверить, что ключевые импорты и CLI работают**

Run:
```bash
.venv/bin/python -c "import telethon, streamlit, PySide6, yaml; import telegram_download_chat; print('imports OK', telegram_download_chat.__name__)"
.venv/bin/python -m telegram_download_chat --help | head -5
```
Expected: `imports OK telegram_download_chat` и вывод справки CLI без трейсбека.

- [ ] **Step 4: Убедиться, что `.venv` и артефакты игнорируются git**

Run:
```bash
grep -qE '(^|/)\.venv' .gitignore && echo ".venv в .gitignore: OK" || echo "НУЖНО добавить .venv"
git status --porcelain | grep -E '\.venv|\.egg-info' && echo "ВНИМАНИЕ: артефакты видны git" || echo "чисто: артефакты не видны git"
```
Expected: `.venv в .gitignore: OK` и `чисто`. Если `.venv` не игнорируется - добавить строку `.venv/` в `.gitignore`.

- [ ] **Step 5: Commit (если правился .gitignore)**

```bash
git add .gitignore
git commit -m "chore: игнорировать .venv (Фаза 0 развёртывание)

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```
Если `.gitignore` не менялся - шаг пропустить.

---

### Task 2: API-данные пользователя через .env (реализовано)

Учётные данные задаются через `.env` (перекрывают `config.yml` и НЕ пишутся на
диск в `config.yml`). Поддержка добавлена: `core/env_config.py` +
`_resolve_api_credentials` в `auth.py`; переменные `TG_API_ID`, `TG_API_HASH`,
`TG_PHONE`, `TG_PROXY_URL`. Приоритет: окружение > `./.env` > `<app>/.env` >
`config.yml`. Шаблон - `.env.example` (сам `.env` в `.gitignore`).

**Files:**
- Create (человек): `.env` в корне репозитория (gitignored) ИЛИ `<app>/.env`
- Alt: `~/Library/Application Support/telegram-download-chat/config.yml` (вне репозитория)

**Interfaces:**
- Consumes: `env_config.resolve_credentials()` -> dict с `api_id`/`api_hash`/...
- Produces: рабочие креды, доступные `auth.connect()` при подключении.

- [ ] **Step 1 (человек): создать `.env` из шаблона и вписать креды**

```bash
cp .env.example .env
# затем вписать TG_API_ID и TG_API_HASH (с my.telegram.org/apps)
```

- [ ] **Step 2: проверить, что креды читаются**

```bash
.venv/bin/python -c "
from telegram_download_chat.core.env_config import resolve_credentials
c = resolve_credentials()
assert str(c.get('api_id','')).isdigit(), 'TG_API_ID не число/не задан'
assert len(str(c.get('api_hash',''))) >= 32, 'TG_API_HASH короткий/не задан'
print('creds OK: api_id задан, api_hash длиной', len(c['api_hash']))
"
```
Expected: `creds OK: ...`.

<details><summary>Альтернатива: старый способ через config.yml</summary>

- [ ] **Step 1: Создать app-каталоги и заготовку конфига**

Run:
```bash
.venv/bin/python -c "from telegram_download_chat.paths import ensure_app_dirs, get_default_config_path; ensure_app_dirs(); print(get_default_config_path())"
```
Expected: печатается путь `.../telegram-download-chat/config.yml`. Каталог создан.

- [ ] **Step 2: [ЧЕЛОВЕК] Получить api_id/api_hash и вписать в конфиг**

Пользователь заходит на https://my.telegram.org/apps, создаёт приложение, берёт `api_id` (число) и `api_hash` (строка). Затем сообщает их ассистенту ИЛИ вписывает сам. Ассистент записывает их в `config.yml` (ключи `settings.api_id`, `settings.api_hash`), сохраняя остальные дефолты из `get_default_config()`.

Пример итогового `config.yml`:
```yaml
settings:
  api_id: "12345678"
  api_hash: "0123456789abcdef0123456789abcdef"
  proxy_url: ""
  request_delay: 1
  max_retries: 5
presets: []
```

- [ ] **Step 3: Проверить, что конфиг читается и валиден**

Run:
```bash
.venv/bin/python -c "
from telegram_download_chat.paths import get_default_config_path
import yaml
c = yaml.safe_load(open(get_default_config_path()))
s = c.get('settings', {})
assert str(s.get('api_id','')).isdigit(), 'api_id должен быть числом'
assert len(str(s.get('api_hash',''))) >= 32, 'api_hash слишком короткий'
print('config OK: api_id заполнен, api_hash длиной', len(str(s['api_hash'])))
"
```
Expected: `config OK: ...`. Ассертов не срабатывает.

- [ ] **Step 4: Подтвердить, что конфиг вне репозитория (не попадёт в git)**

Run:
```bash
git -C "/Users/evgenyganimar/Documents/ПРОГРАММИРОВАНИЕ (разработки)/telegram-download-chat-master" status --porcelain | grep -i config.yml && echo "ВНИМАНИЕ: config виден git" || echo "OK: config вне репозитория"
```
Expected: `OK: config вне репозитория` (файл лежит в `~/Library/Application Support/...`, не в дереве репо).

</details>

---

### Task 3: Первый вход в Telegram (создание сессии)

**Files:**
- Create: `~/Library/Application Support/telegram-download-chat/session.session` (Telethon-сессия, вне репозитория)

**Interfaces:**
- Consumes: `core.auth.AuthMixin.connect(cli=True)` -> интерактивный вход.
- Produces: авторизованная сессия; повторный запуск не требует кода.

- [ ] **Step 1: [ЧЕЛОВЕК] Интерактивный вход через CLI**

Вход проще всего сделать штатным CLI-флоу (телефон -> код из Telegram -> при необходимости 2FA-пароль). Запуск с крошечным лимитом на «Saved Messages» только чтобы триггернуть логин:
```bash
.venv/bin/python -m telegram_download_chat me --limit 1
```
Expected: Telethon просит номер телефона, затем код (придёт в Telegram), затем 2FA-пароль (если включён). После успеха - создаётся `session.session` и скачивается 1 сообщение из «Saved Messages».

- [ ] **Step 2: Проверить, что сессия создана и авторизована**

Run:
```bash
.venv/bin/python -c "
from telegram_download_chat.paths import get_app_dir
p = get_app_dir() / 'session.session'
print('session exists:', p.exists(), p)
"
```
Expected: `session exists: True ...`.

- [ ] **Step 3: Проверить, что повторный запуск НЕ просит код (сессия переиспользуется)**

Run:
```bash
.venv/bin/python -m telegram_download_chat me --limit 1
```
Expected: сразу качает без запроса телефона/кода (использует сохранённую сессию).

- [ ] **Step 4: Подтвердить, что файл сессии вне репозитория**

Run:
```bash
git -C "/Users/evgenyganimar/Documents/ПРОГРАММИРОВАНИЕ (разработки)/telegram-download-chat-master" status --porcelain | grep -i session && echo "ВНИМАНИЕ: session виден git" || echo "OK: session вне репозитория"
```
Expected: `OK: session вне репозитория`.

---

### Task 4: Приёмка - выгрузка одного приватного канала в JSON/TXT

**Files:**
- Output (вне репозитория, в app-каталоге downloads): `<chat_name>/messages.json`, `<chat_name>/messages.txt`

**Interfaces:**
- Consumes: `python -m telegram_download_chat <chat> --limit N`.
- Produces: непустые `messages.json` (список dict с полями id/date/text) и `messages.txt`.

- [ ] **Step 1: [ЧЕЛОВЕК] Выбрать приватный канал, где пользователь состоит**

Пользователь называет идентификатор канала: `@username`, числовой id (для приватных - отрицательный id или ссылка-инвайт `https://t.me/+...`), или пересланное имя. Для списка своих подписок можно позже использовать веб/`iter_dialogs`; на этом шаге достаточно одного известного канала.

- [ ] **Step 2: Скачать первые сообщения канала (текст) с консервативным лимитом**

Run (подставить реальный идентификатор вместо `<CHANNEL>`):
```bash
.venv/bin/python -m telegram_download_chat "<CHANNEL>" --limit 50
```
Expected: лог `Fetched: ...`, затем сохранение в `.../downloads/<chat_name>/messages.json` и `messages.txt`. Печатается путь.

- [ ] **Step 3: Проверить, что JSON непустой и содержит текст**

Run:
```bash
.venv/bin/python -c "
from telegram_download_chat.paths import get_downloads_dir
import json, glob, os
files = glob.glob(str(get_downloads_dir() / '**' / 'messages.json'), recursive=True)
assert files, 'messages.json не найден'
newest = max(files, key=os.path.getmtime)
data = json.load(open(newest, encoding='utf-8'))
assert isinstance(data, list) and len(data) > 0, 'пустой архив'
withtext = [m for m in data if m.get('text')]
print(f'OK: {newest}')
print(f'сообщений: {len(data)}, с текстом: {len(withtext)}')
print('пример:', (withtext[0]['text'][:80] if withtext else '(нет текстовых)'))
"
```
Expected: `OK: ...`, число сообщений > 0.

- [ ] **Step 4: [ЧЕЛОВЕК] Если канал с защитой контента - проверить выгрузку медиа**

Если выбранный канал имеет включённую «защиту контента» (запрет сохранения) и в нём есть материалы, проверить, что медиа тоже выгружается:
```bash
.venv/bin/python -m telegram_download_chat "<CHANNEL>" --limit 20 --media
```
Expected: создаётся `<chat_name>/attachments/` с файлами. Если Telegram вернёт ошибку на защищённый контент - зафиксировать её дословно в заметке (это вход для доработки Фазы 2), но текстовая часть всё равно должна сохраниться.

---

### Task 5: Smoke-тест веб-интерфейса (Streamlit)

**Files:**
- Использует существующий `src/telegram_download_chat/web/main.py`

**Interfaces:**
- Consumes: `streamlit run` точки входа веб-интерфейса.
- Produces: локально поднятый веб на `localhost`, форма загрузки рендерится.

- [ ] **Step 1: Найти точку запуска веба**

Run:
```bash
.venv/bin/python -c "import telegram_download_chat.web.main as m; print(m.__file__)"
grep -rn "streamlit run\|def main" src/telegram_download_chat/web/__init__.py src/telegram_download_chat/web/main.py | head
```
Expected: печатается путь к `web/main.py`.

- [ ] **Step 2: Запустить веб в фоне и проверить, что порт слушается**

Run:
```bash
.venv/bin/streamlit run src/telegram_download_chat/web/main.py --server.headless true --server.port 8520 &
sleep 6
curl -sS -o /dev/null -w "HTTP %{http_code}\n" http://localhost:8520 || echo "порт не ответил"
```
Expected: `HTTP 200`. (Затем процесс можно остановить: `kill %1` или найти по порту.)

- [ ] **Step 3: [ЧЕЛОВЕК] Открыть в браузере и убедиться, что форма рендерится**

Открыть http://localhost:8520 - видна форма «Telegram Download Chat» с полем чата и кнопкой Download. Ошибок в консоли Streamlit нет.

- [ ] **Step 4: Остановить веб-процесс**

Run:
```bash
pkill -f "streamlit run.*web/main.py" && echo "остановлен" || echo "уже не запущен"
```

---

## Критерий приёмки Фазы 0

Выполнено, когда: `.venv` на Python 3.13 работает; конфиг с реальными `api_id`/`api_hash` валиден; пользователь залогинен и сессия переиспользуется без повторного кода; выгружен минимум один приватный канал в непустой `messages.json`/`messages.txt`; веб-интерфейс поднимается и отдаёт HTTP 200. Секреты (config/session) - вне репозитория и не в git.

## После Фазы 0

Фазы 1 (SQLite+FTS5 хранилище, поиск, веб-просмотрщик) и 2 (проверка членства, шифрование сессии, экран согласия, takeout) получат отдельные планы. Их код опирается на факты, которые мы узнаем здесь (работает ли выгрузка медиа из защищённого канала, объём каналов), поэтому пишем их после подтверждения Фазы 0.
