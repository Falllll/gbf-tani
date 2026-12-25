# gbf_tani/gui/solomonis_tab.py
"""Solomonis Evoking tab: saved setups, party (evoker + allies), event answers, guidebooks, unseal order,
Start/Pause/Stop + log.

Lists use plain tkinter widgets (ttk.Treeview / tk.Listbox): one widget for hundreds of rows. CustomTkinter
draws every button on its own canvas, which made the first version slow. Each sub-tab is built the first
time it is opened.

The bot runs in its own process (gui.py --solomonis --setup NAME --gui), same as the raid bot:
the GUI only saves the setup, starts the process, sends p / r / q on stdin and shows its log.
"""
import json
import os
import queue
import textwrap
import threading
import time
import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

from gbf_tani.gui import theme as t
from gbf_tani.gui.runner import BotRunner, solomonis_command
from gbf_tani.gui.wiki_images import WikiImages
from gbf_tani.solomonis import setup as setups
from gbf_tani.solomonis.catalog import AUTO, EVENT_CATALOG, answer_labels, auto_text
from gbf_tani.solomonis.knowledge import CURSE_RARITY, BookLibrary

POLL_MS = 100
MAX_LOG_LINES = 3000
BOOK_MODES = ("Auto", "Priority", "Keep", "Discard")
RARITY_GROUPS = ((3, "★★★  Rarity 3"), (2, "★★  Rarity 2"), (1, "★  Rarity 1"), (CURSE_RARITY, "☠  Curse"))
CHAR_FILES = (os.path.join("data", "solomonis", "characters.json"),
              os.path.join("docs", "solomonis", "data", "wiki", "characters.json"))
NO_EVOKER = "Pick the Evoker..."
# weapon grid as on the unseal screen: slot 1 = main weapon, 2-13 = 3 columns × 4 rows
WEAPON_ROWS = ((2, 3, 4), (5, 6, 7), (8, 9, 10), (11, 12, 13))
SUMMON_SLOTS = (1, 2, 3, 4, 5, 6, 7)   # 6-7 = sub summons
# log lines that mean "someone should look" → alarm (when switched on)
SCAN_SECONDS = 120            # how long "Scan party" listens for the party screen
ALARM_MARKS = ("⏸️ Layar", "🏁", "❌", "Bot stopped")
PORTRAIT = (40, 40)            # list rows
CARD_FORM = (66, 66)           # formation portraits
CARD_FORM_W, CARD_FORM_H = 86, 136   # every formation card has the same size (names of 2 lines included)
CARD_SMALL = ((48, 48), 72, 120)     # compact cards when the window is narrow
LIST_MIN_HEIGHT = 230                # px kept for the ally lists
REPLACE_AUTO = "Auto (dead ally → lowest priority)"
FORMATION_SLOTS = ("Main 1", "Main 2", "Main 3", "Sub 1", "Sub 2")
UNSEAL_SIDE_BY_SIDE = 800     # px: weapons + summons next to each other, else summons below
PICKS = 4                      # 5 ally slots − the Evoker = 4 picks; the rest = alternatives
CARD_CHAR = (78, 78)           # party cards
CARD_WIDE = (92, 52)           # weapon / summon cards (wiki icons are 280×160)
CARD_MAIN = (124, 71)          # main weapon / main summon
CAPTION_MAX = 24               # longer card captions are cut with "…" (2 lines at most)
MODE_COLORS = {"Priority": t.TEAL, "Keep": t.BLUE, "Discard": t.RED, "Auto": t.MUTED}


def load_characters():
    """SSR characters from the gbf.wiki dump: [{"id", "name", "element", "evoker"}]. Empty when not scraped."""
    for path in CHAR_FILES:
        try:
            with open(path, encoding="utf-8") as f:
                rows = json.load(f)
        except (OSError, ValueError):
            continue
        seen, out = set(), []
        for c in rows:
            cid, name = str(c.get("id") or ""), c.get("name")
            if not cid or not name or c.get("rarity") != "SSR" or cid in seen:
                continue
            seen.add(cid)
            page = c.get("page") or name          # "Percival (Grand)" — tells the versions apart
            out.append({"id": cid, "name": name, "element": c.get("element") or "",
                        "evoker": "evoker" in (c.get("series") or "") and page == name,   # original version only
                        "label": page, "page": page})
        return sorted(out, key=lambda c: (c["name"].lower(), c["page"] != c["name"], c["page"].lower()))
    return []


def _wrap(text, width):
    """Two lines at most (rows are two lines high); the rest is cut with …"""
    lines = textwrap.wrap(text, width) or [""]
    if len(lines) > 2:
        lines = [lines[0], lines[1][: max(1, width - 1)] + "…"]
    return "\n".join(lines)


def beep():
    try:
        import winsound
        for _ in range(3):
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            time.sleep(0.4)
    except ImportError:
        print("\a", end="", flush=True)


def _style_tree():
    """Dark ttk style for the tables (Treeview), matching theme.py."""
    style = ttk.Style()
    if style.theme_use() != "clam":
        style.theme_use("clam")
    style.configure("Sol.Treeview", background=t.INNER, fieldbackground=t.INNER, foreground=t.TEXT,
                    borderwidth=0, rowheight=28, font=(t.FAMILY, 10))
    style.configure("Sol.Treeview.Heading", background=t.PANEL, foreground=t.MUTED, borderwidth=0,
                    relief="flat", font=(t.FAMILY, 9, "bold"))
    style.map("Sol.Treeview", background=[("selected", "#1f6f68")], foreground=[("selected", t.TEXT)])
    style.map("Sol.Treeview.Heading", background=[("active", t.PANEL)])
    style.configure("Img.Treeview", background=t.INNER, fieldbackground=t.INNER, foreground=t.TEXT,
                    borderwidth=0, rowheight=46, font=(t.FAMILY, 10))
    style.map("Img.Treeview", background=[("selected", "#1f6f68")], foreground=[("selected", t.TEXT)])
    for name in ("Book", "Img"):
        style.configure(f"{name}.Treeview.Heading", background=t.PANEL, foreground=t.MUTED, borderwidth=0,
                        relief="flat", font=(t.FAMILY, 9, "bold"))
        style.map(f"{name}.Treeview.Heading", background=[("active", t.PANEL)])
    style.configure("Book.Treeview", background=t.INNER, fieldbackground=t.INNER, foreground=t.TEXT,
                    borderwidth=0, rowheight=44, font=(t.FAMILY, 10))
    style.map("Book.Treeview", background=[("selected", "#1f6f68")], foreground=[("selected", t.TEXT)])
    style.configure("Sol.Vertical.TScrollbar", background=t.PANEL_BORDER, troughcolor=t.INNER, borderwidth=0,
                    arrowcolor=t.MUTED)


def _tree(parent, columns, heights=14, style="Sol.Treeview"):
    box = tk.Frame(parent, bg=t.INNER, highlightthickness=1, highlightbackground=t.PANEL_BORDER)
    show = "headings" if style == "Book.Treeview" else ("tree headings" if columns else "tree")
    tree = ttk.Treeview(box, columns=columns, style=style, height=heights, selectmode="extended", show=show)
    bar = ttk.Scrollbar(box, orient="vertical", command=tree.yview, style="Sol.Vertical.TScrollbar")
    tree.configure(yscrollcommand=bar.set)
    tree.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=6)
    bar.pack(side="right", fill="y", pady=6)
    tree.tag_configure("group", background=t.PANEL, foreground=t.GOLD, font=(t.FAMILY, 10, "bold"))
    tree.tag_configure("odd", background="#0d2433")
    for mode, color in MODE_COLORS.items():
        tree.tag_configure(mode, foreground=t.TEXT if mode == "Auto" else color)
    return box, tree


def _listbox(parent, height=10):
    box = tk.Frame(parent, bg=t.INNER, highlightthickness=1, highlightbackground=t.PANEL_BORDER)
    lb = tk.Listbox(box, height=height, bg=t.INNER, fg=t.TEXT, selectbackground="#1f6f68", selectforeground=t.TEXT,
                    highlightthickness=0, borderwidth=0, activestyle="none", font=(t.FAMILY, 10), exportselection=False)
    bar = ttk.Scrollbar(box, orient="vertical", command=lb.yview, style="Sol.Vertical.TScrollbar")
    lb.configure(yscrollcommand=bar.set)
    lb.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=6)
    bar.pack(side="right", fill="y", pady=6)
    return box, lb


class SolomonisPanel(ctk.CTkFrame):
    def __init__(self, app):
        super().__init__(app, fg_color="transparent")
        self.app = app
        self.runner = BotRunner(command=lambda: solomonis_command(self.name), stop_line=b"q\n")
        self.paused = False
        self.started_at = None
        self.characters = load_characters()
        self.char_by_id = {c["id"]: c for c in self.characters}
        self.evokers = [c for c in self.characters if c["evoker"]]
        self.library = BookLibrary()
        self.images = WikiImages()
        self.name = setups.last_setup()
        self.data = setups.load_setup(self.name)
        self._learn_scanned_allies()
        _style_tree()
        self.menu = tk.Menu(self, tearoff=0, bg=t.PANEL, fg=t.TEXT, activebackground="#1f6f68",
                            activeforeground=t.TEXT, borderwidth=0, font=(t.FAMILY, 10))

        self.grid_columnconfigure(0, weight=2, uniform="sol")   # settings ≈ 2/3, log ≈ 1/3
        self.grid_columnconfigure(1, weight=1, uniform="sol")
        self.grid_rowconfigure(0, weight=1)
        self._build_left()
        self._build_right()
        self._load_common()
        self._show_view("party")
        self.after(POLL_MS, self._poll)
        self.after(1000, self._tick)

    def _learn_scanned_allies(self):
        for cid, name in (self.data.get("grid") or {}).get("allies", []):
            self.char_by_id.setdefault(cid, {"id": cid, "name": name, "element": "", "evoker": False,
                                             "label": name, "page": name})

    # ================================================================== layout
    def _build_left(self):
        left = t.panel(self)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(3, weight=1)

        top = ctk.CTkFrame(left, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))
        t.caps(top, "Setup", color=t.GOLD).pack(side="left", padx=(0, 8))
        self.v_setup = ctk.StringVar(value=self.name)
        self.setup_menu = t.menu(top, setups.list_setups(), self.v_setup, command=self._switch_setup, width=170)
        self.setup_menu.pack(side="left")
        t.chip_button(top, "New", self._new_setup).pack(side="left", padx=(8, 0))
        t.chip_button(top, "Save", self._save).pack(side="left", padx=(6, 0))
        t.chip_button(top, "Delete", self._delete_setup).pack(side="left", padx=(6, 0))

        line = ctk.CTkFrame(left, fg_color="transparent")
        line.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))
        t.label(line, "Port", color=t.MUTED, size=12).pack(side="left")
        self.v_port = ctk.StringVar()
        t.entry(line, self.v_port, width=70).pack(side="left", padx=(6, 14))
        self.v_alarm = ctk.BooleanVar()
        t.switch(line, "Alarm when it needs you / stops", self.v_alarm).pack(side="left")
        self.v_attack_reload = ctk.BooleanVar(value=True)
        t.switch(line, "Reload after ATTACK", self.v_attack_reload).pack(side="left", padx=(14, 0))
        self.say_label = t.label(line, "", color=t.TEAL, size=12, wraplength=620)
        self.say_label.pack(side="left", padx=(18, 0))

        tabs = ctk.CTkFrame(left, fg_color="transparent")
        tabs.grid(row=2, column=0, sticky="ew", padx=16, pady=(4, 8))
        holder = ctk.CTkFrame(left, fg_color="transparent")
        holder.grid(row=3, column=0, sticky="nsew", padx=16, pady=(0, 14))
        holder.grid_columnconfigure(0, weight=1)
        holder.grid_rowconfigure(0, weight=1)
        self.view_holder = holder
        self.segments, self.views = {}, {}
        self.builders = {"party": self._build_party, "events": self._build_events,
                         "books": self._build_books, "unseal": self._build_unseal}
        for col, (key, text) in enumerate((("party", "Party"), ("events", "Events"),
                                           ("books", "Guidebooks"), ("unseal", "Unseal"))):
            tabs.grid_columnconfigure(col, weight=1)
            btn = t.segment(tabs, text, lambda k=key: self._show_view(k))
            btn.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 6, 0))
            self.segments[key] = btn

    def _build_right(self):
        right = t.panel(self)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=1)
        head = ctk.CTkFrame(right, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))
        head.grid_columnconfigure(0, weight=1)
        t.caps(head, "Activity").grid(row=0, column=0, sticky="w")
        t.label(head, "Solomonis bot", size=20, weight="bold").grid(row=1, column=0, sticky="w")
        self.pill = t.pill(head, "○ STOPPED", "Berhenti")
        self.pill.grid(row=0, column=1, sticky="e")
        self.elapsed = t.label(head, "00:00:00", color=t.MUTED, size=13)
        self.elapsed.grid(row=1, column=1, sticky="e")

        buttons = ctk.CTkFrame(right, fg_color="transparent")
        buttons.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))
        buttons.grid_columnconfigure((0, 1, 2), weight=1, uniform="run")
        self.start_button = t.primary(buttons, "Start", self._start, width=70)
        self.start_button.grid(row=0, column=0, sticky="ew")
        self.pause_button = t.secondary(buttons, "Pause", self._pause, width=60)
        self.pause_button.grid(row=0, column=1, sticky="ew", padx=6)
        self.stop_button = t.secondary(buttons, "Stop", self._stop, width=60, text_color=t.RED)
        self.stop_button.grid(row=0, column=2, sticky="ew")

        self.log_box = t.textbox(right)
        self.log_box.grid(row=2, column=0, sticky="nsew", padx=16)
        self.log_box.configure(state="disabled")
        foot = ctk.CTkFrame(right, fg_color="transparent")
        foot.grid(row=3, column=0, sticky="ew", padx=16, pady=(6, 4))
        t.chip_button(foot, "Clear", self._clear_log).pack(side="left")
        t.chip_button(foot, "Copy", self._copy_log).pack(side="left", padx=6)
        hint = t.label(right, "Start on the Evoking Solomonis page, the start popup (AAP · OK) or the expedition map.",
                       color=t.DIM, size=11, wraplength=300)
        hint.grid(row=4, column=0, sticky="w", padx=16, pady=(0, 12))
        right.bind("<Configure>", lambda e: hint.configure(wraplength=max(160, e.width - 40)))
        self._set_running(False)

    def _show_view(self, key):
        if key not in self.views:          # built on first open
            if key == "party":             # tall content → scrolls when the window is short
                outer, frame = self._scrollable(self.view_holder)
                outer.grid(row=0, column=0, sticky="nsew")
                self.builders[key](frame)
                self.views[key] = outer
            else:
                frame = ctk.CTkFrame(self.view_holder, fg_color="transparent")
                frame.grid(row=0, column=0, sticky="nsew")
                frame.grid_columnconfigure(0, weight=1)
                self.builders[key](frame)
                self.views[key] = frame
        for name, btn in self.segments.items():
            t.style_segment(btn, name == key)
        self.views[key].tkraise()

    def _scrollable(self, parent):
        """Frame inside a Canvas with a vertical scrollbar. The mouse wheel scrolls the page, except over a
        list (Treeview), which scrolls itself. The inner frame always has the canvas width, and at least
        its height, so on a tall window nothing changes."""
        outer = tk.Frame(parent, bg=t.PANEL)
        canvas = tk.Canvas(outer, bg=t.PANEL, highlightthickness=0, borderwidth=0)
        bar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview, style="Sol.Vertical.TScrollbar")
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        inner = ctk.CTkFrame(canvas, fg_color="transparent")
        inner.grid_columnconfigure(0, weight=1)
        item = canvas.create_window(0, 0, window=inner, anchor="nw")

        def fit(_e=None):
            need = inner.winfo_reqheight()
            canvas.itemconfigure(item, width=canvas.winfo_width(), height=max(need, canvas.winfo_height()))
            canvas.configure(scrollregion=(0, 0, canvas.winfo_width(), max(need, canvas.winfo_height())))
            if need > canvas.winfo_height() + 2:
                if not bar.winfo_ismapped():
                    bar.pack(side="right", fill="y")
            elif bar.winfo_ismapped():
                bar.pack_forget()
                canvas.yview_moveto(0)
        canvas.bind("<Configure>", fit)
        inner.bind("<Configure>", fit)

        def wheel(e):
            widget = e.widget if isinstance(e.widget, tk.Misc) else None
            if widget is None or not str(widget).startswith(str(outer)):
                return
            if isinstance(widget, ttk.Treeview):       # lists scroll themselves
                return
            if not bar.winfo_ismapped():
                return
            step = -1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1
            canvas.yview_scroll(step * 3, "units")
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            canvas.bind_all(seq, wheel, add="+")     # tk widget: CustomTkinter forbids bind_all on its own
        return outer, inner

    def _say(self, text, ok=True):
        """Status line of this tab (the main window's status bar is hidden in Solomonis mode)."""
        warn = not ok or text.startswith(("Pick", "Scan the", "No ", "Stop the", "That's", "Scan failed", "The last"))
        self.say_label.configure(text=text, text_color=t.GOLD if warn else t.TEAL)

    def _hint(self, parent, text, row):
        t.label(parent, text, color=t.DIM, size=11, wraplength=560).grid(row=row, column=0, columnspan=3,
                                                                       sticky="w", pady=(8, 0))

    # ================================================================== party (evoker + allies)
    def _evoker_label(self, char):
        return f"{char.get('page') or char['name']} · {char['element']}"

    def _ally_label(self, cid):
        char = self.char_by_id.get(cid)
        return (char.get("label") or char["name"]) if char else cid

    def _build_party(self, frame):
        frame.grid_columnconfigure((0, 1), weight=1, uniform="party")
        frame.grid_rowconfigure(4, weight=1, minsize=LIST_MIN_HEIGHT)   # the ally lists never collapse
        self.card = (CARD_FORM, CARD_FORM_W, CARD_FORM_H)
        top = ctk.CTkFrame(frame, fg_color="transparent")
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self.evoker_icon = tk.Label(top, bg=t.PANEL, width=6, height=3)
        self.evoker_icon.pack(side="left", padx=(0, 8))
        t.label(top, "Evoker", size=13, weight="bold").pack(side="left", padx=(0, 8))
        self.evoker_labels = {self._evoker_label(c): c["id"] for c in self.evokers}
        self.v_evoker = ctk.StringVar(value=NO_EVOKER)
        t.menu(top, [NO_EVOKER] + list(self.evoker_labels), self.v_evoker, command=self._set_evoker, width=230
               ).pack(side="left")
        self.element_note = t.label(top, "", color=t.MUTED, size=12)
        self.element_note.pack(side="left", padx=10)

        # formation: phase 1 and phase 2 side by side
        form = tk.Frame(frame, bg=t.INNER, highlightthickness=1, highlightbackground=t.PANEL_BORDER)
        form.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        head = tk.Frame(form, bg=t.INNER)
        head.pack(fill="x", padx=10, pady=(8, 2))
        tk.Label(head, text="FORMATION", bg=t.INNER, fg=t.GOLD, font=(t.FAMILY, 9, "bold")).pack(side="left")
        form_hint = tk.Label(form, text="Drag an ally onto a slot (or between slots to swap) · click a slot for a "
                             "list · the bot reorders the party with Swap Order.", bg=t.INNER, fg=t.DIM,
                             font=(t.FAMILY, 9), anchor="w", justify="left", wraplength=600)
        form_hint.pack(fill="x", padx=10)
        swap = tk.Frame(form, bg=t.INNER)
        swap.pack(fill="x", padx=10, pady=(2, 4))
        self.v_evoker_swap = ctk.BooleanVar(value=True)
        self.evoker_swap_switch = t.switch(swap, "When the Evoker gets their own book, move them into main",
                                           self.v_evoker_swap, command=self._set_evoker_swap)
        self.evoker_swap_switch.pack(anchor="w")
        replace_row = tk.Frame(swap, bg=t.INNER)
        replace_row.pack(anchor="w", pady=(4, 0))
        tk.Label(replace_row, text="Evoker replaces", bg=t.INNER, fg=t.MUTED, font=(t.FAMILY, 10)).pack(
            side="left", padx=(4, 6))
        self.v_replace = ctk.StringVar(value=REPLACE_AUTO)
        self.replace_menu = t.menu(replace_row, [REPLACE_AUTO], self.v_replace, command=self._set_replace, width=260)
        self.replace_menu.pack(side="left")
        phases = tk.Frame(form, bg=t.INNER)
        phases.pack(fill="x", padx=6, pady=(0, 8))
        phases.grid_columnconfigure((0, 1), weight=1, uniform="phase")
        self.phase_blocks = []
        self.form_rows = {}
        for col, key in enumerate(("1", "2")):
            block = tk.Frame(phases, bg=t.INNER)
            block.grid(row=0, column=col, pady=2)
            self.phase_blocks.append(block)
            tk.Label(block, text=f"PHASE {key}", bg=t.INNER, fg=t.TEAL if key == "1" else t.GOLD,
                     font=(t.FAMILY, 9, "bold")).pack(anchor="w", padx=4, pady=(2, 2))
            row = tk.Frame(block, bg=t.INNER)
            row.pack(anchor="w")
            self.form_rows[key] = row
        phases.bind("<Configure>", lambda e: self._arrange_phases(e.width))
        self.form_warn = tk.Label(form, text="", bg=t.INNER, fg=t.RED, font=(t.FAMILY, 10), anchor="w",
                                  justify="left", wraplength=1000)
        self.form_warn.pack(fill="x", padx=12, pady=(0, 8))
        form.bind("<Configure>", lambda e: (self.form_warn.configure(wraplength=max(200, e.width - 30)),
                                            form_hint.configure(wraplength=max(200, e.width - 30))))

        if not self.characters:
            t.label(frame, "No gbf.wiki character data yet → run tools\\wiki_scrape.py once.", color=t.GOLD, size=12
                    ).grid(row=2, column=0, columnspan=2, sticky="w")
        t.caps(frame, "SSR allies — most picked first · type to search").grid(row=2, column=0, sticky="w")
        t.caps(frame, "Recruit priority — drag here, drag to reorder").grid(row=2, column=1, sticky="w", padx=(12, 0))
        self.v_ally_query = ctk.StringVar()
        t.entry(frame, self.v_ally_query, width=200).grid(row=3, column=0, sticky="ew", pady=(4, 6))
        self.v_ally_query.trace_add("write", lambda *_: self._fill_candidates())
        box, self.cand_tree = _tree(frame, (), heights=10, style="Img.Treeview")
        box.grid(row=4, column=0, sticky="nsew")
        box, self.prio_tree = _tree(frame, (), heights=10, style="Img.Treeview")
        box.grid(row=4, column=1, sticky="nsew", padx=(12, 0))
        self.prio_tree.configure(selectmode="browse")
        self.prio_tree.tag_configure("alt", foreground=t.MUTED)
        for tree in (self.cand_tree, self.prio_tree):
            self._make_draggable(tree)
        below = ctk.CTkFrame(frame, fg_color="transparent")
        below.grid(row=5, column=1, sticky="ew", pady=(6, 0), padx=(12, 0))
        t.chip_button(below, "Stay in sub on/off", self._toggle_back).pack(side="left")
        t.label(below, "Del = remove", color=t.DIM, size=11).pack(side="left", padx=10)
        self.prio_tree.bind("<Delete>", lambda _e: self._remove_ally())
        self.prio_tree.bind("<Double-Button-1>", self._alt_menu)
        self.prio_tree.bind("<Button-3>", self._alt_menu)
        self._hint(frame, "Drag allies from the left list to the priority list (drag back to remove). Top 4 are the "
                          "picks, the rest are alternatives: double-click one to say who it stands in for. [sub] = never moved to main "
                          "for an evoker book. Missing portraits are fetched from gbf.wiki in the background.", 6)
        self._load_party()

    def _evoker(self):
        return self.char_by_id.get(str(self.data.get("evoker") or ""))

    def _arrange_phases(self, width):
        """Wide: both phases side by side with big cards (or small cards when a bit narrower).
        Narrow: one phase at a time (Phase 1 | Phase 2 switch) so the ally lists keep their room.
        Widths come from the fixed card sizes, so the layout never flips back and forth."""
        def block(card_w):
            return 6 * (card_w + 6) + 12           # 6 cards (padx 3 each side) + the main/sub divider
        if width >= 2 * block(CARD_FORM_W) + 10:
            mode = "big"
        elif width >= 2 * block(CARD_SMALL[1]) + 10:
            mode = "small"
        else:
            mode = "stacked"          # phase 1 above phase 2 (the Party tab scrolls)
        if mode == getattr(self, "_phase_mode", None):
            return
        self._phase_mode = mode
        self.card = (CARD_FORM, CARD_FORM_W, CARD_FORM_H) if mode == "big" else CARD_SMALL
        stacked = mode == "stacked"
        for i, block_frame in enumerate(self.phase_blocks):
            block_frame.grid(row=i if stacked else 0, column=0 if stacked else i, columnspan=2 if stacked else 1,
                             pady=2)
        self._render_formation()

    # --- evoker book → evoker into main, replacing a slot / an ally
    def _evoker_swap(self):
        return self.data.setdefault("evoker_swap", {"enabled": True, "replace": "auto"})

    def _replace_options(self):
        options = {REPLACE_AUTO: "auto", "Whoever is in Main 1": "slot:0", "Whoever is in Main 2": "slot:1",
                   "Whoever is in Main 3": "slot:2"}
        evoker = self.data.get("evoker") or ""
        for cid in self._formation_choices():
            if cid != evoker:
                options[self._ally_label(cid)] = cid
        return options

    def _load_evoker_swap(self):
        swap = self._evoker_swap()
        self.v_evoker_swap.set(bool(swap.get("enabled", True)))
        options = self._replace_options()
        self.replace_menu.configure(values=list(options),
                                    state="normal" if swap.get("enabled", True) else "disabled")
        label = next((k for k, v in options.items() if v == swap.get("replace", "auto")), REPLACE_AUTO)
        self.v_replace.set(label)

    def _set_evoker_swap(self):
        self._evoker_swap()["enabled"] = bool(self.v_evoker_swap.get())
        self._load_evoker_swap()

    def _set_replace(self, label):
        self._evoker_swap()["replace"] = self._replace_options().get(label, "auto")

    def _set_evoker(self, label):
        old = self.data.get("evoker") or ""
        new = self.evoker_labels.get(label, "")
        old_element = (self.char_by_id.get(old) or {}).get("element")
        new_element = (self.char_by_id.get(new) or {}).get("element")
        self.data["evoker"] = new
        if old and (not new or old_element != new_element):
            self._clear_party_setup()        # allies / formation / grid belong to the old element
            old = ""
        self._place_evoker(old or "-")
        self._show_evoker_icon()
        self._fill_candidates()
        if hasattr(self, "form_rows"):
            self._render_formation()

    def _clear_party_setup(self):
        """Evoker removed or switched to another element: everything that belonged to it goes."""
        self.data["lineup"] = {"1": ["", "", "", "", ""], "2": ["", "", "", "", ""]}
        self.data["ally_priority"], self.data["never_front"] = [], []
        self.data["alternates"], self.data["alternate_phases"] = {}, {}
        self.data["grid"] = {}
        self.data["weapon_order"], self.data["summon_order"] = [], []
        self.data["evoker_swap"] = {"enabled": True, "replace": "auto"}
        self._fill_priority()
        if "unseal" in self.views:
            self._render_unseal()
        self._say("Evoker changed to another element (or removed) — party, recruit list and grid were cleared.")

    def _place_evoker(self, old=""):
        """The Evoker stands in Main 1 by default, in both phases (the player can still move them)."""
        evoker = self.data.get("evoker") or ""
        lineups = self.data.setdefault("lineup", {})
        for key in ("1", "2"):
            line = lineups.setdefault(key, ["", "", "", "", ""])
            while len(line) < len(FORMATION_SLOTS):
                line.append("")
            if old and old != evoker:
                line[:] = ["" if c == old else c for c in line]
            if not evoker or evoker in line:
                continue
            if old != evoker and old:      # evoker switched → new one takes Main 1
                line[0] = evoker
            elif not line[0]:              # first time / Main 1 free
                line[0] = evoker

    def _show_evoker_icon(self):
        evoker = self._evoker()
        photo = self.images.get("characters", evoker["id"], (44, 44),
                                lambda p: self.evoker_icon.configure(image=p, width=44, height=44)) if evoker else None
        if photo is not None:
            self.evoker_icon.configure(image=photo, width=44, height=44)
        else:
            self.evoker_icon.configure(image="", width=6, height=3)

    def _tree_row(self, tree, iid, text, cid, tags=()):
        """Insert a row with the character's portrait (filled in later when it is still downloading)."""
        def ready(photo, tree=tree, iid=iid):
            if tree.exists(iid):
                tree.item(iid, image=photo)
        photo = self.images.get("characters", cid, PORTRAIT, ready)
        tree.insert("", "end", iid=iid, text="  " + text, image=photo or "", tags=tags)

    def _pick_counts(self):
        """How often each ally is in the priority list of the saved setups (most picked first)."""
        counts = {}
        for name in setups.list_setups():
            data = self.data if name == self.name else setups.load_setup(name)
            for cid in data.get("ally_priority") or []:
                counts[cid] = counts.get(cid, 0) + 1
        return counts

    def _fill_candidates(self):
        evoker = self._evoker()
        element = evoker["element"] if evoker else None
        self.element_note.configure(text=f"→ SSR {element} allies" if element else "pick one to list allies")
        words = self.v_ally_query.get().lower().split()
        chosen = set(self.data["ally_priority"])
        counts = self._pick_counts()
        rows = [c for c in self.characters
                if element and c["element"] == element and c["id"] not in chosen and c["name"] != evoker["name"]
                and all(w in c["label"].lower() for w in words)]
        rows.sort(key=lambda c: (-counts.get(c["id"], 0), c["label"].lower()))
        tree = self.cand_tree
        tree.delete(*tree.get_children())
        for c in rows:
            used = counts.get(c["id"], 0)
            self._tree_row(tree, c["id"], self._ally_label(c["id"]) + (f"   ★{used}" if used else ""), c["id"])

    def _fill_priority(self, select=None):
        tree = self.prio_tree
        tree.delete(*tree.get_children())
        back = set(self.data["never_front"])
        for i, cid in enumerate(self.data["ally_priority"]):
            if i == PICKS:
                tree.insert("", "end", iid="_alt", text="  — alternatives —", tags=("group",))
            text = f"{i + 1}. " + ("[sub] " if cid in back else "") + self._ally_label(cid)
            if i >= PICKS:
                text += "   " + self._alt_text(cid)
            self._tree_row(tree, cid, text, cid, tags=("alt",) if i >= PICKS else ())
        if select is not None and tree.exists(select):
            tree.selection_set(select)
            tree.see(select)

    def _alt_text(self, cid):
        """'(alt for Zeta (Grand) · Phase 1+2)' — phases = where that ally stands in the formation."""
        main = (self.data.get("alternates") or {}).get(cid)
        if not main:
            return "(alt — double-click: alternative for who?)"
        allowed = (self.data.get("alternate_phases") or {}).get(cid) or ["1", "2"]
        phases = [k for k in ("1", "2") if main in self._lineup(k) and k in allowed]
        if phases:
            where = "Phase " + "+".join(phases)
        elif any(main in self._lineup(k) for k in ("1", "2")):
            where = "Phase " + "+".join(allowed) + " only · not there in the formation"
        else:
            where = "not in formation"
        return f"(alt for {self._ally_label(main)} · {where})"

    def _alt_menu(self, event):
        cid = self.prio_tree.identify_row(event.y)
        prio = self.data["ally_priority"]
        if not cid or cid not in prio or prio.index(cid) < PICKS:
            return
        menu = self.menu
        menu.delete(0, "end")
        menu.add_command(label=f"{self._ally_label(cid)} is the alternative for…", state="disabled")
        current = (self.data.get("alternates") or {}).get(cid)
        evoker = self.data.get("evoker") or ""
        mains = [c for c in prio[:PICKS]] + [c for k in ("1", "2") for c in self._lineup(k) if c and c not in prio]
        seen = set()
        for main in mains:
            if main in seen or main == evoker or main == cid:
                continue
            seen.add(main)
            menu.add_command(label=("● " if main == current else "   ") + self._ally_label(main),
                             command=lambda m=main: self._set_alternate(cid, m))
        menu.add_separator()
        menu.add_command(label="   no one in particular", command=lambda: self._set_alternate(cid, ""))
        if current:
            menu.add_separator()
            menu.add_command(label="Use as alternative in…", state="disabled")
            allowed = (self.data.get("alternate_phases") or {}).get(cid) or ["1", "2"]
            for label, value in (("Phase 1 + 2", ["1", "2"]), ("Phase 1 only", ["1"]), ("Phase 2 only", ["2"])):
                menu.add_command(label=("● " if allowed == value else "   ") + label,
                                 command=lambda v=value: self._set_alt_phases(cid, v))
        menu.tk_popup(event.x_root, event.y_root)

    def _set_alt_phases(self, cid, phases):
        table = self.data.setdefault("alternate_phases", {})
        if phases == ["1", "2"]:
            table.pop(cid, None)          # both phases = the default
        else:
            table[cid] = phases
        self._fill_priority(cid)

    def _set_alternate(self, cid, main):
        alts = self.data.setdefault("alternates", {})
        if main:
            alts[cid] = main
        else:
            alts.pop(cid, None)
            (self.data.get("alternate_phases") or {}).pop(cid, None)
        self._fill_priority(cid)

    def _load_party(self):
        self._place_evoker()
        evoker = self._evoker()
        self.v_evoker.set(self._evoker_label(evoker) if evoker else NO_EVOKER)
        self._show_evoker_icon()
        self._fill_candidates()
        self._fill_priority()
        self._render_formation()

    # --- drag & drop: candidate list ⇄ priority list ⇄ formation slots
    def _make_draggable(self, widget, payload=None):
        """payload(event) → ("ally", char id, source) or None. Default: the tree row under the mouse."""
        def start(e):
            item = payload(e) if payload else self._tree_payload(widget, e)
            self._drag = {"item": item, "x": e.x_root, "y": e.y_root, "ghost": None, "moved": False}

        def motion(e):
            drag = getattr(self, "_drag", None)
            if not drag or not drag["item"]:
                return
            if not drag["moved"] and abs(e.x_root - drag["x"]) + abs(e.y_root - drag["y"]) < 6:
                return
            drag["moved"] = True
            if drag["ghost"] is None:
                ghost = tk.Toplevel(self)
                ghost.overrideredirect(True)
                ghost.attributes("-topmost", True)
                photo = self.images.get("characters", drag["item"][1], CARD_FORM) or ""
                tk.Label(ghost, text=" " + self._ally_label(drag["item"][1]), image=photo, compound="left",
                         bg="#1f6f68", fg=t.TEXT, padx=6, pady=4, font=(t.FAMILY, 10)).pack()
                drag["ghost"] = ghost
            drag["ghost"].geometry(f"+{e.x_root + 12}+{e.y_root + 8}")

        def release(e):
            drag = getattr(self, "_drag", None)
            self._drag = None
            if not drag:
                return
            if drag["ghost"] is not None:
                drag["ghost"].destroy()
            if drag["moved"] and drag["item"]:
                self._drop(drag["item"], e.x_root, e.y_root)
                return "break"

        widget.bind("<ButtonPress-1>", start, add="+")
        widget.bind("<B1-Motion>", motion, add="+")
        widget.bind("<ButtonRelease-1>", release, add="+")

    def _tree_payload(self, tree, e):
        row = tree.identify_row(e.y)
        if not row or row.startswith("_"):
            return None
        return ("ally", row, "prio" if tree is self.prio_tree else "cand")

    def _drop(self, item, x, y):
        _kind, cid, source = item
        target = self.winfo_containing(x, y)
        while target is not None and not hasattr(target, "slot_info") and target not in (self.prio_tree,
                                                                                          self.cand_tree):
            target = target.master
        if target is None:
            return
        if target is self.prio_tree:
            row = target.identify_row(y - target.winfo_rooty())
            before = list(self.data["ally_priority"][:PICKS])
            prio = [c for c in self.data["ally_priority"] if c != cid]
            index = prio.index(row) if row in prio else len(prio)
            if row == "_alt":
                index = min(PICKS, len(prio))
            prio.insert(index, cid)
            self.data["ally_priority"] = prio
            self._follow_top_picks(before, prio[:PICKS])
            self._fill_candidates()
            self._fill_priority(cid)
            self._render_formation()
        elif target is self.cand_tree and source == "prio":
            self._remove_ally(cid)
        elif hasattr(target, "slot_info"):
            phase, slot = target.slot_info
            self._set_slot(phase, slot, cid)

    def _follow_top_picks(self, before, after):
        """Someone dropped out of the top 4 and someone else came in → the newcomer takes their formation
        slot in both phases (e.g. Fenie moved below Anthuria: Anthuria takes Fenie's Sub 2)."""
        left = [c for c in before if c not in after]
        came = [c for c in after if c not in before]
        evoker = self.data.get("evoker") or ""
        for old, new in zip(left, came):
            if old == evoker:
                continue
            for key in ("1", "2"):
                line = self._lineup(key)
                if old in line:
                    line[line.index(old)] = "" if new in line else new

    # --- formation per phase (MC + main 1-3 + sub 1-2, like the party screen)
    def _lineup(self, phase):
        lineups = self.data.setdefault("lineup", {})
        line = lineups.setdefault(phase, ["", "", "", "", ""])
        while len(line) < len(FORMATION_SLOTS):
            line.append("")
        return line

    def _form_card(self, parent, title, cid, slot_info=None):
        portrait, card_w, card_h = self.card
        card = tk.Frame(parent, bg=t.PANEL, highlightthickness=1, width=card_w, height=card_h,
                        highlightbackground=t.ACCENT if cid else t.PANEL_BORDER, cursor="hand2" if slot_info else "")
        card.pack_propagate(False)          # same size for every card, whatever the name length
        icon = tk.Label(card, bg=t.PANEL, image=self._blank(portrait))
        icon.pack(pady=(5, 2))
        if cid:
            photo = self.images.get("characters", cid, portrait, lambda p, w=icon: w.configure(image=p))
            if photo is not None:
                icon.configure(image=photo)
        name = self._ally_label(cid) if cid else ("Any" if slot_info else "")
        tk.Label(card, text=name, bg=t.PANEL, fg=t.TEXT, font=(t.FAMILY, 9 if card_w > 80 else 8), wraplength=card_w - 8,
                 height=2, justify="center").pack(padx=3)
        tk.Label(card, text=title, bg=t.PANEL, fg=t.MUTED, font=(t.FAMILY, 8)).pack(side="bottom", pady=(0, 5))
        if slot_info:
            card.slot_info = slot_info
            phase, slot = slot_info
            for w in (card, *card.winfo_children()):
                w.slot_info = slot_info
                w.bind("<ButtonRelease-1>", lambda e, p=phase, s=slot: self._card_clicked(e, p, s))
                if cid:
                    self._make_draggable(w, lambda e, c=cid, p=phase, s=slot: ("ally", c, f"slot:{p}:{s}"))
        return card

    def _card_clicked(self, event, phase, slot):
        drag = getattr(self, "_drag", None)
        if drag is None or not drag["moved"]:      # a real drag is handled by _drop
            self._pick_slot(event, phase, slot)

    def _render_formation(self):
        if hasattr(self, "replace_menu"):
            self._load_evoker_swap()
        for phase, row in self.form_rows.items():
            for child in row.winfo_children():
                child.destroy()
            mc = self._form_card(row, "MC", "")
            tk.Label(mc, text="MC", bg=t.PANEL, fg=t.GOLD, font=(t.FAMILY, 13, "bold")).place(
                relx=0.5, rely=0.38, anchor="center")
            mc.pack(side="left", padx=3)
            line = self._lineup(phase)
            for slot, title in enumerate(FORMATION_SLOTS):
                if slot == 3:
                    tk.Frame(row, bg=t.PANEL_BORDER, width=2, height=self.card[2] - 20).pack(side="left", padx=5)
                self._form_card(row, title, line[slot], (phase, slot)).pack(side="left", padx=3)
        self._formation_warning()
        if hasattr(self, "prio_tree") and len(self.data["ally_priority"]) > PICKS:
            sel = self.prio_tree.selection()
            self._fill_priority(sel[0] if sel else None)

    def _formation_warning(self):
        """Phase 2 allies that aren't in phase 1 must be recruited late (usually only the shop before the
        last boss) — warn when the phase 2 formation depends on that."""
        first = {c for c in self._lineup("1") if c}
        late = [c for c in self._lineup("2") if c and c not in first]
        names = ", ".join(self._ally_label(c) for c in late)
        if len(late) >= 2:
            self.form_warn.configure(fg=t.RED, text=f"⚠ Risky: Phase 2 needs {len(late)} allies that aren't in Phase 1 "
                                     f"({names}). They have to be recruited late — usually the only chance is the "
                                     f"shop before the last boss — so the boss may start without them.")
        elif late:
            self.form_warn.configure(fg=t.GOLD, text=f"Note: {names} is only in Phase 2 — needs a late recruit "
                                     f"(usually the shop before the last boss).")
        else:
            self.form_warn.configure(text="")

    def _formation_choices(self):
        ids = []
        evoker = self._evoker()
        if evoker:
            ids.append(evoker["id"])
        ids += list(self.data["ally_priority"])
        ids += [cid for cid, _n in (self.data.get("grid") or {}).get("allies", [])]
        seen = set()
        return [c for c in ids if not (c in seen or seen.add(c))]

    def _pick_slot(self, event, phase, slot):
        menu = self.menu
        menu.delete(0, "end")
        evoker = self.data.get("evoker") or ""
        current = self._lineup(phase)[slot]
        if current and current == evoker:
            menu.add_command(label="Evoker can't be removed — pick someone to swap places", state="disabled")
        else:
            menu.add_command(label="Any (keep whoever is there)", command=lambda: self._set_slot(phase, slot, ""))
        menu.add_separator()
        for cid in self._formation_choices():
            menu.add_command(label=self._ally_label(cid), command=lambda c=cid: self._set_slot(phase, slot, c))
        menu.tk_popup(event.x_root, event.y_root)

    def _set_slot(self, phase, slot, cid):
        """Put cid in slot. Someone already placed elsewhere swaps places; the Evoker is never removed."""
        line = self._lineup(phase)
        evoker = self.data.get("evoker") or ""
        if cid and cid != evoker and cid not in self.data["ally_priority"]:
            self.data["ally_priority"].append(cid)      # in the formation → also in the recruit list
            self._fill_candidates()
            self._fill_priority(cid)
        displaced = line[slot]
        if displaced == cid or (not cid and displaced and displaced == evoker):
            return
        previous = line.index(cid) if cid and cid in line else None
        line[slot] = cid
        if phase == "1" and cid and previous is None:
            later = self._lineup("2")                  # copy into phase 2 when that slot is still free
            if cid not in later and not later[slot]:
                later[slot] = cid
        if previous is not None:
            line[previous] = displaced                 # swap places
        elif displaced and displaced == evoker:        # evoker pushed out → first free slot
            free = [i for i, c in enumerate(line) if not c and i != slot]
            if free:
                line[free[0]] = evoker
            else:
                line[slot] = displaced                 # no room: keep the evoker
        self._render_formation()

    def _remove_ally(self, cid=None):
        picked = {cid} if cid else set(self.prio_tree.selection()) - {"_alt"}
        picked.discard(self.data.get("evoker") or "")          # the evoker never leaves the formation
        self.data["ally_priority"] = [c for c in self.data["ally_priority"] if c not in picked]
        self.data["never_front"] = [c for c in self.data["never_front"] if c not in picked]
        for key in ("1", "2"):                                   # gone from the list → gone from the formation
            line = self._lineup(key)
            line[:] = ["" if c in picked else c for c in line]
        self.data["alternates"] = {a: m for a, m in (self.data.get("alternates") or {}).items()
                                   if a not in picked and m not in picked}
        self.data["alternate_phases"] = {a: p for a, p in (self.data.get("alternate_phases") or {}).items()
                                         if a in self.data["alternates"]}
        self._fill_candidates()
        self._fill_priority()
        self._render_formation()

    def _toggle_back(self):
        sel = [i for i in self.prio_tree.selection() if i != "_alt"]
        if not sel:
            return
        cid = sel[0]
        back = self.data["never_front"]
        self.data["never_front"] = [c for c in back if c != cid] if cid in back else back + [cid]
        self._fill_priority(cid)

    # ================================================================== events
    def _build_events(self, frame):
        frame.grid_rowconfigure(1, weight=1)
        t.label(frame, "Auto = the default answer written in the row. Use the box on the right to pick another one.",
                color=t.MUTED, size=12).grid(row=0, column=0, sticky="w", pady=(0, 6))
        outer, body = self._scrollable(frame)
        outer.grid(row=1, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)
        self.event_rows = {}
        body.bind("<Configure>", lambda e: self._wrap_answers(e.width))
        specials = sorted((e for e in EVENT_CATALOG if e[0].startswith("S")), key=lambda e: int(e[0][1:]))
        normal = sorted((e for e in EVENT_CATALOG if not e[0].startswith("S")), key=lambda e: int(e[0]))
        row = 0
        for title, group in (("SPECIAL EVENTS", specials), ("EVENTS", normal)):
            tk.Label(body, text=title, bg=t.PANEL, fg=t.GOLD, font=(t.FAMILY, 10, "bold"), anchor="w").grid(
                row=row, column=0, sticky="ew", padx=4, pady=(12 if row else 2, 4))
            row += 1
            for n, (key, label, _detect, _info, _opts) in enumerate(group):
                self._event_row(body, row, key, label, n % 2)
                row += 1

    def _event_row(self, body, row, key, label, odd):
        bg = "#0d2433" if odd else t.INNER
        line = tk.Frame(body, bg=bg)
        line.grid(row=row, column=0, sticky="ew")
        line.grid_columnconfigure(1, weight=1)
        name, _, about = label.partition(" · ")
        head = tk.Frame(line, bg=bg)
        head.grid(row=0, column=0, sticky="nw", padx=(10, 12), pady=6)
        tk.Label(head, text=f"{key} · {name}", bg=bg, fg=t.TEXT, font=(t.FAMILY, 10, "bold"), anchor="w",
                 width=26).pack(anchor="w")
        if about:
            tk.Label(head, text=about, bg=bg, fg=t.DIM, font=(t.FAMILY, 9), anchor="w", justify="left",
                     wraplength=240).pack(anchor="w")
        answer = tk.Label(line, bg=bg, fg=t.TEXT, font=(t.FAMILY, 10), anchor="w", justify="left",
                          wraplength=getattr(self, "_answer_wrap", 520))
        answer.grid(row=0, column=1, sticky="w", pady=6)
        box = tk.Frame(line, bg="#123044", width=150, height=30, cursor="hand2",
                       highlightthickness=1, highlightbackground=t.PANEL_BORDER)
        box.pack_propagate(False)
        box.grid(row=0, column=2, sticky="e", padx=(12, 10))
        box_text = tk.Label(box, bg="#123044", fg=t.TEXT, font=(t.FAMILY, 10), anchor="w")
        box_text.pack(side="left", padx=(10, 0))
        tk.Label(box, text="⌄", bg="#123044", fg=t.TEXT, font=(t.FAMILY, 11, "bold")).pack(side="right", padx=(0, 10))
        for w in (box, *box.winfo_children()):
            w.bind("<Button-1>", lambda e, k=key: self._event_menu(e, k))
        box = box_text
        answer.bind("<Button-1>", lambda e, k=key: self._event_menu(e, k))
        self.event_rows[key] = (answer, box)
        self._paint_event(key)

    def _wrap_answers(self, width):
        """Answer text takes what is left between the event name (~290 px) and the dropdown box (~180 px)."""
        wrap = max(160, width - 290 - 190)
        if wrap == getattr(self, "_answer_wrap", None):
            return
        self._answer_wrap = wrap
        for answer, _box in self.event_rows.values():
            answer.configure(wraplength=wrap)

    def _answer_text(self, key):
        index = int((self.data.get("event_answers") or {}).get(key) or 0)
        labels = answer_labels(key)
        if index <= 0 or index >= len(labels):
            return f"Auto · {auto_text(key)}", "Auto"
        return labels[index], "Changed"

    def _paint_event(self, key):
        answer, box = self.event_rows[key]
        text, kind = self._answer_text(key)
        answer.configure(text=text, fg=t.TEXT if kind == "Auto" else t.TEAL)
        box.configure(text=kind, fg=t.TEXT if kind == "Auto" else t.TEAL)

    def _fill_events(self):
        for key in getattr(self, "event_rows", {}):
            self._paint_event(key)

    def _event_menu(self, event, key):
        menu = self.menu
        menu.delete(0, "end")
        index = int((self.data.get("event_answers") or {}).get(key) or 0)
        for i, label in enumerate(answer_labels(key)):
            text = f"Auto · {auto_text(key)}" if i == 0 else label
            menu.add_command(label=("● " if i == index else "   ") + text,
                             command=lambda k=key, i=i: self._set_answer(k, i))
        menu.tk_popup(event.x_root, event.y_root)

    def _set_answer(self, key, index):
        answers = self.data.setdefault("event_answers", {})
        if index:
            answers[key] = index
        else:
            answers.pop(key, None)
        self._paint_event(key)

    @staticmethod
    def _chars(tree, column):
        """Characters that fit in a column (for wrapping long text into two lines)."""
        return max(20, int(tree.column(column, "width") / 7))

    def _rewrap_later(self, which):
        """Re-wrap after the window was resized (debounced)."""
        job = getattr(self, f"_wrap_job_{which}", None)
        if job:
            self.after_cancel(job)
        fill = self._fill_books
        setattr(self, f"_wrap_job_{which}", self.after(250, fill))

    # ================================================================== guidebooks
    def _build_books(self, frame):
        frame.grid_rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(frame, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.v_book_query = ctk.StringVar()
        t.entry(bar, self.v_book_query, width=190, placeholder="Search effect...").pack(side="left")
        self.v_book_rarity = ctk.StringVar(value="All rarities")
        t.menu(bar, ["All rarities"] + [label for _r, label in RARITY_GROUPS], self.v_book_rarity,
               command=lambda _v: self._fill_books(), width=140).pack(side="left", padx=6)
        self.v_book_mode = ctk.StringVar(value="All modes")
        t.menu(bar, ["All modes"] + list(BOOK_MODES), self.v_book_mode, command=lambda _v: self._fill_books(),
               width=110).pack(side="left")
        self.book_count = t.label(bar, "", color=t.DIM, size=12)
        self.book_count.pack(side="right")
        self.v_book_query.trace_add("write", lambda *_: self._fill_books())

        box, self.book_tree = _tree(frame, ("no", "effect", "mode"), heights=14, style="Book.Treeview")
        box.grid(row=1, column=0, sticky="nsew")
        tree = self.book_tree
        tree.heading("no", text="#", anchor="w")
        tree.heading("effect", text="Effect", anchor="w")
        tree.heading("mode", text="Mode", anchor="w")
        tree.column("no", width=40, stretch=False)
        tree.column("effect", width=460, stretch=True)
        tree.column("mode", width=130, stretch=False)
        tree.bind("<ButtonRelease-1>", self._book_clicked)
        tree.bind("<Configure>", lambda _e: self._rewrap_later("books"))
        self._hint(frame, "Click Mode to change it (Ctrl / Shift + click to change several at once). "
                          "Priority: picked first, in the order you set them (evoker books stay on top). "
                          "Keep: never changed away. Discard: skipped when offered, changed away first. "
                          "New effects are added by themselves while the bot runs.", 2)
        self._fill_books()

    def _book_mode(self, sid):
        books = self.data["books"]
        if sid in books.get("priority", []):
            return "Priority", f"Priority #{books['priority'].index(sid) + 1}"
        for mode in ("keep", "discard"):
            if sid in books.get(mode, []):
                return mode.title(), mode.title()
        return "Auto", "Auto"

    def _fill_books(self):
        tree = self.book_tree
        tree.delete(*tree.get_children())
        words = self.v_book_query.get().lower().split()
        rarity_pick = self.v_book_rarity.get()
        mode_pick = self.v_book_mode.get()
        width = self._chars(tree, "effect")
        shown = 0
        for rarity, label in RARITY_GROUPS:
            if rarity_pick not in ("All rarities", label):
                continue
            rows = []
            for sid, info in self.library.books.items():
                r = int(info.get("rarity", 1))
                if (r if r in (1, 2, 3) else CURSE_RARITY) != rarity:
                    continue
                mode, text = self._book_mode(sid)
                if words and not all(w in info["name"].lower() for w in words):
                    continue
                if mode_pick not in ("All modes", mode):
                    continue
                rows.append((info["name"], sid, mode, text))
            if not rows:
                continue
            tree.insert("", "end", iid=f"g{rarity}", values=("", f"{label}  —  {len(rows)} effects", ""),
                        tags=("group",))
            for name, sid, mode, text in sorted(rows, key=lambda r: r[0].lower()):
                shown += 1
                tree.insert("", "end", iid=str(sid), values=(shown, _wrap(name, width), f"{text}  ▾"),
                            tags=(mode, "odd") if shown % 2 == 0 else (mode,))
        self.book_count.configure(text=f"{shown} / {len(self.library.books)} effects")

    def _book_clicked(self, event):
        tree = self.book_tree
        row = tree.identify_row(event.y)
        if not row or row.startswith("g") or tree.identify_column(event.x) != "#3":
            return
        if row not in tree.selection():
            tree.selection_set(row)
        menu = self.menu
        menu.delete(0, "end")
        for mode in BOOK_MODES:
            menu.add_command(label=mode, command=lambda m=mode: self._set_books(m))
        menu.tk_popup(event.x_root, event.y_root)

    def _set_books(self, mode):
        ids = [int(i) for i in self.book_tree.selection() if not i.startswith("g")]
        if not ids:
            return
        books = self.data["books"]
        for sid in ids:
            for key in ("priority", "keep", "discard"):
                books[key] = [x for x in books.get(key, []) if x != sid]
            if mode != "Auto":
                books[mode.lower()].append(sid)
        top = self.book_tree.yview()[0]
        self._fill_books()
        self.book_tree.yview_moveto(top)
        for sid in ids:
            if self.book_tree.exists(str(sid)):
                self.book_tree.selection_add(str(sid))

    # ================================================================== unseal order
    def _build_unseal(self, frame):
        frame.grid_rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(frame, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.scan_button = t.chip_button(bar, "Scan party", self._listen_scan)
        self.scan_button.pack(side="left")
        t.chip_button(bar, "Reset order", self._reset_order).pack(side="left", padx=6)
        t.chip_button(bar, "Clear", self._clear_scan).pack(side="left")
        self.scan_label = t.label(bar, "", color=t.DIM, size=12)
        self.scan_label.pack(side="left", padx=6)
        self.unseal_scroll = t.scroll(frame)
        self.unseal_scroll.grid(row=1, column=0, sticky="nsew")
        self.unseal_body = tk.Frame(self.unseal_scroll, bg=t.PANEL)
        self.unseal_body.pack(fill="both", expand=True)
        self.unseal_scroll.bind("<Configure>", self._unseal_resized, add="+")
        self.slot_cards = {}
        self._hint(frame, "Click weapons / summons in the order to unseal them (the number = order). OPEN = already "
                          "unsealed at the start, skipped. Empty order = random. Scan party: press it, then open the Party "
                          "page of the Evoker's party in the game (the bot never opens links itself).", 2)
        if not (self.data.get("grid") or {}).get("weapons"):
            self._scan(quiet=True)
        self._render_unseal()

    def _card(self, parent, kind, game_id, size, caption, on_click=None):
        """Dark card: icon on top, caption under it, order badge top-right (like the party screen)."""
        card = tk.Frame(parent, bg=t.INNER, highlightthickness=2, highlightbackground=t.PANEL_BORDER,
                        cursor="hand2" if on_click else "")
        icon = tk.Label(card, bg=t.INNER, width=size[0], height=size[1])
        icon.pack(padx=6, pady=(6, 2))
        def no_icon(w=icon):
            w.configure(text="no icon", compound="center", fg=t.DIM, font=(t.FAMILY, 8))
        photo = self.images.get(kind, game_id, size, lambda p, w=icon: w.configure(image=p), on_fail=no_icon)
        if photo is not None:
            icon.configure(image=photo)
        else:  # keep the card size until the icon arrives
            icon.configure(image=self._blank(size))
            if self.images.is_missing(kind, game_id):
                no_icon()
        if len(caption) > CAPTION_MAX:
            caption = caption[:CAPTION_MAX - 1].rstrip() + "…"
        text = tk.Label(card, text=caption, bg=t.INNER, fg=t.TEXT, font=(t.FAMILY, 9),
                        wraplength=size[0] + 10, justify="center")
        text.pack(padx=4, pady=(0, 6))
        badge = tk.Label(card, text="", bg=t.GOLD, fg=t.ACCENT_TEXT, font=(t.FAMILY, 9, "bold"), padx=5)
        if on_click:
            for w in (card, icon, text, badge):
                w.bind("<Button-1>", lambda _e: on_click())
        card.badge = badge
        return card

    def _blank(self, size):
        key = ("blank",) + tuple(size)
        if key not in self.images.cache:
            self.images.cache[key] = tk.PhotoImage(width=size[0], height=size[1])
        return self.images.cache[key]

    def _section(self, row, text):
        tk.Label(self.unseal_body, text=text.upper(), bg=t.PANEL, fg=t.MUTED, font=(t.FAMILY, 9, "bold"),
                 anchor="w").grid(row=row, column=0, columnspan=5, sticky="w", padx=4, pady=(12, 4))

    def _render_unseal(self):
        body = self.unseal_body
        for child in body.winfo_children():
            child.destroy()
        self.slot_cards = {}
        grid = self.data.get("grid") or {}
        names = {"weapon_order": grid.get("weapons") or {}, "summon_order": grid.get("summons") or {}}
        ids = {"weapon_order": grid.get("weapon_ids") or {}, "summon_order": grid.get("summon_ids") or {}}
        party = grid.get("party")
        saved = grid.get("saved")
        self.scan_label.configure(text=(f"Party: {party}" + (f" · seen {saved}" if saved else "")) if party else
                                  "Waiting for the bot to see the Evoker's party")

        # party (allies from the scan)
        self._section(0, "Party")
        row = tk.Frame(body, bg=t.PANEL)
        row.grid(row=1, column=0, columnspan=5, sticky="w")
        allies = grid.get("allies") or []
        if not allies:
            tk.Label(row, text="—", bg=t.PANEL, fg=t.DIM).pack(side="left", padx=4)
        for cid, name in allies:
            self._card(row, "characters", cid, CARD_CHAR, self._ally_label(cid)).pack(
                side="left", padx=4)

        # weapons: main (not sealed) + 3 × 4 grid
        tk.Label(body, text="WEAPONS", bg=t.PANEL, fg=t.MUTED, font=(t.FAMILY, 9, "bold"),
                 anchor="w").grid(row=2, column=0, columnspan=5, sticky="w", padx=4, pady=(12, 4))
        wrap = tk.Frame(body, bg=t.PANEL)
        wrap.grid(row=3, column=0, columnspan=5, sticky="nw")
        locked = {"weapon_order": grid.get("weapon_locked") or {}, "summon_order": grid.get("summon_locked") or {}}
        main = self._card(wrap, "weapons", ids["weapon_order"].get("1"), CARD_MAIN,
                          f"Main · {names['weapon_order'].get('1', 'slot 1')}")
        self._mark_open(main)
        main.grid(row=0, column=0, rowspan=4, sticky="n", padx=4, pady=3)
        for r, slots in enumerate(WEAPON_ROWS):
            for c, slot in enumerate(slots):
                is_open = locked["weapon_order"].get(str(slot)) is False
                card = self._card(wrap, "weapons", ids["weapon_order"].get(str(slot)), CARD_WIDE,
                                  names["weapon_order"].get(str(slot)) or f"Slot {slot}",
                                  None if is_open else (lambda s=slot: self._toggle_slot("weapon_order", s)))
                card.grid(row=r, column=1 + c, padx=4, pady=3)
                if is_open:
                    self._mark_open(card)
                else:
                    self.slot_cards[("weapon_order", slot)] = card

        # summons next to the weapons: 1-5 + sub 6-7, two columns
        side = (self.unseal_body.winfo_width() or 0) >= UNSEAL_SIDE_BY_SIDE
        self._unseal_side = side
        tk.Label(body, text="SUMMONS (6-7 = SUB)", bg=t.PANEL, fg=t.MUTED, font=(t.FAMILY, 9, "bold"),
                 anchor="w").grid(row=2 if side else 4, column=5 if side else 0, columnspan=1 if side else 5,
                                  sticky="w", padx=(18, 4) if side else 4, pady=(12, 4))
        wrap = tk.Frame(body, bg=t.PANEL)
        wrap.grid(row=3 if side else 5, column=5 if side else 0, columnspan=1 if side else 5, sticky="nw",
                  padx=(14, 0) if side else 0)
        for i, slot in enumerate(SUMMON_SLOTS):
            is_open = locked["summon_order"].get(str(slot)) is False
            card = self._card(wrap, "summons", ids["summon_order"].get(str(slot)), CARD_WIDE,
                              names["summon_order"].get(str(slot)) or f"Slot {slot}",
                              None if is_open else (lambda s=slot: self._toggle_slot("summon_order", s)))
            card.grid(row=i // 2 if side else i // 4, column=i % 2 if side else i % 4, padx=4, pady=3)
            if is_open:
                self._mark_open(card)
            else:
                self.slot_cards[("summon_order", slot)] = card
        self._paint_order()

    def _unseal_resized(self, event):
        side = event.width >= UNSEAL_SIDE_BY_SIDE
        if side != getattr(self, "_unseal_side", None):
            self._render_unseal()

    def _mark_open(self, card):
        """Slot that is unsealed from the start (main weapon, top-left / top-middle, main summon)."""
        card.configure(highlightbackground=t.PANEL_BORDER, cursor="")
        card.badge.configure(text="OPEN", bg=t.PANEL_BORDER, fg=t.MUTED)
        card.badge.place(relx=1.0, x=-4, y=4, anchor="ne")

    def _paint_order(self):
        for (key, slot), card in self.slot_cards.items():
            order = self.data[key]
            if slot in order:
                card.configure(highlightbackground=t.ACCENT)
                card.badge.configure(text=str(order.index(slot) + 1))
                card.badge.place(relx=1.0, x=-4, y=4, anchor="ne")
            else:
                card.configure(highlightbackground=t.PANEL_BORDER)
                card.badge.place_forget()

    def _toggle_slot(self, key, slot):
        order = self.data[key]
        if slot in order:
            order.remove(slot)
        else:
            order.append(slot)
        self._paint_order()

    def _reset_order(self):
        self.data["weapon_order"], self.data["summon_order"] = [], []
        self._paint_order()

    def _listen_scan(self):
        """Listen to the game's own data (no request, no link opened by the bot) until the party screen
        is shown: the player opens Party (e.g. #party/index/31001/npc/0) or reloads it."""
        evoker = self._evoker()
        if not evoker:
            self._say("Pick the Evoker first (Party tab).")
            return
        if getattr(self, "_scan_watch", None) is not None:
            return
        from gbf_tani.solomonis.net import NetWatcher
        try:
            port = int(self.v_port.get())
        except ValueError:
            port = 9222
        watch = NetWatcher(port)
        self._scan_watch = watch
        self._scan_results = queue.Queue()

        def run():
            try:
                for _path, _req, response in watch.events():
                    deck = setups.find_deck(response)
                    if deck is None:
                        continue
                    scan = setups.scan_from_deck(deck, evoker["id"])
                    if scan is None:
                        self._scan_results.put(("other", deck.get("name") or "?"))
                        continue
                    setups.save_scan(scan)
                    self._scan_results.put(("ok", scan))
                    break
            except Exception as e:  # noqa: BLE001 — shown in the status line
                self._scan_results.put(("error", f"{type(e).__name__}: {e}"))
            finally:
                watch.stop.set()
                self._scan_results.put(("done", None))

        threading.Thread(target=run, daemon=True).start()
        self.after(SCAN_SECONDS * 1000, watch.stop.set)
        self.scan_button.configure(text="Listening…", state="disabled")
        self._say(f"Scan: open the Party page of {evoker['name']}'s party in the game now (or press the "
                         f"game's Reload there) — listening on port {port} for {SCAN_SECONDS} s.")

    def _scan_poll(self):
        results = getattr(self, "_scan_results", None)
        while results is not None:
            try:
                kind, value = results.get_nowait()
            except queue.Empty:
                return
            if kind == "ok":
                self._cleared = False
                self._scan(quiet=True)
                self._say(f"Party scanned: {value['party']} ({len(value['weapons'])} weapons, "
                                 f"{len(value['summons'])} summons).")
            elif kind == "other":
                self._say(f"That's another party ({value}) — open the party with the Evoker.")
            elif kind == "error":
                self._say(f"Scan failed: {value}")
            elif kind == "done":
                self._scan_watch = None
                self._scan_results = None
                if hasattr(self, "scan_button"):
                    self.scan_button.configure(text="Scan party", state="normal")
                return

    def _clear_scan(self):
        """Forget the scanned party / grid / summons (and the unseal order that belongs to that grid)."""
        evoker = self._evoker()
        if evoker:
            setups.clear_scan(evoker["id"])
        self.data["grid"] = {}
        self.data["weapon_order"], self.data["summon_order"] = [], []
        self._cleared = True        # don't refill from old recordings until a new scan
        self._render_unseal()
        self._say("Party cleared — press Scan party and open the Party page in the game.")

    def _scan(self, quiet=False):
        evoker = self._evoker()
        if not evoker:
            if not quiet:
                self._say("Pick the Evoker first (Party tab) — the grid is read from that Evoker's party.")
            return
        scan = setups.load_scan(evoker["id"])      # only what Scan party / the bot saved, never old recordings
        if scan is None:
            if not quiet:
                self._say(f"No party with {evoker['name']} seen yet — it fills in by itself once the bot "
                                 f"sees the party screen / expedition start.")
            return
        self.data["grid"] = {k: scan.get(k) for k in ("party", "weapons", "weapon_ids", "weapon_locked", "summons",
                                                       "summon_ids", "summon_locked", "allies", "saved")}
        for key, lock in (("weapon_order", scan["weapon_locked"]), ("summon_order", scan["summon_locked"])):
            self.data[key] = [x for x in self.data[key] if lock.get(str(x)) is not False]
        self._learn_scanned_allies()
        if "unseal" in self.views:
            self._render_unseal()
        if quiet:
            return
        self._say(f"Party scanned: {scan['party']} ({len(scan['weapons'])} weapons, {len(scan['summons'])} summons).")

    # ================================================================== setups
    def _load_common(self):
        self.v_port.set(str(self.data.get("port") or 9222))
        self.v_alarm.set(bool(self.data.get("alarm")))
        self.v_attack_reload.set(bool(self.data.get("attack_reload", True)))

    def _reload_views(self):
        """After switching setup: refresh only the sub-tabs that were already built."""
        self._load_common()
        if "party" in self.views:
            self._load_party()
        if "events" in self.views:
            self._fill_events()
        if "books" in self.views:
            self._fill_books()
        if "unseal" in self.views:
            self._render_unseal()

    def _collect(self):
        try:
            self.data["port"] = int(self.v_port.get())
        except ValueError:
            self.data["port"] = 9222
        self.data["alarm"] = bool(self.v_alarm.get())
        self.data["attack_reload"] = bool(self.v_attack_reload.get())
        return self.data

    def _save(self, quiet=False):
        path = setups.save_setup(self.name, self._collect())
        if not quiet:
            note = " — applies on next Start" if self.runner.running() else ""
            self._say(f"Setup saved: {os.path.basename(path)}{note}.")
        return True

    def _switch_setup(self, name):
        if name == self.name:
            return
        self._save(quiet=True)
        self.name = name
        self.data = setups.load_setup(name)
        self._learn_scanned_allies()
        self._reload_views()
        self._say(f"Setup loaded: {name}.")

    def _ask_new_setup(self):
        """Small modal: name + start from a copy of the current setup or from an empty one.
        Returns (name, copy) or (None, None) when cancelled."""
        root = self.winfo_toplevel()
        win = ctk.CTkToplevel(root, fg_color=t.PANEL)
        win.title("New setup")
        win.transient(root)
        win.resizable(False, False)
        win.geometry(f"+{root.winfo_rootx() + 80}+{root.winfo_rooty() + 80}")
        v_name, v_mode = ctk.StringVar(), ctk.StringVar(value="copy")
        result = {"name": None, "copy": None}
        t.label(win, "Name for the new setup:").pack(anchor="w", padx=18, pady=(16, 6))
        box = t.entry(win, v_name, width=300)
        box.pack(anchor="w", padx=18)
        for value, text in (("copy", f"Copy the current setup ({self.name})"),
                            ("empty", "Start empty (keeps only the port and the party scan)")):
            ctk.CTkRadioButton(win, text=text, variable=v_mode, value=value, font=t.font(13), text_color=t.TEXT,
                               fg_color=t.ACCENT, hover_color=t.ACCENT_HOVER,
                               border_color=t.PANEL_BORDER).pack(anchor="w", padx=18, pady=(10, 0))
        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(16, 16))

        def ok(_event=None):
            name = v_name.get().strip()
            if name:
                result["name"], result["copy"] = name, v_mode.get() == "copy"
                win.destroy()

        t.primary(row, "Create", ok, width=120).pack(side="left")
        t.secondary(row, "Cancel", win.destroy, width=100).pack(side="left", padx=(8, 0))
        win.bind("<Return>", ok)
        win.bind("<Escape>", lambda _e: win.destroy())
        win.after(150, lambda: (win.grab_set(), box.focus_set()))   # Windows: focus after it is shown
        root.wait_window(win)
        return result["name"], result["copy"]

    def _new_setup(self):
        name, copy = self._ask_new_setup()
        if not name:
            return
        self._save(quiet=True)
        if copy:
            data = self._collect()
        else:
            data = setups.default_setup()
            current = self._collect()
            data["port"], data["grid"] = current.get("port", data["port"]), current.get("grid", {})
        self.name = name
        setups.save_setup(name, data)
        self.data = setups.load_setup(name)
        self.setup_menu.configure(values=setups.list_setups())
        self.v_setup.set(name)
        if not copy:
            self._reload_views()
        self._say(f"Setup created: {name}" + (" (copy)." if copy else " (empty)."))

    def _delete_setup(self):
        if len(setups.list_setups()) <= 1:
            self._say("The last setup can't be deleted.")
            return
        setups.delete_setup(self.name)
        names = setups.list_setups()
        self.name = names[0]
        self.data = setups.load_setup(self.name)
        self.setup_menu.configure(values=names)
        self.v_setup.set(self.name)
        self._reload_views()

    # ================================================================== run
    def _start(self):
        if self.runner.running():
            return
        if self.app.runner.running():
            self._say("Stop the Raid/Fate bot first — one bot per browser.")
            return
        if not self.data.get("evoker"):
            self._say("Pick the Evoker first (Party tab).")
            self._show_view("party")
            return
        if not (self.data.get("grid") or {}).get("weapons"):
            self._scan(quiet=True)
        if not (self.data.get("grid") or {}).get("weapons"):
            self._say("Scan the party first: Unseal tab → Scan party, then open the Party page in the game.")
            self._show_view("unseal")
            return
        self._save(quiet=True)
        self._append_log("—" * 48)
        if not self.data.get("weapon_order"):
            self._append_log("ℹ️ No weapon unseal order set → the bot unseals in random order.")
        if not self.data.get("summon_order"):
            self._append_log("ℹ️ No summon unseal order set → random order.")
        self._append_log("ℹ️ Start from the expedition start popup (party · AAP · OK): the bot presses OK itself.")
        try:
            self.runner.start()
        except OSError as e:
            self._append_log(f"❌ Could not start the bot: {e}")
            return
        self.started_at = time.time()
        self.paused = False
        self._set_running(True)
        self._say(f"Solomonis bot started (setup {self.name}).")

    def _pause(self):
        if not self.runner.running():
            return
        self.paused = not self.paused
        self.runner.send(b"p\n" if self.paused else b"r\n")
        self._set_running(True)

    def _stop(self):
        if self.runner.running():
            self._append_log("⏹️ Stopping...")
            self.stop_button.configure(state="disabled")
            self.runner.stop()

    def stop_for_close(self):
        if self.runner.running():
            self.runner.stop()
            return True
        return False

    def _set_running(self, running):
        self.start_button.configure(state="disabled" if running else "normal",
                                    fg_color="#2c5c58" if running else t.ACCENT)
        self.pause_button.configure(state="normal" if running else "disabled",
                                    text="Resume" if running and self.paused else "Pause")
        self.stop_button.configure(state="normal" if running else "disabled")
        if not running:
            state = ("○ STOPPED", "Berhenti")
        elif self.paused:
            state = ("❚❚ PAUSED", "Istirahat")
        else:
            state = ("● RUNNING", "Jalan")
        t.set_pill(self.pill, *state)
        if getattr(self.app, "mode", "") == "solomonis" and not self.app.runner.running():
            t.set_pill(self.app.header_pill, *state)

    def summary(self):
        """One line for the main window's status card while the Solomonis tab is shown."""
        evoker = self._evoker() if hasattr(self, "evokers") else None
        parts = ["Solomonis", f"setup {self.name}", f"port {self.v_port.get() or 9222}",
                 f"Evoker {evoker['name']}" if evoker else "no Evoker picked"]
        if self.data.get("alarm"):
            parts.append("alarm on")
        return " · ".join(parts)

    # ================================================================== log
    def _append_log(self, text):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text + "\n")
        lines = int(self.log_box.index("end-1c").split(".")[0])
        if lines > MAX_LOG_LINES:
            self.log_box.delete("1.0", f"{lines - MAX_LOG_LINES}.0")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _clear_log(self):
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def _copy_log(self):
        self.clipboard_clear()
        self.clipboard_append(self.log_box.get("1.0", "end-1c"))
        self._say("Log copied.")

    def _poll(self):
        self.images.pump()
        self._scan_poll()
        alarm = False
        while True:
            try:
                kind, value = self.runner.lines.get_nowait()
            except queue.Empty:
                break
            if kind == "line":
                self._append_log(value)
                alarm |= any(mark in value for mark in ALARM_MARKS)
                if "📋 Party kebaca" in value:          # the bot just saved the party → show it
                    self._scan(quiet=True)
            else:
                self._append_log(f"⏹️ Bot stopped (exit code {value})")
                self.started_at = None
                self._set_running(False)
                alarm = alarm or value not in (0, None)
                if getattr(self.app, "_closing", False) and not self.app.runner.running():
                    self.app.destroy()
                    return
        if alarm and self.v_alarm.get():
            threading.Thread(target=beep, daemon=True).start()
        self.after(POLL_MS, self._poll)

    def _tick(self):
        if self.started_at is not None and self.runner.running():
            s = int(time.time() - self.started_at)
            text = f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"
            self.elapsed.configure(text=text)
            if getattr(self.app, "mode", "") == "solomonis" and not self.app.runner.running():
                self.app.time_label.configure(text=text)
        self.after(1000, self._tick)
