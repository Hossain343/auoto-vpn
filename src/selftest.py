"""Check Windows OCR on synthetic versions of the VPN's status labels."""
import asyncio
import os
from PIL import Image, ImageDraw, ImageFont
from engine import _recognize, create_engine
from status import State, classify


def run():
    try:
        engine = create_engine()
    except RuntimeError as exc:
        if 'OCR انگلیسی ویندوز نصب نیست' in str(exc) and not os.environ.get('REQUIRE_OCR'):
            print('English OCR unavailable; package imports tested.')
            return
        raise
    font = ImageFont.truetype('arial.ttf', 64)
    for label, expected in [('Stop', State.CONNECTED), ('Connect', State.DISCONNECTED),
                            ('Connecting', State.CONNECTING), ('Disconnecting', State.DISCONNECTING)]:
        image = Image.new('RGB', (900, 180), '#001633')
        ImageDraw.Draw(image).text((20, 25), label, fill='white', font=font)
        result = asyncio.run(_recognize(image, engine))
        if classify(result) != expected:
            raise AssertionError(f'OCR for {label!r} returned {result!r}')
        print('OCR test passed:', result)
