# gbf_tani/gui/browsers.py
"""
Buka browser mode background (CDP) dari GUI.

Pilihan browser tiap akun:
  1. Shortcut yang sudah kamu punya (Desktop / Start Menu / taskbar) yang berisi
     --remote-debugging-port → dibuka apa adanya, jadi browser & profil (login) tetap yang lama.
     Shortcut otomatis dipasang ke akun yang port-nya cocok (9222 → akun 1, 9223 → akun 2, ...).
  2. Browser yang ter-install (Chrome / Edge / Brave / Iron) atau .exe pilihan sendiri →
     dibuka dengan port akun itu + profil baru milik bot di profiles/akunN.
Kalau port akun itu sudah kebuka, tidak ada yang dibuka lagi.
"""
import json
import os
import re
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from gbf_tani.gui.model import ASSIST_URL, app_dir  # noqa: F401 (ASSIST_URL dipakai app.py)

BASE_PORT = 9222
GAME_HOST = "granbluefantasy.jp"
SETTINGS_FILE = "gui_settings.json"
CUSTOM = "Pilih file .exe..."

FLAGS = (
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
    "--disable-background-timer-throttling",
    "--no-first-run",
    "--no-default-browser-check",
)

# Nama → (nama exe di App Paths registry, lokasi umum relatif ke Program Files / LocalAppData)
_KNOWN = (
    ("Chrome", "chrome.exe", (r"Google\Chrome\Application\chrome.exe",)),
    ("Edge", "msedge.exe", (r"Microsoft\Edge\Application\msedge.exe",)),
    ("Brave", "brave.exe", (r"BraveSoftware\Brave-Browser\Application\brave.exe",)),
    ("Iron", None, (r"SRWare Iron (64-Bit)\chrome.exe", r"SRWare Iron\chrome.exe", r"SRWare Iron\iron.exe")),
)

_PORT_RE = re.compile(r"--remote-debugging-port=(\d+)")
_PROFILE_RE = re.compile(r'--user-data-dir=(?:"([^"]+)"|(\S+))')


def port_for_account(index):
    return BASE_PORT + index - 1


def bot_profile_dir(index):
    return os.path.join(app_dir(), "profiles", f"akun{index}")


# ---------------------------------------------------------------------------
# Pilihan browser
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Choice:
    """Satu pilihan di dropdown browser."""
    kind: str        # "shortcut" / "exe"
    path: str        # .lnk untuk shortcut, .exe untuk exe
    label: str       # teks di dropdown
    port: int = 0    # shortcut: port di argumennya
    profile: str = ""  # shortcut: --user-data-dir di argumennya

    def key(self):
        return f"{self.kind}:{self.path}"

    def caption(self, index):
        """Keterangan kecil di bawah dropdown."""
        if self.kind == "shortcut":
            where = self.profile or "profil bawaan shortcut"
            return f"Shortcut kamu · port {self.port} · {where}"
        return f"Profil bot: profiles\\akun{index} · port {port_for_account(index)}"


def _registry_path(exe):
    try:
        import winreg
    except ImportError:
        return None
    key = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}"
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, key) as handle:
                value = winreg.QueryValue(handle, None)
                if value and os.path.isfile(value.strip('"')):
                    return value.strip('"')
        except OSError:
            continue
    return None


def account_for_port(port):
    return port - BASE_PORT + 1


def find_browsers():
    """[Choice exe] untuk browser Chromium yang ter-install, urut Chrome → Edge → Brave → Iron."""
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "LOCALAPPDATA")]
    found, seen = [], set()
    for name, exe, relatives in _KNOWN:
        path = _registry_path(exe) if exe else None
        if not path:
            path = next((os.path.join(root, rel) for root in roots if root for rel in relatives
                         if os.path.isfile(os.path.join(root, rel))), None)
        if path and os.path.normcase(path) not in seen:
            seen.add(os.path.normcase(path))
            found.append(Choice("exe", path, f"{name} (profil bot)"))
    return found


_SHORTCUT_SCAN = r"""
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$shell = New-Object -ComObject WScript.Shell
$dirs = @(
  [Environment]::GetFolderPath('Desktop'),
  [Environment]::GetFolderPath('CommonDesktopDirectory'),
  [Environment]::GetFolderPath('StartMenu'),
  [Environment]::GetFolderPath('CommonStartMenu'),
  "$env:APPDATA\Microsoft\Internet Explorer\Quick Launch"
)
$out = @()
foreach ($dir in $dirs) {
  if ($dir -and (Test-Path $dir)) {
    Get-ChildItem -Path $dir -Filter *.lnk -Recurse | ForEach-Object {
      $s = $shell.CreateShortcut($_.FullName)
      if ($s.Arguments -match 'remote-debugging-port') {
        $out += [pscustomobject]@{ lnk = $_.FullName; name = $_.BaseName; target = $s.TargetPath; args = $s.Arguments }
      }
    }
  }
}
ConvertTo-Json -InputObject @($out) -Compress
"""


def parse_shortcuts(raw):
    """Hasil scan PowerShell (JSON) → [Choice shortcut]. Dipisah supaya bisa dites tanpa Windows."""
    try:
        items = json.loads(raw or "[]")
    except ValueError:
        return []
    if isinstance(items, dict):
        items = [items]
    out, seen = [], set()
    for item in items:
        args = item.get("args") or ""
        port = _PORT_RE.search(args)
        if not port or not item.get("lnk"):
            continue
        profile = _PROFILE_RE.search(args)
        key = (int(port.group(1)), os.path.normcase(item.get("target") or ""), profile and profile.group(0))
        if key in seen:  # shortcut yang sama di Desktop & taskbar → cukup satu
            continue
        seen.add(key)
        out.append(Choice("shortcut", item["lnk"], f"{item.get('name') or 'Shortcut'}",
                          port=int(port.group(1)),
                          profile=(profile.group(1) or profile.group(2)) if profile else ""))
    return sorted(out, key=lambda c: (c.port, c.label.lower()))


def find_shortcuts():
    """Shortcut browser milikmu yang sudah pakai --remote-debugging-port (Windows saja)."""
    if os.name != "nt":
        return []
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _SHORTCUT_SCAN],
            capture_output=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return parse_shortcuts(result.stdout.decode("utf-8", errors="replace").strip())


def default_choice(index, shortcuts, installed, saved_key=None):
    """Pilihan awal akun ke-index: simpanan kamu → shortcut dengan port yang cocok → browser pertama."""
    every = shortcuts + installed
    port = port_for_account(index)
    if saved_key:
        match = next((c for c in every if c.key() == saved_key), None)
        if match and not (match.kind == "shortcut" and match.port != port):  # shortcut port lain → abaikan
            return match
        kind, _, path = saved_key.partition(":")
        if kind == "exe" and os.path.isfile(path):
            return Choice("exe", path, os.path.basename(path))
    match = next((c for c in shortcuts if c.port == port), None)
    if match:
        return match
    return installed[0] if installed else None


# ---------------------------------------------------------------------------
# Simpanan pilihan (terpisah dari config.json — bot tidak butuh)
# ---------------------------------------------------------------------------

def load_settings():
    try:
        with open(os.path.join(app_dir(), SETTINGS_FILE), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(settings):
    with open(os.path.join(app_dir(), SETTINGS_FILE), "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=4)


# ---------------------------------------------------------------------------
# Status port & buka browser
# ---------------------------------------------------------------------------

def tab_status(port, timeout=0.6):
    """'closed' (port tidak kebuka) / 'open' (browser ada, tab GBF belum) / 'game' (tab GBF ada)."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=timeout) as resp:
            tabs = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, OSError, ValueError):
        return "closed"
    if any(t.get("type") == "page" and GAME_HOST in t.get("url", "") for t in tabs):
        return "game"
    return "open"


def open_tab(port, url):
    """Buka url di tab baru browser yang sudah jalan (Chrome baru minta method PUT)."""
    target = f"http://127.0.0.1:{port}/json/new?{urllib.parse.quote(url, safe=':/#?&=%')}"
    for method in ("PUT", "GET"):
        try:
            with urllib.request.urlopen(urllib.request.Request(target, method=method), timeout=3):
                return True
        except (urllib.error.URLError, OSError):
            continue
    return False


def launch(choice, index, url):
    """Buka browser akun ke-index sesuai pilihan. Browser tetap hidup walau GUI ditutup."""
    if choice.kind == "shortcut":
        os.startfile(choice.path)  # noqa: S606 — buka shortcut milik user apa adanya (Windows)
        return
    profile = bot_profile_dir(index)
    os.makedirs(profile, exist_ok=True)
    args = [choice.path, f"--remote-debugging-port={port_for_account(index)}", f"--user-data-dir={profile}",
            *FLAGS, url]
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=flags, close_fds=True)
