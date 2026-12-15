"""Окно просмотра вышивки; вычисления выполняются вне основного потока."""
import queue
import shutil
import tempfile
import threading
import time
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ModuleNotFoundError as exc:
    if exc.name not in ('tkinter', '_tkinter'):
        raise
    tk = filedialog = messagebox = ttk = None

import src.engine as engine
from src.gui_canvas import PreviewCanvas
from src.gui_palette import ThreadPalette


class Application:
    """Настройки заявки, фоновый расчёт, просмотр и сохранение результата."""

    def __init__(self, root):
        if tk is None:
            raise RuntimeError('Для окна нужен tkinter в составе Python')
        self.root = root
        self.root.title('Chevron Stitch Renderer')
        self.root.geometry('1100x750')
        self.input_path = None
        self.saved_output = None
        self.results = queue.Queue()
        self.busy = False
        self.pending = False
        self.width = tk.StringVar(value='512')
        self.height = tk.StringVar(value='512')
        self.colors = tk.DoubleVar(value=8)
        self.thickness = tk.DoubleVar(value=3.0)
        self.angle = tk.DoubleVar(value=0.0)
        self.sheen = tk.DoubleVar(value=0.22)
        self.puncture = tk.DoubleVar(value=0.35)
        self.status = tk.StringVar(value='Откройте изображение')
        self._layout()
        self.root.protocol('WM_DELETE_WINDOW', self._close)
        self.root.after(100, self._poll)

    def _layout(self):
        top = ttk.Frame(self.root, padding=8)
        top.pack(fill='x')
        ttk.Button(top, text='Открыть файл', command=self._open).pack(side='left')
        for label, var in (('Ширина', self.width), ('Высота', self.height)):
            ttk.Label(top, text=label).pack(side='left', padx=4)
            ttk.Entry(top, textvariable=var, width=6).pack(side='left')
        ttk.Button(top, text='Сохранить результат (PNG)', command=self._save).pack(side='right')
        controls = ttk.Frame(self.root, padding=8)
        controls.pack(fill='x')
        self._slider(controls, 'Количество ниток', self.colors, 1, 16)
        self._slider(controls, 'Толщина нити, пкс', self.thickness, 1.5, 8.0)
        self._slider(controls, 'Угол застила, °', self.angle, 0, 180)
        self._slider(controls, 'Блик', self.sheen, 0, 1)
        self._slider(controls, 'Глубина прокола', self.puncture, 0, 1)
        self.render_button = ttk.Button(controls, text='Перерисовать', command=self._render)
        self.render_button.pack(side='right')
        self.palette = ThreadPalette(self.root, on_change=lambda _: self._render())
        self.palette.pack(fill='x', padx=8)
        self.preview = PreviewCanvas(self.root)
        self.preview.pack(fill='both', expand=True, padx=8, pady=8)
        ttk.Label(self.root, textvariable=self.status, anchor='w').pack(fill='x', padx=8)

    def _slider(self, parent, text, var, low, high):
        pane = ttk.Frame(parent)
        pane.pack(side='left', padx=4)
        ttk.Label(pane, text=text).pack()
        ttk.Scale(pane, variable=var, from_=low, to=high, length=130).pack()

    def _open(self):
        path = filedialog.askopenfilename(filetypes=[
            ('Изображения', '*.svg *.png *.bmp *.ppm'), ('Все файлы', '*.*')])
        if path:
            self.input_path = str(Path(path).resolve())
            self.palette.overrides.clear()
            self._render()

    def _request(self):
        if not self.input_path:
            raise ValueError('Сначала откройте изображение')
        w, h = int(self.width.get()), int(self.height.get())
        if not (1 <= w <= 4096 and 1 <= h <= 4096):
            raise ValueError('Ширина и высота должны быть от 1 до 4096')
        return {'version': 1, 'input': self.input_path, 'width': w, 'height': h,
                'colors': round(self.colors.get()), 'fit': 'contain',
                'thickness_px': self.thickness.get(), 'angle_deg': self.angle.get(),
                'overrides': {str(k): v for k, v in self.palette.get_overrides().items()},
                'stitch': {'style': {'sheen': self.sheen.get(),
                                     'puncture_k': self.puncture.get()}}}

    def _render(self):
        if self.busy:
            self.pending = True
            self.status.set('Новые настройки будут применены после расчёта')
            return
        try:
            request = self._request()
        except ValueError as exc:
            messagebox.showerror('Неверные настройки', str(exc), parent=self.root)
            return
        self.busy = True
        self.render_button.configure(state='disabled')
        self.status.set('Расчёт изображения…')
        threading.Thread(target=self._work, args=(request,), daemon=True).start()

    def _work(self, request):
        work = None
        try:
            work = tempfile.TemporaryDirectory(prefix='chevron-')
            start = time.perf_counter()
            request['output'] = work.name
            result = engine.render_request(request)
            self.results.put((work, result, time.perf_counter() - start, None))
        except Exception as exc:
            if work is not None:
                work.cleanup()
            self.results.put((None, None, None, str(exc)))

    def _poll(self):
        try:
            work, result, elapsed, error = self.results.get_nowait()
        except queue.Empty:
            self.root.after(100, self._poll)
            return
        self.busy = False
        self.render_button.configure(state='normal')
        if error:
            self.status.set('Ошибка расчёта')
            messagebox.showerror('Ошибка', error, parent=self.root)
        else:
            self._show_result(work, result, elapsed)
        if self.pending:
            self.pending = False
            self._render()
        self.root.after(100, self._poll)

    def _show_result(self, work, result, elapsed):
        try:
            folder = Path(work.name)
            self.preview.set_images(folder / 'before.png', folder / 'after.png')
            self.palette.set_threads(result['palette'])
        except Exception as exc:
            work.cleanup()
            self.status.set('Ошибка просмотра')
            messagebox.showerror('Ошибка', str(exc), parent=self.root)
            return
        if self.saved_output is not None:
            self.saved_output.cleanup()
        self.saved_output = work
        self.status.set(f"Готово за {elapsed:.2f} с; ниток: {len(result['threads'])}")

    def _save(self):
        if self.saved_output is None:
            messagebox.showinfo('Сохранение', 'Сначала выполните расчёт', parent=self.root)
            return
        path = filedialog.asksaveasfilename(defaultextension='.png',
                                            filetypes=[('PNG', '*.png')])
        if path:
            try:
                shutil.copyfile(Path(self.saved_output.name) / 'after.png', path)
            except OSError as exc:
                messagebox.showerror('Ошибка записи', str(exc), parent=self.root)

    def _close(self):
        if self.saved_output is not None:
            self.saved_output.cleanup()
        self.root.destroy()


def main():
    """Запустить окно, не создавая его при импорте модуля."""
    if tk is None:
        raise RuntimeError('Для окна нужен tkinter в составе Python')
    root = tk.Tk()
    Application(root)
    root.mainloop()
