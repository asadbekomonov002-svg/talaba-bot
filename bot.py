"""Telegram bot: referat va taqdimot yaratadi (webhook, Render uchun)."""
import asyncio
import hashlib
import logging
import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (BufferedInputFile, CallbackQuery,
                           InlineKeyboardButton, InlineKeyboardMarkup, Message)
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

import ai
import documents

DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "5"))
LANGUAGES = {"uz": "o'zbek", "ru": "rus", "en": "ingliz"}
TASHKENT = timezone(timedelta(hours=5))

router = Router()
usage: Counter = Counter()      # (kun, user_id) -> soni; qayta ishga tushsa nollanadi
busy: set[int] = set()
slots = asyncio.Semaphore(2)    # bir vaqtda ko'pi bilan 2 ta generatsiya


class Order(StatesGroup):
    topic = State()
    language = State()
    size = State()


def keyboard(*buttons: tuple[str, str]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=d)] for t, d in buttons]
    )


MENU = keyboard(("📄 Referat", "kind:report"), ("📊 Taqdimot", "kind:deck"))


@router.message(CommandStart())
@router.message(Command("cancel"))
async def start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Assalomu alaykum! Nima tayyorlaymiz?", reply_markup=MENU)


@router.callback_query(F.data.startswith("kind:"))
async def choose_kind(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.set_data({"kind": call.data.split(":")[1]})
    await state.set_state(Order.topic)
    await call.message.answer("Mavzuni yozing (bekor qilish: /cancel):")


@router.message(Order.topic, F.text)
async def get_topic(message: Message, state: FSMContext):
    topic = message.text.strip()
    if not 3 <= len(topic) <= 300:
        await message.answer("Mavzu 3 tadan 300 tagacha belgidan iborat bo'lsin.")
        return
    await state.update_data(topic=topic)
    await state.set_state(Order.language)
    await message.answer("Qaysi tilda?", reply_markup=keyboard(
        ("🇺🇿 O'zbekcha", "lang:uz"), ("🇷🇺 Ruscha", "lang:ru"), ("🇬🇧 Inglizcha", "lang:en")))


@router.callback_query(Order.language, F.data.startswith("lang:"))
async def get_language(call: CallbackQuery, state: FSMContext):
    await call.answer()
    await state.update_data(language=LANGUAGES[call.data.split(":")[1]])
    await state.set_state(Order.size)
    data = await state.get_data()
    if data["kind"] == "report":
        options = [(f"~{n} bet", f"size:{n}") for n in (5, 10, 15)]
    else:
        options = [(f"{n} slayd", f"size:{n}") for n in (7, 10, 15)]
    await call.message.answer("Hajmini tanlang:", reply_markup=keyboard(*options))


@router.callback_query(Order.size, F.data.startswith("size:"))
async def generate(call: CallbackQuery, state: FSMContext):
    await call.answer()
    user_id = call.from_user.id
    key = (datetime.now(TASHKENT).date(), user_id)
    if user_id in busy:
        await call.message.answer("Oldingi buyurtmangiz hali tayyorlanmoqda.")
        return
    if usage[key] >= DAILY_LIMIT:
        await call.message.answer(f"Kunlik limit tugadi ({DAILY_LIMIT} ta). Ertaga urinib ko'ring.")
        return

    busy.add(user_id)
    try:
        data = await state.get_data()
        await state.clear()
        size = int(call.data.split(":")[1])
        await call.message.answer("⏳ Tayyorlanmoqda, 1-3 daqiqa kuting...")
        async with slots:
            if data["kind"] == "report":
                report = await ai.make_report(data["topic"], data["language"], size)
                content = documents.build_docx(report, data["language"])
                extension = "docx"
            else:
                deck = await ai.make_deck(data["topic"], data["language"], size)
                content = documents.build_pptx(deck)
                extension = "pptx"
        name = re.sub(r"[^\w\- ]", "", data["topic"])[:50].strip() or "fayl"
        await call.message.answer_document(
            BufferedInputFile(content, filename=f"{name}.{extension}"),
            caption="✅ Tayyor! Sun'iy intellekt xato qilishi mumkin, "
                    "ma'lumot va adabiyotlarni tekshiring.",
        )
        usage[key] += 1
        await call.message.answer("Yana nima tayyorlaymiz?", reply_markup=MENU)
    except Exception:
        logging.exception("Generatsiya xatosi")
        await call.message.answer(
            "❌ Xatolik yuz berdi. Birozdan keyin qayta urinib ko'ring.", reply_markup=MENU)
    finally:
        busy.discard(user_id)


@router.callback_query()
async def stale_button(call: CallbackQuery):
    await call.answer("Bu tugma eskirgan. /start bosing.", show_alert=True)


@router.message()
async def fallback(message: Message):
    await message.answer("Boshlash uchun /start bosing.")


async def health(_: web.Request) -> web.Response:
    return web.Response(text="OK")


def create_app() -> web.Application:
    logging.basicConfig(level=logging.INFO)
    # nusxalashda qo'shilib qolgan bo'sh joy va qo'shtirnoqlarni olib tashlaymiz
    token = os.environ["BOT_TOKEN"].strip(" \t\r\n\"'")
    os.environ["GEMINI_API_KEY"] = os.environ["GEMINI_API_KEY"].strip(" \t\r\n\"'")
    base_url = os.getenv("WEBHOOK_URL") or os.environ["RENDER_EXTERNAL_URL"]
    secret = hashlib.sha256(token.encode()).hexdigest()

    bot = Bot(token)
    dp = Dispatcher()
    dp.include_router(router)

    async def on_startup():
        # Webhook o'chirilmaydi: uxlagan serverni Telegram so'rovi uyg'otadi
        await bot.set_webhook(f"{base_url.rstrip('/')}/webhook", secret_token=secret,
                              allowed_updates=dp.resolve_used_update_types())

    dp.startup.register(on_startup)

    app = web.Application()
    app.router.add_get("/", health)
    SimpleRequestHandler(dp, bot, secret_token=secret).register(app, path="/webhook")
    setup_application(app, dp, bot=bot)
    return app


if __name__ == "__main__":
    web.run_app(create_app(), host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
