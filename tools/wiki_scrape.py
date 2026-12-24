"""Fetch gbf.wiki Cargo tables (characters, summons, weapons, ...) into local JSON.

Usage (from the repo root):
    python tools/wiki_scrape.py
    python tools/wiki_scrape.py --tables characters summons
    python tools/wiki_scrape.py --tables characters --images --element fire

Output: docs/solomonis/data/wiki/<table>.json  (+ images/<table>/<id>.jpg with --images)
Polite by design: 1 request per --delay seconds, descriptive User-Agent, resumable images.
Stdlib only (no pip install needed).
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://gbf.wiki/api.php"
FILE_REDIRECT = "https://gbf.wiki/Special:Redirect/file/"
USER_AGENT = "gbf-tani-data/1.0 (personal bot research; low rate)"
PAGE_SIZE = 500  # Cargo API max rows per request
DEFAULT_TABLES = ["characters", "summons", "weapons"]

# Square portrait file name per table; {id} is the game asset id.
IMAGE_PATTERNS = {
    "characters": "Npc_s_{id}_01.jpg",
    "summons": "Summon_s_{id}.jpg",
    "weapons": "Weapon_s_{id}.jpg",
}

OUT_DIR = Path("docs/solomonis/data/wiki")


def http_get(url: str, delay: float, retries: int = 3) -> bytes:
    """GET with rate limit and simple backoff. Raises on final failure."""
    for attempt in range(1, retries + 1):
        time.sleep(delay)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code in (404, 403) or attempt == retries:
                raise
        except urllib.error.URLError:
            if attempt == retries:
                raise
        time.sleep(delay * attempt * 2)
    raise RuntimeError("unreachable")


def api(params: dict, delay: float) -> dict:
    params = {**params, "format": "json"}
    raw = http_get(API + "?" + urllib.parse.urlencode(params), delay)
    data = json.loads(raw)
    if "error" in data:
        raise RuntimeError(data["error"].get("info", str(data["error"])))
    return data


def table_fields(table: str, delay: float) -> list[str]:
    """Ask Cargo which fields the table has, so nothing is guessed."""
    data = api({"action": "cargofields", "table": table}, delay)
    return list(data["cargofields"].keys())


def fetch_table(table: str, delay: float) -> list[dict]:
    # Cargo API forbids aliases starting with "_", so _pageName is exposed as "page".
    fields = ["_pageName=page"] + table_fields(table, delay)
    rows: list[dict] = []
    offset = 0
    while True:
        data = api(
            {
                "action": "cargoquery",
                "tables": table,
                "fields": ",".join(fields),
                "limit": PAGE_SIZE,
                "offset": offset,
            },
            delay,
        )
        batch = [item["title"] for item in data.get("cargoquery", [])]
        rows.extend(batch)
        print(f"  {table}: {len(rows)} rows", flush=True)
        if len(batch) < PAGE_SIZE:
            return rows
        offset += PAGE_SIZE


def download_images(table: str, rows: list[dict], element: str | None, delay: float) -> None:
    pattern = IMAGE_PATTERNS.get(table)
    if not pattern:
        print(f"  no image pattern for {table}, skipped")
        return
    img_dir = OUT_DIR / "images" / table
    img_dir.mkdir(parents=True, exist_ok=True)
    missing: list[str] = []
    for row in rows:
        if element and str(row.get("element", "")).lower() != element.lower():
            continue
        asset_id = str(row.get("id", "")).strip()
        if not asset_id.isdigit():
            continue
        target = img_dir / f"{asset_id}.jpg"
        if target.exists():  # resumable
            continue
        url = FILE_REDIRECT + urllib.parse.quote(pattern.format(id=asset_id))
        try:
            target.write_bytes(http_get(url, delay))
        except urllib.error.HTTPError as e:
            missing.append(f"{asset_id}\t{row.get('page', '')}\tHTTP {e.code}")
    if missing:
        (img_dir / "_missing.txt").write_text("\n".join(missing), encoding="utf-8")
    print(f"  images done, missing: {len(missing)}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tables", nargs="+", default=DEFAULT_TABLES)
    ap.add_argument("--images", action="store_true", help="also download square icons")
    ap.add_argument("--element", help="images only for this element, e.g. fire")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for table in args.tables:
        print(f"[{table}]")
        try:
            rows = fetch_table(table, args.delay)
        except Exception as e:  # keep going with the other tables
            print(f"  FAILED: {e}")
            continue
        out = OUT_DIR / f"{table}.json"
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  saved {out} ({len(rows)} rows)")
        if args.images:
            download_images(table, rows, args.element, args.delay)
    return 0


if __name__ == "__main__":
    sys.exit(main())
