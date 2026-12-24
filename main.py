import signal
import threading
import time
import traceback

from gbf_tani import config, context, session, skyscope
from gbf_tani.config import (account_ids, accounts, background, fate, humanizer, raid_ids, timer,
                             timer_seconds)
from gbf_tani.flows import fate as fate_flow
from gbf_tani.flows.navigator import check_tab
from gbf_tani.humanizer import Humanizer
from gbf_tani.log import log


def main():
    _enable_ctrl_break()
    try:
        _run()
    except KeyboardInterrupt:
        print("⏹️ Bot dihentikan manual.")
    finally:
        # Selalu rekap: timer habis, semua akun berhenti, Ctrl+C, captcha (1 akun), atau error
        if session.started():
            session.print_summary(None if (accounts == 1 and not background) else account_ids)


def _enable_ctrl_break():
    """Windows: Ctrl+Break (dan tombol stop sebagian IDE) diperlakukan seperti Ctrl+C, supaya rekap tetap muncul."""
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, signal.default_int_handler)


def _run():
    print("🚀 Bot start...")
    use_humanizer = humanizer and not fate  # fate: kerjain sampai habis, tanpa istirahat
    if timer:
        note = " jalan (waktu istirahat humanizer tidak dihitung)" if use_humanizer else ""
        print(f"⏱️ Timer aktif: bot berhenti setelah {timer_seconds / 3600:g} jam{note}")

    highest = max(account_ids)
    if fate:
        print("📖 Mode Fate Episodes: cuma episode dengan ikon Reward / Stats Boost / Skill / Lvl Cap +1")
        if background:
            print(f"   Bot buka sendiri {config.FATE_URL}")
        else:
            print(f"   ⚠️ Bookmark R HARUS membuka {config.FATE_URL}")
    elif config.skyscope:
        print("📋 Mode Skyscope: antrian raid finder per akun, berhenti kalau antrian habis")
        _check_skyscope()
    elif len(raid_ids) > highest:
        unused = ", ".join(str(r) for r in raid_ids[highest:])
        print(f"⚠️ raid_id berisi {len(raid_ids)} raid tapi akun terakhir = {highest} → raid {unused} tidak dipakai")

    if "finder" in config.config_data:
        print('ℹ️ "finder" di config.json sudah tidak dipakai (finder / solo dipilih otomatis dari halaman) — boleh dihapus')
    if not fate and not config.skyscope:
        print("🧭 Mode otomatis: halaman backup request → finder, halaman solo → solo")

    if fate and humanizer:
        print("ℹ️ Humanizer tidak dipakai di mode Fate Episodes")
    rest = Humanizer() if use_humanizer else None

    if background:
        run_background(rest)
    elif accounts == 1:
        missing = []
        note = _raid_note(1, config.selected_raid, missing)
        if config.skyscope:
            print(f"🎯 {note[0].upper()}{note[1:]}")
        elif not fate:
            print(f"🎯 {note[0].upper()}{note[1:]}")
            _stop_if_missing(missing)
        session.start()
        _start_humanizer(rest)
        run_single(rest)
    else:
        run_multi(rest)


def _raid_note(index, raid, missing):
    """'raid finder 163 (Agastia)' untuk baris info akun; raid_id yang tidak ada di data.json dicatat ke missing."""
    if fate:
        return "fate episodes"
    if config.skyscope:
        return f"skyscope: {skyscope.describe(index)}"
    rid = config.raid_id_for_account(index)
    if raid:
        return f"raid finder {rid} ({raid['name']})"
    missing.append(str(rid))
    return f"raid finder {rid} (❌ tidak ada di data.json)"


def _check_skyscope():
    """Tiap akun yang jalan harus punya antrian, dan semua raid-nya ada di data.json."""
    errors = []
    for index in account_ids:
        queue = config.skyscope_queues.get(index)
        if not queue:
            errors.append(f'akun {index} belum punya antrian di "skyscope"')
            continue
        missing = [str(e["raid"]) for e in queue if not config.find_raid(e["raid"])]
        if missing:
            errors.append(f"akun {index}: raid {', '.join(missing)} tidak ada di data.json")
    if errors:
        raise SystemExit("❌ Skyscope: " + "; ".join(errors))


def _stop_if_missing(missing):
    if missing:
        raise SystemExit(f"❌ raid_id {', '.join(missing)} tidak ada di data.json. Cek lagi raid_id di config.json.")


def _start_humanizer(rest):
    if rest:
        work = rest.schedule_next()
        print(f"🧍 Humanizer aktif: istirahat pertama dalam {round(work / 60)} menit")


def _timer_done():
    # active_seconds() = elapsed_seconds() kalau humanizer mati (tidak pernah ada istirahat)
    return timer and session.active_seconds() >= timer_seconds


def _print_limit():
    print(f"Runtime limit reached ({timer_seconds / 3600:g} hours). Exiting.")


def _step():
    """Satu langkah bot. Return False kalau akun ini sudah selesai (mode fate: episode habis)."""
    if fate:
        return fate_flow.step()
    if config.skyscope and skyscope.finished():
        return False
    check_tab()
    return not (config.skyscope and skyscope.finished())


# ---------------------------------------------------------------------------
# 1 akun: layar penuh, satu loop (perilaku lama)
# ---------------------------------------------------------------------------

def run_single(rest=None):
    while True:
        if _timer_done():
            _print_limit()
            break
        if rest and rest.should_rest():
            rest.rest(stop_check=lambda: False)  # timer tidak jalan selama istirahat
        if not _step():
            break


# ---------------------------------------------------------------------------
# Multi akun: satu thread per jendela, gantian pakai mouse
# ---------------------------------------------------------------------------

def run_multi(rest=None):
    from gbf_tani.windows import GAME_TITLE, find_game_windows

    windows = find_game_windows()
    if len(windows) != accounts:
        found = "".join(f"\n   {i}. {w.describe()}" for i, w in enumerate(windows, start=1))
        raise SystemExit(
            f'❌ config.json minta {accounts} akun, tapi ketemu {len(windows)} jendela "{GAME_TITLE}":'
            f"{found or chr(10) + '   (tidak ada)'}\n"
            f"   Buka {accounts} jendela browser, tab aktifnya harus tab game, jangan di-minimize."
        )

    account_raids = [config.find_raid(config.raid_id_for_account(i)) for i in range(1, accounts + 1)]

    missing = []
    for index, (window, raid) in enumerate(zip(windows, account_raids), start=1):
        left, top, width, height = window.region()
        line = f"🪟 Akun {index}: jendela di x={left}, y={top} ({width}×{height})"
        print(f"{line} → {_raid_note(index, raid, missing)}")

    _stop_if_missing(missing)

    session.start()
    _start_humanizer(rest)
    threads = [
        threading.Thread(target=_account_loop, args=(index, window, raid, rest), name=f"akun-{index}", daemon=True)
        for index, (window, raid) in enumerate(zip(windows, account_raids), start=1)
    ]
    _supervise(threads, rest)


# ---------------------------------------------------------------------------
# Background: satu thread per browser, lewat DevTools (CDP) — mouse & layar bebas dipakai
# ---------------------------------------------------------------------------

def run_background(rest=None):
    from gbf_tani.cdp import Browser, CdpError, port_for_account

    browsers = []
    account_raids = []
    missing = []
    for index in account_ids:
        browser = Browser(port_for_account(index), config.bookmark_url_for_account(index))
        try:
            tab = browser.connect()
        except CdpError as e:
            raise SystemExit(f"❌ Akun {index}: {e}")

        raid = config.find_raid(config.raid_id_for_account(index))
        line = f"🌐 Akun {index}: browser port {browser.port} — {tab.get('title') or tab.get('url')}"
        print(f"{line} → {_raid_note(index, raid, missing)}")
        browsers.append(browser)
        account_raids.append(raid)

    _stop_if_missing(missing)

    session.start()
    _start_humanizer(rest)
    threads = [
        threading.Thread(target=_account_loop, args=(index, None, raid, rest), kwargs={"browser": browser},
                         name=f"akun-{index}", daemon=True)
        for index, browser, raid in zip(account_ids, browsers, account_raids)
    ]
    _supervise(threads, rest)


def _supervise(threads, rest):
    """Jalankan thread akun, awasi timer / humanizer / stop sampai selesai (dipakai multi & background)."""
    for thread in threads:
        thread.start()

    def alive_count():
        return sum(t.is_alive() for t in threads)

    def must_stop():
        return session.STOP.is_set() or _timer_done()  # _timer_done() tidak bisa True selama istirahat

    while not session.STOP.is_set() and alive_count():
        if _timer_done():
            _print_limit()
            break
        if rest and not rest.supervise(alive_count, stop_check=must_stop):
            if _timer_done():
                _print_limit()
            break
        time.sleep(0.5)
    else:
        if not any(t.is_alive() for t in threads):
            print("⛔ Semua akun sudah berhenti.")
    # main selesai → thread akun (daemon) yang masih jalan ikut berhenti


def _account_loop(index, window, raid, rest=None, browser=None):
    context.set_account(index, window, raid, browser=browser)
    try:
        while not session.STOP.is_set():
            if rest:
                rest.checkpoint(session.STOP)
            if not _step():
                log("⛔ Akun ini selesai.")
                break
    except SystemExit:
        log("⛔ Akun ini berhenti.")
    except Exception:
        log("❌ Error, semua akun dihentikan:\n" + traceback.format_exc())
        session.STOP.set()


if __name__ == "__main__":
    main()
