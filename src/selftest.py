"""Checks imports and, when available, Windows OCR in a packaged build."""
import asyncio
import os
from PIL import Image, ImageDraw, ImageFont
from engine import _recognize, create_engine


def run():
    image = Image.new('RGB', (900, 180), 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('arial.ttf', 64)
    draw.text((20, 25), 'HELLO WORLD', fill='black', font=font)
    try:
        engine = create_engine()
    except RuntimeError as exc:
        if 'OCR انگلیسی ویندوز نصب نیست' in str(exc) and not os.environ.get('REQUIRE_OCR'):
            print('English OCR unavailable; package imports tested.')
            return
        raise
    result = asyncio.run(_recognize(image, engine))
    if 'HELLO' not in result.upper() or 'WORLD' not in result.upper():
        raise AssertionError(f'OCR did not recognize the test image: {result!r}')
    print('Windows OCR self-test passed:', result)
