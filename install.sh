#!/usr/bin/env bash
set -euo pipefail

# ============================================================================
# screen2md — установка Screen-to-MD Clipboard Agent v1.2 (macOS)
# ============================================================================

REPO_URL="https://github.com/oleg1981ekb-ai/screen-text-mdconvert.git"
PROJECT_DIR="$HOME/.local/share/screen2md"
CONFIG_DIR="$HOME/.config/screen2md"
ENV_FILE="$CONFIG_DIR/.env"

echo "==> screen2md installer"
echo "    Проект: $PROJECT_DIR"
echo ""

# 1. Клонируем репозиторий (если ещё не склонирован)
if [[ ! -d "$PROJECT_DIR/.git" ]]; then
  echo "==> Клонируем репозиторий в $PROJECT_DIR ..."
  git clone "$REPO_URL" "$PROJECT_DIR"
else
  echo "==> Репозиторий уже есть в $PROJECT_DIR, обновляем ..."
  cd "$PROJECT_DIR"
  git pull origin main
fi

cd "$PROJECT_DIR"

# 2. Создаём изолированное окружение uv и устанавливаем зависимости
echo "==> Поднимаем uv-окружение и зависимости ..."
uv sync --frozen

# 3. Готовим конфигурацию
echo "==> Настраиваем конфигурацию ..."
mkdir -p "$CONFIG_DIR"

if [[ ! -f "$ENV_FILE" ]]; then
  cp .env.example "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  echo "    Создан $ENV_FILE с правами 600."
  echo "    ВАЖНО: отредактируйте $ENV_FILE и укажите PROVIDER, API_KEY, MODEL_NAME."
else
  echo "    Файл $ENV_FILE уже существует, не перезаписываем."
fi

# 4. Добавляем alias s2md в ~/.zshrc (если ещё нет)
ZSHRC="$HOME/.zshrc"
ALIAS_LINE="alias s2md='uv run --project $PROJECT_DIR python $PROJECT_DIR/main.py'"

if [[ -f "$ZSHRC" ]] && grep -q "alias s2md=" "$ZSHRC"; then
  echo "    Alias s2md уже есть в $ZSHRC."
else
  echo "" >> "$ZSHRC"
  echo "# screen2md" >> "$ZSHRC"
  echo "$ALIAS_LINE" >> "$ZSHRC"
  echo "    Добавлен alias s2md в $ZSHRC."
fi

echo ""
echo "==> Установка завершена."
echo ""
echo "Следующие шаги:"
echo "  1. Отредактируйте $ENV_FILE (PROVIDER, API_KEY, MODEL_NAME и т.д.)."
echo "  2. Перезапустите терминал или выполните: source ~/.zshrc"
echo "  3. Запуск в терминале: s2md"
echo "  4. Или настройте горячую клавишу в Shortcuts.app на команду:"
echo "     uv run --project $PROJECT_DIR python $PROJECT_DIR/main.py"
echo ""
echo "Сделан скриншот Cmd+Shift+4 → запустите агент → Markdown в буфере обмена."
