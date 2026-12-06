"""Faqat admin: kirish kodlari, natijalar, hisobot, savollarni yangilash."""
import csv
import io
from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import db
import keyboards as kb
from common import _Q_RE, QUESTIONS, IsAdmin, fmt_duration, local, now_local, parse_test_text, test_to_text, excel_template, excel_to_text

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
        "/test_yuklash — yangi test yuklash (matn yoki Word fayl)\n"
        "/savollar — joriy testni ko'rish",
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


@router.callback_query(F.data.startswith("adm:"), F.data != "adm:upload")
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


# ------------------------------------------------------------------ test yuklash
class TestUpload(StatesGroup):
    collecting = State()


FORMAT_HELP = (
    "📝 <b>Yangi test yuklash</b>\n\n"
    "Testni quyidagi ko'rinishda yozib yuboring:\n\n"
    "<code>Ota-onalar uchun test\n"
    "1. Farzandingiz necha soat uxlashi kerak?\n"
    "A) 5–6 soat\n"
    "B) 9–11 soat\n"
    "C) 13 soat\n"
    "Javob: B\n\n"
    "2. Keyingi savol...\n"
    "A) ...\n"
    "B) ...\n"
    "Javob: A</code>\n\n"
    "• Birinchi qator — test nomi (ixtiyoriy).\n"
    "• Savollar raqam bilan: <code>1.</code> yoki <code>1)</code>\n"
    "• Variantlar <code>A)</code> <code>B)</code> <code>C)</code> … (8 tagacha)\n"
    "• To'g'ri javob: <code>Javob: B</code> yoki variant oldiga <code>*</code>: <code>*B) ...</code>\n\n"
    "Test uzun bo'lsa, bir necha xabarda yuboring. Word (.docx) yoki .txt fayl ham bo'ladi.\n\n"
    "📊 <b>Eng oson yo'l — Excel:</b> A ustun — savol, B — to'g'ri javob, C, D, E — boshqa javoblar. "
    "Namuna fayl pastda 👇\n\n"
    "🔀 Variantlar har bir ota-ona uchun avtomatik aralashtiriladi.\n"
    "Hammasini yuborgach <b>✅ Saqlash</b> tugmasini bosing."
)


def _upload_kb(can_save: bool):
    b = InlineKeyboardButton
    rows = []
    if can_save:
        rows.append([b(text="✅ Saqlash", callback_data="tu:save")])
    rows.append([b(text="🔄 Boshidan", callback_data="tu:reset"), b(text="❌ Bekor qilish", callback_data="tu:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _split_title(text: str) -> tuple[str | None, str]:
    lines = text.strip().splitlines()
    if lines and not _Q_RE.match(lines[0]):
        return lines[0].strip()[:80], "\n".join(lines[1:])
    return None, text


async def _extract_document_text(message: Message, bot: Bot) -> str | None:
    name = (message.document.file_name or "").lower()
    if name.endswith(".xls"):
        await message.answer("Eski .xls format. Excel'da «Сохранить как» → <b>.xlsx</b> qilib qayta yuboring.")
        return None
    if not name.endswith((".txt", ".docx", ".xlsx")):
        await message.answer("Faqat Excel (.xlsx), Word (.docx) yoki .txt fayl qabul qilinadi.")
        return None
    buf = io.BytesIO()
    await bot.download(message.document, destination=buf)
    if name.endswith(".xlsx"):
        return excel_to_text(buf.getvalue())
    if name.endswith(".txt"):
        raw = buf.getvalue()
        for enc in ("utf-8-sig", "cp1251"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="ignore")
    from docx import Document
    doc = Document(io.BytesIO(buf.getvalue()))
    lines = [p.text for p in doc.paragraphs]
    for table in doc.tables:            # test jadval ichida yozilgan bo'lsa ham
        for row in table.rows:
            lines += [c.text for c in row.cells]
    return "\n".join(lines)


async def _show_progress(message: Message, state: FSMContext):
    data = await state.get_data()
    title, body = _split_title(data.get("text", ""))
    questions, errors = parse_test_text(body)
    lines = [f"📥 Qabul qilindi: <b>{len(questions)}</b> ta savol" + (f" — «{escape(title)}»" if title else "")]
    if errors:
        lines.append("\n⚠️ <b>Tuzatish kerak:</b>")
        lines += [f"• {escape(e)}" for e in errors[:10]]
        if len(errors) > 10:
            lines.append(f"…va yana {len(errors) - 10} ta")
        lines.append("\n«🔄 Boshidan» bosib, tuzatilgan testni qaytadan yuboring.")
    else:
        lines.append("Davomi bo'lsa yuboring, aks holda <b>✅ Saqlash</b> ni bosing.")
    await message.answer("\n".join(lines), reply_markup=_upload_kb(bool(questions) and not errors))


@router.message(Command("test_yuklash"))
async def start_upload(message: Message, state: FSMContext):
    await state.set_state(TestUpload.collecting)
    await state.update_data(text="")
    await message.answer(FORMAT_HELP)
    await message.answer_document(BufferedInputFile(excel_template(), "test_namuna.xlsx"),
                                  caption="📊 Excel namunasi: to'ldirib, shu chatga yuboring.",
                                  reply_markup=_upload_kb(False))


@router.callback_query(F.data == "adm:upload")
async def start_upload_btn(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await start_upload(call.message, state)


@router.message(TestUpload.collecting, F.text, ~F.text.startswith("/"))
async def collect_text(message: Message, state: FSMContext):
    data = await state.get_data()
    await state.update_data(text=data.get("text", "") + "\n" + message.text)
    await _show_progress(message, state)


@router.message(TestUpload.collecting, F.document)
async def collect_doc(message: Message, state: FSMContext, bot: Bot):
    text = await _extract_document_text(message, bot)
    if text is None:
        return
    data = await state.get_data()
    await state.update_data(text=data.get("text", "") + "\n" + text)
    await _show_progress(message, state)


@router.callback_query(F.data.startswith("tu:"))
async def upload_action(call: CallbackQuery, state: FSMContext):
    action = call.data[3:]
    await call.answer()
    if action == "cancel":
        await state.clear()
        await call.message.answer("Bekor qilindi. Joriy test o'zgarmadi.")
        return
    if action == "reset":
        await state.set_state(TestUpload.collecting)
        await state.update_data(text="")
        await call.message.answer("🔄 Tozalandi. Testni boshidan yuboring.")
        return
    data = await state.get_data()
    title, body = _split_title(data.get("text", ""))
    questions, errors = parse_test_text(body)
    if errors or not questions:
        await call.message.answer("Saqlab bo'lmadi: testda xatolar bor yoki savol yo'q.")
        return
    await QUESTIONS.save({"title": title or "Test", "questions": questions})
    await state.clear()
    q = questions[0]
    preview = "\n".join(f"{'ABCDEFGH'[i]}) {escape(o)}" + (" ✅" if i == q["correct"] else "")
                        for i, o in enumerate(q["options"]))
    await call.message.answer(
        f"✅ <b>Test saqlandi!</b> {len(questions)} ta savol" + (f" — «{escape(title)}»" if title else "") +
        f"\n\n<b>1-savol:</b> {escape(q['text'])}\n{preview}\n\n"
        "Ota-onalar endi shu testni topshiradi. Ko'rish uchun: /savollar")


@router.message(Command("savollar"))
async def get_questions(message: Message):
    text = (f"{QUESTIONS.title}\n" if QUESTIONS.title else "") + test_to_text(QUESTIONS.items)
    await message.answer_document(
        BufferedInputFile(text.encode("utf-8-sig"), "joriy_test.txt"),
        caption=f"📄 Joriy test: {len(QUESTIONS.items)} ta savol.\n"
                "O'zgartirish uchun: /test_yuklash → shu faylni tahrirlab yuboring.")
