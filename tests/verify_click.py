"""Verify held, targeted background click to a separate test application."""
import os
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import win32gui
import win32process
from engine import click_connect, window_rect

with tempfile.TemporaryDirectory() as temp:
    out = os.path.join(temp, 'events.txt')
    target = subprocess.Popen([sys.executable, '-c', '''
import sys, time, win32api, win32con, win32gui

def handler(hwnd, msg, wp, lp):
    if msg in (win32con.WM_LBUTTONDOWN, win32con.WM_LBUTTONUP):
        with open(sys.argv[1], 'a') as file:
            file.write(str(msg) + ' ' + str(time.monotonic()) + "\\n")
    return win32gui.DefWindowProc(hwnd, msg, wp, lp)
wc = win32gui.WNDCLASS()
wc.hInstance = win32api.GetModuleHandle(None)
wc.lpszClassName = 'ClickTestTarget8dcb'
wc.lpfnWndProc = handler
win32gui.RegisterClass(wc)
hwnd = win32gui.CreateWindow(wc.lpszClassName, 'Click Test Target 8dcb', win32con.WS_OVERLAPPEDWINDOW | win32con.WS_VISIBLE, 100, 100, 400, 300, 0, 0, wc.hInstance, None)
win32gui.UpdateWindow(hwnd)
win32gui.PumpMessages()
''', out])
    cover = None
    child_process = None
    try:
        deadline = time.monotonic() + 10
        hwnd = 0
        while not hwnd and time.monotonic() < deadline:
            hwnd = win32gui.FindWindow(None, 'Click Test Target 8dcb')
            time.sleep(.1)
        if not hwnd:
            raise RuntimeError('Target window not found')
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        cover = tk.Tk()
        cover.title('Click Test Cover 8dcb')
        cover.geometry('450x350+80+80')
        cover.attributes('-topmost', True)
        cover.update()
        time.sleep(.5)
        foreground = win32gui.GetForegroundWindow()
        rect = window_rect(hwnd, pid)
        size = (rect[2] - rect[0], rect[3] - rect[1])
        click_connect(hwnd, pid, (size[0] // 2, size[1] // 2), size, rect)
        deadline = time.monotonic() + 3
        while (not os.path.exists(out) or len(Path(out).read_text().splitlines()) < 2) and time.monotonic() < deadline:
            time.sleep(.1)
        lines = Path(out).read_text().splitlines()
        if len(lines) != 2:
            raise AssertionError(f'Expected down and up: {lines}')
        first, second = [line.split() for line in lines]
        duration = float(second[1]) - float(first[1])
        if first[0] != '513' or second[0] != '514' or not .20 <= duration <= 2:
            raise AssertionError(f'Wrong events or hold time: {lines}')
        if foreground and win32gui.GetForegroundWindow() != foreground:
            raise AssertionError('Click activated target window')
        print(f'Covered target got press and release after {duration:.2f}s without activation')
        # The VPN's rendered child may be owned by a different process from
        # its top-level HWND. Create exactly that cross-process arrangement.
        os.remove(out)
        child_process = subprocess.Popen([sys.executable, '-c', '''
import sys, time, win32api, win32con, win32gui

def handler(hwnd, msg, wp, lp):
    if msg in (win32con.WM_LBUTTONDOWN, win32con.WM_LBUTTONUP):
        with open(sys.argv[2], 'a') as file:
            file.write(str(msg) + ' ' + str(time.monotonic()) + "\\n")
    return win32gui.DefWindowProc(hwnd, msg, wp, lp)
wc = win32gui.WNDCLASS()
wc.hInstance = win32api.GetModuleHandle(None)
wc.lpszClassName = 'CrossProcessChild8dcb'
wc.lpfnWndProc = handler
win32gui.RegisterClass(wc)
win32gui.CreateWindow(wc.lpszClassName, 'Cross-process child', win32con.WS_CHILD | win32con.WS_VISIBLE, 0, 0, 400, 300, int(sys.argv[1]), 0, wc.hInstance, None)
win32gui.PumpMessages()
''', str(hwnd), out])
        deadline = time.monotonic() + 10
        child = 0
        while not child and time.monotonic() < deadline:
            child = win32gui.FindWindowEx(hwnd, 0, 'CrossProcessChild8dcb', None)
            time.sleep(.1)
        if not child:
            raise AssertionError('Cross-process child did not appear')
        if win32process.GetWindowThreadProcessId(child)[1] == pid:
            raise AssertionError('Child should run in another process')
        click_connect(hwnd, pid, (size[0] // 2, size[1] // 2), size, rect)
        deadline = time.monotonic() + 3
        while (not os.path.exists(out) or len(Path(out).read_text().splitlines()) < 2) and time.monotonic() < deadline:
            time.sleep(.1)
        lines = Path(out).read_text().splitlines() if os.path.exists(out) else []
        if len(lines) != 2 or [line.split()[0] for line in lines] != ['513', '514']:
            raise AssertionError(f'Cross-process child did not receive click: {lines}')
        print('Cross-process descendant received click without activating parent')
    finally:
        if cover is not None:
            cover.destroy()
        if child_process is not None:
            child_process.terminate()
            child_process.wait(timeout=5)
        target.terminate()
        target.wait(timeout=5)
