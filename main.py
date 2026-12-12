#!/usr/bin/env python3
"""Screen-to-MD Clipboard Agent v1.2

Reads an image from macOS clipboard (NSPasteboard), sends it to a vision
language model, saves structured Markdown to /tmp/screen_md/, and copies the
result back to the clipboard.
"""

import base64
import fcntl
import os
import sys
import time
from datetime import datetime
from io import BytesIO
from pathlib import Path

import httpx
from AppKit import NSPasteboard
from dotenv import load_dotenv
from Foundation import (
    NSURL,
    NSString,
)
from PIL import Image

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
HOME = Path.home()
PROJECT_DIR = Path(__file__).resolve().parent
ENV_FILE = HOME / ".config" / "screen2md" / ".env"
LOG_DIR = PROJECT_DIR / "logs"

# ---------------------------------------------------------------------------
# Exit codes
# ---------------------------------------------------------------------------
EXIT_OK = 0
EXIT_NO_IMAGE = 1
EXIT_VLM_ERROR = 2
EXIT_WRITE_ERROR = 3


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def notify(title: str, message: str) -> None:
    """Show a macOS notification via osascript."""
    script = f'display notification "{message}" with title "{title}"'
    try:
        subprocess_run(["osascript", "-e", script])
    except OSError as exc:
        log(f"Notification failed: {exc}")  # notification is best-effort


def subprocess_run(cmd: list[str]) -> None:
    import subprocess

    subprocess.run(cmd, check=False, capture_output=True)


def log(message: str) -> None:
    """Append a line to the project log file."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOG_DIR / "screen2md.log"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(f"[{timestamp}] {message}\n")


def load_config() -> dict:
    """Load configuration from ~/.config/screen2md/.env."""
    if not ENV_FILE.exists():
        notify("screen2md", f"Конфиг не найден: {ENV_FILE}")
        log(f"CONFIG NOT FOUND: {ENV_FILE}")
        sys.exit(EXIT_WRITE_ERROR)

    load_dotenv(dotenv_path=ENV_FILE, override=True)

    config = {
        "PROVIDER": os.getenv("PROVIDER", "ollama"),
        "API_KEY": os.getenv("API_KEY", ""),
        "MODEL_NAME": os.getenv("MODEL_NAME", ""),
        "OLLAMA_HOST": os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434"),
        "REQUEST_TIMEOUT": int(os.getenv("REQUEST_TIMEOUT", "30")),
        "COPY_MODE": os.getenv("COPY_MODE", "both"),
        "OUTPUT_DIR": os.getenv("OUTPUT_DIR", "/tmp/screen_md"),
        "MAX_LONG_SIDE": int(os.getenv("MAX_LONG_SIDE", "1600")),
        "OUTPUT_LANG": os.getenv("OUTPUT_LANG", "ru"),
    }

    if not config["MODEL_NAME"]:
        notify("screen2md", "MODEL_NAME не задан в .env")
        log("MODEL_NAME is empty in .env")
        sys.exit(EXIT_WRITE_ERROR)

    return config


# ---------------------------------------------------------------------------
# Clipboard (image read)
# ---------------------------------------------------------------------------


def read_image_from_clipboard():
    """Read an image from NSPasteboard. Returns PIL Image or None."""
    pb = NSPasteboard.generalPasteboard()

    types = pb.availableTypeFromArray_(["public.png", "public.tiff"])
    if not types:
        return None

    data = pb.dataForType_(types)
    if not data:
        return None

    image_bytes = bytes(data)
    img = Image.open(BytesIO(image_bytes))
    img.load()
    return img


def resize_image(img: Image.Image, max_long_side: int) -> Image.Image:
    """Resize if longest side exceeds max_long_side, preserving aspect ratio."""
    width, height = img.size
    longest = max(width, height)
    if longest <= max_long_side:
        return img

    scale = max_long_side / longest
    new_size = (int(width * scale), int(height * scale))
    return img.resize(new_size, Image.LANCZOS)


def image_to_png_bytes(img: Image.Image) -> bytes:
    """Convert PIL Image to PNG bytes."""
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ---------------------------------------------------------------------------
# VLM client
# ---------------------------------------------------------------------------


class VLMClient:
    def __init__(self, config: dict):
        self.config = config
        self.provider = config["PROVIDER"].lower()
        self.timeout = config["REQUEST_TIMEOUT"]

    def call(self, image_bytes: bytes, system_prompt: str) -> str:
        if self.provider == "ollama":
            return self._call_ollama(image_bytes, system_prompt)
        if self.provider == "openai":
            return self._call_openai(image_bytes, system_prompt)
        if self.provider == "anthropic":
            return self._call_anthropic(image_bytes, system_prompt)
        if self.provider == "gemini":
            return self._call_gemini(image_bytes, system_prompt)
        raise ValueError(f"Unknown provider: {self.provider}")

    # -- Ollama -----------------------------------------------------------

    def _call_ollama(self, image_bytes: bytes, system_prompt: str) -> str:
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        payload = {
            "model": self.config["MODEL_NAME"],
            "prompt": system_prompt,
            "images": [b64],
            "stream": False,
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.config['OLLAMA_HOST']}/api/generate",
                json=payload,
            )
            resp.raise_for_status()
            return resp.json().get("response", "")

    # -- OpenAI -----------------------------------------------------------

    def _call_openai(self, image_bytes: bytes, system_prompt: str) -> str:
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        payload = {
            "model": self.config["MODEL_NAME"],
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Опиши изображение по схеме."},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{b64}"},
                        },
                    ],
                },
            ],
            "max_tokens": 2000,
        }
        headers = {"Authorization": f"Bearer {self.config['API_KEY']}"}
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                "https://api.openai.com/v1/chat/completions",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

    # -- Anthropic --------------------------------------------------------

    def _call_anthropic(self, image_bytes: bytes, system_prompt: str) -> str:
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        payload = {
            "model": self.config["MODEL_NAME"],
            "system": system_prompt,
            "max_tokens": 2000,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Опиши изображение по схеме."},
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": b64,
                            },
                        },
                    ],
                },
            ],
        }
        headers = {
            "x-api-key": self.config["API_KEY"],
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                "https://api.anthropic.com/v1/messages",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            return resp.json()["content"][0]["text"]

    # -- Gemini -----------------------------------------------------------

    def _call_gemini(self, image_bytes: bytes, system_prompt: str) -> str:
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": "Опиши изображение по схеме."},
                        {
                            "inline_data": {
                                "mime_type": "image/png",
                                "data": b64,
                            }
                        },
                    ],
                },
            ],
            "generationConfig": {
                "maxOutputTokens": 2000,
                "temperature": 0.2,
            },
        }
        api_key = self.config["API_KEY"]
        model = self.config["MODEL_NAME"]
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates", [])
            if not candidates:
                return ""
            parts = candidates[0].get("content", {}).get("parts", [])
            return "".join(p.get("text", "") for p in parts)


# ---------------------------------------------------------------------------
# Post-processing
# ---------------------------------------------------------------------------


def postprocess_markdown(text: str) -> str:
    """Remove introductory text before the first # or ## header."""
    lines = text.split("\n")
    start_idx = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(("# ", "## ")):
            start_idx = i
            break
    if start_idx is not None:
        text = "\n".join(lines[start_idx:])
    return text.strip()


# ---------------------------------------------------------------------------
# Save, clipboard, cleanup
# ---------------------------------------------------------------------------


def save_markdown(content: str, output_dir: Path) -> Path:
    """Save Markdown to output_dir with unique filename."""
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    pid = os.getpid()
    filename = f"screen_{timestamp}_{pid}.md"
    file_path = output_dir / filename

    try:
        file_path.write_text(content, encoding="utf-8")
    except OSError as exc:
        log(f"Failed to write {file_path}: {exc}")
        notify("screen2md", f"Ошибка записи файла: {exc}")
        sys.exit(EXIT_WRITE_ERROR)

    return file_path


def copy_to_clipboard(file_path: Path, content: str, copy_mode: str) -> None:
    """Write result to NSPasteboard according to COPY_MODE."""
    pb = NSPasteboard.generalPasteboard()
    pb.clearContents()

    objects = []

    if copy_mode in ("text", "both"):
        objects.append(NSString.stringWithString_(content))

    if copy_mode in ("file", "both"):
        objects.append(NSURL.fileURLWithPath_(str(file_path)))

    if objects:
        pb.writeObjects_(objects)


def cleanup_old_files(output_dir: Path, max_age_hours: int = 24) -> None:
    """Delete .md files older than max_age_hours with flock protection."""
    lock_file = output_dir / ".cleanup.lock"
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        with open(lock_file, "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            cutoff = time.time() - (max_age_hours * 3600)

            for f in output_dir.iterdir():
                if f.is_file() and f.suffix == ".md":
                    try:
                        if f.stat().st_mtime < cutoff:
                            f.unlink()
                    except OSError:
                        pass
    except OSError, BlockingIOError:
        # Another process holds the lock; skip cleanup this run.
        pass


def build_system_prompt(lang: str = "ru") -> str:
    """System prompt for VLM to produce the fixed Markdown schema."""
    if lang == "ru":
        return """Ты — эксперт по извлечению контента с экранов. Верни ТОЛЬКО Markdown без вступлений, без фраз «Вот что я вижу» и без markdown-обёртки вида ```markdown. Используй строго четыре раздела:

## Context & Screen Type
Укажи тип экрана, приложение или окно.

## Extracted Content
Точный текст с экрана, код в блоках кода (```), таблицы, ключевые параметры и значения. Сохраняй код, команды, термины и цитаты в оригинале (не переводи).

## Errors & State
Ошибки, статусы, предупреждения или «Ошибок не обнаружено».

## Handoff Task
Краткое описание контекста и задачи для следующего агента.

Начинай сразу с ## Context & Screen Type."""
    return """You are an expert screen content extractor. Return ONLY Markdown without introductions, without phrases like "Here is what I see", and without markdown code fences. Use strictly four sections:

## Context & Screen Type
Specify screen type, application or window.

## Extracted Content
Exact text from screen, code in code blocks (```), tables, key parameters and values. Keep code, commands, terms and quotes in original language (do not translate).

## Errors & State
Errors, statuses, warnings or "No errors detected".

## Handoff Task
Brief description of context and task for the next agent.

Start immediately with ## Context & Screen Type."""


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


STATUS_GREEN = "✅"
STATUS_YELLOW = "⚠️"
STATUS_RED = "❌"


def print_status(status: str, message: str) -> None:
    """Print a formatted status line with traffic light indicator."""
    print(f"{status} {message}")


def main() -> int:
    config = load_config()

    output_dir = Path(config["OUTPUT_DIR"])
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    # ── Start banner ──
    print_status(
        STATUS_GREEN,
        "screen2md v1.3 — Clipboard-to-Markdown agent",
    )
    print_status(
        STATUS_GREEN,
        f"Provider: {config['PROVIDER']} | Model: {config['MODEL_NAME']} | "
        f"Max side: {config['MAX_LONG_SIDE']}px",
    )
    print()

    # ──────────────────────────────────────────────────────────────
    # 1. Read image from clipboard
    # ──────────────────────────────────────────────────────────────
    print_status(STATUS_YELLOW, "Шаг 1: Чтение изображения из буфера обмена...")
    img = read_image_from_clipboard()
    if img is None:
        print_status(STATUS_RED, "Нет изображения в буфере обмена")
        log("No image found in clipboard")
        notify("screen2md", "Нет изображения в буфере обмена")
        return EXIT_NO_IMAGE
    print_status(STATUS_GREEN, "Изображение успешно прочитано")

    # ──────────────────────────────────────────────────────────────
    # 2. Resize
    # ──────────────────────────────────────────────────────────────
    print_status(
        STATUS_YELLOW,
        f"Шаг 2: Ресайз (максимальная сторона {config['MAX_LONG_SIDE']}px)...",
    )
    img = resize_image(img, config["MAX_LONG_SIDE"])
    print_status(STATUS_GREEN, "Изображение размещено")

    # ──────────────────────────────────────────────────────────────
    # 3. Convert to bytes
    # ──────────────────────────────────────────────────────────────
    print_status(STATUS_YELLOW, "Шаг 3: Конвертация в PNG...")
    image_bytes = image_to_png_bytes(img)
    print_status(STATUS_GREEN, "PNG-данные готовы")

    # ──────────────────────────────────────────────────────────────
    # 4. Call VLM
    # ──────────────────────────────────────────────────────────────
    print_status(STATUS_YELLOW, "Шаг 4: Отправка в VLM (Ollama / Gemini)...")
    system_prompt = build_system_prompt(config["OUTPUT_LANG"])
    client = VLMClient(config)

    try:
        raw_md = client.call(image_bytes, system_prompt)
    except httpx.HTTPError as exc:
        print_status(STATUS_RED, f"Ошибка VLM: {exc}")
        notify("screen2md", f"Ошибка VLM: {exc}")
        log(f"VLM error: {exc}")
        return EXIT_VLM_ERROR
    print_status(STATUS_GREEN, "Получен ответ от VLM")

    # ──────────────────────────────────────────────────────────────
    # 5. Post-process
    # ──────────────────────────────────────────────────────────────
    print_status(STATUS_YELLOW, "Шаг 5: Пост-обработка Markdown...")
    md = postprocess_markdown(raw_md)
    print_status(STATUS_GREEN, "Markdown подготовлен")

    # ──────────────────────────────────────────────────────────────
    # 6. Save file
    # ──────────────────────────────────────────────────────────────
    print_status(STATUS_YELLOW, f"Шаг 6: Сохранение в {config['OUTPUT_DIR']}...")
    file_path = save_markdown(md, output_dir)
    print_status(STATUS_GREEN, f"Сохранено: {file_path.name}")

    # ──────────────────────────────────────────────────────────────
    # 7. Copy to clipboard
    # ──────────────────────────────────────────────────────────────
    print_status(STATUS_YELLOW, "Шаг 7: Копирование результата в буфер обмена...")
    try:
        copy_to_clipboard(file_path, md, config["COPY_MODE"])
    except OSError as exc:
        print_status(STATUS_RED, f"Ошибка буфера обмена: {exc}")
        notify("screen2md", f"Ошибка буфера обмена: {exc}")
        log(f"Clipboard error: {exc}")
        return EXIT_WRITE_ERROR
    print_status(STATUS_GREEN, "Результат скопирован в буфер обмена")

    # ──────────────────────────────────────────────────────────────
    # 8. Notify success
    # ──────────────────────────────────────────────────────────────
    print_status(STATUS_GREEN, "Готово! Markdown в буфере обмена")
    notify("screen2md", "Готово. Markdown в буфере обмена")
    log("Success")

    # ──────────────────────────────────────────────────────────────
    # 9. Cleanup old files
    # ──────────────────────────────────────────────────────────────
    print_status(STATUS_YELLOW, "Шаг 9: Удаление старых файлов...")
    cleanup_old_files(output_dir)
    print_status(STATUS_GREEN, "Очистка завершена")

    print()
    print_status(STATUS_GREEN, "✅ screen2md завершил работу успешно")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
