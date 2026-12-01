"""Windows interactive integration check: capture a target obscured by another window."""
import sys
import time
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import win32gui
from engine import capture_graphics, restore_in_background

root = tk.Tk()
root.title('Capture Test Target 8dcb')
root.geometry('380x260+80+80')
root.configure(background='#174bb9')
root.update()
time.sleep(1)
root.update()
hwnd = win32gui.FindWindow(None, 'Capture Test Target 8dcb')
if not hwnd:
    raise RuntimeError('Target window not found')
cover = tk.Toplevel(root)
cover.title('Capture Test Cover 8dcb')
cover.geometry('420x300+60+60')
cover.configure(background='#c51b1b')
cover.attributes('-topmost', True)
cover.lift()
root.update()
time.sleep(1)
root.update()
try:
    image = capture_graphics(hwnd)
    red, green, blue = image.getpixel((image.width // 2, image.height // 2))
    if not (blue > red * 1.4 and blue > green * 1.2):
        raise AssertionError(f'Expected target blue, got pixel {(red, green, blue)}')
    print('Windows Graphics Capture returned the covered target window')
    root.iconify()
    root.update()
    time.sleep(.4)
    root.update()
    if not win32gui.IsIconic(hwnd):
        raise AssertionError('Test target was not minimized')
    previous = win32gui.GetForegroundWindow()
    restore_in_background(hwnd)
    root.update()
    if win32gui.IsIconic(hwnd):
        raise AssertionError('Target remains minimized')
    if previous and win32gui.GetForegroundWindow() != previous:
        raise AssertionError('Restoring target stole focus')
    image = capture_graphics(hwnd)
    red, green, blue = image.getpixel((image.width // 2, image.height // 2))
    if not (blue > red * 1.4 and blue > green * 1.2):
        raise AssertionError(f'Expected restored target blue, got {(red, green, blue)}')
    print('Minimized target restored without activation and captured')
finally:
    root.destroy()
