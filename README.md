# screen2md — Screen-to-MD Clipboard Agent v1.2 (macOS)

Утилита для macOS: берёт скриншот из буфера обмена (`Cmd+Shift+4`), отправляет в модель зрения (VLM), сохраняет структурированный Markdown в `/tmp/screen_md/` и кладёт результат обратно в буфер обмена для вставки в Cursor, VS Code, мессенджер или другой инструмент.

## Быстрая установка

```bash
git clone https://github.com/oleg1981ekb-ai/screen-text-mdconvert.git ~/.local/share/screen2md
cd ~/.local/share/screen2md
bash install.sh
```

Скрипт `install.sh` сам:
- поднимет изолированное окружение `uv` с зависимостями;
- создаст `~/.config/screen2md/.env` с правами `600`;
- добавит alias `s2md` в `~/.zshrc`.

## Настройка

Отредактируйте `~/.config/screen2md/.env`:

```env
PROVIDER=ollama
MODEL_NAME=llama3.2-vision
OLLAMA_HOST=http://127.0.0.1:11434
REQUEST_TIMEOUT=30
COPY_MODE=both
OUTPUT_DIR=/tmp/screen_md
MAX_LONG_SIDE=1600
OUTPUT_LANG=ru
```

## Запуск

**Через терминал:**
```bash
s2md
```

**Через Shortcuts.app:**
Назначьте горячую клавишу на команду:
```bash
uv run --project ~/.local/share/screen2md python ~/.local/share/screen2md/main.py
```

**Сценарий работы:**
1. Сделайте скриншот участка экрана: `Cmd+Shift+4`.
2. Запустите агент (горячая клавиша или `s2md`).
3. Получите уведомление macOS «Готово».
4. Вставьте результат `Cmd+V` в Cursor, VS Code, мессенджер и т.д.

## Выходной Markdown

```markdown
## Context & Screen Type
<тип экрана, приложение или окно>

## Extracted Content
<точный текст, код в fenced-блоках, таблицы, ключевые значения>

## Errors & State
<ошибки, статусы, предупреждения или «Ошибок не обнаружено»>

## Handoff Task
<краткая задача и контекст для следующего агента>
```

## Коды выхода

| Код | Значение |
|-----|----------|
| `0` | Успех |
| `1` | Нет изображения в буфере обмена |
| `2` | Ошибка VLM / сеть / таймаут |
| `3` | Ошибка записи файла или буфера обмена |

## Стек

Python 3.15 + `uv`, `pyobjc-framework-Cocoa`, `Pillow`, `httpx`, `python-dotenv`.

## Структура проекта

```
~/.local/share/screen2md/        ← проект (изолирован через uv)
├── pyproject.toml
├── .env.example
├── .gitignore
├── AGENTS.md
├── README.md
├── main.py
├── install.sh
└── uv.lock

~/.config/screen2md/.env         ← секреты и настройки (chmod 600)
/tmp/screen_md/                  ← временные результаты (очистка >24 ч)
```

## Безопасность

- Секреты хранятся только в `~/.config/screen2md/.env` с правами `chmod 600`.
- `.env` не попадает в репозиторий (добавлен в `.gitignore`).
- Временные файлы удаляются старше 24 часов с блокировкой `fcntl.flock`.
