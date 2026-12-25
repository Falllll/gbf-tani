# gbf_tani/gui/runner.py
"""
Jalankan bot sebagai proses terpisah dan teruskan log-nya ke GUI.

Bot jalan di prosesnya sendiri (gui.py --bot --gui), jadi:
  - kalau bot error / berhenti, GUI tetap hidup
  - alur bot tidak berubah sama sekali (sama persis dengan `python main.py`)
Stop: GUI kirim "stop" lewat stdin → bot berhenti seperti Ctrl+C (rekap tetap dicetak).
Kalau dalam STOP_TIMEOUT detik bot belum keluar, prosesnya dimatikan paksa.
"""
import os
import queue
import subprocess
import sys
import threading

from gbf_tani.gui.model import app_dir

STOP_TIMEOUT = 15  # detik


def bot_command():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--bot", "--gui"]
    return [sys.executable, "-u", os.path.join(app_dir(), "gui.py"), "--bot", "--gui"]


def solomonis_command(setup):
    args = ["--solomonis", "--setup", setup, "--gui"]
    if getattr(sys, "frozen", False):
        return [sys.executable] + args
    return [sys.executable, "-u", os.path.join(app_dir(), "gui.py")] + args


class BotRunner:
    def __init__(self, command=bot_command, stop_line=b"stop\n"):
        self.command = command        # function → argv list (called on every start)
        self.stop_line = stop_line
        self.proc = None
        self.lines = queue.Queue()  # ("line", teks) / ("exit", returncode)
        self._stopping = False

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        if self.running():
            return
        self._stopping = False
        flags = 0
        if os.name == "nt":
            flags = subprocess.CREATE_NO_WINDOW
        self.proc = subprocess.Popen(
            self.command(),
            cwd=app_dir(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=flags,
        )
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()

    def _read(self, proc):
        for raw in iter(proc.stdout.readline, b""):
            self.lines.put(("line", raw.decode("utf-8", errors="replace").rstrip("\r\n")))
        proc.wait()
        self.lines.put(("exit", proc.returncode))

    def stop(self):
        """Minta bot berhenti dengan rapi; matikan paksa kalau tidak keluar dalam STOP_TIMEOUT detik."""
        proc = self.proc
        if proc is None or proc.poll() is not None or self._stopping:
            return
        self._stopping = True
        self.send(self.stop_line)
        threading.Thread(target=self._kill_later, args=(proc,), daemon=True).start()

    def send(self, line):
        """Write one command line to the bot's stdin (e.g. b"p\\n" = pause for the Solomonis bot)."""
        proc = self.proc
        if proc is None or proc.poll() is not None:
            return False
        try:
            proc.stdin.write(line)
            proc.stdin.flush()
            return True
        except OSError:
            return False

    def _kill_later(self, proc):
        try:
            proc.wait(timeout=STOP_TIMEOUT)
        except subprocess.TimeoutExpired:
            self.lines.put(("line", f"⚠️ Bot did not stop within {STOP_TIMEOUT} s → killed"))
            proc.kill()
