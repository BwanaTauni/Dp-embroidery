"""Два синхронных окна просмотра PNG/PPM без дополнительных библиотек."""
import math
try:
    import tkinter as tk
    from tkinter import ttk
except ModuleNotFoundError as exc:
    if exc.name not in ('tkinter', '_tkinter'):
        raise
    tk = ttk = None


class PreviewCanvas(ttk.Frame if ttk else object):
    """Масштаб и перетаскивание одновременно для изображений до и после."""

    LEVELS = tuple((1, 2 ** n) for n in range(12, 0, -1)) + (
        (1, 1), (2, 1), (4, 1), (8, 1))
    MAX_PIXELS = 32_000_000

    def __init__(self, master, **kwargs):
        if ttk is None:
            raise RuntimeError('Для окна нужен tkinter в составе Python')
        super().__init__(master, **kwargs)
        self.level = self.LEVELS.index((1, 1))
        self.offset = [0, 0]
        self.drag_start = None
        self.originals = [None, None]
        self.scaled = [None, None]
        bar = ttk.Frame(self)
        bar.pack(fill='x')
        ttk.Button(bar, text='−', width=3, command=lambda: self.zoom(-1)).pack(side='left')
        ttk.Button(bar, text='+', width=3, command=lambda: self.zoom(1)).pack(side='left')
        ttk.Button(bar, text='1:1', command=self.reset).pack(side='left')
        ttk.Button(bar, text='По экрану', command=self.fit).pack(side='left')
        self.zoom_text = ttk.Label(bar, text='100%')
        self.zoom_text.pack(side='left', padx=8)
        area = ttk.Frame(self)
        area.pack(fill='both', expand=True)
        self.canvases = []
        for title in ('До', 'После'):
            pane = ttk.Frame(area)
            pane.pack(side='left', fill='both', expand=True)
            ttk.Label(pane, text=title, anchor='center').pack(fill='x')
            canvas = tk.Canvas(pane, background='#ffffff', highlightthickness=0)
            canvas.pack(fill='both', expand=True)
            canvas.bind('<Configure>', self._resize)
            canvas.bind('<MouseWheel>', self._wheel)
            canvas.bind('<Button-4>', lambda event: self.zoom(1))
            canvas.bind('<Button-5>', lambda event: self.zoom(-1))
            canvas.bind('<ButtonPress-1>', self._start_drag)
            canvas.bind('<B1-Motion>', self._drag)
            canvas.bind('<ButtonRelease-1>', self._end_drag)
            self.canvases.append(canvas)
        self.mini = tk.Canvas(self.canvases[-1], width=110, height=110,
                              background='#2b2b2b', highlightthickness=1)
        self.mini.place(relx=1, rely=1, x=-6, y=-6, anchor='se')
        self.mini.bind('<Button-1>', self._mini_jump)
        self.mini.bind('<B1-Motion>', self._mini_jump)
        self.mini_image = None

    def set_background(self, color):
        """Сменить подложку прозрачных PNG, не пересчитывая изображение."""
        if color not in ('white', 'grey'):
            raise ValueError('Неизвестный фон просмотра')
        for canvas in self.canvases:
            canvas.configure(background='#ffffff' if color == 'white' else '#808080')

    def set_images(self, before, after):
        """Прочитать обе картинки; при ошибке прежняя пара остаётся видимой."""
        images = [tk.PhotoImage(master=self, file=str(path)) for path in (before, after)]
        self.originals = images
        self.level = self.LEVELS.index((1, 1))
        self.offset = [0, 0]
        self.after_idle(self.fit)

    def zoom(self, step):
        """Изменить общий масштаб, не создавая слишком большой растр."""
        level = max(0, min(len(self.LEVELS) - 1, self.level + step))
        num, den = self.LEVELS[level]
        if any(image and image.width() * num // den * (image.height() * num // den)
               > self.MAX_PIXELS for image in self.originals):
            return
        self.level = level
        self._redraw()

    def reset(self):
        self.level = self.LEVELS.index((1, 1))
        self.offset = [0, 0]
        self._redraw()

    def fit(self):
        """Выбрать наибольший масштаб, полностью помещающий обе картинки."""
        candidates = []
        for level, (num, den) in enumerate(self.LEVELS):
            if all(image is None or (image.width() * num / den <= canvas.winfo_width()
                   and image.height() * num / den <= canvas.winfo_height()
                   and image.width() * num / den * image.height() * num / den
                   <= self.MAX_PIXELS)
                   for image, canvas in zip(self.originals, self.canvases)):
                candidates.append(level)
        self.level = max(candidates, default=0)
        self.offset = [0, 0]
        self._redraw()

    def _clamp(self):
        """Центрировать маленькие изображения, большие удерживать внутри окна."""
        num, den = self.LEVELS[self.level]
        for axis in (0, 1):
            limits = []
            for canvas, image in zip(self.canvases, self.originals):
                if image is None:
                    continue
                view = max(1, (canvas.winfo_width(), canvas.winfo_height())[axis])
                size = max(1, (image.width(), image.height())[axis] * num // den)
                center = (view - size) // 2
                limits.append((view - size, 0) if size > view else (center, center))
            if limits:
                low, high = max(a for a, _ in limits), min(b for _, b in limits)
                self.offset[axis] = max(low, min(high, self.offset[axis])) if low <= high else low

    def _mini_draw(self):
        """Показать изображение и рамку текущего видимого участка."""
        image = self.originals[-1]
        self.mini.delete('all')
        if image is None:
            return
        factor = max(1, math.ceil(max(image.width(), image.height()) / 104))
        self.mini_image = image.subsample(factor, factor)
        self.mini.create_image(3, 3, anchor='nw', image=self.mini_image)
        num, den = self.LEVELS[self.level]
        sx = self.mini_image.width() / image.width() * den / num
        sy = self.mini_image.height() / image.height() * den / num
        canvas = self.canvases[-1]
        x0, y0 = 3 - self.offset[0] * sx, 3 - self.offset[1] * sy
        x1, y1 = x0 + canvas.winfo_width() * sx, y0 + canvas.winfo_height() * sy
        self.mini.create_rectangle(max(3, x0), max(3, y0),
                                   min(3 + self.mini_image.width(), x1),
                                   min(3 + self.mini_image.height(), y1), outline='#ff4747')

    def _mini_jump(self, event):
        """Перенести центр просмотра в выбранную точку миникарты."""
        image = self.originals[-1]
        if image is None or self.mini_image is None:
            return
        num, den = self.LEVELS[self.level]
        canvas = self.canvases[-1]
        self.offset = [canvas.winfo_width() // 2 - (event.x - 3) * image.width() * num
                       / (self.mini_image.width() * den),
                       canvas.winfo_height() // 2 - (event.y - 3) * image.height() * num
                       / (self.mini_image.height() * den)]
        self._clamp()
        for canvas in self.canvases:
            canvas.coords('preview', *self.offset)
        self._mini_draw()

    def _resize(self, event):
        self._clamp()
        for canvas in self.canvases:
            canvas.coords('preview', *self.offset)
        if hasattr(self, 'mini'):
            self._mini_draw()

    def _wheel(self, event):
        if event.delta:
            self.zoom(1 if event.delta > 0 else -1)
        return 'break'

    def _start_drag(self, event):
        self.drag_start = (event.x_root, event.y_root)

    def _drag(self, event):
        if self.drag_start is None:
            return
        self.offset[0] += event.x_root - self.drag_start[0]
        self.offset[1] += event.y_root - self.drag_start[1]
        self.drag_start = (event.x_root, event.y_root)
        self._clamp()
        for canvas in self.canvases:
            canvas.coords('preview', *self.offset)
        self._mini_draw()

    def _end_drag(self, event):
        self.drag_start = None

    def _redraw(self):
        self._clamp()
        num, den = self.LEVELS[self.level]
        self.zoom_text.configure(text=f'{round(100 * num / den)}%')
        for i, (canvas, image) in enumerate(zip(self.canvases, self.originals)):
            canvas.delete('preview')
            if image is None:
                self.scaled[i] = None
                continue
            self.scaled[i] = image.zoom(num, num).subsample(den, den)
            canvas.create_image(*self.offset, anchor='nw', image=self.scaled[i], tags='preview')
        self._mini_draw()


def create_sidebar(app, modes, materials):
    """Закрепить прокручиваемую панель шириной 310 пикселей."""
    from src.gui_swatch import Swatch
    side = tk.Frame(app.root, width=310, background='#1e1e1e')
    side.pack(side='left', fill='y')
    side.pack_propagate(False)
    canvas = tk.Canvas(side, width=290, background='#1e1e1e', highlightthickness=0)
    scroll = ttk.Scrollbar(side, orient='vertical', command=canvas.yview)
    canvas.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right', fill='y')
    canvas.pack(side='left', fill='both', expand=True)
    inner = ttk.Frame(canvas, padding=6)
    window = canvas.create_window(0, 0, anchor='nw', window=inner)
    inner.bind('<Configure>', lambda event: canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>', lambda event: canvas.itemconfigure(window, width=event.width))
    top = ttk.LabelFrame(inner, text='Изображение', padding=6)
    top.pack(fill='x', pady=3)
    ttk.Button(top, text='Открыть файл', command=app._open).pack(fill='x')
    for label, var in (('Ширина', app.width), ('Высота', app.height)):
        row = ttk.Frame(top)
        row.pack(fill='x')
        ttk.Label(row, text=label).pack(side='left')
        ttk.Entry(row, textvariable=var, width=7).pack(side='right')
    ttk.Button(top, text='Сохранить PNG', command=app._save).pack(fill='x')
    controls = ttk.LabelFrame(inner, text='Нить', padding=6)
    controls.pack(fill='x', pady=3)
    Swatch(controls, (app.thickness, app.angle, app.max_stitch, app.density,
                      app.sheen, app.puncture, app.fill_mode, app.material,
                      app.preview_quality), modes, materials).pack(anchor='center')
    for label, var, low, high, integer in (
            ('Количество ниток', app.colors, 1, 16, True),
            ('Толщина нити, пкс', app.thickness, 1.5, 8.0, False),
            ('Макс. длина стежка, пкс', app.max_stitch, 4, 40, False),
            ('Угол застила, °', app.angle, 0, 180, False),
            ('Плотность', app.density, 0.5, 2.0, False),
            ('Блик', app.sheen, 0, 1, False),
            ('Глубина прокола', app.puncture, 0, 1, False)):
        app._slider(controls, label, var, low, high, integer)
    app._materials(inner)
