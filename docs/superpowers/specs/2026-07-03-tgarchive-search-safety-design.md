# TgArchive: локальный архив приватных каналов с поиском и слоем безопасности

- Дата: 2026-07-03
- Статус: согласовано, готово к планированию
- Владелец: Евгений Ганимар
- Репозиторий: https://github.com/jegangan12/telegram-download-chat
- Базируется на существующем `telegram-download-chat` (достраиваем, не переписываем)

## 1. Цель и главная задача

Дать возможность **безопасно для аккаунта** скачивать **текст сообщений и материалы**
(файлы, видео, PDF) из **приватных каналов**, где пользователь состоит, **включая
каналы с включённой защитой контента** («Restrict saving content» / запрет
пересылки и сохранения), и хранить всё локально на Mac с **полнотекстовым поиском**
и просмотром оффлайн.

Приоритет ценности: **текст - основа архива и поиска; медиа - приложение к тексту**.
Даже без загрузки медиа пользователь получает полный текстовый архив с поиском.

Технический факт (проверяется в Фазе 0/1): у каналов с защитой контента официальный
клиент прячет кнопки «сохранить/переслать», но через MTProto (Telethon) легитимный
участник обычно может выгрузить и текст, и медиа. Существующий пайплайн `--media`
это делает; при выгрузке из защищённого канала это подтверждается на реальном канале.

## 2. Границы

**Делает:** аутентификация через официальный MTProto API; скачивание текста и медиа
доступных пользователю приватных каналов; локальное хранение в JSON/TXT + SQLite;
полнотекстовый поиск и просмотр; инкрементальная докачка.

**Не делает:** не публикует и не пересылает контент обратно в Telegram; не работает
с каналами, где пользователь не состоит (проверка членства); не передаёт учётные
данные или контент на сторонние серверы. Всё остаётся на машине пользователя.

## 3. Стратегия: достраиваем существующий репозиторий

Репозиторий уже реализует ~70% исходного ТЗ (auth, fetcher с FloodWait/resume,
экспорт TXT/JSON/HTML/PDF, загрузка медиа с параллельной докачкой, CLI/GUI/Web/MCP,
список диалогов через `iter_dialogs`). Мы **переиспользуем зрелое ядро** и добавляем
недостающее изолированными модулями.

### Не трогаем (переиспользуем как есть)
`core/auth.py`, `core/download.py`, `core/media.py` (включая `core/fast_download.py`),
`core/messages.py`, `core/render.py`, CLI.

### Новые изолированные модули

| Модуль | Задача | Зависимости |
|---|---|---|
| `core/storage.py` | Схема SQLite + FTS5; `ingest_json()`, `upsert_channel()`, `update_last_msg_id()`, `reindex()` | `sqlite3` (stdlib) |
| `core/search.py` | `search(query, channel?, date_from?, date_to?, sender?, limit)` с bm25-ранжированием и `snippet()` подсветкой | `storage` |
| `core/membership.py` | `ensure_member(client, entity)` через `get_permissions`; отказ для чужих каналов | Telethon |
| `core/session_crypto.py` | Шифрование файла сессии: ключ из пароля (scrypt/PBKDF2) + Fernet; прозрачная расшифровка при старте | `cryptography` |
| `core/consent.py` | Флаг «согласие принято» в конфиге + текст экрана первого запуска | конфиг |
| `web/` (доработка) | Вкладки «Поиск» и «Мои архивы»; экран согласия при 1-м запуске; дружелюбные ошибки | `search`, `storage` |

## 4. Хранилище: вариант A (индексация JSON после выгрузки)

Пайплайн загрузки не меняется. БД - **производный поисковый индекс**, пересобираемый
из `messages.json` в любой момент.

- После загрузки команда автоматически вызывает `storage.ingest_json(<messages.json>)`.
- Отдельная CLI-команда/кнопка «Переиндексировать» пересобирает БД из всех JSON.
- Инкрементальная докачка использует существующий `since_id` + `last_msg_id` (в БД).

### Схема БД (из исходного ТЗ + расширение под медиа)

```sql
CREATE TABLE IF NOT EXISTS channels (
    id           INTEGER PRIMARY KEY,       -- Telegram peer id
    username     TEXT,
    title        TEXT,
    type         TEXT,                       -- channel / group / chat
    added_at     TEXT DEFAULT (datetime('now')),
    last_msg_id  INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS senders (
    id           INTEGER PRIMARY KEY,
    display_name TEXT
);

CREATE TABLE IF NOT EXISTS messages (
    id           INTEGER NOT NULL,
    channel_id   INTEGER NOT NULL,
    sender_id    INTEGER,
    date         TEXT,                        -- ISO 8601, UTC
    text         TEXT,
    reply_to     INTEGER,
    raw_json     TEXT,
    PRIMARY KEY (channel_id, id),
    FOREIGN KEY (channel_id) REFERENCES channels(id),
    FOREIGN KEY (sender_id)  REFERENCES senders(id)
);

CREATE INDEX IF NOT EXISTS idx_messages_date    ON messages(date);
CREATE INDEX IF NOT EXISTS idx_messages_channel ON messages(channel_id);

-- Расширение под медиа: материалы привязаны к сообщению
CREATE TABLE IF NOT EXISTS attachments (
    channel_id INTEGER NOT NULL,
    msg_id     INTEGER NOT NULL,
    path       TEXT NOT NULL,                 -- относительный путь к файлу
    kind       TEXT,                          -- photo/video/document/audio/...
    PRIMARY KEY (channel_id, msg_id, path),
    FOREIGN KEY (channel_id, msg_id) REFERENCES messages(channel_id, id)
);

CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
    text,
    content='messages',
    content_rowid='rowid',
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
    INSERT INTO messages_fts(rowid, text) VALUES (new.rowid, new.text);
END;
CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, text) VALUES('delete', old.rowid, old.text);
END;
CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE ON messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, text) VALUES('delete', old.rowid, old.text);
    INSERT INTO messages_fts(rowid, text) VALUES (new.rowid, new.text);
END;
```

Поиск (подсветка + ранжирование):

```sql
SELECT m.channel_id, m.id, m.date,
       snippet(messages_fts, 0, '[', ']', '…', 12) AS excerpt
FROM messages_fts
JOIN messages m ON m.rowid = messages_fts.rowid
WHERE messages_fts MATCH ?
ORDER BY bm25(messages_fts)
LIMIT 50;
```

Токенайзер `unicode61 remove_diacritics 2` корректно работает с русским. Морфология
(«обучение» по «обучать») - за рамками MVP.

Ingest читает `attachment_path` из каждого сообщения JSON (это поле уже проставляется
существующим пайплайном медиа и для комментариев) и пишет строки в `attachments`.

## 5. Поток данных

```
1. Выбор канала (веб: список подписок через iter_dialogs)
2. membership.ensure_member()      -> не состоишь -> понятный отказ
3. download.download_chat()        -> текст (+ resume since_id, FloodWait, takeout)
4. messages.save_messages()        -> messages.json (текст+метаданные) + messages.txt
5. media.download_all_media()      -> материалы в attachments/ (по флагу --media)
6. storage.ingest_json()           -> текст в SQLite + FTS5, медиа в таблицу attachments
7. web «Поиск»: search.search()    -> поиск по слову, фильтр по дате/автору, подсветка, чтение
```

Шаги 3-5 - существующий проверенный код. Шаги 2, 6, 7 - новые модули.

## 6. Веб-интерфейс (Streamlit)

- **Экран согласия** при первом запуске: пояснение про личное архивирование своих
  подписок и ответственность за использование контента (авторские права, условия
  каналов). Флаг сохраняется; повторно не показывается.
- **Вкладка «Загрузка»** (существующая): + чекбокс медиа, + предупреждение/индикатор
  при отсутствии членства.
- **Вкладка «Поиск»** (новая): поле запроса, фильтры (канал, диапазон дат, автор),
  результаты с подсветкой `snippet`, ранжирование bm25, открытие сообщения с контекстом
  и привязанными материалами.
- **Вкладка «Мои архивы»** (новая): список скачанных каналов, инкрементальная докачка
  («только новое»), переиндексация, удаление.
- **Ошибки**: дружелюбные плашки с эмодзи (что случилось + что делать), техническая
  деталь свёрнута; тексты через безопасную подстановку (не innerHTML).

## 7. Слой безопасности/соответствия (все 4 фичи)

- **Проверка членства** (`membership.ensure_member`): перед выгрузкой `get_permissions`;
  если не участник - отказ с понятным сообщением. Работает и для приватных каналов
  (по id / инвайт-ссылке, которые уже разрешаются в entity).
- **Шифрование сессии** (`session_crypto`): файл сессии хранится зашифрованным; ключ
  выводится из пароля пользователя; прозрачная расшифровка во временный файл на время
  работы, перешифровка/очистка при выходе. Кнопка «Выйти» удаляет файл сессии.
- **Экран согласия** (`consent`): см. раздел 6.
- **takeout + консервативные лимиты**: для больших выгрузок использовать takeout-режим
  Telethon (пониженные лимиты); дефолтные задержки консервативные; обработка
  `TakeoutInitDelayError` с фолбэком на обычный режим.

## 8. Обработка ошибок и лимиты

Явно обрабатываем: неверный код/2FA; FloodWait (ожидание с индикатором); отсутствие
доступа к каналу (отказ); обрыв сети (автовозобновление по `last_msg_id`); удалённые/
недоступные сообщения (пропуск с отметкой в логе). Консервативные дефолтные задержки,
чтобы минимизировать риск ограничений аккаунта.

## 9. Приватность

Данные не покидают машину. Учётные данные не логируются. Сессия шифруется. Никакой
функции массовой ретрансляции/публикации. Экран согласия при первом запуске.

## 10. Фазы и критерии приёмки

### Фаза 0 - Развёртывание на Mac
- venv на Python 3.13 (не 3.14: у PySide6 и части зависимостей нет колёс под 3.14).
- Установка `pip install -e ".[gui,web,export,proxy]"`.
- Настройка git: `git init`, привязка к `origin` (github.com/jegangan12/telegram-download-chat),
  сверка рабочего дерева с `origin/master`, работа в отдельной ветке.
- Конфиг с реальными `api_id`/`api_hash` (my.telegram.org); первый вход (телефон+код+2FA).
- **Приёмка:** веб запускается; пользователь залогинен; скачан 1 приватный канал в JSON/TXT.

### Фаза 1 - Архив + поиск (ядро ценности)
- `core/storage.py` (схема раздела 4) + `core/search.py`.
- Автоиндексация JSON в SQLite после загрузки + команда/кнопка переиндексации.
- Веб-вкладка «Поиск»: запрос, фильтры по дате/автору/каналу, подсветка, чтение.
- **Приёмка:** сообщение находится по слову в локальном архиве; чтение оффлайн работает.

### Фаза 2 - Безопасность/соответствие (все 4 фичи)
- `membership`, `session_crypto`, `consent`, takeout.
- **Приёмка:** чужой канал -> отказ; файл сессии зашифрован; экран согласия показан
  при первом запуске; крупный канал качается через takeout без блокировки аккаунта.

## 11. Тестирование

- Unit-тесты (pytest, как в репозитории) на `storage`, `search`, `membership`,
  `session_crypto`, `consent`, ingest медиа-привязок.
- E2E: проверка на реальном приватном/защищённом канале пользователя; результаты
  сохраняются в `./data` (gitignored) по правилу проекта.
- Прогон `black`/`isort`/`mypy` по новым модулям.

## 12. Развёртывание и git

- Целевая ОС: macOS (MacBook пользователя), Python 3.13 venv.
- Изменения сохраняются в GitHub пользователя (`jegangan12/telegram-download-chat`).
- Работа ведётся в отдельной ветке от `origin/master`; история `master` не клоббрится.
- Push в GitHub и коммиты - по существующим правилам проекта (трейлер `Co-Authored-By`).

## 13. Открытые вопросы (уточнить при реализации)

- Пароль шифрования сессии: спрашивать при каждом старте vs хранить в системном
  keychain macOS (удобнее, но сложнее). Дефолт для MVP: спрашивать пароль.
- Морфологический поиск (стеммер) - отложено за рамки MVP.
