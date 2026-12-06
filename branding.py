"""BILOL SCHOOL logotipi asosida bot rasmlari: avatar, xush kelibsiz banneri, natija kartasi.

Ranglar logotipdan olingan: osmon ko'k (#7ABDE8), ko'k (#5A9BD5) va to'q ko'k fon,
chunki logotip yozuvi oq va foni shaffof.
"""
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from config import ASSETS, FONTS, LOGO_PATH

NAVY_TOP = (14, 36, 66)
NAVY_BOTTOM = (24, 66, 112)
SKY = (122, 189, 232)
BLUE = (90, 155, 213)
WHITE = (255, 255, 255)
MUTED = (178, 206, 232)
GREEN = (110, 214, 160)
AMBER = (247, 196, 92)
RED = (240, 128, 128)


def _font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / f"Inter-{weight}.otf"), size)


def _background(w: int, h: int) -> Image.Image:
    img = Image.new("RGB", (w, h), NAVY_TOP)
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        draw.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(NAVY_TOP, NAVY_BOTTOM)))
    # yumshoq yorug'lik doirasi (logotipdagi shu'la kabi)
    glow = Image.new("L", (w, h), 0)
    ImageDraw.Draw(glow).ellipse([w * 0.15, -h * 0.25, w * 0.85, h * 0.45], fill=70)
    from PIL import ImageFilter
    glow = glow.filter(ImageFilter.GaussianBlur(w // 8))
    img.paste(Image.new("RGB", (w, h), SKY), (0, 0), glow)
    return img


def _logo(size: int) -> Image.Image:
    logo = Image.open(LOGO_PATH).convert("RGBA")
    bbox = logo.getbbox()
    logo = logo.crop(bbox)
    logo.thumbnail((size, size), Image.LANCZOS)
    return logo


def _center_text(draw, y, text, font, fill, w):
    tw = draw.textlength(text, font=font)
    draw.text(((w - tw) / 2, y), text, font=font, fill=fill)


def _to_bytes(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def make_avatar() -> bytes:
    """BotFather'ga yuklash uchun 640x640 avatar."""
    w = 640
    img = _background(w, w)
    logo = _logo(500)
    img.paste(logo, ((w - logo.width) // 2, (w - logo.height) // 2), logo)
    return _to_bytes(img)


def make_welcome() -> bytes:
    w, h = 1280, 720
    img = _background(w, h)
    logo = _logo(470)
    img.paste(logo, ((w - logo.width) // 2, 40), logo)
    d = ImageDraw.Draw(img)
    _center_text(d, h - 150, "Ota-onalar uchun test platformasi", _font("SemiBold", 40), WHITE, w)
    _center_text(d, h - 92, "Kirish faqat administrator bergan kod orqali", _font("Regular", 28), MUTED, w)
    return _to_bytes(img)


def _fmt_duration(sec: int) -> str:
    m, s = divmod(int(sec or 0), 60)
    return f"{m} daq {s:02d} son"


def make_result_card(*, full_name: str, child_name: str | None, score: int, total: int,
                     attempt_no: int, max_attempts: int, started: str, duration_sec: int,
                     timed_out: bool = False) -> bytes:
    w, h = 1080, 1350
    img = _background(w, h)
    d = ImageDraw.Draw(img)

    logo = _logo(330)
    img.paste(logo, ((w - logo.width) // 2, 50), logo)

    _center_text(d, 420, "TEST NATIJASI", _font("ExtraBold", 54), WHITE, w)
    _center_text(d, 492, full_name[:34], _font("SemiBold", 38), SKY, w)
    if child_name:
        _center_text(d, 545, f"Farzandi: {child_name[:30]}", _font("Regular", 30), MUTED, w)

    # foiz halqasi
    pct = round(score * 100 / total) if total else 0
    color = GREEN if pct >= 80 else AMBER if pct >= 50 else RED
    cx, cy, r = w // 2, 790, 165
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(40, 78, 122), width=26)
    d.arc([cx - r, cy - r, cx + r, cy + r], start=-90, end=-90 + 360 * pct / 100, fill=color, width=26)
    _center_text(d, cy - 72, f"{pct}%", _font("ExtraBold", 96), WHITE, w)
    _center_text(d, cy + 40, f"{score} / {total} to'g'ri", _font("SemiBold", 30), MUTED, w)

    # ma'lumot qatorlari
    rows = [
        ("Topshirilgan vaqt", started),
        ("Sarflangan vaqt", _fmt_duration(duration_sec) + ("  (vaqt tugadi)" if timed_out else "")),
        ("Urinish", f"{attempt_no}-urinish" + (f" / {max_attempts}" if max_attempts else "")),
    ]
    top = 1010
    card = Image.new("RGBA", (w - 160, 72 * len(rows) + 40), (255, 255, 255, 22))
    img.paste(card, (80, top), card)
    lab, val = _font("Regular", 30), _font("SemiBold", 30)
    for i, (k, v) in enumerate(rows):
        y = top + 28 + i * 72
        d.text((120, y), k, font=lab, fill=MUTED)
        d.text((w - 120 - d.textlength(v, font=val), y), v, font=val, fill=WHITE)
    _center_text(d, h - 56, "bilol school · test natijasi", _font("Regular", 24), BLUE, w)
    return _to_bytes(img)


def ensure_static_assets() -> None:
    """Avatar va banner fayllarini bir marta yaratib qo'yadi."""
    for name, fn in (("avatar.png", make_avatar), ("welcome.png", make_welcome)):
        path = ASSETS / name
        if not path.exists():
            path.write_bytes(fn())
