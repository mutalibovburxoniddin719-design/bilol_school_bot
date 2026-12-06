"""Faqat admin: kirish kodlari, natijalar, hisobot, savollarni yangilash."""
import csv
import io
import json
from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import BufferedInputFile, CallbackQuery, Message

import db
import keyboards as kb
from common import QUESTIONS, IsAdmin, fmt_duration, local, now_local

router = Router(name="admin")
# Routerdagi barcha handlerlar faqat ADMIN_IDS uchun ishlaydi
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

STATUS = {"finished": "✅", "timeout": "⏱", "in_progress": "⏳"}


@router.message(Command("admin"))
async def panel(message: Message):
    await message.answer(
        "🛠 <b>BILOL SCHOOL — admin panel</b>\n\n"
        "<b>Buyruqlar:</b>\n"
        "/kod — 1 martalik kirish kodi\n"
        "/kod 10 7-guruh — 10 kishilik kod, izoh bilan\n"
        "/kodlar — barcha kodlar\n"
        "/ochir BILOL-XXXXXX — kodni bekor qilish\n"
        "/natijalar — so'nggi 20 ta urinish\n"
        "/otaonalar — ro'yxatdan o'tganlar\n"
        "/urinish &lt;tg_id&gt; 1 — ota-onaga qo'shimcha urinish\n"
        "/hisobot — CSV (Excel) fayl\n"
        "/savollar — joriy savollar faylini olish\n"
        "📎 Yangi <code>questions.json</code> faylni «/savollar» izohi bilan yuborsangiz, test yangilanadi.",
        reply_markup=kb.admin_panel(),
    )


# ------------------------------------------------------------------ kodlar
async def _send_new_code(message: Message, admin_id: int, uses: int, note: str | None):
    code = await db.create_code(admin_id, uses, note)
    me = await message.bot.me()
    await message.answer(
        f"🔑 Yangi kirish kodi:\n\n<code>{code}</code>\n\n"
        f"Foydalanish: {uses} marta" + (f"\nIzoh: {escape(note)}" if note else "") +
        f"\n\nOta-onaga yuboring: @{me.username} → /start → kodni kiriting.",
    )


@router.message(Command("kod"))
async def new_code(message: Message, command: CommandObject):
    uses, note = 1, None
    if command.args:
        parts = command.args.split(maxsplit=1)
        if parts[0].isdigit():
            uses = max(1, min(int(parts[0]), 1000))
            note = parts[1] if len(parts) > 1 else None
        else:
            note = command.args
    await _send_new_code(message, message.from_user.id, uses, note)


@router.callback_query(F.data.startswith("adm:code:"))
async def new_code_btn(call: CallbackQuery):
    await call.answer()
    await _send_new_code(call.message, call.from_user.id, int(call.data.split(":")[2]), None)


async def _codes_text() -> str:
    rows = await db.list_codes()
    if not rows:
        return "Hali kod yaratilmagan. /kod buyrug'ini ishlating."
    lines = ["📋 <b>Kirish kodlari</b> (so'nggi 30)\n"]
    for r in rows:
        state = "🚫" if not r["active"] else ("✅" if r["used_count"] < r["max_uses"] else "⚪️")
        note = f" — {escape(r['note'])}" if r["note"] else ""
        lines.append(f"{state} <code>{r['code']}</code>  {r['used_count']}/{r['max_uses']}{note}")
    lines.append("\n✅ faol  ⚪️ limit tugagan  🚫 bekor qilingan")
    return "\n".join(lines)


@router.message(Command("kodlar"))
async def codes_cmd(message: Message):
    await message.answer(await _codes_text())


@router.message(Command("ochir"))
async def revoke(message: Message, command: CommandObject):
    if not command.args:
        await message.answer("Foydalanish: /ochir BILOL-XXXXXX")
        return
    code = command.args.strip().upper()
    ok = await db.deactivate_code(code)
    await message.answer(f"🚫 {code} bekor qilindi." if ok else "Bunday kod topilmadi.")


# ------------------------------------------------------------------ natijalar
async def _results_text() -> str:
    rows = await db.all_attempts(limit=20)
    if not rows:
        return "Hali hech kim test topshirmagan."
    lines = ["📊 <b>So'nggi 20 ta urinish</b>\n"]
    for r in rows:
        lines.append(
            f"{STATUS[r['status']]} <b>{escape(r['full_name'])}</b> — {r['attempt_no']}-urinish\n"
            f"   📅 {local(r['started_at'])}  •  {r['score']}/{r['total']}  •  {fmt_duration(r['duration_sec'])}"
        )
    return "\n".join(lines)


async def _users_text() -> str:
    rows = await db.list_users()
    if not rows:
        return "Hali ro'yxatdan o'tgan ota-ona yo'q."
    lines = [f"👥 <b>Ota-onalar</b> ({len(rows)} ta)\n"]
    for r in rows[:40]:
        best = f"eng yaxshi: {r['best_score']}" if r["best_score"] is not None else "test topshirmagan"
        extra = f" (+{r['extra_attempts']})" if r["extra_attempts"] else ""
        lines.append(
            f"• <b>{escape(r['full_name'])}</b> — {escape(r['child_name'] or '')}\n"
            f"   📞 {r['phone']}  •  ID <code>{r['tg_id']}</code>\n"
            f"   Urinishlar: {r['attempts_count']}{extra}  •  {best}  •  oxirgi: {local(r['last_attempt'])}"
        )
    if len(rows) > 40:
        lines.append(f"\n…va yana {len(rows) - 40} ta. To'liq ro'yxat: /hisobot")
    return "\n".join(lines)


async def _stats_text() -> str:
    s = await db.stats()
    avg = fmt_duration(int(s["avg_duration"])) if s["avg_duration"] is not None else "—"
    return (f"📈 <b>Statistika</b>\n\n"
            f"Ota-onalar: <b>{s['users']}</b>\n"
            f"Jami urinishlar: <b>{s['attempts']}</b> (yakunlangan: {s['finished']})\n"
            f"O'rtacha sarflangan vaqt: <b>{avg}</b>\n"
            f"Faol kodlar: <b>{s['active_codes']}</b>\n"
            f"Savollar soni: <b>{len(QUESTIONS.items)}</b>")


@router.message(Command("natijalar"))
async def results_cmd(message: Message):
    await message.answer(await _results_text())


@router.message(Command("otaonalar"))
async def users_cmd(message: Message):
    await message.answer(await _users_text())


@router.message(Command("urinish"))
async def extra_cmd(message: Message, command: CommandObject, bot: Bot):
    parts = (command.args or "").split()
    if len(parts) != 2 or not all(p.lstrip("-").isdigit() for p in parts):
        await message.answer("Foydalanish: /urinish &lt;tg_id&gt; &lt;soni&gt;\nID ni /otaonalar dan oling.")
        return
    tg_id, n = int(parts[0]), int(parts[1])
    if not await db.add_extra_attempts(tg_id, n):
        await message.answer("Bunday ota-ona topilmadi.")
        return
    await message.answer(f"✅ {tg_id} ga {n} ta qo'shimcha urinish berildi.")
    try:
        await bot.send_message(tg_id, f"🎁 Administrator sizga {n} ta qo'shimcha urinish berdi.")
    except Exception:
        pass


async def _export_file() -> BufferedInputFile:
    rows = await db.all_attempts()
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Ota-ona", "Farzandi", "Telefon", "Telegram", "Kod", "Urinish №", "Boshlangan",
                "Tugagan", "Sarflangan (soniya)", "Sarflangan", "Ball", "Jami", "Foiz", "Holat"])
    for r in reversed(rows):
        pct = round(r["score"] * 100 / r["total"]) if r["total"] else 0
        w.writerow([r["full_name"], r["child_name"], r["phone"], f"@{r['username']}" if r["username"] else "",
                    r["code"], r["attempt_no"], local(r["started_at"], "%d.%m.%Y %H:%M:%S"),
                    local(r["finished_at"], "%d.%m.%Y %H:%M:%S"), r["duration_sec"] if r["duration_sec"] is not None else "",
                    fmt_duration(r["duration_sec"]), r["score"], r["total"], pct,
                    {"finished": "Yakunlangan", "timeout": "Vaqt tugagan", "in_progress": "Davom etmoqda"}[r["status"]]])
    data = buf.getvalue().encode("utf-8-sig")  # Excel o'zbekcha harflarni to'g'ri ochishi uchun
    return BufferedInputFile(data, f"bilol_natijalar_{now_local():%Y%m%d_%H%M}.csv")


@router.message(Command("hisobot"))
async def export_cmd(message: Message):
    await message.answer_document(await _export_file(), caption="📥 Barcha urinishlar (Excel'da ochiladi)")


@router.callback_query(F.data.startswith("adm:"))
async def panel_buttons(call: CallbackQuery):
    action = call.data.split(":")[1]
    await call.answer()
    if action == "codes":
        await call.message.answer(await _codes_text())
    elif action == "users":
        await call.message.answer(await _users_text())
    elif action == "results":
        await call.message.answer(await _results_text())
    elif action == "stats":
        await call.message.answer(await _stats_text())
    elif action == "export":
        await call.message.answer_document(await _export_file(), caption="📥 Barcha urinishlar")


# ------------------------------------------------------------------ savollar
@router.message(Command("savollar"))
async def get_questions(message: Message):
    from config import QUESTIONS_PATH
    with open(QUESTIONS_PATH, "rb") as f:
        await message.answer_document(BufferedInputFile(f.read(), "questions.json"),
                                      caption=f"Joriy test: {len(QUESTIONS.items)} ta savol.\n"
                                              "Tahrirlab, «/savollar» izohi bilan qayta yuboring.")


@router.message(F.document, F.caption.startswith("/savollar"))
async def upload_questions(message: Message, bot: Bot):
    if not message.document.file_name.endswith(".json"):
        await message.answer("Faqat .json fayl qabul qilinadi.")
        return
    buf = io.BytesIO()
    await bot.download(message.document, destination=buf)
    try:
        data = json.loads(buf.getvalue().decode("utf-8-sig"))
        QUESTIONS.save(data)
    except Exception as e:  # noqa: BLE001
        await message.answer(f"❌ Fayl xato: {escape(str(e))}")
        return
    await message.answer(f"✅ Test yangilandi: {len(QUESTIONS.items)} ta savol.\n"
                         "⚠️ Hozir test ishlayotgan ota-onalar uchun savollar tartibi o'zgarishi mumkin.")
