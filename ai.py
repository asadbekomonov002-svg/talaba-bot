"""Gemini orqali referat va taqdimot matnini yaratish."""
import asyncio
import logging
import os

from google import genai
from google.genai import errors, types
from pydantic import BaseModel

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

_client = None


class Section(BaseModel):
    heading: str
    paragraphs: list[str]


class Report(BaseModel):
    title: str
    introduction: list[str]
    sections: list[Section]
    conclusion: list[str]
    references: list[str]


class Slide(BaseModel):
    heading: str
    bullets: list[str]


class Deck(BaseModel):
    title: str
    slides: list[Slide]


async def _generate(prompt: str, schema: type[BaseModel]):
    global _client
    if _client is None:
        _client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=schema,
        max_output_tokens=32000,
    )
    for attempt in range(3):
        try:
            response = await _client.aio.models.generate_content(
                model=MODEL, contents=prompt, config=config
            )
            return schema.model_validate_json(response.text or "")
        except errors.APIError as error:
            # 429 - limit, 5xx - vaqtinchalik server xatosi: qayta urinamiz
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            logging.warning("Gemini %s, qayta urinish", error.code)
        except ValueError:
            if attempt == 2:
                raise
            logging.warning("Gemini noto'g'ri javob qaytardi, qayta urinish")
        await asyncio.sleep(10 * (attempt + 1))


async def make_report(topic: str, language: str, pages: int) -> Report:
    prompt = f"""Mavzu: {topic}
Til: {language}
Shu mavzuda talaba uchun referat yoz. Hajmi taxminan {pages * 280} so'z.
Tuzilishi: kirish, {max(3, pages // 2)} ta bo'lim, xulosa, adabiyotlar.
Butun matn (sarlavhalar ham) ko'rsatilgan tilda bo'lsin.
Oddiy matn yoz, markdown belgilarisiz. Sarlavhalarni raqamlama.
Adabiyotlarga faqat mavjudligiga ishonching komil manbalarni yoz.
Aniq bo'lmagan raqam va iqtiboslarni to'qib chiqarma."""
    return await _generate(prompt, Report)


async def make_deck(topic: str, language: str, slides: int) -> Deck:
    prompt = f"""Mavzu: {topic}
Til: {language}
Shu mavzuda taqdimot tayyorla: aniq {slides} ta slayd (titul slayddan tashqari).
Har bir slaydda qisqa sarlavha va 3-5 ta band, har bir band 18 so'zdan oshmasin.
Oxirgi slayd xulosa bo'lsin.
Butun matn ko'rsatilgan tilda bo'lsin. Markdown belgilarisiz yoz."""
    return await _generate(prompt, Deck)
