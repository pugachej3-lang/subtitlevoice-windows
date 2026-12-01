"""Маленький индикатор в углу экрана: показывает, что озвучка включена."""
import ctypes
import tkinter as tk

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020   # клики проходят сквозь окно
WS_EX_NOACTIVATE = 0x08000000    # окно не забирает фокус у игры
WS_EX_TOOLWINDOW = 0x00000080    # не показывать на панели задач
WS_EX_LAYERED = 0x00080000

CORNERS = {
    "top-left": "Вверху слева",
    "top-right": "Вверху справа",
    "bottom-left": "Внизу слева",
    "bottom-right": "Внизу справа",
}


class Indicator:
    SIZE_W, SIZE_H, MARGIN = 150, 32, 14

    def __init__(self, master):
        self.master = master
        self.win = None

    def _create(self):
        w = tk.Toplevel(self.master)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.attributes("-alpha", 0.85)
        w.configure(bg="#14281c")
        tk.Label(w, text="● Озвучка включена", fg="#50c878", bg="#14281c",
                 font=("Segoe UI", 9, "bold")).pack(fill="both", expand=True, padx=8)
        self.win = w
        w.update_idletasks()
        try:
            hwnd = ctypes.windll.user32.GetParent(w.winfo_id()) or w.winfo_id()
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            style |= WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_LAYERED
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
        except Exception:
            pass

    def show(self, corner="top-left"):
        if self.win is None:
            self._create()
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        x = self.MARGIN if "left" in corner else sw - self.SIZE_W - self.MARGIN
        y = self.MARGIN if "top" in corner else sh - self.SIZE_H - self.MARGIN - 40
        self.win.geometry(f"{self.SIZE_W}x{self.SIZE_H}+{x}+{y}")
        self.win.deiconify()
        self.win.attributes("-topmost", True)

    def hide(self):
        if self.win is not None:
            self.win.withdraw()

    def destroy(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None
