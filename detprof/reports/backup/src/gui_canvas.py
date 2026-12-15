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

    LEVELS = ((1, 8), (1, 4), (1, 2), (1, 1), (2, 1), (4, 1), (8, 1))
    MAX_PIXELS = 32_000_000

    def __init__(self, master, **kwargs):
        if ttk is None:
            raise RuntimeError('Для окна нужен tkinter в составе Python')
        super().__init__(master, **kwargs)
        self.level = 3
        self.offset = [0, 0]
        self.drag_start = None
        self.originals = [None, None]
        self.scaled = [None, None]
        bar = ttk.Frame(self)
        bar.pack(fill='x')
        ttk.Button(bar, text='−', width=3, command=lambda: self.zoom(-1)).pack(side='left')
        ttk.Button(bar, text='+', width=3, command=lambda: self.zoom(1)).pack(side='left')
        ttk.Button(bar, text='1:1', command=self.reset).pack(side='left')
        self.zoom_text = ttk.Label(bar, text='100%')
        self.zoom_text.pack(side='left', padx=8)
        area = ttk.Frame(self)
        area.pack(fill='both', expand=True)
        self.canvases = []
        for title in ('До', 'После'):
            pane = ttk.Frame(area)
            pane.pack(side='left', fill='both', expand=True)
            ttk.Label(pane, text=title, anchor='center').pack(fill='x')
            canvas = tk.Canvas(pane, background='#e8e8e8', highlightthickness=0)
            canvas.pack(fill='both', expand=True)
            canvas.bind('<MouseWheel>', self._wheel)
            canvas.bind('<Button-4>', lambda event: self.zoom(1))
            canvas.bind('<Button-5>', lambda event: self.zoom(-1))
            canvas.bind('<ButtonPress-1>', self._start_drag)
            canvas.bind('<B1-Motion>', self._drag)
            canvas.bind('<ButtonRelease-1>', self._end_drag)
            self.canvases.append(canvas)

    def set_images(self, before, after):
        """Прочитать обе картинки; при ошибке прежняя пара остаётся видимой."""
        images = [tk.PhotoImage(master=self, file=str(path)) for path in (before, after)]
        self.originals = images
        self.level = 3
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
        self.level = 3
        self.offset = [0, 0]
        self._redraw()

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
        for canvas in self.canvases:
            canvas.coords('preview', *self.offset)

    def _end_drag(self, event):
        self.drag_start = None

    def _redraw(self):
        num, den = self.LEVELS[self.level]
        self.zoom_text.configure(text=f'{round(100 * num / den)}%')
        for i, (canvas, image) in enumerate(zip(self.canvases, self.originals)):
            canvas.delete('preview')
            if image is None:
                self.scaled[i] = None
                continue
            self.scaled[i] = image.zoom(num, num).subsample(den, den)
            canvas.create_image(*self.offset, anchor='nw', image=self.scaled[i], tags='preview')
