# AGENTS.md — правила для проекта screen2md

## Назначение
Утилита Screen-to-MD Clipboard Agent v1.2 для macOS: берёт скриншот из буфера обмена (`Cmd+Shift+4`), отправляет в модель зрения (VLM), сохраняет структурированный Markdown в `/tmp/screen_md/` и кладёт результат обратно в буфер обмена.

## Стек
- Python 3.15 + `uv` (изолированное окружение в `.venv`)
- `pyobjc-framework-Cocoa` — `NSPasteboard`, уведомления macOS
- `Pillow` — сжатие изображения
- `httpx` — запросы к VLM API (Ollama, Gemini, OpenAI, Anthropic)
- `python-dotenv` — загрузка конфигурации

## Пути (не менять без согласования)
- Код проекта: `~/code/dev_tools/screen2md/`
- Конфигурация и секреты: `~/.config/screen2md/.env` (права `chmod 600`)
- Шаблон конфига: `screen2md/.env.example`
- Логи проекта: `screen2md/logs/`
- Временные результаты: `/tmp/screen_md/`

## Как запускать
1. Сделайте скриншот участка экрана: `Cmd+Shift+4` (изображение попадает в буфер обмена macOS).
2. В терминале: `uv run --project ~/code/dev_tools/screen2md python ~/code/dev_tools/screen2md/main.py`
3. Через Shortcuts.app: горячая клавиша вызывает ту же команду `uv run ...`
4. Alias `s2md` добавляется в `~/.zshrc` при установке

## Переменные окружения (в `.env`)
`PROVIDER`, `API_KEY`, `MODEL_NAME`, `OLLAMA_HOST`, `REQUEST_TIMEOUT`, `COPY_MODE`, `OUTPUT_DIR`, `MAX_LONG_SIDE`, `OUTPUT_LANG`

## Коды выхода
- `0` — успех
- `1` — нет изображения в буфере
- `2` — ошибка VLM / сеть / таймаут
- `3` — ошибка записи файла или буфера обмена

## Что не изменять без одобрения
- `.env` — Secrets, не коммитить
- `.venv` — локальное окружение, не коммитить
- `pyproject.toml` — зависимости добавлять только через `uv add`
- Фиксированный шаблон Markdown (4 раздела: Context & Screen Type, Extracted Content, Errors & State, Handoff Task)
