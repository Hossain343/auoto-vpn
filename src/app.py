"""A small Windows desktop window reader. No network calls are made."""
import ctypes
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from engine import capture_window, recognize, windows


class App:
    def __init__(self, root):
        self.root = root
        root.title('Window Reader | خواننده پنجره')
        root.geometry('880x650')
        root.minsize(650, 500)
        self.items = []
        self.selected = None
        self.active = False
        self.generation = 0
        self.busy = False
        self.results = queue.Queue()
        self.last_text = ''
        self.status = tk.StringVar(value='یک پنجره انتخاب کنید و «شروع» را بزنید.')
        self.interval = tk.StringVar(value='2')
        self.build_ui()
        self.refresh()
        self.root.after(100, self.poll)
        self.root.protocol('WM_DELETE_WINDOW', self.close)

    def build_ui(self):
        self.root.configure(bg='#f2f5f9')
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TFrame', background='#f2f5f9')
        style.configure('TLabel', background='#f2f5f9', foreground='#17263f', font=('Segoe UI', 10))
        style.configure('Title.TLabel', font=('Segoe UI', 21, 'bold'))
        style.configure('Sub.TLabel', foreground='#53647b', font=('Segoe UI', 10))
        style.configure('TButton', font=('Segoe UI', 10), padding=(12, 7))
        style.configure('Accent.TButton', font=('Segoe UI', 10, 'bold'), background='#315fda', foreground='white')
        style.map('Accent.TButton', background=[('active', '#244db9')])
        frame = ttk.Frame(self.root, padding=22)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Window Reader', style='Title.TLabel').pack(anchor='w')
        ttk.Label(frame, text='خواندن متن انگلیسی پنجره‌ها، آفلاین و روی همین دستگاه', style='Sub.TLabel').pack(anchor='w', pady=(2, 20))
        ttk.Label(frame, text='۱. پنجرهٔ موردنظر را انتخاب کنید').pack(anchor='w', pady=(0, 6))
        row = ttk.Frame(frame)
        row.pack(fill='x')
        self.combo = ttk.Combobox(row, state='readonly', font=('Segoe UI', 10))
        self.combo.pack(side='left', fill='x', expand=True)
        self.combo.bind('<<ComboboxSelected>>', self.selection_changed)
        ttk.Button(row, text='↻  تازه‌سازی', command=self.refresh).pack(side='left', padx=(8, 0))
        controls = ttk.Frame(frame)
        controls.pack(fill='x', pady=(14, 12))
        self.start_btn = ttk.Button(controls, text='▶  شروع خواندن', style='Accent.TButton', command=self.start)
        self.start_btn.pack(side='left')
        ttk.Button(controls, text='■  توقف', command=self.stop).pack(side='left', padx=6)
        ttk.Button(controls, text='خواندن یک‌باره', command=self.once).pack(side='left')
        ttk.Label(controls, text='   فاصله (ثانیه):').pack(side='left')
        ttk.Combobox(controls, textvariable=self.interval, values=('1', '2', '3', '5', '10'), state='readonly', width=4).pack(side='left')
        ttk.Label(frame, text='۲. متن شناسایی‌شده', font=('Segoe UI', 10, 'bold')).pack(anchor='w', pady=(4, 6))
        text_frame = ttk.Frame(frame)
        text_frame.pack(fill='both', expand=True)
        self.text = tk.Text(text_frame, wrap='word', font=('Segoe UI', 12), bg='white', fg='#18263b', relief='flat', padx=16, pady=14, undo=False)
        self.text.pack(side='left', fill='both', expand=True)
        scrollbar = ttk.Scrollbar(text_frame, command=self.text.yview)
        scrollbar.pack(side='right', fill='y')
        self.text.configure(yscrollcommand=scrollbar.set, state='disabled')
        bottom = ttk.Frame(frame)
        bottom.pack(fill='x', pady=(12, 0))
        ttk.Button(bottom, text='کپی متن', command=self.copy).pack(side='left')
        ttk.Button(bottom, text='ذخیره متن', command=self.save).pack(side='left', padx=6)
        ttk.Label(frame, textvariable=self.status, style='Sub.TLabel', wraplength=820).pack(anchor='w', pady=(10, 0))
        ttk.Label(frame, text='پنجره را باز نگه دارید. برخی برنامه‌ها یا محتوای محافظت‌شده اجازهٔ تصویربرداری نمی‌دهند.', style='Sub.TLabel', wraplength=820).pack(anchor='w', pady=(5, 0))

    def refresh(self):
        self.stop()
        try:
            self.items = windows()
            self.combo['values'] = [f'{title}  (PID {pid}, HWND {hwnd})' for hwnd, pid, title in self.items]
            self.combo.set('')
            self.selected = None
            self.status.set(f'{len(self.items)} پنجره پیدا شد. یکی را انتخاب کنید.' if self.items else 'پنجره‌ای پیدا نشد؛ برنامهٔ مقصد را باز کنید.')
        except Exception as exc:
            self.status.set(f'خطا در فهرست پنجره‌ها: {exc}')

    def selection_changed(self, _event=None):
        self.stop()
        index = self.combo.current()
        self.selected = self.items[index] if 0 <= index < len(self.items) else None
        self.status.set('آمادهٔ خواندن پنجرهٔ انتخاب‌شده.')

    def start(self):
        if not self.selected:
            self.status.set('ابتدا یک پنجره انتخاب کنید.')
            return
        self.active = True
        self.generation += 1
        self.status.set('در حال خواندن خودکار…')
        self.schedule()

    def stop(self):
        self.active = False
        self.generation += 1
        self.status.set('خواندن متوقف شد.')

    def once(self):
        self.stop()
        if not self.selected:
            self.status.set('ابتدا یک پنجره انتخاب کنید.')
            return
        self.launch()

    def schedule(self):
        if self.active:
            if not self.busy:
                self.launch()
            self.root.after(int(self.interval.get()) * 1000, self.schedule_guarded(self.generation))

    def schedule_guarded(self, generation):
        def run():
            if self.active and self.generation == generation:
                self.schedule()
        return run

    def launch(self):
        if self.busy:
            self.status.set('خواندن قبلی هنوز در حال انجام است.')
            return
        self.busy = True
        generation = self.generation
        hwnd, pid, _ = self.selected
        self.status.set('در حال پردازش تصویر پنجره…')
        def work():
            try:
                text = recognize(capture_window(hwnd, pid))
                self.results.put((generation, text, None))
            except Exception as exc:
                self.results.put((generation, None, str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        try:
            while True:
                generation, result, error = self.results.get_nowait()
                self.busy = False
                if generation != self.generation:
                    continue
                if error:
                    self.active = False
                    self.generation += 1
                    self.status.set('خطا: ' + error)
                else:
                    self.last_text = result
                    self.text.configure(state='normal')
                    self.text.delete('1.0', 'end')
                    self.text.insert('1.0', result)
                    self.text.configure(state='disabled')
                    self.status.set(('متن به‌روز شد' if result else 'متنی پیدا نشد') + ' · ' + time.strftime('%H:%M:%S'))
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def copy(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.last_text)
        self.status.set('متن کپی شد.')

    def save(self):
        path = filedialog.asksaveasfilename(defaultextension='.txt', filetypes=[('Text', '*.txt')])
        if path:
            try:
                with open(path, 'w', encoding='utf-8') as file:
                    file.write(self.last_text)
                self.status.set('متن ذخیره شد.')
            except OSError as exc:
                messagebox.showerror('خطا در ذخیره', str(exc))

    def close(self):
        self.active = False
        self.generation += 1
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
        from selftest import run
        run()
    else:
        main()
