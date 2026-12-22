"""
GBF-TANI dengan GUI.

    python gui.py          → buka jendela GUI (atur config, Start/Stop, log, rekap, cek setup)
    python gui.py --bot    → jalankan bot tanpa GUI (sama dengan python main.py)

Versi .exe (bundle) memakai file ini sebagai pintu masuk; GUI menjalankan bot lewat `--bot --gui`.
"""
import os
import sys


def _app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _windows_std_stream(handle_id, mode):
    """Versi .exe tanpa konsol: sys.stdout/stdin bisa None → buka dari handle pipe yang dikasih GUI."""
    try:
        import ctypes
        import msvcrt
        handle = ctypes.windll.kernel32.GetStdHandle(handle_id)
        if handle in (0, -1, None):
            return None
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY if mode == "r" else os.O_WRONLY)
        if mode == "r":
            return open(fd, "r", encoding="utf-8", errors="replace")
        return open(fd, "w", encoding="utf-8", errors="replace", buffering=1)
    except Exception:  # noqa: BLE001
        return None


def _prepare_streams():
    """Log bot selalu UTF-8 (emoji) dan langsung dikirim per baris ke GUI."""
    for name, handle_id in (("stdout", -11), ("stderr", -12)):
        stream = getattr(sys, name)
        if stream is None:
            stream = _windows_std_stream(handle_id, "w") or open(os.devnull, "w", encoding="utf-8")
            setattr(sys, name, stream)
        else:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    if sys.stdin is None:
        sys.stdin = _windows_std_stream(-10, "r")


def _listen_for_stop():
    """GUI kirim baris "stop" lewat stdin → berhenti seperti Ctrl+C (rekap tetap dicetak)."""
    import _thread
    import threading

    def loop():
        if sys.stdin is None:
            return
        for line in sys.stdin:
            if line.strip() == "stop":
                _thread.interrupt_main()
                return

    threading.Thread(target=loop, name="gui-stop", daemon=True).start()


def run_bot(from_gui):
    _prepare_streams()
    if from_gui:
        _listen_for_stop()
    import main
    main.main()


if __name__ == "__main__":
    os.chdir(_app_dir())
    if "--bot" in sys.argv:
        run_bot(from_gui="--gui" in sys.argv)
    else:
        from gbf_tani.gui.app import run
        run()
