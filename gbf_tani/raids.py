# gbf_tani/raids.py
"""Raid yang dipakai akun yang sedang jalan."""
from gbf_tani import config, context, skyscope


def current():
    """
    dict raid (data.json) untuk akun ini, {} kalau tidak ketemu.
    1 akun: raid dari raid_id (yang pertama kalau berupa daftar).
    Multi : raid milik akun ini (raid_id ke-N, atau yang terakhir kalau daftarnya kurang).
    Skyscope: raid yang sedang jalan di antrian akun ini.
    """
    if config.skyscope:
        return skyscope.current_raid() or {}
    raid = context.raid()
    if raid is context.NO_RAID_SET:
        return config.selected_raid or {}
    return raid or {}
