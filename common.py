"""Umumiy yordamchilar: savollar, vaqt formatlash, admin filtri."""
import io
import json
import random
import re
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
    """Joriy test. Bazada saqlanadi (server qayta ishga tushsa ham o'chmaydi);
    bazada hali test bo'lmasa, questions.json dagi namuna ishlatiladi."""

    def __init__(self) -> None:
        self.title = ""
        self.items: list[dict] = []
        with open(QUESTIONS_PATH, encoding="utf-8") as f:
            self._set(json.load(f))

    def _set(self, data: dict) -> None:
        self.items = validate_questions(data)
        self.title = data.get("title") or "Test"

    async def load_from_db(self) -> None:
        raw = await db.get_setting("questions")
        if raw:
            self._set(json.loads(raw))

    async def save(self, data: dict) -> None:
        validate_questions(data)
        await db.set_setting("questions", json.dumps(data, ensure_ascii=False))
        self._set(data)

    def as_dict(self) -> dict:
        return {"title": self.title, "questions": self.items}


# ------------------------------------------------------------------ matn formati
# Admin testni oddiy matn bilan yozadi:
#   1. Savol matni?
#   A) variant
#   B) variant
#   Javob: B
# To'g'ri variant oldiga * qo'yish ham mumkin:  *B) variant
_CYR = str.maketrans({"А": "A", "В": "B", "С": "C", "Д": "D", "Е": "E", "Ф": "F",
                      "а": "A", "в": "B", "с": "C", "д": "D", "е": "E", "ф": "F"})
_Q_RE = re.compile(r"^\s*(\d{1,3})\s*[.)]\s*(.+)$")
_OPT_RE = re.compile(r"^\s*(\*?)\s*([A-Ha-hАВСДЕФавсдеф])\s*[).]\s*(.+)$")
_ANS_RE = re.compile(r"^\s*(javob|to'g'ri javob|togri javob|ответ|answer|j)\s*[:\-–]\s*([A-Ha-hАВСДЕФавсдеф])\s*\.?\s*$",
                     re.IGNORECASE)


def parse_test_text(text: str) -> tuple[list[dict], list[str]]:
    """Matndan savollarni ajratadi. (savollar, xatolar) qaytaradi."""
    text = text.replace("\u2019", "'").replace("`", "'").replace("ʻ", "'").replace("ʼ", "'")
    questions, errors = [], []
    cur = None

    def close(q):
        if q is None:
            return
        n = q["no"]
        if len(q["options"]) < 2:
            errors.append(f"{n}-savol: kamida 2 ta variant kerak (A, B ...)")
        elif q["correct"] is None:
            errors.append(f"{n}-savol: to'g'ri javob ko'rsatilmagan (Javob: B)")
        elif q["correct"] >= len(q["options"]):
            errors.append(f"{n}-savol: javob harfi variantlar orasida yo'q")
        else:
            questions.append({"text": q["text"].strip(), "options": q["options"], "correct": q["correct"]})

    for line in text.splitlines():
        if not line.strip():
            continue
        m = _ANS_RE.match(line)
        if m and cur is not None:
            cur["correct"] = ord(m.group(2).translate(_CYR).upper()) - ord("A")
            continue
        m = _OPT_RE.match(line)
        if m and cur is not None:
            letter = ord(m.group(2).translate(_CYR).upper()) - ord("A")
            if letter != len(cur["options"]):
                errors.append(f"{cur['no']}-savol: variant harflari ketma-ket emas ({m.group(2)})")
            if m.group(1):
                cur["correct"] = len(cur["options"])
            cur["options"].append(m.group(3).strip())
            continue
        m = _Q_RE.match(line)
        if m:
            close(cur)
            cur = {"no": m.group(1), "text": m.group(2), "options": [], "correct": None}
            continue
        if cur is not None and not cur["options"]:
            cur["text"] += "\n" + line.strip()   # savol matni bir necha qatorli bo'lishi mumkin
        elif cur is not None:
            cur["options"][-1] += " " + line.strip()
    close(cur)
    return questions, errors


def option_order(attempt_id: int, q_index: int, n: int) -> list[int]:
    """Variantlar tartibi: har bir urinish va savol uchun o'ziga xos, lekin doim bir xil
    (bazada saqlash shart emas). ekrandagi o'rin -> asl variant raqami."""
    order = list(range(n))
    random.Random(f"bilol:{attempt_id}:{q_index}").shuffle(order)
    return order


def excel_to_text(data: bytes) -> str:
    """Excel: A — savol, B — to'g'ri javob, C, D, E... — boshqa variantlar.
    Birinchi qator sarlavha bo'lsa (Savol / Javob), o'tkazib yuboriladi."""
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active

    def cell(v):
        if v is None:
            return ""
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        return " ".join(str(v).split())          # qator ichidagi Enter va ortiqcha bo'shliqlarni tozalaydi

    lines, n = [], 0
    for r, row in enumerate(ws.iter_rows(values_only=True)):
        vals = [cell(v) for v in row]
        while vals and not vals[-1]:
            vals.pop()
        if not vals or not vals[0]:
            continue
        if r == 0 and (vals[0].lower().startswith("savol") or
                       (len(vals) > 1 and "javob" in vals[1].lower())):
            continue
        n += 1
        answers = [v for v in vals[1:] if v]
        lines.append(f"{n}. {vals[0]}")
        lines += [f"{'ABCDEFGH'[i]}) {a}" for i, a in enumerate(answers[:8])]
        if answers:
            lines.append("Javob: A")
        lines.append("")
    return "\n".join(lines)


def excel_template() -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Test"
    head = ["Savol", "To'g'ri javob", "Noto'g'ri javob 1", "Noto'g'ri javob 2", "Noto'g'ri javob 3"]
    ws.append(head)
    ws.append(["Maktab yoshidagi bola necha soat uxlashi kerak?", "9–11 soat", "5–6 soat", "7 soat", "13–14 soat"])
    ws.append(["Ingliz tilini o'rganishda qaysi odat foydali?", "Har kuni oz-ozdan takrorlash",
               "Faqat imtihon oldidan o'qish", "Hech narsa qilmaslik"])
    fill = PatternFill("solid", fgColor="5A9BD5")
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = fill
    ws["B1"].fill = PatternFill("solid", fgColor="2E9E6B")
    for col, w in zip("ABCDE", (55, 28, 24, 24, 24)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_to_text(items: list[dict]) -> str:
    out = []
    for i, q in enumerate(items, 1):
        out.append(f"{i}. {q['text']}")
        out += [f"{'ABCDEFGH'[j]}) {o}" for j, o in enumerate(q["options"])]
        out.append(f"Javob: {'ABCDEFGH'[q['correct']]}")
        out.append("")
    return "\n".join(out)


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
