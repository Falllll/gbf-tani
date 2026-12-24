# gbf_tani/skyscope.py
"""
Skyscope: antrian raid finder per akun. Contoh akun 1: Agastia ×20 → Proto Baha ×10 → berhenti.

Tiap battle finder yang selesai = 1 run untuk raid yang sedang jalan. Jatahnya habis → pindah ke
raid berikutnya (slot Finder disesuaikan lagi oleh finder_filter). Antrian habis → akun berhenti.
"""
from gbf_tani import config, context
from gbf_tani.log import log


def queue():
    """Antrian akun ini: [{"raid": id, "runs": n}, ...]. Mode 1 akun pakai antrian akun "1"."""
    return config.skyscope_queues.get(context.account_index() or 1, [])


def current_raid():
    """dict raid (data.json) yang sedang dijalankan, None kalau antrian sudah habis."""
    entry = _entry()
    return config.find_raid(entry["raid"]) if entry else None


def all_raids():
    """Semua raid (dict data.json) di antrian akun ini, termasuk yang sudah selesai."""
    found = (config.find_raid(entry["raid"]) for entry in queue())
    return [raid for raid in found if raid]


def finished():
    return _entry() is None


def record_run():
    """Dipanggil setiap battle finder selesai. Pindah ke raid berikutnya kalau jatahnya sudah habis."""
    entry = _entry()
    if entry is None:
        return
    st = _state()
    st["done"] += 1
    raid = config.find_raid(entry["raid"]) or {"name": entry["raid"]}
    log(f"📋 Skyscope: {raid['name']} {st['done']}/{entry['runs']}")
    if st["done"] < entry["runs"]:
        return
    st["position"] += 1
    st["done"] = 0
    following = _entry()
    if following is None:
        log("🏁 Skyscope: semua raid di antrian akun ini selesai")
    else:
        nxt = config.find_raid(following["raid"]) or {"name": following["raid"]}
        log(f"➡️ Skyscope: lanjut {nxt['name']} ×{following['runs']}")


def describe(account):
    """'Agastia ×20 → Proto Baha ×10' untuk baris info akun."""
    parts = []
    for entry in config.skyscope_queues.get(account, []):
        raid = config.find_raid(entry["raid"])
        parts.append(f"{raid['name'] if raid else str(entry['raid']) + ' (❌ tidak ada di data.json)'} ×{entry['runs']}")
    return " → ".join(parts)


def _entry():
    q = queue()
    position = _state()["position"]
    return q[position] if position < len(q) else None


def _state():
    return context.state().setdefault("skyscope", {"position": 0, "done": 0})
