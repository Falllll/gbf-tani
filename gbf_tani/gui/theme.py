# gbf_tani/gui/theme.py
"""Warna & widget siap pakai: navy gelap + aksen mint (rapi, kontras, tidak norak)."""
import sys

import customtkinter as ctk

BG = "#081926"            # latar jendela
PANEL = "#0f2837"         # kartu / panel
PANEL_BORDER = "#284d5b"
INNER = "#0a1e2c"         # kotak di dalam panel (log, input, kartu akun)
HOVER = "#14334a"
ACCENT = "#71decf"        # mint: tombol utama, status OK
ACCENT_HOVER = "#5cc7b8"
ACCENT_TEXT = "#091b28"   # teks di atas tombol mint
TEXT = "#eaf2ee"
MUTED = "#97b3bc"
DIM = "#5f7e88"
TEAL = "#6fdbcd"
GOLD = "#dfc78e"
RED = "#ef8a80"
BLUE = "#7fb6ff"

FAMILY = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
MONO = "Consolas" if sys.platform == "win32" else "DejaVu Sans Mono"

STATUS = {  # status akun → (warna teks, warna latar pill)
    "Siap": (MUTED, "#13303f"),
    "Jalan": (TEAL, "#0f3a3a"),
    "Istirahat": (BLUE, "#13304a"),
    "Captcha": (GOLD, "#3a3420"),
    "Berhenti": (MUTED, "#13303f"),
    "Error": (RED, "#3d1f22"),
}


# status internal (dari log bot) → teks di GUI
STATUS_LABEL = {"Siap": "Ready", "Jalan": "Running", "Istirahat": "Resting", "Captcha": "Captcha",
                "Berhenti": "Stopped", "Error": "Error"}


def font(size=13, weight="normal", mono=False):
    return ctk.CTkFont(family=MONO if mono else FAMILY, size=size, weight=weight)


def panel(parent, **kw):
    return ctk.CTkFrame(parent, fg_color=PANEL, border_color=PANEL_BORDER, border_width=1, corner_radius=12, **kw)


def inner(parent, **kw):
    return ctk.CTkFrame(parent, fg_color=INNER, border_color=PANEL_BORDER, border_width=1, corner_radius=10, **kw)


def caps(parent, text, color=MUTED):
    """Label kecil huruf besar (judul bagian)."""
    return ctk.CTkLabel(parent, text=text.upper(), text_color=color, font=font(11, "bold"), anchor="w")


def label(parent, text, color=TEXT, size=13, weight="normal", **kw):
    return ctk.CTkLabel(parent, text=text, text_color=color, font=font(size, weight), anchor="w", justify="left", **kw)


def primary(parent, text, command, width=150):
    return ctk.CTkButton(parent, text=text, command=command, width=width, height=38, corner_radius=10,
                         fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color=ACCENT_TEXT,
                         text_color_disabled="#3c6b66", font=font(14, "bold"))


def secondary(parent, text, command, width=130, height=36, text_color=TEXT):
    return ctk.CTkButton(parent, text=text, command=command, width=width, height=height, corner_radius=10,
                         fg_color=INNER, hover_color=HOVER, border_width=1, border_color=PANEL_BORDER,
                         text_color=text_color, text_color_disabled=DIM, font=font(13))


def chip_button(parent, text, command):
    return ctk.CTkButton(parent, text=text, command=command, width=10, height=24, corner_radius=6,
                         fg_color="#1a3a4a", hover_color=HOVER, text_color=TEXT, font=font(12))


def segment(parent, text, command, active=False):
    btn = ctk.CTkButton(parent, text=text, command=command, height=34, corner_radius=10, font=font(13),
                        border_width=1, border_color=PANEL_BORDER)
    style_segment(btn, active)
    return btn


def style_segment(btn, active):
    if active:
        btn.configure(fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color=ACCENT_TEXT, border_color=ACCENT)
    else:
        btn.configure(fg_color=INNER, hover_color=HOVER, text_color=TEXT, border_color=PANEL_BORDER)


def menu(parent, values, variable, command=None, width=200):
    return ctk.CTkOptionMenu(parent, values=values, variable=variable, command=command, width=width, height=32,
                             corner_radius=8, dynamic_resizing=False, font=font(13), dropdown_font=font(12),
                             fg_color="#123044", button_color="#123044", button_hover_color=HOVER,
                             text_color=TEXT, dropdown_fg_color=PANEL, dropdown_hover_color=HOVER,
                             dropdown_text_color=TEXT)


def entry(parent, variable, width=200, placeholder=""):
    return ctk.CTkEntry(parent, textvariable=variable, width=width, height=32, corner_radius=8,
                        fg_color="#123044", border_color=PANEL_BORDER, border_width=1, text_color=TEXT,
                        placeholder_text=placeholder, font=font(12, mono=True))


def switch(parent, text, variable, command=None):
    return ctk.CTkSwitch(parent, text=text, variable=variable, command=command, font=font(13), text_color=TEXT,
                         progress_color=ACCENT, button_color=TEXT, button_hover_color="#ffffff",
                         fg_color=PANEL_BORDER, text_color_disabled=DIM)


def textbox(parent, mono=True, size=12):
    return ctk.CTkTextbox(parent, fg_color=INNER, border_color=PANEL_BORDER, border_width=1, corner_radius=10,
                          text_color=TEXT, font=font(size, mono=mono), wrap="word",
                          scrollbar_button_color=PANEL_BORDER, scrollbar_button_hover_color=DIM)


def scroll(parent):
    return ctk.CTkScrollableFrame(parent, fg_color="transparent", scrollbar_button_color=PANEL_BORDER,
                                  scrollbar_button_hover_color=DIM)


def pill(parent, text="", status="Siap"):
    fg, bg = STATUS.get(status, STATUS["Siap"])
    return ctk.CTkLabel(parent, text=text, text_color=fg, fg_color=bg, corner_radius=8, height=22,
                        font=font(11, "bold"), padx=8)


def set_pill(widget, text, status):
    fg, bg = STATUS.get(status, STATUS["Siap"])
    widget.configure(text=text, text_color=fg, fg_color=bg)
