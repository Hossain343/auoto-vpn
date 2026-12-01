"""Locally monitor and optionally reconnect the Hotspot Shield window."""
import ctypes
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

from automation import connect_point, next_delay, parse_interval, retry_due
from engine import capture_window_snapshot, click_connect, recognize_lines, windows
from status import State, classify, target_windows

COLORS = {
    State.CONNECTED: '#15815b', State.DISCONNECTED: '#d45151',
    State.CONNECTING: '#bc7816', State.DISCONNECTING: '#bc7816', State.UNKNOWN: '#586a81',
}


def check_vpn(restore_minimized=False):
    matches = target_windows(windows())
    if not matches:
        return State.UNKNOWN, 'پنجرهٔ Hotspot Shield پیدا نشد؛ برنامه را باز کنید.', None
    if len(matches) > 1:
        return State.UNKNOWN, 'چند پنجرهٔ VPN پیدا شد؛ فقط یکی را باز نگه دارید.', None
    hwnd, pid, _ = matches[0]
    image, rect = capture_window_snapshot(hwnd, pid, restore_minimized=restore_minimized)
    width, height = image.size
    x, y = int(width * .2), int(height * .12)
    area = image.crop((x, y, int(width * .8), int(height * .8)))
    lines = recognize_lines(area)
    state = classify('\n'.join(line[0] for line in lines))
    # Only the central Connect label may authorize a click. Full-frame OCR is
    # useful for display but can contain unrelated text or buttons.
    mapped = [(t, l+x, top+y, r+x, bottom+y) for t, l, top, r, bottom in lines]
    point = connect_point(mapped, width, height) if state == State.DISCONNECTED else None
    if state == State.UNKNOWN:
        state = classify('\n'.join(line[0] for line in recognize_lines(image)))
    if state == State.UNKNOWN:
        return state, 'وضعیت خوانا نیست؛ هیچ کلیکی انجام نمی‌شود.', None
    if state == State.DISCONNECTED and point is None:
        return state, 'دکمهٔ اتصال با اطمینان پیدا نشد؛ کلیک انجام نمی‌شود.', None
    return state, 'آخرین بررسی: ' + time.strftime('%H:%M:%S'), (hwnd, pid, point, image.size, rect) if point else None


class App:
    def __init__(self, root):
        self.root = root
        root.title('VPN Auto Connect | اتصال خودکار')
        root.geometry('690x610')
        root.minsize(620, 560)
        root.configure(bg='#f2f5f9')
        self.results = queue.Queue()
        self.lock = threading.Lock()
        self.active = False
        self.closed = False
        self.generation = 0
        self.busy = False
        self.timer = None
        self.last_attempt = None
        self.last_state = State.UNKNOWN
        self.last_target = None
        self.interval = 5.0
        self.interval_text = tk.StringVar(value='5')
        self.retry_interval = 3.0
        self.retry_text = tk.StringVar(value='3')
        self.state_text = tk.StringVar(value='خاموش')
        self.detail = tk.StringVar(value='برای شروع اسکن و اتصال خودکار، روشن کنید.')
        self.running_text = tk.StringVar(value='سیستم خاموش است')
        self.restore_minimized = tk.BooleanVar(value=False)
        self.build_ui()
        self.root.after(100, self.poll)
        self.root.protocol('WM_DELETE_WINDOW', self.close)

    def build_ui(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TFrame', background='#f2f5f9')
        style.configure('TLabel', background='#f2f5f9', foreground='#17263f', font=('Segoe UI', 10))
        style.configure('Title.TLabel', font=('Segoe UI', 21, 'bold'))
        style.configure('Sub.TLabel', foreground='#53647b', font=('Segoe UI', 10))
        style.configure('TButton', font=('Segoe UI', 10), padding=(12, 7))
        style.configure('Accent.TButton', font=('Segoe UI', 11, 'bold'), padding=(18, 8), background='#315fda', foreground='white')
        style.map('Accent.TButton', background=[('active', '#244db9')])
        frame = ttk.Frame(self.root, padding=20)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Hotspot Shield', style='Title.TLabel').pack(anchor='center')
        ttk.Label(frame, text='بررسی وضعیت و اتصال خودکار', style='Sub.TLabel').pack(anchor='center', pady=(2, 8))
        card = tk.Frame(frame, bg='white', highlightbackground='#dfe7f0', highlightthickness=1)
        card.pack(fill='both', expand=True)
        tk.Label(card, textvariable=self.running_text, bg='white', fg='#687990', font=('Segoe UI', 10)).pack(pady=(10, 1))
        self.state_label = tk.Label(card, textvariable=self.state_text, bg='white', fg=COLORS[State.UNKNOWN], font=('Segoe UI', 23, 'bold'))
        self.state_label.pack(pady=3)
        tk.Label(card, textvariable=self.detail, bg='white', fg='#64748b', font=('Segoe UI', 9), wraplength=560, justify='center').pack(padx=15, pady=(0, 8))
        row = ttk.Frame(frame)
        row.pack(pady=(9, 0))
        ttk.Button(row, text='▶ روشن', style='Accent.TButton', command=self.start).pack(side='left', padx=4)
        ttk.Button(row, text='■ خاموش', command=self.stop).pack(side='left', padx=4)
        interval_row = ttk.Frame(frame)
        interval_row.pack(pady=(8, 0))
        ttk.Label(interval_row, text='فاصلهٔ اسکن (ثانیه):').pack(side='left', padx=4)
        ttk.Entry(interval_row, textvariable=self.interval_text, width=7, justify='center').pack(side='left')
        click_row = ttk.Frame(frame)
        click_row.pack(pady=(6, 0))
        ttk.Label(click_row, text='فاصلهٔ کلیک‌ها در حالت قطع (ثانیه):').pack(side='left', padx=4)
        ttk.Entry(click_row, textvariable=self.retry_text, width=7, justify='center').pack(side='left')
        ttk.Button(click_row, text='اعمال زمان‌ها', command=self.apply_interval).pack(side='left', padx=5)
        ttk.Checkbutton(frame, text='اگر VPN مینیمایز شد، آن را در پس‌زمینه باز کن', variable=self.restore_minimized).pack(pady=(8, 0))
        ttk.Label(frame, text='هر کلیک ۰٫۲۵ ثانیه نگه داشته می‌شود؛ در حال اتصال کلیک نمی‌کند.', style='Sub.TLabel', wraplength=600).pack(pady=(8, 0))

    def apply_interval(self):
        try:
            scan_interval = parse_interval(self.interval_text.get(), 'اسکن')
            retry_interval = parse_interval(self.retry_text.get(), 'کلیک')
        except ValueError as exc:
            self.detail.set(str(exc))
            return False
        with self.lock:
            self.interval = scan_interval
            self.retry_interval = retry_interval
        self.detail.set(f'اسکن: {self.interval:g} ثانیه · فاصلهٔ کلیک‌ها: {self.retry_interval:g} ثانیه')
        if self.active and not self.busy:
            self.schedule(next_delay(self.interval, self.last_state, self.last_target, time.monotonic(), self.last_attempt, self.retry_interval))
        return True

    def start(self):
        if not self.apply_interval() or self.closed:
            return
        with self.lock:
            if self.active:
                return
            self.active = True
            self.generation += 1
        self.running_text.set('سیستم روشن است · اتصال خودکار فعال')
        self.state_text.set('در حال بررسی…')
        self.state_label.configure(fg=COLORS[State.UNKNOWN])
        self.detail.set('در حال خواندن پنجرهٔ VPN…')
        if not self.busy:
            self.launch()

    def cancel_timer(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None

    def stop(self):
        # A held press is completed and released before OFF returns; no new
        # click can start after this lock is acquired.
        with self.lock:
            self.active = False
            self.generation += 1
        self.cancel_timer()
        self.running_text.set('سیستم خاموش است')
        self.state_text.set('خاموش')
        self.state_label.configure(fg=COLORS[State.UNKNOWN])
        self.detail.set('اسکن و اتصال خودکار متوقف شد.')

    def schedule(self, seconds):
        self.cancel_timer()
        if self.active and not self.closed:
            self.timer = self.root.after(max(100, round(seconds * 1000)), self.launch)

    def launch(self):
        self.timer = None
        if not self.active or self.busy or self.closed:
            return
        self.busy = True
        generation = self.generation
        restore_minimized = self.restore_minimized.get()
        def worker():
            self.results.put((generation, *self.scan_and_act(generation, restore_minimized)))
        threading.Thread(target=worker, daemon=True).start()

    def scan_and_act(self, generation, restore_minimized):
        # A click error must not overwrite the independently observed VPN state.
        try:
            state, detail, target = check_vpn(restore_minimized)
        except Exception as exc:
            return State.UNKNOWN, f'خطا در خواندن وضعیت: {exc}', None
        try:
            with self.lock:
                now = time.monotonic()
                if self.active and generation == self.generation and retry_due(state, target, now, self.last_attempt, self.retry_interval):
                    hwnd, pid, point, size, rect = target
                    matches = target_windows(windows())
                    if len(matches) != 1 or matches[0][:2] != (hwnd, pid):
                        raise RuntimeError('پنجرهٔ VPN تغییر کرده؛ کلیک لغو شد.')
                    try:
                        click_connect(hwnd, pid, point, size, rect)
                    finally:
                        self.last_attempt = time.monotonic()
                    detail = 'درخواست کلیک ارسال شد؛ منتظر بررسی نتیجه.'
        except Exception as exc:
            detail = f'وضعیت قطع است؛ خطا در کلیک: {exc}'
        return state, detail, target

    def poll(self):
        if self.closed:
            return
        try:
            while True:
                generation, state, detail, target = self.results.get_nowait()
                self.busy = False
                if not self.active:
                    continue
                if generation != self.generation:
                    self.launch()
                    continue
                self.last_state, self.last_target = state, target
                self.state_text.set(state.value)
                self.state_label.configure(fg=COLORS[state])
                self.detail.set(detail)
                delay = next_delay(self.interval, state, target, time.monotonic(), self.last_attempt, self.retry_interval)
                self.schedule(delay)
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def close(self):
        self.stop()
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
