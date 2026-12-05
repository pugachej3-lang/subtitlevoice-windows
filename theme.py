"""Яркое оформление окна: красочные кнопки и закладки."""
from tkinter import ttk

BG = "#d9ecfb"
NAVY = "#14288c"
GOLD = "#ffd600"
RED_BAR = "#de0814"

COLORS = {
    "Green": ("#1fa463", "#3fc582", "#14774a"),
    "Orange": ("#f07814", "#ff9a40", "#b85a08"),
    "Purple": ("#7a4fe0", "#9a76f0", "#5532a8"),
    "Red": ("#d62839", "#f0505d", "#9c1220"),
    "Navy": ("#14288c", "#2f4cc4", "#0b1858"),
    "Blue": ("#2b6cff", "#5a90ff", "#1a47b3"),
}


def apply(root):
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except Exception:
        pass
    root.configure(bg=BG)
    st.configure(".", background=BG, font=("Segoe UI", 10))
    for w in ("TFrame", "TLabel", "TCheckbutton", "TRadiobutton", "TScale"):
        st.configure(w, background=BG)
    st.configure("TLabelframe", background=BG, bordercolor="#8fbfee", borderwidth=2, relief="groove")
    st.configure("TLabelframe.Label", background=BG, foreground=NAVY, font=("Segoe UI", 11, "bold"))
    st.configure("Horizontal.TScale", background=BG, troughcolor="#b6d3f0")
    st.configure("TCheckbutton", font=("Segoe UI", 10, "bold"), foreground="#1b1f2a")

    def button(name, base, light, dark):
        st.configure(name, background=base, foreground="white", bordercolor=dark, focuscolor=base,
                     lightcolor=light, darkcolor=dark, borderwidth=2, relief="raised",
                     font=("Segoe UI", 10, "bold italic"), padding=(10, 7))
        st.map(name, background=[("disabled", "#aab4c2"), ("pressed", dark), ("active", light)],
               foreground=[("disabled", "#eef2f7")])

    button("TButton", *COLORS["Blue"])
    for n, (b, l, d) in COLORS.items():
        button(f"{n}.TButton", b, l, d)

    st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(4, 6, 4, 0))
    st.configure("TNotebook.Tab", background="#c4d6ee", foreground="#28375a", bordercolor="#96b4d7",
                 padding=(10, 8), font=("Segoe UI", 10, "bold"))
    st.map("TNotebook.Tab", background=[("selected", GOLD), ("active", "#e3eefb")],
           foreground=[("selected", "black")], bordercolor=[("selected", "#ebaa00")],
           expand=[("selected", (0, 3, 0, 0))])
