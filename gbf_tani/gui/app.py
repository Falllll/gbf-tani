# gbf_tani/gui/app.py
"""Jendela utama GUI GBF-TANI."""
import os
import queue
import threading
import time
from tkinter import filedialog

import customtkinter as ctk

from gbf_tani.gui import browsers, checks
from gbf_tani.gui import theme as t
from gbf_tani.gui.model import (
    ALLY_CHOICES,
    FATE_URL,
    HP_PRIORITIES,
    MANUAL_ACTIONS,
    MAX_ACCOUNTS,
    RunTracker,
    ally_label,
    default_step,
    lint_manual,
    load_config,
    load_manual,
    load_raids,
    raid_label,
    resize,
    save_config,
    save_manual,
    skyscope_queue,
    state_from_config,
    validate,
)
from gbf_tani.gui.runner import STOP_TIMEOUT, BotRunner
from gbf_tani.gui.solomonis_tab import SolomonisPanel
from gbf_tani.gui.widgets import SearchPicker

MAX_LOG_LINES = 3000
RUNNABLE_MODES = ("farm", "fate", "skyscope")
POLL_MS = 100
PORT_POLL_SECONDS = 2.5
OPEN_TIMEOUT = 20  # detik nunggu port browser kebuka setelah klik Buka

PORT_PILL = {  # hasil tab_status → (teks, status warna)
    "game": ("● Connected", "Jalan"),
    "open": ("● No GBF tab", "Captcha"),
    "closed": ("○ Not open", "Siap"),
}


def _duration(seconds):
    seconds = int(seconds)
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


COPY_ALL = "All accounts"  # pilihan "Copy to…" di antrian Skyscope

class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=t.BG)
        self.title("GBF-TANI")
        self.geometry("1140x800")
        self.minsize(1020, 700)

        self.runner = BotRunner()
        self.tracker = RunTracker()
        self.started_at = None
        self._closing = False

        self.raids = load_raids()
        self.raid_labels = [raid_label(rid, name) for rid, name in self.raids]
        self.form = state_from_config(load_config(), self.raids)
        self.manual_refresh, self.manual_steps, self.manual_extra = load_manual()
        self.settings = browsers.load_settings()
        self.installed = browsers.find_browsers()
        self.shortcuts = []          # diisi thread scan shortcut
        self.choice_keys = {}        # nomor akun → key Choice yang dipilih
        self.account_widgets = {}    # nomor akun → dict widget (pill, caption, ...)
        self.port_state = {}         # nomor akun → hasil tab_status terakhir
        self._watch = (self.form.background, self.form.account_count)  # dibaca thread cek port (bukan widget Tk)

        self.mode = {"fate": "fate", "skyscope": "skyscope"}.get(self.form.mode, "farm")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        self._build_header()
        self._build_status_card()
        self._build_mode_bar()
        self._build_main()
        self._build_solomonis()
        self._build_bottom_bar()
        self._show_mode(self.mode)

        self._show_view("akun")
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(POLL_MS, self._poll)
        self.after(1000, self._tick)
        threading.Thread(target=self._scan_shortcuts, daemon=True).start()
        threading.Thread(target=self._port_watch, daemon=True).start()

    # ================================================================== kerangka
    def _build_header(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=22, pady=(16, 10))
        bar.grid_columnconfigure(1, weight=1)
        title = ctk.CTkFrame(bar, fg_color="transparent")
        title.grid(row=0, column=0, sticky="w")
        t.label(title, "GBF-TANI", size=26, weight="bold").pack(anchor="w")
        t.caps(title, "Granblue Fantasy farming bot", color=t.TEAL).pack(anchor="w")
        self.header_pill = t.pill(bar, "○ STOPPED", "Berhenti")
        self.header_pill.grid(row=0, column=2, sticky="e", padx=(0, 14))
        self.time_label = ctk.CTkLabel(bar, text="00:00:00", text_color=t.TEXT, font=t.font(20, "bold", mono=True))
        self.time_label.grid(row=0, column=3, sticky="e")

    def _build_status_card(self):
        card = t.panel(self)
        card.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 10))
        card.grid_columnconfigure(0, weight=1)
        left = ctk.CTkFrame(card, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w", padx=16, pady=10)
        t.caps(left, "Status").pack(anchor="w")
        line = ctk.CTkFrame(left, fg_color="transparent")
        line.pack(anchor="w", pady=(2, 0))
        self.status_text = t.label(line, "Ready.", color=t.TEAL, size=14)
        self.status_text.pack(side="left")
        self.summary_text = t.label(line, "", color=t.MUTED, size=12)
        self.summary_text.pack(side="left", padx=(14, 0))
        t.secondary(card, "Check setup", self._check_from_header, width=140, height=32).grid(row=0, column=1, padx=16)

    def _build_mode_bar(self):
        """Pilih mode bot. Tombol ringkas berjejer ke kanan — mode baru tinggal ditambah di MODES."""
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 10))
        t.caps(bar, "Mode").pack(side="left", padx=(0, 10))
        self.modes = {}
        for key, title in (("farm", "Raid & Quest"), ("fate", "Fate Episodes"), ("solomonis", "Solomonis Evoking"),
                           ("skyscope", "Skyscope")):
            btn = t.segment(bar, title, lambda k=key: self._show_mode(k))
            btn.configure(height=32, width=10)
            btn.pack(side="left", padx=(0, 6))
            self.modes[key] = btn

    def _show_mode(self, key):
        changed = key != self.mode
        self.mode = key
        for name, btn in self.modes.items():
            t.style_segment(btn, name == key)
        runnable = key in RUNNABLE_MODES
        if hasattr(self, "summary_text") and not self.runner.running():
            self._refresh_summary()
        if hasattr(self, "bottom_bar"):
            if runnable:
                self.bottom_bar.grid()
            else:
                self.bottom_bar.grid_remove()
        if runnable:
            self.solomonis_panel.grid_remove()
            self.main_area.grid()
            if changed:
                self._collect_rows()
                self._render_accounts()  # kartu akun & petunjuk beda antara Raid, Fate dan Skyscope
        else:
            self.main_area.grid_remove()
            self.solomonis_panel.grid()
        if not self.runner.running():
            self.start_button.configure(state="normal" if runnable else "disabled",
                                        fg_color=t.ACCENT if runnable else "#2c5c58")
        if hasattr(self, "solomonis_panel") and not self.runner.running():
            # header pill / timer show the bot of the mode on screen
            sol = self.solomonis_panel.runner.running() and key == "solomonis"
            t.set_pill(self.header_pill, "● RUNNING" if sol else "○ STOPPED", "Jalan" if sol else "Berhenti")
            if not sol:
                self.time_label.configure(text="00:00:00")

    def _build_solomonis(self):
        panel = SolomonisPanel(self)
        panel.grid(row=3, column=0, sticky="nsew", padx=16)
        self.solomonis_panel = panel

    def _build_main(self):
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=3, column=0, sticky="nsew", padx=16)
        self.main_area = main
        main.grid_columnconfigure(0, weight=6, uniform="main")
        main.grid_columnconfigure(1, weight=5, uniform="main")
        main.grid_rowconfigure(0, weight=1)

        # --- kiri: pengaturan
        left = t.panel(main)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)
        tabs = ctk.CTkFrame(left, fg_color="transparent")
        tabs.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 8))
        self.segments = {}
        for col, (key, text) in enumerate((("akun", "Accounts"), ("battle", "Battle"), ("setup", "Setup"))):
            tabs.grid_columnconfigure(col, weight=1 if key != "akun" else 0)
            btn = t.segment(tabs, text, lambda k=key: self._show_view(k))
            btn.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 6, 0))
            if key == "akun":
                btn.configure(width=104)
            self.segments[key] = btn
        self.views = {}
        holder = ctk.CTkFrame(left, fg_color="transparent")
        holder.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 8))
        holder.grid_columnconfigure(0, weight=1)
        holder.grid_rowconfigure(0, weight=1)
        for key, build in (("akun", self._build_accounts_view), ("battle", self._build_battle_view),
                           ("setup", self._build_setup_view)):
            frame = ctk.CTkFrame(holder, fg_color="transparent")
            frame.grid(row=0, column=0, sticky="nsew")
            build(frame)
            self.views[key] = frame

        # --- kanan: aktivitas
        right = t.panel(main)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=1)
        head = ctk.CTkFrame(right, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))
        t.caps(head, "Activity").pack(anchor="w")
        t.label(head, "Bot log", size=20, weight="bold").pack(anchor="w")
        self.cards = ctk.CTkFrame(right, fg_color="transparent")
        self.cards.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))
        self.log_box = t.textbox(right)
        self.log_box.grid(row=2, column=0, sticky="nsew", padx=16)
        self.log_box.configure(state="disabled")
        foot = ctk.CTkFrame(right, fg_color="transparent")
        foot.grid(row=3, column=0, sticky="ew", padx=16, pady=(6, 12))
        t.chip_button(foot, "Clear", self._clear_log).pack(side="left")
        t.chip_button(foot, "Copy", self._copy_log).pack(side="left", padx=6)
        self.total_label = t.label(foot, "Total runs: 0", color=t.MUTED, size=12)
        self.total_label.pack(side="right")
        self._render_cards()

    def _build_bottom_bar(self):
        bar = t.panel(self)
        bar.grid(row=4, column=0, sticky="ew", padx=16, pady=12)
        self.bottom_bar = bar   # Raid/Fate/Skyscope only — the Solomonis tab has its own buttons
        bar.grid_columnconfigure(0, weight=1)
        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w", padx=16, pady=10)
        t.caps(left, "Config", color=t.GOLD).pack(anchor="w")
        self.save_label = t.label(left, "Saved automatically on Start.", color=t.MUTED, size=12)
        self.save_label.pack(anchor="w")
        buttons = ctk.CTkFrame(bar, fg_color="transparent")
        buttons.grid(row=0, column=1, sticky="e", padx=14, pady=10)
        t.secondary(buttons, "Save", self._save, width=140).pack(side="left")
        self.stop_button = t.secondary(buttons, "Stop", self._stop, width=110, text_color=t.RED)
        self.stop_button.pack(side="left", padx=8)
        self.stop_button.configure(state="disabled")
        self.start_button = t.primary(buttons, "Start", self._start, width=150)
        self.start_button.pack(side="left")

    def _show_view(self, key):
        for name, frame in self.views.items():
            if name == key:
                frame.tkraise()
            t.style_segment(self.segments[name], name == key)

    # ================================================================== view Akun
    def _build_accounts_view(self, view):
        view.grid_columnconfigure(0, weight=1)
        view.grid_rowconfigure(2, weight=1)
        s = self.form
        self.v_background = ctk.BooleanVar(value=s.background)
        self.v_count = ctk.StringVar(value=str(s.account_count))

        top = ctk.CTkFrame(view, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 2))
        t.switch(top, "Background mode", self.v_background, self._on_accounts_change).pack(side="left")
        t.menu(top, [str(i) for i in range(1, MAX_ACCOUNTS + 1)], self.v_count,
               lambda _: self._on_accounts_change(), width=64).pack(side="right")
        t.label(top, "Accounts", color=t.MUTED, size=12).pack(side="right", padx=8)

        self.accounts_hint = ctk.CTkFrame(view, fg_color="transparent")
        self.accounts_hint.grid(row=1, column=0, sticky="ew", padx=8, pady=(4, 6))
        self.accounts_list = t.scroll(view)
        self.accounts_list.grid(row=2, column=0, sticky="nsew")
        self.accounts_list.grid_columnconfigure(0, weight=1)
        self._render_accounts()

    def _render_accounts(self):
        for child in self.accounts_hint.winfo_children() + self.accounts_list.winfo_children():
            child.destroy()
        self.row_vars = {}
        self.account_widgets = {}
        background = self.v_background.get()
        fate = self.mode == "fate"
        self.queue_vars = {}

        if background:
            picker = ctk.CTkFrame(self.accounts_hint, fg_color="transparent")
            picker.pack(fill="x")
            t.caps(picker, "Run").pack(side="left", padx=(0, 10))
            for index in range(1, self.form.account_count + 1):
                # cukup nomornya: 8 akun tetap muat satu baris
                btn = t.segment(picker, str(index), lambda n=index: self._toggle_account(n),
                                active=self.form.enabled[index - 1])
                btn.configure(width=38, height=30, font=t.font(13, "bold"))
                btn.pack(side="left", padx=(0, 5))

            row = ctk.CTkFrame(self.accounts_hint, fg_color="transparent")
            row.pack(fill="x", pady=(8, 0))
            t.secondary(row, "Open all", self._open_all_browsers, width=110, height=32).pack(side="left")
            if fate:
                hint = ("Fate Episodes: the bot opens the Fate page itself.\n"
                        "Only Reward · Stats Boost · Skill · Lvl Cap +1 episodes.")
            elif self.mode == "skyscope":
                hint = ("Skyscope: raids run top to bottom, then the account stops.\n"
                        "The bot opens Backup Requests and sets the Finder slot itself.")
            else:
                hint = "Finder / Solo is automatic from Page:\nBackup Requests → Finder · quest summon page → Solo"
            t.label(row, hint, color=t.MUTED, size=11).pack(side="left", padx=10)
        elif self.mode == "skyscope":
            t.label(self.accounts_hint, "Uses your mouse & screen. Account 1 = leftmost game window.\n"
                                        "Skyscope: raids run top to bottom, then the account stops.\n"
                                        "   Bookmark R → Backup Requests. The bot sets the Finder slot itself.",
                    color=t.MUTED, size=11).pack(side="left")
        elif fate:
            t.label(self.accounts_hint, "Uses your mouse & screen. Account 1 = leftmost game window.\n"
                                        "Fate Episodes: bookmark R must open\n"
                                        f"   {FATE_URL}\n"
                                        "Only Reward · Stats Boost · Skill · Lvl Cap +1 episodes.",
                    color=t.GOLD, size=11).pack(side="left")
        else:
            # mode biasa: finder / solo otomatis dari halaman yang dibuka bookmark R
            t.label(self.accounts_hint, "Uses your mouse & screen. Account 1 = leftmost game window.\n"
                                        "Finder / Solo is automatic — set where bookmark R goes:\n"
                                        "   Backup Requests → Finder   ·   quest summon page → Solo",
                    color=t.MUTED, size=11).pack(side="left")

        shown = [i + 1 for i in range(self.form.account_count) if self.form.enabled[i] or not background]
        for row, index in enumerate(shown):
            self._account_card(index, background, row, fate)

    def _toggle_account(self, index):
        """Pilih / batal pilih akun yang di-bot (mode background). Minimal satu akun tetap dipilih."""
        self._collect_rows()
        enabled = self.form.enabled
        if enabled[index - 1] and sum(enabled) == 1:
            self._status("At least one account must run.", ok=False)
            return
        enabled[index - 1] = not enabled[index - 1]
        self._render_accounts()

    def _account_card(self, index, background, row, fate=False):
        i = index - 1
        card = t.inner(self.accounts_list)
        card.grid(row=row, column=0, sticky="ew", padx=(2, 8), pady=5)
        card.grid_columnconfigure(1, weight=1)
        widgets = {}

        raid = ctk.StringVar(value=self._raid_choice(self.form.raids[i]))
        url = ctk.StringVar(value=str(self.form.urls[i]))
        self.row_vars[index] = (raid, url)

        head = ctk.CTkFrame(card, fg_color="transparent")
        head.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(10, 6))
        widgets["card"] = card
        widgets["name"] = t.label(head, f"Account {index}", size=14, weight="bold")
        widgets["name"].pack(side="left")
        if background:
            port = browsers.port_for_account(index)
            text, status = PORT_PILL[self.port_state.get(index, "closed")]
            widgets["pill"] = t.pill(head, f"{text} · :{port}", status)
            widgets["pill"].pack(side="left", padx=8)
            widgets["open"] = t.secondary(head, "Open", lambda n=index: self._open_browser(n), width=64, height=28)
            widgets["open"].pack(side="right")
        else:
            t.pill(head, "Window %d from left" % index, "Siap").pack(side="left", padx=8)

        if self.mode == "skyscope":
            self._queue_editor(card, index, background)
        elif not fate:  # fate tidak pakai raid
            values = list(self.raid_labels) or [raid.get()]
            if raid.get() not in values:
                values.insert(0, raid.get())
            t.caps(card, "Raid (finder only)", color=t.DIM).grid(row=1, column=0, sticky="w", padx=12)
            SearchPicker(card, values, raid, title=f"Raid — account {index}", width=120).grid(
                row=1, column=1, sticky="ew", padx=(8, 12), pady=3 if background else (3, 12))
        elif not background:
            head.grid_configure(pady=(10, 10))

        if background:
            choices = self._choices_for(index)
            current = self._current_choice(index)
            labels = [c.label for c in choices] + [browsers.CUSTOM]
            browser_var = ctk.StringVar(value=current.label if current else browsers.CUSTOM)
            t.caps(card, "Browser", color=t.DIM).grid(row=2, column=0, sticky="w", padx=12)
            t.menu(card, labels, browser_var, lambda value, n=index: self._on_browser_choice(n, value),
                   width=120).grid(row=2, column=1, sticky="ew", padx=(8, 12), pady=3)
            widgets["caption"] = t.label(card, "", color=t.MUTED, size=11, wraplength=330)
            widgets["caption"].grid(row=3, column=1, sticky="ew", padx=(10, 12))
            self.account_widgets[index] = widgets
            self._update_caption(index)
            if fate or self.mode == "skyscope":  # halaman tetap (Fate / Backup Requests), dibuka bot sendiri
                widgets["caption"].grid_configure(pady=(0, 10))
            else:
                t.caps(card, "Page", color=t.DIM).grid(row=4, column=0, sticky="w", padx=12)
                t.entry(card, url, width=120, placeholder="bookmark_url").grid(row=4, column=1, sticky="ew",
                                                                                padx=(8, 12), pady=(3, 10))
        self.account_widgets[index] = widgets

    def _queue_editor(self, card, index, background):
        """Antrian Skyscope akun ini: [raid ▾] [runs] [✕] per baris + tombol Add raid."""
        box = ctk.CTkFrame(card, fg_color="transparent")
        box.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 4 if background else 12))
        box.grid_columnconfigure(1, weight=1)
        rows = []
        for position, (rid, runs) in enumerate(skyscope_queue(self.form, index)):
            raid_var = ctk.StringVar(value=self._raid_choice(rid))
            runs_var = ctk.StringVar(value=str(runs))
            rows.append((raid_var, runs_var))
            t.caps(box, f"{position + 1}.", color=t.DIM).grid(row=position, column=0, sticky="w", padx=(0, 6))
            values = list(self.raid_labels) or [raid_var.get()]
            if raid_var.get() not in values:
                values.insert(0, raid_var.get())
            SearchPicker(box, values, raid_var, title=f"Skyscope — account {index}", width=120).grid(
                row=position, column=1, sticky="ew", pady=3)
            t.entry(box, runs_var, width=56, placeholder="runs").grid(row=position, column=2, padx=(6, 2), pady=3)
            t.label(box, "×", color=t.MUTED, size=12).grid(row=position, column=3, padx=(0, 4))
            t.secondary(box, "✕", lambda n=index, p=position: self._queue_remove(n, p), width=30, height=28,
                        text_color=t.RED).grid(row=position, column=4, pady=3)
        self.queue_vars[index] = rows
        actions = ctk.CTkFrame(box, fg_color="transparent")
        actions.grid(row=len(rows), column=1, columnspan=4, sticky="ew", pady=(4, 0))
        t.secondary(actions, "+ Add raid", lambda n=index: self._queue_add(n), width=110, height=28).pack(
            side="left")
        targets = [f"Account {n}" for n in range(1, self.form.account_count + 1) if n != index]
        if targets:
            if len(targets) > 1:
                targets.append(COPY_ALL)
            copy_var = ctk.StringVar(value="Copy to…")
            t.menu(actions, targets, copy_var, lambda value, n=index: self._queue_copy(n, value),
                   width=130).pack(side="left", padx=(8, 0))

    def _queue_copy(self, index, value):
        """Salin antrian akun ini ke akun lain (atau semua akun)."""
        self._collect_rows()
        source = [list(entry) for entry in skyscope_queue(self.form, index)]
        if value == COPY_ALL:
            targets = [n for n in range(1, self.form.account_count + 1) if n != index]
        else:
            targets = [int(value.split()[-1])]
        for target in targets:
            self.form.skyscope[target] = [list(entry) for entry in source]
        self._render_accounts()
        names = ", ".join(str(n) for n in targets)
        self._status(f"Skyscope queue of account {index} copied to account {names}.")

    def _queue_add(self, index):
        self._collect_rows()
        queue = skyscope_queue(self.form, index)
        queue.append([queue[-1][0] if queue else self.form.raids[index - 1], 10])
        self._render_accounts()

    def _queue_remove(self, index, position):
        self._collect_rows()
        queue = skyscope_queue(self.form, index)
        if len(queue) <= 1:
            self._status("Skyscope needs at least one raid per account.", ok=False)
            return
        del queue[position]
        self._render_accounts()

    def _raid_choice(self, raid_id):
        for (rid, _name), text in zip(self.raids, self.raid_labels):
            if rid == raid_id:
                return text
        return f"{raid_id} — (not in data.json)"

    # ------------------------------------------------------------------ pilihan browser
    def _choices_for(self, index):
        """Shortcut yang port-nya cocok dengan akun ini + browser ter-install (profil bot) + pilihan sendiri."""
        current = self._current_choice(index)
        port = browsers.port_for_account(index)
        choices = [c for c in self.shortcuts if c.port == port] + list(self.installed)
        if current and current not in choices:
            choices.append(current)
        # label unik: shortcut bernama sama → tambahkan port
        seen = {}
        for c in choices:
            seen[c.label] = seen.get(c.label, 0) + 1
        return [c if seen[c.label] == 1 or c.kind != "shortcut"
                else browsers.Choice(c.kind, c.path, f"{c.label} · {c.port}", c.port, c.profile) for c in choices]

    def _current_choice(self, index):
        key = self.choice_keys.get(index) or self.settings.get("accounts", {}).get(str(index))  # pilihan user
        return browsers.default_choice(index, self.shortcuts, self.installed, key)

    def _on_browser_choice(self, index, value):
        if value == browsers.CUSTOM:
            path = filedialog.askopenfilename(title=f"Browser for account {index}",
                                              filetypes=[("Browser", "*.exe"), ("All files", "*.*")])
            if not path:
                self._collect_rows()
                self._render_accounts()
                return
            choice = browsers.Choice("exe", os.path.normpath(path), os.path.basename(path))
        else:
            choice = next((c for c in self._choices_for(index) if c.label == value), None)
            if choice is None:
                return
        self.choice_keys[index] = choice.key()
        self.settings.setdefault("accounts", {})[str(index)] = choice.key()
        try:
            browsers.save_settings(self.settings)
        except OSError:
            pass
        if value == browsers.CUSTOM:  # pilihan baru masuk daftar → baris perlu dibangun ulang
            self._collect_rows()
            self._render_accounts()
        else:
            self._update_caption(index)

    def _update_caption(self, index):
        widgets = self.account_widgets.get(index, {})
        caption = widgets.get("caption")
        if caption is None:
            return
        choice = self._current_choice(index)
        if choice is None:
            caption.configure(text="No browser found — pick an .exe",
                              text_color=t.RED)
        elif choice.kind == "shortcut" and choice.port != browsers.port_for_account(index):
            caption.configure(text=f"Shortcut uses port {choice.port}, needs {browsers.port_for_account(index)}",
                              text_color=t.RED)
        else:
            caption.configure(text=choice.caption(index), text_color=t.MUTED)

    def _scan_shortcuts(self):
        found = browsers.find_shortcuts()
        self.after(0, lambda: self._on_shortcuts(found))

    def _on_shortcuts(self, found):
        self.shortcuts = found
        if found:
            self._append_log(f"🔗 Found {len(found)} browser shortcuts: "
                             + ", ".join(f"{c.label} → account {browsers.account_for_port(c.port)}" for c in found))
        if self.v_background.get():
            self._collect_rows()
            self._show_all_shortcut_accounts()
            self._render_accounts()

    def _show_all_shortcut_accounts(self):
        """Mode background: tampilkan kartu sampai akun shortcut tertinggi. Akun tambahan awalnya tidak dijalankan."""
        highest = max((browsers.account_for_port(c.port) for c in self.shortcuts
                       if 1 <= browsers.account_for_port(c.port) <= MAX_ACCOUNTS), default=0)
        count = self.form.account_count
        if highest > count:
            resize(self.form, highest)
            for i in range(count, highest):
                self.form.enabled[i] = False
            self.v_count.set(str(highest))
            self._watch = (self.form.background, self.form.account_count)

    # ------------------------------------------------------------------ status port (live)
    def _port_watch(self):
        while not self._closing:
            background, count = self._watch
            if background:
                states = {i: browsers.tab_status(browsers.port_for_account(i)) for i in range(1, count + 1)}
                self.after(0, lambda s=states: self._apply_port_states(s))
            time.sleep(PORT_POLL_SECONDS)

    def _apply_port_states(self, states):
        self.port_state.update(states)
        for index, state in states.items():
            widgets = self.account_widgets.get(index, {})
            if "pill" in widgets:
                text, status = PORT_PILL[state]
                t.set_pill(widgets["pill"], f"{text} · :{browsers.port_for_account(index)}", status)
                widgets["open"].configure(text="Open" if state == "closed" else ("Add tab" if state == "open" else "✓"),
                                          state="disabled" if state == "game" else "normal")

    # ------------------------------------------------------------------ buka browser
    def _open_browser(self, index):
        self._collect_rows()
        choice = self._current_choice(index)
        if self.mode == "fate":
            url = FATE_URL
        elif self.mode == "skyscope":
            url = browsers.ASSIST_URL
        else:
            url = self.form.urls[index - 1] or browsers.ASSIST_URL
        port = browsers.port_for_account(index)
        if choice is None:
            self._status(f"Account {index}: pick a browser first.", ok=False)
            return
        if choice.kind == "shortcut" and choice.port != port:
            self._status(f"Account {index}: shortcut uses port {choice.port}, needs {port}.",
                         ok=False)
            return
        self._status(f"Account {index}: opening {choice.label}...")
        threading.Thread(target=self._open_worker, args=(index, choice, url, port), daemon=True).start()

    def _open_worker(self, index, choice, url, port):
        state = browsers.tab_status(port)
        if state == "game":
            self.after(0, lambda: self._status(f"Account {index}: already open (port {port})."))
            return
        if state == "closed":
            try:
                browsers.launch(choice, index, url)
            except OSError as e:
                error = f"Account {index}: could not open browser — {e}"
                self.after(0, lambda: self._status(error, ok=False))
                return
            deadline = time.time() + OPEN_TIMEOUT
            while time.time() < deadline and (state := browsers.tab_status(port)) == "closed":
                time.sleep(0.5)
        if state == "closed":
            message, ok = (f"Account {index}: port {port} didn't open. Close that browser completely and try again."), False
        else:
            if state == "open":
                time.sleep(1.5)  # beri waktu halaman awal shortcut kebuka dulu
                state = browsers.tab_status(port)
            if state == "open":
                # bot ga buka tab/link sendiri — pemain yang buka game di browser itu
                message, ok = (f"Account {index}: browser is open on port {port}, but no GBF tab. "
                               f"Open the game in it yourself."), False
            else:
                message, ok = f"Account {index}: ready on port {port}.", True
        self.after(0, lambda: self._status(message, ok=ok))

    def _open_all_browsers(self):
        self._collect_rows()
        for index, on in enumerate(self.form.enabled, start=1):
            if on:
                self._open_browser(index)

    # ------------------------------------------------------------------ form ⇄ state
    def _collect_rows(self):
        if not self.v_background.get():
            self.form.enabled = [True] * self.form.account_count
        for index, (raid, url) in self.row_vars.items():
            i = index - 1
            if i >= self.form.account_count:
                continue
            try:
                self.form.raids[i] = int(raid.get().split("—")[0].strip())
            except ValueError:
                pass
            self.form.urls[i] = url.get().strip()
        for index, rows in getattr(self, "queue_vars", {}).items():
            queue = []
            for raid_var, runs_var in rows:
                try:
                    rid = int(raid_var.get().split("—")[0].strip())
                except ValueError:
                    continue
                try:
                    runs = int(runs_var.get().strip())
                except ValueError:
                    runs = 0  # validate() yang kasih tahu
                queue.append([rid, runs])
            self.form.skyscope[index] = queue

    def _on_accounts_change(self):
        self._collect_rows()
        old_count = self.form.account_count
        resize(self.form, int(self.v_count.get()))
        self.form.background = self.v_background.get()
        if self.form.background:
            for i in range(old_count, self.form.account_count):
                self.form.enabled[i] = True  # akun yang kamu tambah sendiri langsung dijalankan
            # jangan _show_all_shortcut_accounts() di sini: itu bikin jumlah akun balik naik
            # ke nomor shortcut tertinggi, jadi user tidak bisa menurunkan 4 → 3
        self._watch = (self.form.background, self.form.account_count)
        self._render_accounts()
        self._refresh_guide()

    # ================================================================== view Battle & Sesi
    def _build_battle_view(self, view):
        s = self.form
        self.v_full_auto = ctk.BooleanVar(value=s.full_auto)
        self.v_fast_refresh = ctk.BooleanVar(value=s.fast_refresh)
        self.v_revive_finder = ctk.BooleanVar(value=s.revive_finder)
        self.v_auto_threshold = ctk.StringVar(value=f"{s.auto_threshold:g}")
        self.v_timer = ctk.BooleanVar(value=s.timer)
        self.v_hours = ctk.StringVar(value=f"{s.timer_hours:g}")
        self.v_humanizer = ctk.BooleanVar(value=s.humanizer)
        view.grid_columnconfigure(0, weight=1)
        view.grid_rowconfigure(0, weight=1)
        view = t.scroll(view)
        view.grid(row=0, column=0, sticky="nsew")
        view.grid_columnconfigure(0, weight=1)

        battle = t.inner(view)
        battle.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 6))
        t.caps(battle, "Battle").pack(anchor="w", padx=14, pady=(12, 6))
        t.switch(battle, "Full auto", self.v_full_auto, self._toggle_manual).pack(anchor="w", padx=14)
        t.label(battle, "Off = run the manual steps.", color=t.MUTED, size=11).pack(anchor="w", padx=60)
        t.switch(battle, "Fast refresh", self.v_fast_refresh).pack(anchor="w", padx=14, pady=(10, 0))
        t.label(battle, "Press back right after auto (skips long animations).",
                color=t.MUTED, size=11, wraplength=380).pack(anchor="w", padx=60)
        t.switch(battle, "Revive in finder", self.v_revive_finder).pack(anchor="w", padx=14, pady=(10, 0))
        t.label(battle, "Off = leave the raid on party wipe. Solo always revives.",
                color=t.MUTED, size=11, wraplength=380).pack(anchor="w", padx=60)
        t.label(battle, "Raid HP priority", size=13).pack(anchor="w", padx=14, pady=(12, 4))
        row = ctk.CTkFrame(battle, fg_color="transparent")
        row.pack(anchor="w", padx=14)
        self.hp_buttons = {}
        for key, text in HP_PRIORITIES:
            btn = t.segment(row, text, lambda k=key: self._set_hp_priority(k), active=key == s.hp_priority)
            btn.configure(width=92, height=30)
            btn.pack(side="left", padx=(0, 6))
            self.hp_buttons[key] = btn
        t.label(battle, "Which raid to join first in Finder. Raid & Quest and Skyscope.",
                color=t.MUTED, size=11, wraplength=380).pack(anchor="w", padx=14, pady=(2, 0))
        match = ctk.CTkFrame(battle, fg_color="transparent")
        match.pack(anchor="w", padx=14, pady=(12, 0))
        t.label(match, "Auto button match", size=13).pack(side="left")
        t.entry(match, self.v_auto_threshold, width=64, placeholder="0.5").pack(side="left", padx=(10, 0))
        t.label(battle, "Default 0.5. Log keeps saying \"Tombol auto tidak ditemukan\" while Auto is on screen → try 0.4.",
                color=t.MUTED, size=11, wraplength=380).pack(anchor="w", padx=14, pady=(2, 12))

        self.manual_card = t.inner(view)
        self._build_manual_editor(self.manual_card)
        self._toggle_manual()

        session = t.inner(view)
        session.grid(row=2, column=0, sticky="ew", padx=8, pady=6)
        t.caps(session, "Session").pack(anchor="w", padx=14, pady=(12, 6))
        row = ctk.CTkFrame(session, fg_color="transparent")
        row.pack(anchor="w", padx=14)
        t.switch(row, "Stop after", self.v_timer).pack(side="left")
        t.entry(row, self.v_hours, width=60).pack(side="left", padx=8)
        t.label(row, "hours", color=t.MUTED, size=12).pack(side="left")
        t.label(session, "Rest time isn't counted.",
                color=t.MUTED, size=11).pack(anchor="w", padx=60)
        t.switch(session, "Humanizer", self.v_humanizer).pack(anchor="w", padx=14, pady=(10, 0))
        t.label(session, "Run 30–60 min, rest 30–60 min. Raid & Quest only.",
                color=t.MUTED, size=11).pack(anchor="w", padx=60, pady=(0, 12))

        revive = t.inner(view)
        revive.grid(row=3, column=0, sticky="ew", padx=8, pady=6)
        t.caps(revive, "Automatic").pack(anchor="w", padx=14, pady=(12, 4))
        t.label(revive, "• Finder or solo is picked from the open page.\n"
                        "• Party wipe (full auto) → revive with Salute / Rejoin.\n"
                        "• 'Waiting for last turn' popup → OK, then reload.",
                color=t.MUTED, size=12, wraplength=420).pack(anchor="w", padx=14, pady=(0, 12))

    def _set_hp_priority(self, key):
        self.form.hp_priority = key
        for name, btn in self.hp_buttons.items():
            t.style_segment(btn, name == key)

    # ------------------------------------------------------------------ editor manual.json
    def _build_manual_editor(self, card):
        card.grid_columnconfigure(0, weight=1)
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 2))
        t.caps(head, "Manual steps", color=t.GOLD).pack(side="left")
        t.chip_button(head, "Reload", self._reload_manual).pack(side="right")
        t.chip_button(head, "Use example", self._example_manual).pack(side="right", padx=6)
        t.label(card, "Run top to bottom every battle.", color=t.MUTED, size=11,
                wraplength=430).grid(row=1, column=0, sticky="w", padx=14)
        self.v_manual_refresh = ctk.BooleanVar(value=self.manual_refresh)
        t.switch(card, "Reload after each step", self.v_manual_refresh).grid(
            row=2, column=0, sticky="w", padx=14, pady=(8, 6))
        self.manual_rows = ctk.CTkFrame(card, fg_color="transparent")
        self.manual_rows.grid(row=3, column=0, sticky="ew", padx=10)
        foot = ctk.CTkFrame(card, fg_color="transparent")
        foot.grid(row=4, column=0, sticky="ew", padx=14, pady=(6, 4))
        t.secondary(foot, "+ Add step", self._add_step, width=150, height=30).pack(side="left")
        self.manual_lint = t.label(card, "", color=t.GOLD, size=11, wraplength=430)
        self.manual_lint.grid(row=5, column=0, sticky="w", padx=14, pady=(2, 12))
        self._render_manual()

    def _toggle_manual(self):
        if self.v_full_auto.get():
            self.manual_card.grid_remove()
        else:
            self.manual_card.grid(row=1, column=0, sticky="ew", padx=8, pady=6)

    def _render_manual(self):
        """Bangun ulang semua baris (cuma saat muat ulang / pakai contoh)."""
        for child in self.manual_rows.winfo_children():
            child.destroy()
        self.step_rows = []
        for step in self.manual_steps:
            self._add_step_row(step)
        self._refresh_manual_lint()

    def _add_step_row(self, step):
        """Satu baris langkah. Callback pegang objek baris, bukan nomor — aman walau urutan berubah."""
        labels = {action: text for action, (text, _) in MANUAL_ACTIONS.items()}
        by_label = {text: action for action, text in labels.items()}
        row = {"frame": ctk.CTkFrame(self.manual_rows, fg_color="transparent")}
        row["frame"].pack(fill="x", pady=2)
        line = ctk.CTkFrame(row["frame"], fg_color="transparent")
        line.pack(fill="x")
        # baris ke-2 (cuma Pakai skill): target karakter di popup "Select a Character"
        row["line2"] = ctk.CTkFrame(row["frame"], fg_color="transparent", width=1, height=28)
        row["number"] = t.label(line, "", color=t.DIM, size=12, width=24)
        row["number"].pack(side="left")
        row["action"] = ctk.StringVar(value=labels[step["action"]])
        t.menu(line, list(labels.values()), row["action"],
               lambda value, r=row: self._set_step_action(r, by_label[value]), width=150).pack(side="left")
        # width/height kecil: kalau aksinya tanpa isian (Auto, Attack) wadah ini kosong — ukuran bawaan
        # CTkFrame 200×200 bikin barisnya tinggi banget
        row["params"] = ctk.CTkFrame(line, fg_color="transparent", width=1, height=28)
        row["params"].pack(side="left")
        for text, command in (("✕", lambda r=row: self._remove_step(r)), ("↓", lambda r=row: self._move_step(r, 1)),
                              ("↑", lambda r=row: self._move_step(r, -1))):
            ctk.CTkButton(line, text=text, width=28, height=28, corner_radius=6, fg_color=t.INNER,
                          hover_color=t.HOVER, border_width=1, border_color=t.PANEL_BORDER,
                          text_color=t.RED if text == "✕" else t.TEXT, font=t.font(12),
                          command=command).pack(side="right", padx=(4, 0))
        self.step_rows.append(row)
        self._fill_step_row(row, step)
        self._renumber_steps()
        return row

    def _fill_step_row(self, row, step):
        """Tampilkan isi step di baris yang sudah ada (ganti menu isian hanya kalau aksinya berubah)."""
        row["action"].set(MANUAL_ACTIONS[step["action"]][0])
        if row.get("params_action") != step["action"]:
            for child in row["params"].winfo_children():
                child.destroy()
            row["param_vars"] = {}
            for name, options in MANUAL_ACTIONS[step["action"]][1]:
                prefix = {"skill_index": "Skill ", "summon_index": "Summon "}.get(name, "")
                shown = [f"{prefix}{o}" for o in options]
                var = ctk.StringVar()
                t.menu(row["params"], shown, var, lambda value, r=row, key=name, opts=options, sh=shown:
                       self._set_step_param(r, key, opts[sh.index(value)]),
                       width=92 if prefix else 70).pack(side="left", padx=(6, 0))
                row["param_vars"][name] = (var, prefix)
            for child in row["line2"].winfo_children():
                child.destroy()
            if step["action"] == "use_skill":
                # skill yang minta pilih karakter (popup "Select a Character"): Target 1–6 / dua target
                row["ally_var"] = ctk.StringVar()
                t.label(row["line2"], "↳ target", color=t.DIM, size=11, width=60).pack(
                    side="left", padx=(30, 6))
                t.menu(row["line2"], [label for label, _ in ALLY_CHOICES], row["ally_var"],
                       lambda value, r=row: self._set_step_ally(r, value), width=130).pack(side="left")
                t.label(row["line2"], "party order: 1 2 3 / 4 5 6", color=t.DIM, size=10).pack(
                    side="left", padx=8)
                row["line2"].pack(fill="x", pady=(3, 2))
            else:
                row.pop("ally_var", None)
                row["line2"].pack_forget()
            row["params_action"] = step["action"]
        for name, (var, prefix) in row["param_vars"].items():
            var.set(f"{prefix}{step[name]}")
        if "ally_var" in row:
            row["ally_var"].set(ally_label(step.get("ally")))

    def _renumber_steps(self):
        for number, row in enumerate(self.step_rows, start=1):
            row["number"].configure(text=f"{number}.")

    def _refresh_manual_lint(self):
        problems = lint_manual(self.manual_steps)
        self.manual_lint.configure(text="\n".join(f"⚠ Step {n}: {msg}" if n else f"⚠ {msg}"
                                                  for n, msg in problems))

    def _set_step_action(self, row, action):
        index = self.step_rows.index(row)
        if self.manual_steps[index]["action"] != action:
            self.manual_steps[index] = default_step(action)
            self._fill_step_row(row, self.manual_steps[index])
            self._refresh_manual_lint()

    def _set_step_ally(self, row, label):
        step = self.manual_steps[self.step_rows.index(row)]
        value = next(v for text, v in ALLY_CHOICES if text == label)
        if value is None:
            step.pop("ally", None)
        else:
            step["ally"] = value

    def _set_step_param(self, row, key, value):
        self.manual_steps[self.step_rows.index(row)][key] = value
        self._refresh_manual_lint()

    def _add_step(self):
        step = default_step("attack")
        self.manual_steps.append(step)
        self._add_step_row(step)
        self._refresh_manual_lint()

    def _remove_step(self, row):
        index = self.step_rows.index(row)
        del self.manual_steps[index]
        self.step_rows.pop(index)["frame"].destroy()
        self._renumber_steps()
        self._refresh_manual_lint()

    def _move_step(self, row, delta):
        index = self.step_rows.index(row)
        target = index + delta
        if not 0 <= target < len(self.manual_steps):
            return
        steps = self.manual_steps
        steps[index], steps[target] = steps[target], steps[index]
        # baris tetap di tempat, isinya yang ditukar → tidak ada yang dibangun ulang
        self._fill_step_row(self.step_rows[index], steps[index])
        self._fill_step_row(self.step_rows[target], steps[target])
        self._refresh_manual_lint()

    def _reload_manual(self):
        self.manual_refresh, self.manual_steps, self.manual_extra = load_manual()
        self.v_manual_refresh.set(self.manual_refresh)
        self._render_manual()
        self._status("manual.json reloaded.")

    def _example_manual(self):
        refresh, steps, _extra = load_manual("example.json")
        self.manual_steps = steps
        self.v_manual_refresh.set(refresh)
        self._render_manual()
        self._status("Example loaded — click Save to keep it.")

    # ================================================================== view Setup & Cek
    def _build_setup_view(self, view):
        view.grid_columnconfigure(0, weight=1)
        view.grid_rowconfigure(1, weight=3)
        view.grid_rowconfigure(3, weight=2)
        t.caps(view, "Setup guide").grid(row=0, column=0, sticky="w", padx=10, pady=(4, 4))
        self.guide_box = t.textbox(view, mono=False, size=12)
        self.guide_box.grid(row=1, column=0, sticky="nsew", padx=8)
        head = ctk.CTkFrame(view, fg_color="transparent")
        head.grid(row=2, column=0, sticky="ew", padx=10, pady=(10, 4))
        t.caps(head, "Check").pack(side="left")
        self.check_button = t.secondary(head, "Run check", self._run_checks, width=130, height=30)
        self.check_button.pack(side="right")
        self.check_box = t.textbox(view, mono=False, size=12)
        self.check_box.grid(row=3, column=0, sticky="nsew", padx=8, pady=(0, 4))
        self._set_text(self.check_box, "Click \"Run check\". Nothing gets clicked.")
        self._refresh_guide()

    def _refresh_guide(self):
        if hasattr(self, "guide_box"):
            self._set_text(self.guide_box, checks.GUIDE_BACKGROUND if self.v_background.get()
                           else checks.GUIDE_NORMAL)

    def _check_from_header(self):
        self._show_view("setup")
        self._run_checks()

    def _run_checks(self):
        state = self._collect_state()
        self.check_button.configure(state="disabled", text="Checking...")
        self._set_text(self.check_box, "Checking...")

        def work():
            try:
                results = checks.run_all(state)
            except Exception as e:  # noqa: BLE001 — tampilkan saja, jangan bikin GUI crash
                results = [("err", f"Check failed: {e}")]
            self.after(0, lambda: self._show_checks(results))

        threading.Thread(target=work, daemon=True).start()

    def _show_checks(self, results):
        icons = {"ok": "✅", "warn": "⚠️", "err": "❌", "info": "ℹ️"}
        text = "\n".join(f"{icons[level]} {message}" for level, message in results)
        problems = sum(level in ("err", "warn") for level, _ in results)
        text += "\n\n" + ("All good." if not problems else f"{problems} issue(s) to fix.")
        self._set_text(self.check_box, text)
        self.check_button.configure(state="normal", text="Run check")

    # ================================================================== simpan / start / stop
    def _collect_state(self):
        self._collect_rows()
        s = self.form
        s.background = self.v_background.get()
        if not s.background:
            s.enabled = [True] * s.account_count
        s.mode = {"fate": "fate", "skyscope": "skyscope"}.get(self.mode, "raid")
        s.full_auto = self.v_full_auto.get()
        s.fast_refresh = self.v_fast_refresh.get()
        s.revive_finder = self.v_revive_finder.get()
        try:
            s.auto_threshold = float(self.v_auto_threshold.get().replace(",", "."))
        except ValueError:
            s.auto_threshold = -1  # ditolak validate()
        s.timer = self.v_timer.get()
        try:
            s.timer_hours = float(self.v_hours.get().replace(",", "."))
        except ValueError:
            s.timer_hours = 0
        s.humanizer = self.v_humanizer.get()
        return s

    def _status(self, text, ok=True):
        self.save_label.configure(text=text, text_color=t.TEAL if ok else t.RED)

    def _save(self, quiet=False):
        state = self._collect_state()
        errors = validate(state, self.raids)
        if errors:
            self._status(" · ".join(errors), ok=False)
            self._append_log("❌ Config not valid:\n   " + "\n   ".join(errors))
            self._show_view("akun")
            return False
        if not state.full_auto and not self.manual_steps:
            self._status("Full auto is off but there are no manual steps.", ok=False)
            self._show_view("battle")
            return False
        try:
            save_config(state)
            if not state.full_auto:
                save_manual(self.v_manual_refresh.get(), self.manual_steps, self.manual_extra)
        except OSError as e:
            self._status(f"Could not save: {e}", ok=False)
            return False
        if not quiet:
            note = " — applies on next start" if self.runner.running() else ""
            saved = "config.json" if state.full_auto else "config.json & manual.json"
            self._status(f"{saved} saved{note}.")
        return True

    def _start(self):
        if getattr(self, "mode", "farm") not in RUNNABLE_MODES:
            return
        if self.runner.running() or not self._save(quiet=True):
            return
        self._status("Saved. Bot started.")
        self.tracker = RunTracker()
        self._render_cards()
        self._append_log("—" * 48)
        try:
            self.runner.start()
        except OSError as e:
            self._append_log(f"❌ Could not start the bot: {e}")
            return
        self.started_at = time.time()
        self._set_running(True)

    def _stop(self):
        if self.runner.running():
            self._append_log("⏹️ Stopping...")
            self.stop_button.configure(state="disabled")
            self.status_text.configure(text="Stopping...", text_color=t.GOLD)
            self.runner.stop()

    def _set_running(self, running):
        self.start_button.configure(state="disabled" if running else "normal",
                                    fg_color="#2c5c58" if running else t.ACCENT)
        self.stop_button.configure(state="normal" if running else "disabled")
        if not running and getattr(self, "mode", "farm") not in RUNNABLE_MODES:
            self.start_button.configure(state="disabled", fg_color="#2c5c58")
        if running:
            t.set_pill(self.header_pill, "● RUNNING", "Jalan")
            self.status_text.configure(text="Running.", text_color=t.TEAL)
        else:
            t.set_pill(self.header_pill, "○ STOPPED", "Berhenti")
            self.status_text.configure(text="Stopped.", text_color=t.MUTED)

    # ================================================================== log & rekap
    def _render_cards(self):
        for child in self.cards.winfo_children():
            child.destroy()
        accounts = self.tracker.accounts
        if not accounts:
            t.label(self.cards, "Runs per account show up here.", color=t.DIM, size=12).grid(
                row=0, column=0, columnspan=4, sticky="w")
        # kartu ringkas 4 per baris (8 akun = 2 baris), supaya log tetap lega.
        # Status selain "Jalan" (captcha, istirahat, error) → titik & garis tepi berwarna + namanya.
        per_row = 4
        for column in range(per_row):
            self.cards.grid_columnconfigure(column, weight=1, uniform="card")
        for position, (index, info) in enumerate(sorted(accounts.items())):
            status = info["status"]
            fg, _bg = t.STATUS.get(status, t.STATUS["Siap"])
            special = status not in ("Jalan", "Siap", "Berhenti")
            card = t.inner(self.cards)
            if special:
                card.configure(border_color=fg)
            card.grid(row=position // per_row, column=position % per_row, padx=(0, 6), pady=3, sticky="ew")
            card.grid_columnconfigure(0, weight=1)
            # kartu sempit: status khusus ditulis pendek "#4 CAPTCHA" supaya tidak terpotong
            t.caps(card, f"#{index} {t.STATUS_LABEL[status]}" if special else f"Account {index}",
                   color=fg if special else t.MUTED
                   ).grid(row=0, column=0, sticky="w", padx=(10, 0), pady=(6, 0))
            if not special:
                ctk.CTkLabel(card, text="●", text_color=fg, width=10, font=t.font(11)).grid(
                    row=0, column=1, sticky="e", padx=(4, 10), pady=(6, 0))
            t.label(card, f"{info['runs']} run", size=15, weight="bold").grid(
                row=1, column=0, columnspan=2, sticky="w", padx=(10, 0), pady=(0, 6))
        self.total_label.configure(text=f"Total runs: {self.tracker.total_runs()}")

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
        self._status("Log copied.")

    @staticmethod
    def _set_text(box, text):
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("end", text)
        box.configure(state="disabled")

    # ================================================================== loop
    def _poll(self):
        changed = False
        while True:
            try:
                kind, value = self.runner.lines.get_nowait()
            except queue.Empty:
                break
            if kind == "line":
                self._append_log(value)
                changed |= self.tracker.feed(value)
            else:
                self.tracker.finish()
                changed = True
                self._append_log(f"⏹️ Bot stopped (exit code {value})")
                self._set_running(False)
                if self._closing:
                    self.destroy()
                    return
        if changed:
            self._render_cards()
        self.after(POLL_MS, self._poll)

    def _tick(self):
        if self.started_at is not None and self.runner.running():
            self.time_label.configure(text=_duration(time.time() - self.started_at))
        self._refresh_summary()
        self.after(1000, self._tick)

    def _refresh_summary(self):
        if getattr(self, "mode", "") == "solomonis" and hasattr(self, "solomonis_panel"):
            self.summary_text.configure(text=self.solomonis_panel.summary())
            return
        try:
            n = int(self.v_count.get())
            if self.v_background.get():
                n = sum(self.form.enabled[:n])  # yang benar-benar dijalankan
            kind = {"fate": "fate episodes", "skyscope": "skyscope"}.get(
                self.mode, "full auto" if self.v_full_auto.get() else "manual")
            parts = ["Background" if self.v_background.get() else "Mouse & screen", f"{n} accounts", kind]
            if self.v_humanizer.get() and self.mode != "fate":
                parts.append("humanizer")
            if self.v_timer.get():
                parts.append(f"timer {self.v_hours.get()} h")
            self.summary_text.configure(text=" · ".join(parts))
        except (ValueError, AttributeError):
            pass

    def _on_close(self):
        self._closing = True
        if self.solomonis_panel.stop_for_close():
            self.after((STOP_TIMEOUT + 2) * 1000, self.destroy)
            if not self.runner.running():
                return
        if self.runner.running():
            self.runner.stop()
            self.after((STOP_TIMEOUT + 2) * 1000, self.destroy)  # jaga-jaga kalau bot tidak keluar
            return
        self.destroy()


def run():
    ctk.set_appearance_mode("dark")
    App().mainloop()
