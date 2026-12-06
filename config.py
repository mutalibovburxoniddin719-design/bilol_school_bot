"""BILOL SCHOOL bot sozlamalari (.env faylidan o'qiladi)."""
import hashlib
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _int_list(value: str) -> set[int]:
    return {int(x) for x in value.replace(" ", "").split(",") if x}


BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_IDS: set[int] = _int_list(os.getenv("ADMIN_IDS", ""))

# Webhook: Telegram shu manzilga POST yuboradi -> https://bot.example.uz/webhook
# Render o'zi RENDER_EXTERNAL_URL beradi, shuning uchun u yerda WEBHOOK_BASE_URL shart emas.
WEBHOOK_BASE_URL = (os.getenv("WEBHOOK_BASE_URL") or os.environ["RENDER_EXTERNAL_URL"]).rstrip("/")
WEBHOOK_PATH = os.getenv("WEBHOOK_PATH", "/webhook")
# Berilmasa tokendan avtomatik yasaladi (faqat A-Z a-z 0-9 _ - bo'lishi kerak)
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET") or hashlib.sha256(BOT_TOKEN.encode()).hexdigest()[:48]
WEB_SERVER_HOST = os.getenv("WEB_SERVER_HOST", "0.0.0.0")
# Hostinglar portni PORT orqali beradi
WEB_SERVER_PORT = int(os.getenv("PORT") or os.getenv("WEB_SERVER_PORT", "8080"))

# Postgres (Neon) manzili. Bo'sh bo'lsa lokal SQLite ishlatiladi.
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "bilol_bot.db"))
QUESTIONS_PATH = os.getenv("QUESTIONS_PATH", str(BASE_DIR / "questions.json"))

# 0 = cheksiz urinish
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "3"))
# 0 = vaqt chegarasi yo'q (daqiqa)
TEST_TIME_LIMIT_MIN = int(os.getenv("TEST_TIME_LIMIT_MIN", "30"))

TZ = ZoneInfo(os.getenv("TZ_NAME", "Asia/Tashkent"))

ASSETS = BASE_DIR / "assets"
LOGO_PATH = ASSETS / "logo.png"
FONTS = ASSETS / "fonts"
