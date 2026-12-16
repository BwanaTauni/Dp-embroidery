"""Два синхронных окна просмотра PNG/PPM без дополнительных библиотек."""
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
        self._redraw()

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
        """Оставлять в каждом окне видимой минимум 30% стороны изображения."""
        num, den = self.LEVELS[self.level]
        for axis in (0, 1):
            limits = []
            for canvas, image in zip(self.canvases, self.originals):
                if image is None:
                    continue
                view = max(1, (canvas.winfo_width(), canvas.winfo_height())[axis])
                size = max(1, (image.width(), image.height())[axis] * num // den)
                visible = min(view, size * 0.3)
                limits.append((visible - size, view - visible))
            if limits:
                low = max(a for a, _ in limits)
                high = min(b for _, b in limits)
                self.offset[axis] = max(low, min(high, self.offset[axis])) if low <= high else low

    def _resize(self, event):
        self._clamp()
        for canvas in self.canvases:
            canvas.coords('preview', *self.offset)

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
