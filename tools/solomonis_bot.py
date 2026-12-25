"""Run the Solomonis bot on an expedition that is already open on the map.

    .\\.venv\\Scripts\\python.exe tools\\solomonis_bot.py            # account 1, port 9222
    .\\.venv\\Scripts\\python.exe tools\\solomonis_bot.py --port 9223

While it runs, type in this window and press Enter:
    p = pause    r = resume    q = stop

Use a setup saved in the GUI (Solomonis tab):  --setup "Default"
Optional settings file solomonis.json (repo root):
    {"ally_priority": ["3040161000", "3040541000"], "weapon_order": [11, 12, 13, 4, 5, 6, 7, 8, 9, 10]}
Log: debug/solomonis/bot_<time>.log   Server responses: debug/netlog/<time>/
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gbf_tani.solomonis.run import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
