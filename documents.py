"""Tayyor matndan .docx va .pptx fayl yasash (diskka yozilmaydi)."""
import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from pptx import Presentation
from pptx.dml.color import RGBColor as SlideColor
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.util import Inches
from pptx.util import Pt as SlidePt

# XML fayllarga yozib bo'lmaydigan boshqaruv belgilari
_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")


def _clean(text: str) -> str:
    return _BAD.sub("", text).replace("**", "").strip()


def _add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    paragraph._p.append(field)


def build_docx(report, language: str) -> bytes:
    labels = {
        "o'zbek": ("REFERAT", "Mavzu", "Kirish", "Xulosa", "Foydalanilgan adabiyotlar"),
        "rus": ("РЕФЕРАТ", "Тема", "Введение", "Заключение", "Список литературы"),
        "ingliz": ("REPORT", "Topic", "Introduction", "Conclusion", "References"),
    }
    kind, topic_word, intro, outro, refs = labels[language]

    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.top_margin = section.bottom_margin = Cm(2)
    section.left_margin, section.right_margin = Cm(3), Cm(1.5)
    section.different_first_page_header_footer = True
    _add_page_number(section.footer.paragraphs[0])

    for name in ("Normal", "Heading 1"):
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style.font.size = Pt(14)
        style.font.color.rgb = RGBColor(0, 0, 0)
        fonts = style.element.rPr.rFonts
        for attr in list(fonts.attrib):
            if "Theme" in attr:
                del fonts.attrib[attr]
        fonts.set(qn("w:eastAsia"), "Times New Roman")
    normal = doc.styles["Normal"].paragraph_format
    normal.line_spacing = 1.5
    normal.space_after = Pt(0)

    def centered(text, size=14, bold=False, before=0):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(before)
        run = p.add_run(_clean(text))
        run.font.size, run.bold = Pt(size), bold

    centered(kind, 28, True, before=180)
    centered(f"{topic_word}: {report.title}", 16, before=24)
    doc.add_page_break()

    def block(heading, paragraphs):
        h = doc.add_heading(_clean(heading), level=1)
        h.alignment = WD_ALIGN_PARAGRAPH.CENTER
        h.paragraph_format.space_after = Pt(12)
        for text in paragraphs:
            p = doc.add_paragraph(_clean(text))
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.first_line_indent = Cm(1.25)

    block(intro, report.introduction)
    for part in report.sections:
        block(part.heading, part.paragraphs)
    block(outro, report.conclusion)
    if report.references:
        block(refs, [f"{i}. {r}" for i, r in enumerate(report.references, 1)])

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def build_pptx(deck) -> bytes:
    navy, white, dark = SlideColor(20, 40, 80), SlideColor(255, 255, 255), SlideColor(35, 35, 35)
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    def text_box(slide, left, top, width, height, lines, size, color, bold=False):
        frame = slide.shapes.add_textbox(left, top, width, height).text_frame
        frame.word_wrap = True
        frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
        for i, line in enumerate(lines):
            p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            p.text = _clean(line)
            p.space_after = SlidePt(14)
            p.font.size, p.font.bold, p.font.color.rgb = SlidePt(size), bold, color

    def fill(shape_fill):
        shape_fill.solid()
        shape_fill.fore_color.rgb = navy

    title = prs.slides.add_slide(blank)
    fill(title.background.fill)
    text_box(title, Inches(1), Inches(2.4), Inches(11.3), Inches(3), [deck.title], 44, white, True)

    for item in deck.slides:
        slide = prs.slides.add_slide(blank)
        bar = slide.shapes.add_shape(1, 0, 0, prs.slide_width, Inches(1.5))
        fill(bar.fill)
        bar.line.fill.background()
        text_box(slide, Inches(0.7), Inches(0.3), Inches(12), Inches(1), [item.heading], 30, white, True)
        bullets = [f"• {b}" for b in item.bullets[:5]]
        text_box(slide, Inches(0.9), Inches(1.9), Inches(11.5), Inches(5), bullets, 22, dark)

    buffer = io.BytesIO()
    prs.save(buffer)
    return buffer.getvalue()
