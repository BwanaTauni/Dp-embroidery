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
from src.gui_canvas import PreviewCanvas, create_sidebar
from src.gui_palette import ThreadPalette
from src.gui_swatch import quality_controls

FILL_MODES = {'Авто: Гладь + Татами': 'auto', 'Короткий 45°': 'short_45',
              'Гладь (Satin)': 'satin',
              'Застил Татами': 'tatami', 'Шеврон': 'chevron'}
MATERIALS = {'Полиэстер': 'polyester', 'Вискоза / Шёлк': 'rayon',
             'Хлопок (матовый)': 'cotton', 'Металлик': 'metallic'}
TEXTURES = {'Шёлк': 'silky', 'Объём 3D': 'plush', 'Пряжа': 'heavy',
            'Рельеф': 'macro_relief'}
FABRICS = {'Фетр тёмный': 'felt_dark', 'Фетр светлый': 'felt_light',
           'Габардин': 'gabardine', 'Саржа / Твил': 'twill'}
class Application:
    """Настройки заявки, фоновый расчёт, просмотр и сохранение результата."""
    def __init__(self, root):
        if tk is None:
            raise RuntimeError('Для окна нужен tkinter в составе Python')
        self.root = root
        self.root.title('Chevron Stitch Renderer')
        self.root.geometry('1200x820')
        self._theme()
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
        self.max_stitch = tk.DoubleVar(value=16.0)
        self.fill_mode = tk.StringVar(value='Авто: Гладь + Татами')
        self.fill_mode.trace_add('write', self._short_angle)
        self.material = tk.StringVar(value='Полиэстер')
        self.fabric = tk.StringVar(value='Фетр тёмный')
        self.skip_bg = tk.BooleanVar(value=True)
        self.density = tk.DoubleVar(value=1.0)
        self.preview_bg = tk.StringVar(value='white')
        self.render_quality = tk.StringVar(value='detailed')
        self.preview_quality = tk.StringVar(value='fast')
        self.shader_style = tk.StringVar(value='macro')
        self.texture_preset = tk.StringVar(value='silky')
        self.sheen = tk.DoubleVar(value=0.22)
        self.puncture = tk.DoubleVar(value=0.35)
        self.status = tk.StringVar(value='Откройте изображение')
        self._layout()
        self.root.protocol('WM_DELETE_WINDOW', self._close)
        self.root.after(100, self._poll)
    def _short_angle(self, *_):
        """При выборе короткого режима предложить диагональ 45 градусов."""
        if self.fill_mode.get() == 'Короткий 45°':
            self.angle.set(45.0)
    def _theme(self):
        self.root.configure(bg='#1e1e1e')
        style = ttk.Style(self.root)
        style.theme_use('clam')
        style.configure('.', background='#2b2b2b', foreground='#f0f0f0',
                        fieldbackground='#383838', bordercolor='#383838')
        style.configure('TEntry', foreground='#ffffff', fieldbackground='#383838',
                        insertcolor='#ffffff', bordercolor='#383838', lightcolor='#383838')
        style.map('TEntry', bordercolor=[('focus', '#3b82f6')],
                  lightcolor=[('focus', '#3b82f6')])
        for name in ('TButton', 'TRadiobutton', 'TCheckbutton'):
            style.map(name, background=[('active', '#3a3a3a')],
                      foreground=[('active', '#ffffff')])
        style.configure('TRadiobutton', indicatorcolor='#2b2b2b')
        style.configure('TCheckbutton', indicatorcolor='#2b2b2b')
    def _layout(self):
        create_sidebar(self, FILL_MODES, MATERIALS)
        view = ttk.Frame(self.root, padding=8)
        view.pack(side='left', fill='both', expand=True)
        ttk.Label(view, textvariable=self.status, anchor='w').pack(side='bottom', fill='x')
        self.palette = ThreadPalette(view, on_change=lambda _: self._render())
        self.palette.pack(side='bottom', fill='x')
        self.preview = PreviewCanvas(view)
        self.preview.pack(fill='both', expand=True)
    def _materials(self, parent):
        pane = ttk.LabelFrame(parent, text='Застил и просмотр', padding=6)
        pane.pack(fill='x', pady=3)
        for name, var, options in (('Тип', self.fill_mode, FILL_MODES),
                                   ('Материал', self.material, MATERIALS),
                                   ('Ткань', self.fabric, FABRICS)):
            self._toggle(pane, name, var, options)
        self._toggle(pane, 'Фон просмотра', self.preview_bg, {'Белый': 'white', 'Серый': 'grey'},
                     command=lambda: self.preview.set_background(self.preview_bg.get()))
        self._toggle(pane, 'Стиль нити', self.shader_style,
                     {'Макро': 'macro', 'Классический': 'classic'})
        self._toggle(pane, 'Фактура', self.texture_preset, TEXTURES)
        quality_controls(pane, self.render_quality, self.preview_quality)
        ttk.Checkbutton(pane, text='Не зашивать фон', variable=self.skip_bg).pack(anchor='w')
        self.render_button = ttk.Button(pane, text='Перерисовать', command=self._render)
        self.render_button.pack(fill='x')
    def _toggle(self, parent, name, var, options, command=None):
        row = ttk.Frame(parent)
        row.pack(fill='x', pady=2)
        columns = 4 if var is self.texture_preset else 2
        ttk.Label(row, text=name).grid(row=0, column=0, columnspan=columns, sticky='w')
        for index, (label, value) in enumerate(options.items()):
            selected = value if var in (self.preview_bg, self.shader_style,
                                         self.texture_preset) else label
            ttk.Radiobutton(row, text=label, variable=var, value=selected,
                            command=command).grid(row=1 + index // columns, column=index % columns,
                                                  sticky='w')
    def _slider(self, parent, text, var, low, high, integer=False):
        pane = ttk.Frame(parent)
        pane.pack(fill='x', pady=2)
        ttk.Label(pane, text=text).pack()
        value = ttk.Label(pane, font=('Segoe UI', 10, 'bold'))
        value.pack()
        def update(*_):
            value.configure(text=str(round(var.get())) if integer else f'{var.get():.2f}')
        var.trace_add('write', update)
        update()
        ttk.Scale(pane, variable=var, from_=low, to=high, length=130).pack()
    def _open(self):
        path = filedialog.askopenfilename(filetypes=[('Вектор SVG', '*.svg')])
        if path and Path(path).suffix.lower() != '.svg':
            messagebox.showerror('Неверный файл', 'Выберите файл SVG', parent=self.root)
            return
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
                'max_stitch_len_px': self.max_stitch.get(),
                'fill_mode': FILL_MODES[self.fill_mode.get()],
                'texture_preset': self.texture_preset.get()
                if hasattr(self, 'texture_preset') else 'silky',
                'thread_material': MATERIALS[self.material.get()],
                'fabric_base': FABRICS[self.fabric.get()], 'skip_bg': self.skip_bg.get(),
                'shader_style': self.shader_style.get() if hasattr(self, 'shader_style')
                else 'macro',
                'render_quality': self.render_quality.get() if hasattr(self, 'render_quality')
                else 'detailed', 'preview_quality': self.preview_quality.get()
                if hasattr(self, 'preview_quality') else 'fast',
                'density': self.density.get() if hasattr(self, 'density') else 1.0,
                'preview_bg': self.preview_bg.get() if hasattr(self, 'preview_bg') else 'white',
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
