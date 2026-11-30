"""Local Windows OCR and explicit, single-window capture."""
import asyncio
import ctypes
import io
import os

import win32con
import win32gui
import win32process
import win32ui
from PIL import Image, ImageOps, ImageStat
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import BitmapDecoder
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import InMemoryRandomAccessStream


def windows():
    """Return visible titled top-level windows, excluding this process."""
    found = []

    def visit(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or not win32gui.GetWindowText(hwnd).strip():
            return
        if win32gui.GetWindow(hwnd, win32con.GW_OWNER):
            return
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if pid != os.getpid():
            found.append((hwnd, pid, win32gui.GetWindowText(hwnd).strip()))

    win32gui.EnumWindows(visit, None)
    return sorted(found, key=lambda row: row[2].casefold())


def capture_window(hwnd, pid):
    if not win32gui.IsWindow(hwnd) or win32process.GetWindowThreadProcessId(hwnd)[1] != pid:
        raise RuntimeError('پنجره بسته شده است؛ دوباره آن را انتخاب کنید.')
    if win32gui.IsIconic(hwnd):
        raise RuntimeError('پنجره مینیمایز است؛ ابتدا آن را باز کنید.')
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    width, height = right - left, bottom - top
    if width <= 0 or height <= 0 or width * height > 100_000_000:
        raise RuntimeError('اندازهٔ پنجره معتبر نیست.')
    source_handle = win32gui.GetWindowDC(hwnd)
    if not source_handle:
        raise RuntimeError('دسترسی به تصویر پنجره ممکن نیست.')
    source = memory = bitmap = old = None
    try:
        source = win32ui.CreateDCFromHandle(source_handle)
        memory = source.CreateCompatibleDC()
        bitmap = win32ui.CreateBitmap()
        bitmap.CreateCompatibleBitmap(source, width, height)
        old = memory.SelectObject(bitmap)
        if not ctypes.windll.user32.PrintWindow(hwnd, memory.GetSafeHdc(), 2):
            raise RuntimeError('این برنامه اجازهٔ تصویربرداری از پنجره را نمی‌دهد.')
        info = bitmap.GetInfo()
        image = Image.frombuffer('RGB', (info['bmWidth'], info['bmHeight']),
                                 bitmap.GetBitmapBits(True), 'raw', 'BGRX', 0, 1).copy()
        if max(channel[1] for channel in image.getextrema()) <= 3:
            raise RuntimeError('تصویر پنجره سیاه است. پنجره را باز و قابل مشاهده نگه دارید؛ برخی برنامه‌ها ضبط را مسدود می‌کنند.')
        return image
    finally:
        if old is not None and memory is not None:
            memory.SelectObject(old)
        if bitmap is not None:
            win32gui.DeleteObject(bitmap.GetHandle())
        if memory is not None:
            memory.DeleteDC()
        if source is not None:
            source.DeleteDC()
        win32gui.ReleaseDC(hwnd, source_handle)


def create_engine():
    # Use any installed English OCR recognizer, independent of Windows display language.
    languages = OcrEngine.available_recognizer_languages
    for language in languages:
        if language.language_tag.lower().split('-')[0] == 'en':
            engine = OcrEngine.try_create_from_language(language)
            if engine:
                return engine
    raise RuntimeError('OCR انگلیسی ویندوز نصب نیست. در Settings > Time & language > Language & region، زبان English را با قابلیت OCR نصب کنید.')


def prepare_image(image, limit):
    """Improve contrast for both dark and light interfaces without altering the source."""
    gray = ImageOps.grayscale(image)
    if ImageStat.Stat(gray).mean[0] < 128:
        gray = ImageOps.invert(gray)
    gray = ImageOps.autocontrast(gray)
    width, height = gray.size
    scale = min(2.0, limit / max(width, height))
    if scale > 1:
        gray = gray.resize((max(1, int(width * scale)), max(1, int(height * scale))), Image.Resampling.LANCZOS)
    elif scale < 1:
        gray.thumbnail((limit, limit), Image.Resampling.LANCZOS)
    return gray.convert('RGB')


async def _recognize(image, engine):
    limit = OcrEngine.max_image_dimension
    image = prepare_image(image, limit)
    if max(image.size) > limit:
        image = image.copy()
        image.thumbnail((limit, limit), Image.Resampling.LANCZOS)
    data = io.BytesIO()
    image.save(data, format='PNG')
    stream = InMemoryRandomAccessStream()
    try:
        await stream.write_async(data.getvalue())
        stream.seek(0)
        decoder = await BitmapDecoder.create_async(stream)
        bitmap = await decoder.get_software_bitmap_async()
        try:
            result = await engine.recognize_async(bitmap)
            return '\n'.join(line.text for line in result.lines)
        finally:
            bitmap.close()
    finally:
        stream.close()


def recognize(image):
    # Create the WinRT objects inside the same worker thread/event loop.
    async def run():
        return await _recognize(image, create_engine())
    return asyncio.run(run())
