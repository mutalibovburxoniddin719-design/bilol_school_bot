"""Umumiy yordamchilar: savollar, vaqt formatlash, admin filtri."""
import json
from datetime import datetime

from aiogram.filters import BaseFilter
from aiogram.types import CallbackQuery, Message

import db
from config import ADMIN_IDS, QUESTIONS_PATH, TZ


class IsAdmin(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        return event.from_user is not None and event.from_user.id in ADMIN_IDS


def validate_questions(data: dict) -> list[dict]:
    qs = data.get("questions")
    if not isinstance(qs, list) or not qs:
        raise ValueError("'questions' ro'yxati bo'sh yoki yo'q")
    for i, q in enumerate(qs, 1):
        opts = q.get("options")
        if not q.get("text") or not isinstance(opts, list) or not 2 <= len(opts) <= 8:
            raise ValueError(f"{i}-savol: 'text' va 2–8 ta 'options' bo'lishi kerak")
        if not isinstance(q.get("correct"), int) or not 0 <= q["correct"] < len(opts):
            raise ValueError(f"{i}-savol: 'correct' 0 dan {len(opts) - 1} gacha bo'lishi kerak")
    return qs


class QuestionBank:
    def __init__(self) -> None:
        self.title = ""
        self.items: list[dict] = []
        self.reload()

    def reload(self) -> None:
        with open(QUESTIONS_PATH, encoding="utf-8") as f:
            data = json.load(f)
        self.items = validate_questions(data)
        self.title = data.get("title", "Test")

    def save(self, data: dict) -> None:
        validate_questions(data)
        with open(QUESTIONS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        self.reload()


QUESTIONS = QuestionBank()


def local(dt_str: str | None, fmt: str = "%d.%m.%Y %H:%M") -> str:
    if not dt_str:
        return "—"
    return db.parse_dt(dt_str).astimezone(TZ).strftime(fmt)


def fmt_duration(sec: int | None) -> str:
    if sec is None:
        return "—"
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    return f"{h} soat {m} daq {s} son" if h else f"{m} daq {s} son"


def now_local() -> datetime:
    return datetime.now(TZ)
