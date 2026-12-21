# gbf_tani/context.py
"""
Konteks per akun (per thread).

Mode 1 akun : tidak ada jendela terdaftar → screenshot & klik pakai layar penuh (perilaku lama).
Mode multi  : tiap akun jalan di thread sendiri dan terikat ke satu jendela browser.
              Semua koordinat di flows/game/vision RELATIF ke jendela itu; baru diubah
              ke koordinat layar (to_screen) tepat sebelum pyautogui dipanggil.
              Posisi jendela dibaca langsung dari Windows setiap kali dipakai,
              jadi jendela boleh digeser selama bot jalan.
Mode background: tiap akun terikat ke satu browser (gbf_tani.cdp.Browser);
              screenshot & klik lewat CDP, mouse dan layar asli tidak dipakai.
"""
import threading

# Mouse & screenshot cuma satu → semua panggilan pyautogui antre lewat lock ini.
INPUT_LOCK = threading.RLock()

_local = threading.local()

# Penanda "akun ini tidak punya raid sendiri" (mode 1 akun → pakai raid dari config)
NO_RAID_SET = object()


def set_account(index, window, raid=NO_RAID_SET, browser=None):
    """
    Dipanggil sekali di awal thread akun.
    window  = objek jendela dari gbf_tani.windows (mode multi), None di mode background
    raid    = dict raid dari data.json (atau None)
    browser = gbf_tani.cdp.Browser (mode background), None di mode lain
    """
    _local.index = index
    _local.window = window
    _local.raid = raid
    _local.browser = browser
    _local.state = {}


def browser():
    """Browser CDP akun ini (mode background), None di mode lain."""
    return getattr(_local, "browser", None)


def raid():
    """Raid milik akun ini, atau NO_RAID_SET di mode 1 akun."""
    return getattr(_local, "raid", NO_RAID_SET)


def region():
    """Area jendela akun ini (left, top, width, height) saat ini, None kalau mode 1 akun."""
    window = getattr(_local, "window", None)
    if window is None:
        return None
    return window.region()


def account_index():
    """Nomor akun di thread ini (1, 2, ...), None di mode 1 akun."""
    return getattr(_local, "index", None)


def account_label():
    """'[Akun 2] ' di mode multi, '' di mode 1 akun."""
    index = getattr(_local, "index", None)
    return f"[Akun {index}] " if index else ""


def to_screen(x, y):
    """Koordinat relatif jendela → koordinat layar."""
    r = region()
    if r is None:
        return x, y
    return x + r[0], y + r[1]


def state():
    """Dict state milik akun ini (contoh: karakter terakhir yang dipilih di mode manual)."""
    if not hasattr(_local, "state"):
        _local.state = {}
    return _local.state
