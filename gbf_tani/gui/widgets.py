# gbf_tani/gui/widgets.py
"""Widget tambahan: pemilih dengan kotak cari + daftar yang bisa di-scroll (pengganti dropdown panjang)."""
import customtkinter as ctk

from gbf_tani.gui import theme as t


class SearchPicker(ctk.CTkFrame):
    """
    Mirip dropdown. Diklik → jendela kecil berisi kotak cari dan daftar pilihan yang bisa
    di-scroll pakai mouse (dropdown bawaan Windows tidak bisa di-scroll kalau isinya banyak).
    """

    def __init__(self, master, values, variable, command=None, title="Pick", width=200):
        super().__init__(master, width=width, height=32, corner_radius=8, fg_color="#123044")
        self.grid_columnconfigure(0, weight=1)
        self.button = ctk.CTkButton(self, textvariable=variable, command=self._open, height=32, corner_radius=8,
                                    anchor="w", fg_color="#123044", hover_color=t.HOVER, text_color=t.TEXT,
                                    font=t.font(13))
        self.button.grid(row=0, column=0, sticky="ew")
        arrow = ctk.CTkLabel(self, text="▾", width=24, text_color=t.TEXT, fg_color="#123044", font=t.font(14))
        arrow.grid(row=0, column=1, padx=(0, 6))
        arrow.bind("<Button-1>", lambda _e: self._open())
        self.values = list(values)
        self.variable = variable
        self.on_pick = command
        self.title_text = title
        self.popup = None

    def _open(self):
        if self.popup is not None and self.popup.winfo_exists():
            self.popup.lift()
            return
        root = self.winfo_toplevel()
        popup = ctk.CTkToplevel(root, fg_color=t.PANEL)
        popup.title(self.title_text)
        popup.transient(root)
        popup.resizable(False, True)
        width, height = max(self.winfo_width(), 380), 440
        x, y = self.winfo_rootx(), self.winfo_rooty() + self.winfo_height() + 4
        # jangan sampai keluar layar (kartu akun di bawah → jendela muncul di atas tombol)
        if y + height > self.winfo_screenheight() - 48:
            y = max(0, self.winfo_rooty() - height - 36)
        x = max(0, min(x, self.winfo_screenwidth() - width))
        popup.geometry(f"{width}x{height}+{x}+{y}")
        self.popup = popup

        query = ctk.StringVar()
        search = ctk.CTkEntry(popup, textvariable=query, height=34, corner_radius=8, fg_color=t.INNER,
                              border_color=t.PANEL_BORDER, text_color=t.TEXT, font=t.font(13),
                              placeholder_text="Search name or number...")
        search.pack(fill="x", padx=10, pady=(10, 6))
        listing = ctk.CTkScrollableFrame(popup, fg_color=t.INNER, corner_radius=8, border_width=1,
                                         border_color=t.PANEL_BORDER, scrollbar_button_color=t.PANEL_BORDER,
                                         scrollbar_button_hover_color=t.DIM)
        listing.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        empty = t.label(listing, "No match.", color=t.DIM, size=12)

        current = self.variable.get()
        rows = []
        chosen = None
        for value in self.values:
            selected = value == current
            btn = ctk.CTkButton(listing, text=value, anchor="w", height=30, corner_radius=6, font=t.font(13),
                                fg_color=t.ACCENT if selected else "transparent",
                                hover_color=t.ACCENT_HOVER if selected else t.HOVER,
                                text_color=t.ACCENT_TEXT if selected else t.TEXT,
                                command=lambda v=value: self._pick(v))
            btn.pack(fill="x", padx=4, pady=1)
            rows.append((value.lower(), btn))
            if selected:
                chosen = btn

        def refresh(*_):
            words = query.get().lower().split()
            # lepas semua dulu lalu pasang ulang sesuai urutan asli: pack() pada tombol yang masih
            # terpasang tidak memindahkan posisinya, jadi tanpa ini urutan kacau setelah kotak cari dihapus
            for _text, btn in rows:
                btn.pack_forget()
            shown = 0
            for text, btn in rows:
                if all(word in text for word in words):
                    btn.pack(fill="x", padx=4, pady=1)
                    shown += 1
            if shown:
                empty.pack_forget()
            else:
                empty.pack(anchor="w", padx=8, pady=8)
            # daftar tadi sudah digulung ke raid yang dipilih → balik ke atas, hasil cari ada di situ
            listing.update_idletasks()
            listing._parent_canvas.yview_moveto(0)

        query.trace_add("write", refresh)
        search.bind("<Return>", lambda _e: self._pick_first(rows))
        popup.bind("<Escape>", lambda _e: self._close())
        popup.protocol("WM_DELETE_WINDOW", self._close)

        def focus_search():
            # langsung bisa ngetik: kursor teks di kotak cari
            if popup.winfo_exists():
                popup.focus_force()
                search._entry.focus_force()

        def show():
            popup.lift()
            focus_search()
            if chosen is not None:
                _scroll_to(listing, chosen)
            try:
                popup.grab_set()  # klik di luar jendela ini diabaikan sampai dipilih / ditutup
            except Exception:  # noqa: BLE001 — jendela belum tampil, abaikan
                pass
        popup.after(80, show)
        popup.after(300, focus_search)  # Windows: CTkToplevel suka ambil fokus lagi setelah muncul

    def _pick_first(self, rows):
        for _text, btn in rows:
            if btn.winfo_manager():
                btn.invoke()
                return

    def _pick(self, value):
        self.variable.set(value)
        self._close()
        if self.on_pick:
            self.on_pick(value)

    def _close(self):
        if self.popup is not None and self.popup.winfo_exists():
            try:
                self.popup.grab_release()
            except Exception:  # noqa: BLE001
                pass
            self.popup.destroy()
        self.popup = None


def _scroll_to(listing, btn):
    """Gulung daftar supaya pilihan yang sedang aktif ada di tengah (bukan mulai dari paling atas)."""
    listing.update_idletasks()
    canvas = listing._parent_canvas
    total = listing.winfo_height()
    view = canvas.winfo_height()
    if total <= view:
        return
    top = btn.winfo_y() - (view - btn.winfo_height()) / 2
    canvas.yview_moveto(max(0.0, min(top, total - view)) / total)
