"""Capture a separate application's window, covered and after minimize/restore."""
import subprocess
import sys
import time
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import win32con
import win32gui
from engine import capture_graphics, restore_in_background

# Target must be another process, as the actual VPN is. A same-thread Tk target
# cannot process an asynchronous restore while the test thread is waiting.
target = subprocess.Popen([sys.executable, '-c', '''
import tkinter as tk
root = tk.Tk()
root.title('Capture Test Target 8dcb')
root.geometry('380x260+80+80')
root.configure(background='#174bb9')
root.mainloop()
'''])
root = None
try:
    hwnd = 0
    deadline = time.monotonic() + 10
    while not hwnd and time.monotonic() < deadline:
        hwnd = win32gui.FindWindow(None, 'Capture Test Target 8dcb')
        time.sleep(.1)
    if not hwnd:
        raise RuntimeError('Target window not found')
    root = tk.Tk()
    root.title('Capture Test Cover 8dcb')
    root.geometry('420x300+60+60')
    root.configure(background='#c51b1b')
    root.attributes('-topmost', True)
    root.lift()
    root.update()
    time.sleep(1)
    root.update()

    def assert_target():
        image = capture_graphics(hwnd)
        red, green, blue = image.getpixel((image.width // 2, image.height // 2))
        if not (blue > red * 1.4 and blue > green * 1.2):
            raise AssertionError(f'Expected target blue, got pixel {(red, green, blue)}')

    assert_target()
    print('Captured covered target')
    win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
    time.sleep(.5)
    if not win32gui.IsIconic(hwnd):
        raise AssertionError('Target was not minimized')
    previous = win32gui.GetForegroundWindow()
    restore_in_background(hwnd)
    if win32gui.IsIconic(hwnd):
        raise AssertionError('Target remains minimized')
    if previous and win32gui.GetForegroundWindow() != previous:
        raise AssertionError('Restoring target stole focus')
    assert_target()
    print('Restored minimized target without activation and captured it')
finally:
    if root is not None:
        root.destroy()
    target.terminate()
    target.wait(timeout=5)
