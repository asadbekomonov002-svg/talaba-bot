# Talaba bot

Referat (.docx) va taqdimot (.pptx) tayyorlaydigan Telegram bot.

## Render sozlamalari (New -> Web Service)

| Maydon | Qiymat |
|---|---|
| Language | Python 3 |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `python bot.py` |
| Instance Type | Free |

## Environment

| Nomi | Qiymat |
|---|---|
| `BOT_TOKEN` | @BotFather bergan token |
| `GEMINI_API_KEY` | Google AI Studio kaliti |
| `PYTHON_VERSION` | `3.13.5` |
| `DAILY_LIMIT` | ixtiyoriy, bir foydalanuvchiga kuniga (standart 5) |
| `GEMINI_MODEL` | ixtiyoriy (standart `gemini-3.5-flash-lite`) |

Token va kalitlarni kodga yoki GitHub'ga yozmang.

## Cheklovlar

- Bepul serverda 15 daqiqa jimlikdan keyingi birinchi javob taxminan 1 daqiqa kechikadi.
- Kunlik limit va suhbat holati xotirada saqlanadi, qayta ishga tushsa nollanadi.
