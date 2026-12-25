"""
GBF-TANI dengan GUI.

    python gui.py          → buka jendela GUI (atur config, Start/Stop, log, rekap, cek setup)
    python gui.py --bot    → jalankan bot tanpa GUI (sama dengan python main.py)
    python gui.py --solomonis --setup NAME --gui → bot Solomonis (dipanggil tab Solomonis di GUI)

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


def _stdin_lines():
    """Baris dari stdin (pipe dari GUI).

    Di Windows TIDAK boleh baca blocking (for line in sys.stdin): selama ReadFile pipe masih
    menunggu, Windows mengunci handle itu, dan DLL baru (numpy/OpenCV) yang mengecek handle
    std saat dimuat ikut menunggu → bot macet di "Loading bot...". Jadi cek dulu pakai
    PeekNamedPipe, baru baca kalau memang ada data.
    """
    if os.name != "nt":
        yield from sys.stdin
        return
    import ctypes
    import msvcrt
    import time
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
            return  # pipe ditutup (GUI keluar)
        if available.value:
            buffer += os.read(fd, available.value)
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                yield line.decode("utf-8", "replace")
        else:
            time.sleep(0.3)


def _listen_for_stop():
    """GUI kirim baris "stop" lewat stdin → berhenti seperti Ctrl+C (rekap tetap dicetak)."""
    import _thread
    import threading

    def loop():
        if sys.stdin is None:
            return
        try:
            for line in _stdin_lines():
                if line.strip() == "stop":
                    _thread.interrupt_main()
                    return
        except (OSError, ValueError):
            return

    threading.Thread(target=loop, name="gui-stop", daemon=True).start()


def run_bot(from_gui):
    _prepare_streams()
    # Library berat (numpy/OpenCV) dimuat di sini; di .exe start pertama bisa lama karena
    # antivirus nge-scan DLL-nya. Waktunya dicetak supaya kelihatan bagian mana yang lambat.
    import time
    print("⏳ Loading bot...")
    # Import ditulis biasa (bukan __import__ dinamis) supaya PyInstaller ikut membungkus modulnya.
    started = time.perf_counter()
    t = time.perf_counter()
    import numpy  # noqa: F401
    print(f"   numpy loaded ({time.perf_counter() - t:.1f} s)")
    t = time.perf_counter()
    import cv2  # noqa: F401
    print(f"   cv2 loaded ({time.perf_counter() - t:.1f} s)")
    t = time.perf_counter()
    import main as module
    print(f"   main loaded ({time.perf_counter() - t:.1f} s)")
    print(f"✅ Bot ready ({time.perf_counter() - started:.1f} s)")
    if from_gui:
        _listen_for_stop()  # setelah library dimuat: jaga-jaga, walau pembacaan stdin sudah non-blocking
    module.main()


def run_solomonis(argv):
    _prepare_streams()
    print("⏳ Loading Solomonis bot...")
    from gbf_tani.solomonis.run import main as solomonis_main
    sys.exit(solomonis_main(argv))


if __name__ == "__main__":
    os.chdir(_app_dir())
    if "--solomonis" in sys.argv:
        run_solomonis([a for a in sys.argv[1:] if a != "--solomonis"])
    elif "--bot" in sys.argv:
        run_bot(from_gui="--gui" in sys.argv)
    else:
        from gbf_tani.gui.app import run
        run()
