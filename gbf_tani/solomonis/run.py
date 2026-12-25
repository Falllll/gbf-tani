"""Start the Solomonis bot (from tools/solomonis_bot.py or from the GUI through `gui.py --solomonis`).

Commands on stdin, one per line: p = pause, r = resume, q / stop = stop.
Settings: data/solomonis/setups/<name>.json picked with --setup (GUI), plus the older solomonis.json
in the repo root when it exists (setup values win).
"""
import argparse
import json
import os
import sys
import threading
import time
from datetime import datetime

from gbf_tani.solomonis.driver import SolomonisBot, _load_char_names
from gbf_tani.solomonis.setup import load_setup, to_bot_settings

LEGACY_SETTINGS = "solomonis.json"


def make_logger(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    f = open(path, "a", encoding="utf-8")

    def log(text):
        line = f"{time.strftime('%H:%M:%S')} {text}"
        print(line, flush=True)
        f.write(line + "\n")
        f.flush()
    return log


def _pipe_lines():
    """stdin lines from the GUI pipe. Windows: peek first, never block in ReadFile (see gui.py _stdin_lines)."""
    if os.name != "nt":
        yield from sys.stdin
        return
    import ctypes
    import msvcrt
    from ctypes import wintypes
    fd = sys.stdin.fileno()
    handle = msvcrt.get_osfhandle(fd)
    peek = ctypes.windll.kernel32.PeekNamedPipe
    peek.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                     ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    peek.restype = wintypes.BOOL
    buffer = b""
    while True:
        available = wintypes.DWORD(0)
        if not peek(handle, None, 0, None, ctypes.byref(available), None):
            return  # pipe closed (GUI gone)
        if available.value:
            buffer += os.read(fd, available.value)
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                yield line.decode("utf-8", "replace")
        else:
            time.sleep(0.3)


def console(bot, from_gui):
    if sys.stdin is None:
        return
    try:
        for line in (_pipe_lines() if from_gui else sys.stdin):
            cmd = line.strip().lower()
            if cmd == "p":
                bot.paused.set()
                bot.log("⏸️ Pause")
            elif cmd == "r":
                bot.paused.clear()
                bot.log("▶️ Lanjut")
            elif cmd in ("q", "stop"):
                bot.stopped.set()
                bot.log("⏹️ Berhenti")
                return
    except (OSError, ValueError):
        return


def build_settings(setup_name):
    settings = {}
    if os.path.exists(LEGACY_SETTINGS):
        with open(LEGACY_SETTINGS, encoding="utf-8") as f:
            settings.update(json.load(f))
    port = None
    if setup_name:
        data = load_setup(setup_name)
        names = _load_char_names()
        settings.update(to_bot_settings(data, names.get))
        port = data.get("port")
    return settings, port


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--setup", default=None, help="setup name from data/solomonis/setups")
    ap.add_argument("--gui", action="store_true", help="started by the GUI (stdin is a pipe)")
    args = ap.parse_args(argv)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    settings, setup_port = build_settings(args.setup)
    port = args.port or setup_port or 9222
    settings.setdefault("record_dir", os.path.join("debug", "netlog", stamp))
    log = make_logger(os.path.join("debug", "solomonis", f"bot_{stamp}.log"))
    if args.setup:
        log(f"📋 Setup: {args.setup} · port {port} · {len(settings.get('event_answers', {}))} jawaban event diubah · "
            f"{len(settings.get('ally_priority', []))} ally prioritas")
    bot = SolomonisBot(port, settings, log=log)
    threading.Thread(target=console, args=(bot, args.gui), daemon=True).start()
    try:
        bot.start()
    except KeyboardInterrupt:
        bot.stopped.set()
        log("⏹️ Berhenti.")
    except Exception as e:  # noqa: BLE001 — shown in the GUI log instead of a silent exit
        log(f"❌ Bot error: {type(e).__name__}: {e}")
        return 1
    return 0
