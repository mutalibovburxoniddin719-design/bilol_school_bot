"""Ota-onalar: kod bilan kirish, ro'yxatdan o'tish, test topshirish."""
from datetime import datetime, timezone
from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, FSInputFile, InaccessibleMessage, Message

import db
import keyboards as kb
from branding import make_result_card
from common import QUESTIONS, fmt_duration, local, option_order
from config import ADMIN_IDS, ASSETS, MAX_ATTEMPTS, TEST_TIME_LIMIT_MIN

router = Router(name="parent")


class Reg(StatesGroup):
    code = State()
    full_name = State()
    child_name = State()
    phone = State()


# ------------------------------------------------------------------ start / ro'yxat
@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    user = await db.get_user(message.from_user.id)
    if user:
        await message.answer_photo(
            FSInputFile(ASSETS / "welcome.png"),
            caption=f"Assalomu alaykum, <b>{escape(user['full_name'])}</b>! 👋\n"
                    f"<b>BILOL SCHOOL</b> test botiga xush kelibsiz.",
            reply_markup=kb.main_menu(),
        )
        return
    await message.answer_photo(
        FSInputFile(ASSETS / "welcome.png"),
        caption="Assalomu alaykum! 👋\n<b>BILOL SCHOOL</b> ota-onalar test botiga xush kelibsiz.\n\n"
                "🔑 Davom etish uchun <b>kirish kodini</b> yuboring.\n"
                "<i>Kodni faqat akademiya administratori beradi.</i>",
        reply_markup=kb.remove,
    )
    await state.set_state(Reg.code)


@router.message(Reg.code, F.text)
async def got_code(message: Message, state: FSMContext):
    code = message.text.strip().upper().replace(" ", "")
    if not code.startswith("BILOL-"):
        code = "BILOL-" + code
    error = await db.redeem_code(code, consume=False)
    if error:
        await message.answer(f"❌ {error}\nIltimos, administratordan olgan kodni qayta yuboring.")
        return
    await state.update_data(code=code)
    await state.set_state(Reg.full_name)
    await message.answer("✅ Kod qabul qilindi.\n\nIsm va familiyangizni yozing:")


@router.message(Reg.full_name, F.text)
async def got_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 3:
        await message.answer("Iltimos, to'liq ism-familiyangizni yozing.")
        return
    await state.update_data(full_name=name[:80])
    await state.set_state(Reg.child_name)
    await message.answer("Farzandingizning ism-familiyasi va guruhi (masalan: <i>Ali Valiyev, 3-guruh</i>):")


@router.message(Reg.child_name, F.text)
async def got_child(message: Message, state: FSMContext):
    await state.update_data(child_name=message.text.strip()[:80])
    await state.set_state(Reg.phone)
    await message.answer("Telefon raqamingizni yuboring 👇", reply_markup=kb.phone_request())


@router.message(Reg.phone, F.contact)
async def got_phone(message: Message, state: FSMContext, bot: Bot):
    if message.contact.user_id != message.from_user.id:
        await message.answer("Iltimos, o'zingizning raqamingizni tugma orqali yuboring.")
        return
    data = await state.get_data()
    error = await db.redeem_code(data["code"])  # endi kod rasman ishlatiladi
    if error:
        await state.set_state(Reg.code)
        await message.answer(f"❌ {error}\nYangi kod yuboring.", reply_markup=kb.remove)
        return
    await db.register_user(message.from_user.id, message.from_user.username, data["full_name"],
                           data["child_name"], message.contact.phone_number, data["code"])
    await state.clear()
    limit = f"{MAX_ATTEMPTS} ta urinish" if MAX_ATTEMPTS else "cheksiz urinish"
    time_txt = f", vaqt: {TEST_TIME_LIMIT_MIN} daqiqa" if TEST_TIME_LIMIT_MIN else ""
    await message.answer(
        f"🎉 Ro'yxatdan o'tdingiz!\n\nTestda {len(QUESTIONS.items)} ta savol ({limit}{time_txt}).\n"
        f"Boshlash uchun «{kb.BTN_START_TEST}» tugmasini bosing.",
        reply_markup=kb.main_menu(),
    )
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(
                admin_id,
                f"🆕 Yangi ota-ona: <b>{escape(data['full_name'])}</b>\n"
                f"Farzandi: {escape(data['child_name'])}\nTel: {message.contact.phone_number}\n"
                f"Kod: <code>{data['code']}</code>",
            )
        except Exception:
            pass


@router.message(Reg.phone)
async def phone_hint(message: Message):
    await message.answer("Pastdagi «📱 Raqamni yuborish» tugmasini bosing.", reply_markup=kb.phone_request())


# ------------------------------------------------------------------ test
def _question_text(attempt_id: int, q_index: int, started_at: str) -> str:
    q = QUESTIONS.items[q_index]
    order = option_order(attempt_id, q_index, len(q["options"]))
    total = len(QUESTIONS.items)
    done = round(10 * q_index / total)
    bar = "▰" * done + "▱" * (10 - done)
    # variantlar har bir urinish uchun aralashtirilgan tartibda ko'rsatiladi
    opts = "\n".join(f"<b>{kb.LETTERS[pos]})</b> {escape(q['options'][orig])}" for pos, orig in enumerate(order))
    timer = ""
    if TEST_TIME_LIMIT_MIN:
        spent = (datetime.now(timezone.utc) - db.parse_dt(started_at)).total_seconds()
        left = max(0, TEST_TIME_LIMIT_MIN * 60 - int(spent))
        timer = f"   ⏱ {left // 60}:{left % 60:02d} qoldi"
    return (f"<b>{q_index + 1}/{total}-savol</b>{timer}\n{bar}\n\n"
            f"{escape(q['text'])}\n\n{opts}")


def allowed_attempts(user) -> int:
    """0 = cheksiz."""
    return MAX_ATTEMPTS + user["extra_attempts"] if MAX_ATTEMPTS else 0


def _time_over(attempt) -> bool:
    if not TEST_TIME_LIMIT_MIN:
        return False
    spent = (datetime.now(timezone.utc) - db.parse_dt(attempt["started_at"])).total_seconds()
    return spent > TEST_TIME_LIMIT_MIN * 60


async def _require_user(message: Message):
    user = await db.get_user(message.from_user.id)
    if not user:
        await message.answer("Avval /start buyrug'i orqali kirish kodini kiriting.")
    return user


@router.message(F.text == kb.BTN_START_TEST)
@router.message(Command("test"))
async def start_test(message: Message, bot: Bot):
    user = await _require_user(message)
    if not user:
        return
    active = await db.get_active_attempt(user["tg_id"])
    if active:
        if _time_over(active):
            await _finish(bot, user, active["id"], timed_out=True)
            return
        await message.answer("↩️ Tugallanmagan testingiz davom etmoqda:")
        await message.answer(_question_text(active["id"], active["current_q"], active["started_at"]),
                             reply_markup=kb.answer_kb(active["id"], active["current_q"],
                                                       len(QUESTIONS.items[active["current_q"]]["options"])))
        return

    used = await db.count_attempts(user["tg_id"])
    limit = allowed_attempts(user)
    if limit and used >= limit:
        await message.answer(f"⛔ Siz {limit} ta urinishning hammasidan foydalangansiz.\n"
                             "Qo'shimcha urinish kerak bo'lsa, administratorga murojaat qiling.")
        return

    attempt_id = await db.start_attempt(user["tg_id"], len(QUESTIONS.items))
    attempt = await db.get_attempt(attempt_id)
    left = f" (qolgan urinishlar: {limit - attempt['attempt_no']})" if limit else ""
    await message.answer(f"🚀 <b>{attempt['attempt_no']}-urinish</b> boshlandi{left}.\n"
                         f"Boshlangan vaqt: {local(attempt['started_at'], '%H:%M:%S, %d.%m.%Y')}")
    await message.answer(_question_text(attempt_id, 0, attempt["started_at"]),
                         reply_markup=kb.answer_kb(attempt_id, 0, len(QUESTIONS.items[0]["options"])))


async def _edit_or_send(call: CallbackQuery, text: str, reply_markup=None):
    """Xabar juda eski bo'lsa (Telegram tahrirlashga ruxsat bermasa) yangisini yuboradi."""
    if call.message and not isinstance(call.message, InaccessibleMessage):
        try:
            await call.message.edit_text(text, reply_markup=reply_markup)
            return
        except Exception:
            pass
    await call.bot.send_message(call.from_user.id, text, reply_markup=reply_markup)


@router.callback_query(F.data.startswith("ans:"))
async def on_answer(call: CallbackQuery, bot: Bot):
    _, attempt_id, q_index, chosen = call.data.split(":")
    attempt_id, q_index, chosen = int(attempt_id), int(q_index), int(chosen)
    attempt = await db.get_attempt(attempt_id)
    if not attempt or attempt["tg_id"] != call.from_user.id or attempt["status"] != "in_progress":
        await call.answer("Bu test yakunlangan.", show_alert=True)
        return
    user = await db.get_user(call.from_user.id)
    if _time_over(attempt):
        await call.answer("⏱ Vaqt tugadi!", show_alert=True)
        await _edit_or_send(call, "⏱ Test vaqti tugadi.")
        await _finish(bot, user, attempt_id, timed_out=True)
        return
    if q_index >= len(QUESTIONS.items):
        await call.answer()
        return
    q = QUESTIONS.items[q_index]
    order = option_order(attempt_id, q_index, len(q["options"]))
    if chosen >= len(order):
        await call.answer()
        return
    original = order[chosen]                      # ekrandagi harf -> asl variant
    correct = original == q["correct"]
    if not await db.save_answer(attempt_id, q_index, original, correct):
        await call.answer("Bu savolga javob berilgan.")
        return
    await call.answer(f"Javob: {kb.LETTERS[chosen]}")

    nxt = q_index + 1
    if nxt < len(QUESTIONS.items):
        await _edit_or_send(call, _question_text(attempt_id, nxt, attempt["started_at"]),
                            kb.answer_kb(attempt_id, nxt, len(QUESTIONS.items[nxt]["options"])))
    else:
        await _edit_or_send(call, "✅ Barcha savollarga javob berdingiz. Natija tayyorlanmoqda…")
        await _finish(bot, user, attempt_id)


async def _finish(bot: Bot, user, attempt_id: int, timed_out: bool = False):
    a = await db.finish_attempt(attempt_id, "timeout" if timed_out else "finished")
    limit = allowed_attempts(user)
    card = make_result_card(
        full_name=user["full_name"], child_name=user["child_name"], score=a["score"], total=a["total"],
        attempt_no=a["attempt_no"], max_attempts=limit,
        started=local(a["started_at"]), duration_sec=a["duration_sec"], timed_out=timed_out,
    )
    pct = round(a["score"] * 100 / a["total"]) if a["total"] else 0
    left = ""
    if limit:
        rest = limit - a["attempt_no"]
        left = f"\nQolgan urinishlar: <b>{rest}</b>" if rest > 0 else "\nUrinishlar tugadi."
    caption = (f"{'⏱ Vaqt tugadi. ' if timed_out else ''}🏁 <b>Test yakunlandi!</b>\n\n"
               f"Natija: <b>{a['score']}/{a['total']}</b> ({pct}%)\n"
               f"Boshlangan: {local(a['started_at'], '%d.%m.%Y %H:%M:%S')}\n"
               f"Tugagan: {local(a['finished_at'], '%d.%m.%Y %H:%M:%S')}\n"
               f"Sarflangan vaqt: {fmt_duration(a['duration_sec'])}\n"
               f"Urinish: {a['attempt_no']}-urinish{left}")
    await bot.send_photo(user["tg_id"], BufferedInputFile(card, "natija.png"), caption=caption,
                         reply_markup=kb.main_menu())
    admin_caption = (f"📥 <b>{escape(user['full_name'])}</b> (farzandi: {escape(user['child_name'] or '—')})\n"
                     f"Tel: {user['phone']}\n" + caption.split("\n\n", 1)[1])
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_photo(admin_id, BufferedInputFile(card, "natija.png"), caption=admin_caption)
        except Exception:
            pass


@router.message(F.text == kb.BTN_MY_RESULTS)
async def my_results(message: Message):
    user = await _require_user(message)
    if not user:
        return
    rows = await db.user_attempts(user["tg_id"])
    if not rows:
        await message.answer("Siz hali test topshirmagansiz.")
        return
    lines = [f"📊 <b>Natijalaringiz</b> ({len(rows)} ta urinish"
             + (f" / {allowed_attempts(user)}" if MAX_ATTEMPTS else "") + ")\n"]
    for r in rows:
        status = {"finished": "✅", "timeout": "⏱", "in_progress": "⏳ davom etmoqda"}[r["status"]]
        lines.append(f"<b>{r['attempt_no']}-urinish</b> {status}\n"
                     f"   📅 {local(r['started_at'])}  •  {r['score']}/{r['total']}  •  "
                     f"{fmt_duration(r['duration_sec'])}")
    await message.answer("\n".join(lines))


@router.message(F.text == kb.BTN_HELP)
@router.message(Command("help"))
async def help_cmd(message: Message):
    await message.answer(
        "ℹ️ <b>BILOL SCHOOL test boti</b>\n\n"
        "• Kirish uchun administrator bergan kod kerak.\n"
        f"• «{kb.BTN_START_TEST}» — testni boshlash.\n"
        f"• «{kb.BTN_MY_RESULTS}» — urinishlar, vaqt va ballar.\n"
        + (f"• Har bir ota-onaga {MAX_ATTEMPTS} ta urinish beriladi.\n" if MAX_ATTEMPTS else "")
        + (f"• Test vaqti: {TEST_TIME_LIMIT_MIN} daqiqa.\n" if TEST_TIME_LIMIT_MIN else ""),
    )


@router.message()
async def fallback(message: Message, state: FSMContext):
    if await state.get_state() == Reg.code:
        await message.answer("Iltimos, kirish kodini matn ko'rinishida yuboring.")
        return
    if await db.get_user(message.from_user.id):
        await message.answer("Menyudan tanlang 👇", reply_markup=kb.main_menu())
    else:
        await message.answer("Boshlash uchun /start bosing.")
