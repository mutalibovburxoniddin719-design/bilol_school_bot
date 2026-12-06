# BILOL SCHOOL — ota-onalar test boti (webhook)

Ota-onalar admin bergan kod bilan kiradi, test topshiradi; bot har bir urinishning
**boshlangan/tugagan vaqti**, **sarflangan vaqti**, **urinish raqami** va **ballini** saqlaydi.
Rasmlar (banner, natija kartasi, avatar) BILOL SCHOOL logotipi va ranglarida yasaladi.

## Imkoniyatlar
**Ota-ona:** `/start` → kirish kodi → ism → farzand ismi → telefon → «📝 Testni boshlash».
Savollar A/B/C/D tugmalari bilan, taymer va progress bilan. Oxirida logotipli natija kartasi.
«📊 Natijalarim» — barcha urinishlar: sana, vaqt, ball.

**Admin (faqat `ADMIN_IDS`):**
| Buyruq | Vazifasi |
|---|---|
| `/admin` | Tugmali panel |
| `/kod` · `/kod 10 7-guruh` | 1 martalik yoki N kishilik kod (izoh bilan) |
| `/kodlar` · `/ochir BILOL-XXXXXX` | Kodlar ro'yxati / bekor qilish |
| `/natijalar` · `/otaonalar` | So'nggi urinishlar / ota-onalar va urinishlar soni |
| `/urinish <tg_id> 1` | Ota-onaga qo'shimcha urinish |
| `/hisobot` | Barcha urinishlar CSV (Excel'da ochiladi) |
| `/savollar` | Savollar faylini olish; tahrirlangan `.json`ni shu izoh bilan yuborsangiz, test yangilanadi |

Har bir yangi ro'yxat va har bir yakunlangan test haqida adminlarga xabar boradi.
Kod faqat ro'yxatdan to'liq o'tganda "ishlatilgan" hisoblanadi.

## Bepul hosting: Render (bot) + Neon (baza)
Render'ning bepul serverida disk vaqtinchalik — fayl bazasi o'chib ketadi. Shuning uchun
ma'lumotlar bepul **Neon Postgres**'da saqlanadi (1 GB, muddatsiz, karta shart emas).

1. **Neon** — https://neon.com → ro'yxatdan o'ting → *New project* (region: Frankfurt).
   *Connect* tugmasidan `postgresql://...` manzilni nusxalang — bu `DATABASE_URL`.
2. **Render** — https://render.com → GitHub bilan kiring → *New* → *Blueprint* →
   shu repozitoriyni tanlang (`render.yaml` hamma narsani o'zi sozlaydi).
   So'ralganda 3 ta qiymatni kiriting: `BOT_TOKEN`, `ADMIN_IDS`, `DATABASE_URL`.
3. Deploy tugagach (2–4 daqiqa) bot webhookni o'zi o'rnatadi. Botga `/admin` yozib tekshiring.
4. **Uxlab qolmasligi uchun** — Render bepul xizmatni 15 daqiqa jim tursa "uxlatadi"
   (keyingi xabarga javob ~1 daqiqa kechikadi). https://cron-job.org da bepul vazifa oching:
   manzil `https://<sizning-xizmat>.onrender.com/health`, har **10 daqiqada**.
   Render oyiga 750 soat beradi — bu 24/7 ishlash uchun yetadi.

Kod yangilansa: GitHub'ga push → Render avtomatik qayta deploy qiladi. Ma'lumotlar Neon'da qoladi.

## O'z serveringizda (VPS) ishlatish
```bash
python3 -m venv venv && . venv/bin/activate && pip install -r requirements.txt
cp .env.example .env && nano .env   # BOT_TOKEN, ADMIN_IDS, WEBHOOK_BASE_URL (HTTPS domen)
python bot.py
```
Nginx `location /webhook { proxy_pass http://127.0.0.1:8080; }` + certbot SSL, va systemd xizmati.

## Logotip bo'yicha
- `assets/avatar.png` — BotFather → `/setuserpic` orqali bot rasmi qilib qo'ying.
- `assets/welcome.png` — /start banneri (birinchi ishga tushishda yaratiladi).
- Ranglar `branding.py` boshida; logotipni almashtirsangiz `assets/logo.png`ni yangilab,
  `welcome.png` va `avatar.png`ni o'chiring — qayta yaratiladi.

## Sozlamalar (`.env`)
`MAX_ATTEMPTS` — urinishlar soni (0 = cheksiz), `TEST_TIME_LIMIT_MIN` — test vaqti (0 = cheklanmagan).
`DATABASE_URL` bo'lmasa ma'lumotlar lokal `bilol_bot.db` (SQLite) faylida saqlanadi.
