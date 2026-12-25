"""Solomonis dry-run: you play, the bot only reads the game's data and prints what it WOULD do.

No clicks, no JavaScript in the game page (reads server responses via the DevTools Network domain).

    .\\.venv\\Scripts\\python.exe tools\\solomonis_advisor.py                 # live, port 9222
    .\\.venv\\Scripts\\python.exe tools\\solomonis_advisor.py --port 9223
    .\\.venv\\Scripts\\python.exe tools\\solomonis_advisor.py --replay debug\\netlog\\20261224_214356

Log: debug/solomonis/advisor_<time>.log  (live mode also records responses to debug/netlog/<time>/)
"""
import argparse
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gbf_tani.solomonis.advisor import Advisor  # noqa: E402
from gbf_tani.solomonis.net import NetWatcher, replay  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9222)
    ap.add_argument("--replay", help="folder from net_recorder / an earlier live run")
    args = ap.parse_args()

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    advisor = Advisor(os.path.join("debug", "solomonis", f"advisor_{stamp}.log"))
    if args.replay:
        source = replay(args.replay)
    else:
        source = NetWatcher(args.port, record_dir=os.path.join("debug", "netlog", stamp)).events()
    try:
        for path, request, response in source:
            advisor.feed(path, request, response)
    except KeyboardInterrupt:
        print("\n⏹️ Berhenti.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
