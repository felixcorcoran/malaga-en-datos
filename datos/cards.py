"""Share images (Open Graph): a 1200 x 630 PNG per page worth sharing.

Drawn with Pillow from the stored data, in the site's colours, with Inter
(SIL Open Font License, cut to Latin characters, in ``datos/fonts``).
"""

import io
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1200, 630
MARGIN = 72
BACKGROUND = "#fbfaf7"
TEXT = "#1c1917"
MUTED = "#57534e"
ACCENT = "#c2410c"
SEA = "#0e7490"
LINE = "#e7e5e4"
FONTS = Path(__file__).parent / "fonts"


@cache
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONTS / ("Inter-Bold.ttf" if bold else "Inter-Regular.ttf"), size)


@dataclass(frozen=True)
class Card:
    kicker: str  # small line above the title, e.g. the section
    title: str
    figure: str = ""  # the big number
    figure_label: str = ""  # what the number is
    note: str = ""  # one more line under it
    curve: Sequence[float] = ()  # a small line chart, values over the day
    curve_label: str = ""


def _fit(draw: ImageDraw.ImageDraw, text: str, width: int, size: int, bold: bool) -> int:
    """The largest size, down from ``size``, at which ``text`` fits in ``width``."""
    while size > 24 and draw.textlength(text, font=font(size, bold)) > width:
        size -= 2
    return size


def _shorten(draw: ImageDraw.ImageDraw, text: str, width: int, face: ImageFont.FreeTypeFont) -> str:
    if draw.textlength(text, font=face) <= width:
        return text
    while text and draw.textlength(text + "…", font=face) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def _curve(
    draw: ImageDraw.ImageDraw, values: Sequence[float], box: tuple[int, int, int, int]
) -> None:
    left, top, right, bottom = box
    draw.line([(left, bottom), (right, bottom)], fill=LINE, width=2)
    if len(values) < 2:
        return
    highest = max(values) or 1.0
    step = (right - left) / (len(values) - 1)
    points = [
        (left + i * step, bottom - (bottom - top) * value / highest)
        for i, value in enumerate(values)
    ]
    draw.line(points, fill=SEA, width=6, joint="curve")


def render(card: Card) -> bytes:
    image = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(image)
    inner = WIDTH - 2 * MARGIN

    # Brand, top left, and a strip of the accent colour along the bottom.
    draw.text((MARGIN, 56), "Málaga", font=font(34, bold=True), fill=TEXT)
    brand = draw.textlength("Málaga ", font=font(34, bold=True))
    draw.text((MARGIN + brand, 56), "en datos", font=font(34, bold=True), fill=ACCENT)
    draw.rectangle([(0, HEIGHT - 14), (WIDTH, HEIGHT)], fill=ACCENT)

    y = 150
    kicker = font(30)
    draw.text((MARGIN, y), _shorten(draw, card.kicker, inner, kicker), font=kicker, fill=MUTED)
    y += 48
    size = _fit(draw, card.title, inner, 76, bold=True)
    title = font(size, bold=True)
    draw.text((MARGIN, y), _shorten(draw, card.title, inner, title), font=title, fill=TEXT)
    y += size + 44

    if card.figure:
        big = font(112, bold=True)
        draw.text((MARGIN, y), card.figure, font=big, fill=ACCENT)
        after = MARGIN + draw.textlength(card.figure, font=big) + 24
        label = font(34)
        room = int(WIDTH - MARGIN - after)
        if card.figure_label and room > 200:
            words = _shorten(draw, card.figure_label, room, label)
            draw.text((after, y + 62), words, font=label, fill=MUTED)
        y += 150
    if card.curve:
        _curve(draw, card.curve, (MARGIN, y, WIDTH - MARGIN, y + 140))
        if card.curve_label:
            draw.text((MARGIN, y + 152), card.curve_label, font=font(26), fill=MUTED)
        y += 200
    if card.note:
        note = font(32)
        draw.text((MARGIN, y), _shorten(draw, card.note, inner, note), font=note, fill=MUTED)

    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()
