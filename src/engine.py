"""Local Windows OCR and explicit, single-window capture."""
import asyncio
import ctypes
import io
import os
import threading
import time

import win32api
import win32con
import win32gui
import win32process
import win32ui
from PIL import Image, ImageOps, ImageStat
from windows_capture import WindowsCapture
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


def capture_graphics(hwnd, timeout=3.0):
    """Capture the target HWND, even if it is covered by other windows.

    A fresh session avoids returning a stale cached frame on unchanged windows.
    We never fall back to a desktop screenshot, which could read another window.
    """
    event = threading.Event()
    result = {}
    capture = WindowsCapture(window_hwnd=hwnd, cursor_capture=False)

    @capture.event
    def on_frame_arrived(frame, control):
        try:
            result['image'] = Image.frombytes('RGBA', (frame.width, frame.height),
                                               frame.frame_buffer.tobytes(), 'raw', 'BGRA').convert('RGB')
        except Exception as exc:
            result['error'] = exc
        finally:
            control.stop()
            event.set()

    @capture.event
    def on_closed():
        event.set()

    control = capture.start_free_threaded()
    try:
        if not event.wait(timeout):
            raise RuntimeError('دریافت تصویر پنجره به پایان مهلت رسید.')
    finally:
        control.stop()
    if 'error' in result:
        raise RuntimeError('خواندن فریم پنجره ناموفق بود.') from result['error']
    if 'image' not in result:
        raise RuntimeError('پنجره پیش از دریافت تصویر بسته شد.')
    return result['image']


def restore_in_background(hwnd, timeout=2.0):
    """Restore only on explicit user opt-in, without activating the window.

    Keep it behind other windows; leave it restored for subsequent captures.
    """
    flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE
    win32gui.SetWindowPos(hwnd, win32con.HWND_BOTTOM, 0, 0, 0, 0, flags)
    if not ctypes.windll.user32.ShowWindowAsync(ctypes.c_void_p(hwnd), win32con.SW_SHOWNOACTIVATE):
        raise RuntimeError('باز کردن پنجرهٔ VPN در پس‌زمینه ممکن نشد.')
    deadline = time.monotonic() + timeout
    while win32gui.IsIconic(hwnd) and time.monotonic() < deadline:
        time.sleep(.05)
    if win32gui.IsIconic(hwnd):
        raise RuntimeError('باز کردن پنجرهٔ مینیمایز در پس‌زمینه ممکن نشد.')
    win32gui.SetWindowPos(hwnd, win32con.HWND_BOTTOM, 0, 0, 0, 0, flags)
    # Give the application time to paint its restored window, not the stale frame.
    time.sleep(.3)


def capture_window(hwnd, pid, restore_minimized=False):
    if not win32gui.IsWindow(hwnd) or win32process.GetWindowThreadProcessId(hwnd)[1] != pid:
        raise RuntimeError('پنجره بسته شده است؛ دوباره آن را انتخاب کنید.')
    if win32gui.IsIconic(hwnd):
        if not restore_minimized:
            raise RuntimeError('پنجرهٔ VPN مینیمایز است؛ آن را باز کنید یا گزینهٔ باز کردن در پس‌زمینه را فعال کنید.')
        restore_in_background(hwnd)
        if not win32gui.IsWindow(hwnd) or win32process.GetWindowThreadProcessId(hwnd)[1] != pid:
            raise RuntimeError('پنجرهٔ VPN بسته شده است.')
    try:
        image = capture_graphics(hwnd)
        if max(channel[1] for channel in image.getextrema()) <= 3:
            raise RuntimeError('تصویر پنجره سیاه است.')
        return image
    except Exception:
        # Legacy fallback for systems where Windows Graphics Capture is unavailable.
        # PrintWindow may return an incomplete frame for GPU-rendered windows.
        return capture_print_window(hwnd)


def capture_print_window(hwnd):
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


async def _recognize(image, engine, with_lines=False):
    limit = OcrEngine.max_image_dimension
    original_size = image.size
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
            if not with_lines:
                return '\n'.join(line.text for line in result.lines)
            # Coordinates of WinRT words refer to the prepared (possibly resized)
            # bitmap; convert back to the original captured image dimensions.
            sx = original_size[0] / image.width
            sy = original_size[1] / image.height
            lines = []
            for line in result.lines:
                words = list(line.words)
                if not words:
                    continue
                rects = [word.bounding_rect for word in words]
                lines.append((line.text,
                              min(r.x for r in rects) * sx,
                              min(r.y for r in rects) * sy,
                              max(r.x + r.width for r in rects) * sx,
                              max(r.y + r.height for r in rects) * sy))
            return lines
        finally:
            bitmap.close()
    finally:
        stream.close()


def recognize(image):
    # Create the WinRT objects inside the same worker thread/event loop.
    async def run():
        return await _recognize(image, create_engine())
    return asyncio.run(run())


def recognize_lines(image):
    async def run():
        return await _recognize(image, create_engine(), with_lines=True)
    return asyncio.run(run())


def window_rect(hwnd, pid):
    if not win32gui.IsWindow(hwnd) or win32process.GetWindowThreadProcessId(hwnd)[1] != pid:
        raise RuntimeError('پنجرهٔ VPN بسته شده است.')
    if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
        raise RuntimeError('پنجرهٔ VPN باز نیست یا مینیمایز است.')
    return win32gui.GetWindowRect(hwnd)



def capture_window_snapshot(hwnd, pid, restore_minimized=False):
    # Measure on both sides of capture; never use an image of a different
    # layout to calculate a click in a newly resized or moved window.
    if not win32gui.IsWindow(hwnd) or win32process.GetWindowThreadProcessId(hwnd)[1] != pid:
        raise RuntimeError('پنجرهٔ VPN بسته شده است.')
    if win32gui.IsIconic(hwnd):
        if not restore_minimized:
            raise RuntimeError('پنجرهٔ VPN مینیمایز است؛ آن را باز کنید یا گزینهٔ باز کردن در پس‌زمینه را فعال کنید.')
        restore_in_background(hwnd)
    before = window_rect(hwnd, pid)
    image = capture_window(hwnd, pid)
    if window_rect(hwnd, pid) != before:
        raise RuntimeError('پنجره هنگام خواندن تغییر کرد؛ دوباره بررسی می‌شود.')
    return image, before


def click_connect(hwnd, pid, point, image_size, rect, hold=.25):
    """Post a held click to the chosen window only, without moving the cursor.

    Applications may ignore synthetic messages; no connection success is inferred.
    A moved/resized/replaced/minimized window is never clicked using stale OCR.
    """
    if window_rect(hwnd, pid) != rect:
        raise RuntimeError('پنجره تغییر مکان یا اندازه داده؛ کلیک لغو شد.')
    left, top, right, bottom = rect
    width, height = image_size
    if width <= 0 or height <= 0 or not (0 <= point[0] < width and 0 <= point[1] < height):
        raise RuntimeError('مختصات دکمه معتبر نیست؛ کلیک لغو شد.')
    screen = (left + round(point[0] * (right - left) / width),
              top + round(point[1] * (bottom - top) / height))
    root_point = win32gui.ScreenToClient(hwnd, screen)
    client = win32gui.GetClientRect(hwnd)
    if not (0 <= root_point[0] < client[2] and 0 <= root_point[1] < client[3]):
        raise RuntimeError('دکمه بیرون محدودهٔ پنجره است؛ کلیک لغو شد.')
    target = hwnd
    local = root_point
    # Browsers and other multi-process UIs can legitimately host a child in
    # another process. Require it to be a true descendant of the selected VPN
    # window instead of rejecting it simply because its PID differs.
    while True:
        child = win32gui.ChildWindowFromPointEx(target, local, win32con.CWP_SKIPINVISIBLE | win32con.CWP_SKIPDISABLED | win32con.CWP_SKIPTRANSPARENT)
        if not child or child == target:
            break
        if not win32gui.IsWindow(child) or not win32gui.IsChild(hwnd, child):
            raise RuntimeError('پنجرهٔ دکمه معتبر نیست؛ کلیک لغو شد.')
        target = child
        local = win32gui.ScreenToClient(target, screen)
    if window_rect(hwnd, pid) != rect:
        raise RuntimeError('پنجره تغییر کرده؛ کلیک لغو شد.')
    target_pid = win32process.GetWindowThreadProcessId(target)[1]
    if target != hwnd and not win32gui.IsChild(hwnd, target):
        raise RuntimeError('پنجرهٔ دکمه تغییر کرده؛ کلیک لغو شد.')
    lparam = win32api.MAKELONG(local[0], local[1])
    win32gui.PostMessage(target, win32con.WM_MOUSEMOVE, 0, lparam)
    win32gui.PostMessage(target, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lparam)
    try:
        time.sleep(hold)
    finally:
        # Always release a delivered press, including if the monitor is stopped.
        if win32gui.IsWindow(target) and win32process.GetWindowThreadProcessId(target)[1] == target_pid:
            win32gui.PostMessage(target, win32con.WM_LBUTTONUP, 0, lparam)
