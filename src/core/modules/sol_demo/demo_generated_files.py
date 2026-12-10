import io
import math

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A5
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from odoo.tools.misc import file_path

# A font bundled with Odoo that has the Vietnamese letters.
FONT = "web/static/fonts/sign/NotoSans-Regular.ttf"
FONT_NAME = "MedilabDemoNotoSans"
INK = (40, 40, 40)
AXES = (90, 90, 90)
TRACE = (31, 119, 180)


def pdf_document(title, lines):
    """A one-page A5 PDF of the title and the lines under it, the same bytes every time."""
    if FONT_NAME not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(FONT_NAME, file_path(FONT)))
    stream = io.BytesIO()
    page = canvas.Canvas(stream, pagesize=A5, invariant=1)
    page.setTitle(title)
    top = A5[1] - 50
    page.setFont(FONT_NAME, 13)
    page.drawString(40, top, title)
    page.setFont(FONT_NAME, 10)
    for number, line in enumerate(lines, start=1):
        page.drawString(40, top - 8 - 18 * number, line)
    page.showPage()
    page.save()
    return stream.getvalue()


def peak_image(title, axis_label):
    """A PNG of an absorbance peak over time, as an atomic absorption spectrometer draws a measurement."""
    width, height = 360, 200
    left, bottom, right, top = 40, height - 28, width - 12, 30
    image = Image.new("RGB", (width, height), "white")
    drawing = ImageDraw.Draw(image)
    font = ImageFont.truetype(file_path(FONT), 12)
    drawing.line([(left, top), (left, bottom), (right, bottom)], fill=AXES, width=1)
    span = right - left
    drawing.line(
        [
            (left + step, bottom - 2 - (bottom - top) * 0.9 * math.exp(-(((step / span - 0.45) / 0.07) ** 2) / 2))
            for step in range(span + 1)
        ],
        fill=TRACE,
        width=2,
    )
    drawing.text((left, 8), title, font=font, fill=INK)
    drawing.text((right - 80, bottom + 6), axis_label, font=font, fill=INK)
    output = io.BytesIO()
    image.convert("P", palette=Image.Palette.ADAPTIVE, colors=16).save(output, format="PNG", optimize=True)
    return output.getvalue()
