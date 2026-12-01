"""Monitor the visible Hotspot Shield window using local Windows OCR."""
import ctypes
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

from engine import capture_window, recognize, windows
from status import State, classify, target_windows

INTERVAL_MS = 2000
COLORS = {
    State.CONNECTED: '#15815b',
    State.DISCONNECTED: '#d45151',
    State.CONNECTING: '#bc7816',
    State.DISCONNECTING: '#bc7816',
    State.UNKNOWN: '#586a81',
}


def check_vpn(restore_minimized=False):
    matches = target_windows(windows())
    if not matches:
        return State.UNKNOWN, 'پنجرهٔ Hotspot Shield پیدا نشد؛ برنامه را باز کنید.'
    if len(matches) > 1:
        return State.UNKNOWN, 'چند پنجرهٔ Hotspot Shield پیدا شد؛ فقط یکی را باز نگه دارید.'
    hwnd, pid, _ = matches[0]
    image = capture_window(hwnd, pid, restore_minimized=restore_minimized)
    # Isolate the central status area so small transition text is enlarged by OCR
    # and labels elsewhere in the window cannot be mistaken for its status.
    width, height = image.size
    area = image.crop((int(width * .2), int(height * .12), int(width * .8), int(height * .8)))
    state = classify(recognize(area))
    if state == State.UNKNOWN:
        state = classify(recognize(image))
    if state == State.UNKNOWN:
        return state, 'وضعیت از تصویر تشخیص داده نشد. پنجره را باز نگه دارید و دوباره بررسی کنید.'
    return state, 'آخرین بررسی: ' + time.strftime('%H:%M:%S')


class App:
    def __init__(self, root):
        self.root = root
        root.title('VPN Status Monitor | وضعیت اتصال')
        root.geometry('630x470')
        root.minsize(570, 420)
        root.configure(bg='#f2f5f9')
        self.results = queue.Queue()
        self.busy = False
        self.pending = False
        self.closed = False
        self.state_text = tk.StringVar(value='در حال بررسی…')
        self.detail = tk.StringVar(value='پنجرهٔ Hotspot Shield به‌صورت خودکار پیدا می‌شود.')
        self.restore_minimized = tk.BooleanVar(value=False)
        self.build_ui()
        self.refresh()
        self.root.after(100, self.poll)
        self.root.after(INTERVAL_MS, self.tick)
        self.root.protocol('WM_DELETE_WINDOW', self.close)

    def build_ui(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TFrame', background='#f2f5f9')
        style.configure('TLabel', background='#f2f5f9', foreground='#17263f', font=('Segoe UI', 10))
        style.configure('Title.TLabel', font=('Segoe UI', 21, 'bold'))
        style.configure('Sub.TLabel', foreground='#53647b', font=('Segoe UI', 10))
        style.configure('Accent.TButton', font=('Segoe UI', 11, 'bold'), padding=(20, 9), background='#315fda', foreground='white')
        style.map('Accent.TButton', background=[('active', '#244db9')])
        frame = ttk.Frame(self.root, padding=24)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Hotspot Shield', style='Title.TLabel').pack(anchor='center')
        ttk.Label(frame, text='وضعیت اتصال VPN', style='Sub.TLabel').pack(anchor='center', pady=(3, 18))
        card = tk.Frame(frame, bg='white', highlightbackground='#dfe7f0', highlightthickness=1)
        card.pack(fill='both', expand=True)
        tk.Label(card, text='وضعیت فعلی', bg='white', fg='#687990', font=('Segoe UI', 10)).pack(pady=(16, 1))
        self.state_label = tk.Label(card, textvariable=self.state_text, bg='white', fg=COLORS[State.UNKNOWN], font=('Segoe UI', 23, 'bold'))
        self.state_label.pack(pady=4)
        tk.Label(card, textvariable=self.detail, bg='white', fg='#64748b', font=('Segoe UI', 9), wraplength=470, justify='center').pack(padx=15, pady=(0, 10))
        ttk.Checkbutton(frame, text='اگر VPN مینیمایز شد، آن را در پس‌زمینه باز کن',
                        variable=self.restore_minimized).pack(pady=(10, 0))
        ttk.Button(frame, text='↻  بررسی دوباره', style='Accent.TButton', command=self.refresh).pack(pady=(8, 4))
        ttk.Label(frame, text='بررسی خودکار هر ۲ ثانیه · پردازش آفلاین', style='Sub.TLabel').pack()

    def refresh(self):
        if self.closed:
            return
        if self.busy:
            # Run a fresh check after the current one; do not present its stale result.
            self.pending = True
            self.state_text.set('در حال بررسی…')
            self.state_label.configure(fg=COLORS[State.UNKNOWN])
            self.detail.set('در انتظار بررسی جدید…')
            return
        self.busy = True
        self.state_text.set('در حال بررسی…')
        self.state_label.configure(fg=COLORS[State.UNKNOWN])
        self.detail.set('در حال خواندن پنجره…')
        restore_minimized = self.restore_minimized.get()
        def worker():
            try:
                result = check_vpn(restore_minimized)
            except Exception as exc:
                result = (State.UNKNOWN, f'خطا در بررسی: {exc}')
            self.results.put(result)
        threading.Thread(target=worker, daemon=True).start()

    def tick(self):
        if self.closed:
            return
        if not self.busy:
            self.refresh()
        self.root.after(INTERVAL_MS, self.tick)

    def poll(self):
        if self.closed:
            return
        try:
            while True:
                state, detail = self.results.get_nowait()
                self.busy = False
                if self.pending:
                    self.pending = False
                    self.refresh()
                    continue
                self.state_text.set(state.value)
                self.state_label.configure(fg=COLORS[state])
                self.detail.set(detail)
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def close(self):
        self.closed = True
        self.root.destroy()


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    if '--self-test' in sys.argv:
        try:
            from selftest import run
            run()
        except Exception:
            import os
            import traceback
            path = os.environ.get('SELFTEST_LOG')
            if path:
                with open(path, 'a', encoding='utf-8') as file:
                    traceback.print_exc(file=file)
            sys.exit(1)
    else:
        main()
