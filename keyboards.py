from aiogram.types import (InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
                           ReplyKeyboardMarkup, ReplyKeyboardRemove)

BTN_START_TEST = "📝 Testni boshlash"
BTN_MY_RESULTS = "📊 Natijalarim"
BTN_HELP = "ℹ️ Yordam"

remove = ReplyKeyboardRemove()


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=BTN_START_TEST)],
                  [KeyboardButton(text=BTN_MY_RESULTS), KeyboardButton(text=BTN_HELP)]],
        resize_keyboard=True,
    )


def phone_request() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Raqamni yuborish", request_contact=True)]],
        resize_keyboard=True, one_time_keyboard=True,
    )


LETTERS = "ABCDEFGH"


def answer_kb(attempt_id: int, q_index: int, n_options: int) -> InlineKeyboardMarkup:
    row = [InlineKeyboardButton(text=LETTERS[i], callback_data=f"ans:{attempt_id}:{q_index}:{i}")
           for i in range(n_options)]
    return InlineKeyboardMarkup(inline_keyboard=[row])


def admin_panel() -> InlineKeyboardMarkup:
    b = InlineKeyboardButton
    return InlineKeyboardMarkup(inline_keyboard=[
        [b(text="🔑 1 martalik kod", callback_data="adm:code:1"),
         b(text="🔑 5 martalik kod", callback_data="adm:code:5")],
        [b(text="🔑 30 martalik kod (guruh)", callback_data="adm:code:30")],
        [b(text="📋 Kodlar", callback_data="adm:codes"),
         b(text="👥 Ota-onalar", callback_data="adm:users")],
        [b(text="📊 So'nggi natijalar", callback_data="adm:results"),
         b(text="📥 Hisobot (CSV)", callback_data="adm:export")],
        [b(text="📝 Test yuklash", callback_data="adm:upload"),
         b(text="📈 Statistika", callback_data="adm:stats")],
    ])
