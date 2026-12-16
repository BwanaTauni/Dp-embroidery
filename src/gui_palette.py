"""Палитра ниток и выбор замены из встроенного каталога."""
try:
    import tkinter as tk
    from tkinter import ttk
except ModuleNotFoundError as exc:
    if exc.name not in ('tkinter', '_tkinter'):
        raise
    tk = ttk = None

from src.nodes import catalog


class ThreadPalette(ttk.Frame if ttk else object):
    """Показывает до 16 ниток и сообщает о замене выбранного цвета."""

    def __init__(self, master, on_change=None, **kwargs):
        if ttk is None:
            raise RuntimeError('Для окна нужен tkinter в составе Python')
        super().__init__(master, **kwargs)
        self.on_change = on_change
        self.rows = []
        self.overrides = {}
        self.buttons = []
        ttk.Label(self, text='Нитки').pack(anchor='w')
        self.bar = ttk.Frame(self)
        self.bar.pack(fill='x')

    def set_threads(self, rows):
        """Палитра результата движка: index, thread, hex, name."""
        rows = list(rows)
        if len(rows) > 16:
            raise ValueError('В палитре допускается не более 16 ниток')
        if any(type(row.get('index')) is not int or not 0 <= row['index'] < 16
               for row in rows):
            raise ValueError('Неверный номер цвета')
        self.rows = [dict(row) for row in rows]
        active = {row['index'] for row in self.rows}
        self.overrides = {k: v for k, v in self.overrides.items() if k in active}
        self._refresh()

    def get_overrides(self):
        """Независимая копия соответствий номер цвета -> hex нитки."""
        return dict(self.overrides)

    def _groups(self):
        """Группы кластеров с одинаковой фактической ниткой."""
        groups = {}
        for row in self.rows:
            color = self.overrides.get(row['index'], '#' + row['hex'].lstrip('#')).upper()
            groups.setdefault(color, []).append(row)
        return groups

    @staticmethod
    def _foreground(color):
        rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
        return '#1e1e1e' if 299 * rgb[0] + 587 * rgb[1] + 114 * rgb[2] >= 150000 else '#ffffff'

    def _refresh(self):
        for button in self.buttons:
            button.destroy()
        self.buttons = []
        for hex_color, rows in self._groups().items():
            row = rows[0]
            choice = next((c for c in catalog.colors()
                           if c['hex'].lower() == hex_color.lstrip('#').lower()), None)
            name = choice['name'] if choice else row['name']
            code = choice['index'] if choice else row['thread']
            text = f"{name}\n№{code} {hex_color}"
            members = tuple(r['index'] for r in rows)
            button = tk.Button(self.bar, text=text, bg=hex_color,
                               fg=self._foreground(hex_color), wraplength=120,
                               command=lambda ids=members: self._choose(ids))
            button.pack(side='left', padx=2, pady=2)
            self.buttons.append(button)

    def _choose(self, cluster):
        window = tk.Toplevel(self)
        window.title('Выберите нитку')
        window.configure(bg='#2b2b2b')
        window.transient(self.winfo_toplevel())
        for item in catalog.colors():
            code = item['index']
            text = f"{code}: {item['name']}\n#{item['hex']}"
            button = tk.Button(window, text=text, bg='#' + item['hex'], width=16,
                               fg=self._foreground('#' + item['hex']),
                               command=lambda c=item: self._select(cluster, c, window))
            button.grid(row=code // 8, column=code % 8, sticky='nsew')

    def _select(self, cluster, choice, window):
        for index in cluster:
            self.overrides[index] = '#' + choice['hex']
        window.destroy()
        self._refresh()
        if self.on_change is not None:
            self.on_change(self.get_overrides())
