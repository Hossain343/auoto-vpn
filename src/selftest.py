"""Check Windows OCR on synthetic versions of the VPN's status labels."""
import asyncio
import os
from PIL import Image, ImageDraw, ImageFont
from engine import _recognize, create_engine
from status import State, classify


def log(message):
    path = os.environ.get('SELFTEST_LOG')
    if path:
        with open(path, 'a', encoding='utf-8') as file:
            file.write(message + '\n')


def run():
    log('starting OCR test')
    try:
        engine = create_engine()
    except RuntimeError as exc:
        if 'OCR انگلیسی ویندوز نصب نیست' in str(exc) and not os.environ.get('REQUIRE_OCR'):
            print('English OCR unavailable; package imports tested.')
            return
        raise
    log('engine created: ' + engine.recognizer_language.language_tag)
    fixture_dir = os.environ.get('SELFTEST_FIXTURES')
    if fixture_dir:
        for name, expected in [('connected', State.CONNECTED), ('disconnected', State.DISCONNECTED), ('disconnecting', State.DISCONNECTING), ('cancel-synthetic', State.CONNECTING)]:
            with Image.open(os.path.join(fixture_dir, name + '.png')) as image:
                result = asyncio.run(_recognize(image, engine))
                log(f'fixture {name}: {result!r}')
                if classify(result) != expected:
                    raise AssertionError(f'OCR for fixture {name}: {result!r}')
        return
    font = ImageFont.truetype('arial.ttf', 64)
    for label, expected in [('Stop', State.CONNECTED), ('Connect', State.DISCONNECTED),
                            ('Connecting', State.CONNECTING), ('Cancel', State.CONNECTING), ('Disconnecting', State.DISCONNECTING)]:
        log('testing ' + label)
        image = Image.new('RGB', (900, 180), '#001633')
        draw = ImageDraw.Draw(image)
        draw.text((20, 25), label, fill='white', font=font)
        log(f'font={font.path!r} bbox={draw.textbbox((20, 25), label, font=font)} extrema={image.getextrema()}')
        result = asyncio.run(_recognize(image, engine))
        if classify(result) != expected:
            raise AssertionError(f'OCR for {label!r} returned {result!r}')
        log('passed ' + label)
        print('OCR test passed:', result)
