# Screen-State Automation Framework

A Python framework for automating repetitive UI sequences in applications that expose no API.
It determines the current screen state by matching reference images against live screen captures
with OpenCV, then dispatches the corresponding input actions through PyAutoGUI.

Originally built to automate repetitive sequences in a browser game, but the state-detection
engine is deliberately game-agnostic — the behaviour is defined entirely by configuration and
reference images, not by code.

---

## How it works

The core loop is a simple state machine driven by computer vision rather than by an API:

1. **Capture** — a screenshot of the target region is taken.
2. **Match** — OpenCV `matchTemplate` compares that capture against a set of reference images
   in `assets/`, each representing a known UI state.
3. **Resolve** — the highest-confidence match above the configured threshold becomes the
   current state. If nothing clears the threshold, the loop waits rather than guessing.
4. **Act** — the action mapped to that state in `config.json` is dispatched via PyAutoGUI.
5. **Repeat** — with a randomised delay, so timing is not perfectly uniform.

Because state is derived from what is actually on screen rather than from an assumed sequence,
the loop recovers from unexpected screens instead of blindly continuing.

---

## Design notes

**Configuration over code.** Reference images, thresholds, coordinates and action sequences all
live in `config.json` and `data.json`. Adapting the tool to a different application means
replacing images and editing configuration — the engine itself is untouched.

**Separated concerns.** State detection, action dispatch and configuration loading are separate
modules, so the matching strategy can be changed without rewriting the action layer.

**Fail-safe by default.** Two safeguards are built in:

- **Auto-termination** — the process exits automatically after a configured duration, so an
  unattended run cannot continue indefinitely.
- **PyAutoGUI failsafe** — moving the cursor to a screen corner aborts execution immediately.

---

## Requirements

- Python **3.12.10**
- pip (bundled with the Python installer)

## Installation

```bash
git clone https://github.com/Falllll/gbf-tani.git
cd gbf-tani
pip install -r requirements.txt
```

Run it again after every update (`git pull`) — new versions may add packages
(e.g. `websocket-client` for [background mode](#background-mode-background-true)).

Then create your own `config.json` from the example (or let the GUI create it — see [GUI](#gui)):

```bash
cp config.example.json config.json
```

## Setup (before the first run)

The bot recognises the game by comparing the screen with reference images in `assets/`.
Those images were captured with the setup below — if yours differs, the bot won't find
the buttons.

### Game

- In the game settings, set **Window Size** to **Medium**. Only Medium is supported for now —
  Small and Large will come later. This applies to every mode, background included.

  ![Window Size set to Medium](docs/window_size_medium.png)

### Browser

Normal mode (`"background": false`). For background mode, see [Background mode](#background-mode-background-true) instead.

- Use the browser's **dark theme**. The bookmarks bar in the reference images is dark.
- Show the **bookmarks bar** and add a bookmark named exactly **`R`** that opens the page the
  bot should work from. The bot clicks `R` to reset after every battle and whenever it gets lost.
  The page `R` opens also decides the mode — the bot recognises it by itself, nothing to set in
  `config.json`:
  - **Finder:** the raid **Backup Requests** page. The bot switches to the Finder tab by itself
    and joins the raid in `raid_id`.
  - **Solo:** the **summon selection** page of the quest you want to farm (the page with
    *Auto Select* and the *OK* button).

  ![Bookmark named R on a dark bookmarks bar](docs/bookmark_r.png)

- Any browser works (Chrome, Iron, …). The game tab must be the active tab and must not be
  covered by another window.
- **Multiple accounts:** do this for every browser window (dark theme + its own `R` bookmark).

### Screen

- Normal mode only: if the bot still doesn't detect anything, set the Windows display resolution to
  **1920 × 1080**.

### Background mode (`"background": true`)

With `"background": true` the bot doesn't use your mouse or screen at all: it takes screenshots of
the page and sends clicks straight to the browser through Chrome DevTools. You can keep playing or
using your PC while it runs. It works with any Chromium browser (Chrome, Iron, Edge, Brave — not
Firefox), and different browsers can be mixed.

The browser must be started with a DevTools port, otherwise the bot can't connect to it.

**Easiest:** open the [GUI](#gui), switch on background mode and click **Open** for each account —
it starts the browser with the right port and its own profile, replacing steps 1–2 below.
The manual way:

**1. Make a shortcut per bot account** (once). Right-click the desktop → New → Shortcut, and paste:

```
"C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="D:\gbf-bot\akun1" --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --disable-background-timer-throttling
```

- Account 1 uses port `9222`, account 2 `9223`, account 3 `9224`, and so on. The port decides the
  account number, not where the window is on screen.
- Each account needs its own `--user-data-dir` folder (`akun1`, `akun2`, …).
- For another browser, replace the `chrome.exe` path with that browser's `.exe` (e.g. `iron.exe`).
  To find it: right-click the browser's usual shortcut → Properties → **Target**.
- **Or reuse the shortcut you already use:** right-click it → Properties, and at the end of
  **Target** (after the closing quote, with a space) add
  `--remote-debugging-port=9222 --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --disable-background-timer-throttling`.
  Close **every** window of that browser before opening it with the new shortcut — if one is still
  running, the new window joins it and the port stays closed.
- Recent Chrome versions only open the port with a separate profile, so keep `--user-data-dir`
  if the bot says `ga ada browser di port …` even though the browser is open.

**2. First time only:** open the shortcut, log in to Granblue Fantasy in that window, and set
**Window Size** to **Medium**. The window remembers this next time.

**3. Every run:**

1. Open every bot account with its shortcut and go to the page in its `bookmark_url`.
2. Set `"background": true`, `"accounts"` and `"bookmark_url"` in `config.json`. As with `R`,
   the page decides the mode: `https://game.granbluefantasy.jp/#quest/assist` (Backup Requests)
   = finder, a quest's summon selection page = solo.
3. Run `python main.py`. The bot lists every browser it connected to:

   ```
   🌐 Akun 1: browser port 9222 — Granblue Fantasy → raid finder 118 (Grimnir)
   🌐 Akun 2: browser port 9223 — Granblue Fantasy → raid finder 119 (Metatron)
   ```

**Running only some accounts:** put the account numbers in a list. `"accounts": [3]` runs only
account 3 (port `9224`); `"accounts": [1, 3]` runs accounts 1 and 3. Each account still uses its own
entry in `raid_id` and `bookmark_url` (the 3rd one for account 3, or the last one if the list is
shorter), so you don't need to change the shortcuts or the other lists.

Rules for the bot windows:

- **Don't minimise them.** They can be behind other windows, on another monitor, anywhere.
- The game tab must be the active tab in its window, one game tab per window.
- The account you're playing yourself can't be botted at the same time.
- No `R` bookmark, dark theme or 1920 × 1080 resolution is needed in this mode.
- Stop the bot with **Ctrl+C** (moving the mouse to a corner doesn't stop it here).

## Configuration

| File | Purpose |
|------|---------|
| `config.json` | Which raid to run and how (see below) |
| `data.json` | State definitions and their associated reference images |
| `assets/` | Reference images used for template matching |

### `config.json`

```json
{
    "mode": "raid",
    "raid_id": 163,

    "full_auto": true,
    "fast_refresh": false,
    "revive_finder": true,
    "hp_priority": "any",

    "accounts": 1,
    "background": false,
    "bookmark_url": "https://game.granbluefantasy.jp/#quest/assist",

    "timer": true,
    "timer_seconds": "1 * 60 * 60",
    "humanizer": true
}
```

| Group | Key | Value | Meaning                                                                                                                                                                                    |
|-------|-----|-------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Mode | `mode` | `"raid"` / `"fate"` / `"skyscope"` | Optional (default `"raid"`). `"fate"` = clear Fate Episodes instead of raids (see [Fate Episodes](#fate-episodes-mode-fate)). `"skyscope"` = a queue of finder raids per account (see [Skyscope](#skyscope-mode-skyscope)) |
| Mode | `skyscope` | object | Skyscope only: the queue per account, e.g. `{"1": [{"raid": 163, "runs": 20}, {"raid": 101, "runs": 10}]}` |
| Raid | `raid_id` | number or list | Raid `id` from `data.json`, joined when the page is Backup Requests (finder). Must exist in `data.json` even if you only farm solo. Multi-account: one per account, e.g. `[118, 119, 120]` (see below) |
| Battle | `full_auto` | `true` / `false` | `true` = full auto, `false` = run the steps in `manual.json` (start from `example.json`)                                                                                                   |
| Battle | `fast_refresh` | `true` / `false` | Full auto only. `true` = press back 0.5–1 s after pressing auto, without waiting for the attack button to disappear (faster for setups with long skill animations). Ignored in manual mode |
| Battle | `revive_finder` | `true` / `false` | Full auto only, optional (default `true`). `false` = on party wipe in a finder raid, leave and go back to `R` instead of reviving. Solo always revives |
| Battle | `hp_priority` | `"any"` / `"most"` / `"least"` | Finder raids only, optional (default `"any"`). `"most"` / `"least"` = join the raid on screen with the most / least HP left (see [Raid HP priority](#raid-hp-priority)) |
| Accounts | `accounts` | number or list | How many accounts to run: `3` = accounts 1, 2 and 3. Background mode only: a list of account numbers runs just those, e.g. `[3]` or `[1, 3]` (see [Multiple accounts](#multiple-accounts) and [Background mode](#background-mode-background-true)) |
| Accounts | `background` | `true` / `false` | `true` = control the browsers through DevTools so you can keep using your mouse and screen (see [Background mode](#background-mode-background-true)), `false` = control the real mouse and screen |
| Accounts | `bookmark_url` | URL or list | Background mode only: replaces the `R` bookmark. The URL of the page `R` would open, one per account (`["url1", "url2"]`); if the list is shorter than `accounts`, the remaining accounts use the last one |
| Session | `timer` | `true` / `false` | `true` = stop automatically after `timer_seconds` of running time, `false` = run until stopped manually                                                                                    |
| Session | `timer_seconds` | number or `"a * b * c"` | Running time in seconds when `timer` is `true`, e.g. `3600` or `"1 * 60 * 60"` (1 hour)                                                                                                    |
| Session | `humanizer` | `true` / `false` | `true` = run 30–60 min, rest 30–60 min, repeat (random each time)                                                                                                                          |

`full_auto`, `fast_refresh`, `accounts`, `background`, `timer` and `humanizer` must be written without quotes. JSON cannot hold a formula,
so a calculated `timer_seconds` must be quoted (`"1 * 60 * 60"`); only numbers and `*` are
accepted. If any key is missing or invalid, the bot stops at startup and says which key is wrong.

### Run counter

Every finished battle prints `🔁 Run ke-N selesai` (with `[Akun N]` in multi-account mode).
When the bot stops — timer, captcha, all accounts stopped, or Ctrl+C — it prints a summary:

```
📊 Total run: Akun 1 = 18, Akun 2 = 24 (total 42)
⏱️ Total run time: 00:16:14
```

In multi-account mode an account stopped by a captcha also prints its own total right away.

### Humanizer

With `"humanizer": true` the bot works in sessions like a person would: it runs for a random
30–60 minutes, rests for a random 30–60 minutes, and repeats. A rest only starts between rounds,
never in the middle of a battle. With multiple accounts, all accounts rest at the same time.
The timer only counts time the bot is actually running; rests are not counted. For example,
with a 1-hour timer: run 45 min → rest 30 min → run the remaining 15 min → stop.
The ranges are constants at the top of `gbf_tani/humanizer.py`.

### Revive on party wipe

Full auto only. When the whole party is down (all 4 party slots show `EMPTY`), the bot revives
instead of leaving the battle:

1. Clicks **Reload** (or **Back**) so the game offers a revive.
2. **Salute** → OK → OK → Reload, or **Rejoin** → OK → Reload.
3. Checks the party is really back. If it is still wiped (some raids show **Rejoin** but no
   longer allow a revive), it leaves instead of trying again forever.
4. Carries on with the battle.

There is no limit: the bot revives as long as the game offers Salute or Rejoin (some raids allow
it only once). When neither shows up, it goes back to `R` / `bookmark_url` like before.
Manual mode (`"full_auto": false`) does not revive. To never revive in finder raids, set
`"revive_finder": false` (GUI: **Revive in finder**).

The **Processing — "Waiting for last turn to be processed"** popup (shows up when back is pressed
too early) is handled in full auto: the bot presses **OK** and then **Reload** (not Back).

### Fate Episodes (`"mode": "fate"`)

Clears Fate Episodes on its own, one after another, from `https://game.granbluefantasy.jp/#quest/fate`.
In the GUI pick **Fate Episodes** in the mode bar.

- Only episodes with one of these reward icons: **Reward** (crystal), **Stats Boost**, **Skill**,
  **Lvl Cap +1**. Everything else is left alone.
- **Background mode** opens the Fate page by itself. **Mouse mode**: bookmark `R` must open
  `https://game.granbluefantasy.jp/#quest/fate`.
- The bot reads the screen each time and presses what fits, so episodes with any number of
  chapters, with or without battles, all work:

| On screen | The bot presses |
|-----------|-----------------|
| Fate Episodes list | the top card with an allowed icon (scrolls down, then page 2…5) |
| "There's no battle in this … quest" / "Use … AP to start this quest?" | OK |
| Story | SKIP, then Skip in the Summary popup |
| Select a Summon | the top summon |
| Party with your own characters | Auto Select → Add → OK, then OK |
| Other popups (Quest Details, …) | OK |
| Battle | Auto until it turns on; when the Attack button disappears → Reload (not Back) |
| "Continue playing?" | OK |
| QUEST RESULTS | back to the Fate page |
| Completion Loot | OK, back to the Fate page |

- **"…reading through the following side story"** with a **Spoil Me** box: the bot ticks it and
  presses **Play**, then carries on as usual.
- **Lost a battle** (all party slots `EMPTY`) or the side-story popup **without** Spoil Me
  (the episode needs a side story first): the bot presses Close and leaves that episode for the rest of the session
  and saves its title to the `fate_manual` folder, so you know which ones to do yourself.
- The list has pages. The bot scrolls each page, then presses the next page number (2, 3, …) —
  up to page 5. Finished episodes drop off the list (later ones move up) and the Fate page always
  opens on page 1, so the bot jumps straight to the page where it last found an episode.
- When pages 1–5 (or the last page) have no allowed episode left, that account stops. AP is not
  checked — the game refills it.

### Finder slots (1st–4th)

The Finder tab only shows backup requests from the active slot, and the slots are set in
**Settings**. Before searching, the bot makes sure the raid is in a slot and that slot is active:

1. Slot pictures hidden (**▲**) → press it so the raid pictures show.
2. Raid in 1st–4th → press that slot.
3. Not in any slot → **Settings** → **Standard** / **Impossible** tab (`type` in `data.json`) → tile
   number `tile` (counted from the top left) → pick the raid (scrolls if needed) → **OK** → **Close**.
   The raid goes into the slot that is selected in Set Filters. Raid not in the list / OK does not
   show up → the raid is not unlocked on that account, and that account stops.
4. Back in Finder → check the pictures again → press the right slot.

The slot is remembered, so the full check runs once per raid. Pictures per raid:
`assets/raids/thumb/<id>.png` (cut from the "Select a raid battle" list). A raid without one is
searched in the active slot, like before.

When the raid is not found, the bot also checks where it is: on the **Recent** tab → press
**Finder**; a popup covers the page (e.g. an item next to **Back** got pressed) → **Reload**. A raid half hidden by the
bottom bar is only clicked on its visible part.

### Raid HP priority

`"hp_priority"` (GUI: **Battle** → **Raid HP priority**) picks which raid to join when the Finder
list shows more than one. It works in Raid & Quest and Skyscope, with background mode on or off.

- `"any"` (**Any**): the raid whose picture matches best, whatever its HP.
- `"most"` (**Most HP**) / `"least"` (**Least HP**): the bot reads the red HP bar of every raid on
  screen and joins the one with the most / least HP left. Same HP → the top one.

Only raids visible on screen are compared, the bot does not scroll the list. If no HP bar can be
read, it picks like `"any"`.

### Skyscope (`"mode": "skyscope"`)

A queue of finder raids per account: e.g. account 1 runs Agastia ×20, then Proto Bahamut ×10,
then stops. In the GUI pick **Skyscope** and add raids per account with **+ Add raid**.

```json
"mode": "skyscope",
"skyscope": {
    "1": [{"raid": 163, "runs": 20}, {"raid": 101, "runs": 10}],
    "2": [{"raid": 176, "runs": 15}]
}
```

- Every finished finder battle counts as 1 run of the raid at the top of the queue.
- When a raid reaches its runs, the bot switches the Finder slot to the next raid (see
  [Finder slots](#finder-slots-1st4th)).
- When the queue is done, that account stops. `R` / `bookmark_url` must open Backup Requests.

### Manual mode (`manual.json`)

With `"full_auto": false` the bot runs the steps in `manual.json` from top to bottom every battle
(or build them in the GUI's step editor):

```json
{
  "refresh": true,
  "steps": [
    {"action": "use_skill", "target": "1st", "skill_index": 2},
    {"action": "use_skill", "target": "3rd", "skill_index": 3, "ally": 4},
    {"action": "use_skill", "target": "3rd", "skill_index": 1, "ally": [2, 5]},
    {"action": "select_summon"},
    {"action": "use_summon", "summon_index": 6},
    {"action": "attack"}
  ]
}
```

| `action` | Fields |
|----------|--------|
| `use_skill` | `target`: `1st`–`4th` (whose skill), `skill_index`: 1–4. Opens that character's skill panel by itself when it isn't open yet. Optional `ally` (below) |
| `select_summon` | — opens the summon menu |
| `use_summon` | `summon_index`: 1–6 from the left |
| `quick_summon`, `attack`, `auto` | — |

`"refresh": true` clicks Reload after each action. Older files with `select_character` steps still
work (the step just opens that character's panel); the GUI editor drops them because `use_skill`
does it already.

**`ally`** — for skills that open the *Select a Character* popup: the character to target, numbered
as in the popup (top row 1 2 3, bottom row 4 5 6 — the party order). One target: `"ally": 4`;
two targets: `"ally": [2, 5]`, picked in that order. Leave it out for skills without the popup.

### Multiple accounts

With `"accounts": 2` (or more), each account runs in its own browser window and the bot
handles all of them at the same time, following the same flow as a single account.

- Open one browser window per account (e.g. one Chrome profile per account). The active tab
  of each window must be the game tab, titled `Granblue Fantasy`.
- Windows can be placed anywhere, with any size, as long as no other window covers them.
- Window positions are read once at startup and numbered from left to right: the leftmost
  window is account 1. Don't move the windows while the bot is running.
- Log lines are prefixed with the account, e.g. `[Akun 2] ✅ Raid ditemukan`.
- Each account can farm a different raid: `"raid_id": [118, 119, 120]` → account 1 = 118,
  account 2 = 119, account 3 = 120. If the list is shorter than `accounts`, the remaining accounts
  use the last raid (`[118, 119]` with 3 accounts → 118, 119, 119). A single number
  (`"raid_id": 163`) means every account farms the same raid. Extra raids are ignored with a warning.
- A captcha only stops the account that got it; the other accounts keep running.
- With `"accounts": 1` the bot uses the whole screen exactly as before.

Reference images must be captured at the same resolution and scaling as the target application.
Template matching is not scale-invariant, so a mismatched display scale is the most common
cause of failed detection.

## Usage

1. Open the game and go to your `R` bookmark page (see [Setup](#setup-before-the-first-run)).
2. Set up `config.json` (see [Configuration](#configuration) and the recipes below).
3. Run:

   ```bash
   python main.py
   ```

4. The bot stops by itself when the timer runs out (if `timer` is `true`) or when a captcha
   appears. To stop it yourself, press **Ctrl+C** in the terminal, or move the mouse to a corner
   of the screen (PyAutoGUI failsafe). A run summary is printed when it stops.

### GUI

```bash
python gui.py
```

One window, dark navy theme, in English:

- **Mode** — *Raid & Quest* (everything below) or *Solomonis Evoking* (coming soon).
- **Accounts** — background mode switch, number of accounts and, in background mode, which ones
  run (buttons 1–8). One card per running account: raid (searchable list from `data.json`) and,
  in background mode, browser, page (`bookmark_url`), a live badge (*Connected* / *No GBF tab* /
  *Not open*) and **Open**. Browser choices: your own shortcuts that use
  `--remote-debugging-port` (picked automatically by port: 9222 → account 1, …, opened as they
  are, so profile and login stay), or an installed Chrome / Edge / Brave / Iron with a new bot
  profile in `profiles\akunN`, or any `.exe`. If the port is already open nothing new is opened.
- **Battle** — full auto, fast refresh, timer (hours), humanizer. With full auto off, a **manual
  step editor** appears (use skill + optional target, summon, attack, auto…); saving writes
  `manual.json`.
- **Setup** — short setup guide and **Run check** (files, config, game windows and bookmark `R`,
  or a browser with a GBF tab on every port). Nothing gets clicked.
- **Bot log** (right) — live log and runs per account. **Start** saves `config.json` first;
  **Stop** works like Ctrl+C, so the run summary is still printed.

The bot itself runs as a separate process with exactly the same flow as `python main.py`.

### Bundle for friends (no Python needed)

```powershell
.\build.ps1
```

Builds `dist\GBF-TANI\` and `dist\GBF-TANI.zip` with PyInstaller. The receiver unzips it and
opens `GBF-TANI.exe` (the GUI). `assets\`, `data.json`, `manual.json` and `config.example.json`
sit next to the `.exe` so they can still be edited; your own `config.json` is not included.
Rebuilding is safe: your settings and data in `dist\GBF-TANI\` (`config.json`, `manual.json`,
browser choices, Solomonis setups, profiles) are kept, and the zip always gets the sample
settings. Close `GBF-TANI.exe` before building.
Some antivirus programs flag bundled automation tools — the receiver may need to allow it.

### Common setups

Only the keys that matter are shown; keep the rest of `config.json` as it is.

| I want to… | In `config.json` |
|------------|------------------|
| Farm a solo quest on full auto | `"full_auto": true` — `R` = the quest's summon selection page |
| Join raids from the Finder tab | `"raid_id": 163` — `R` = Backup Requests page |
| Account 1 joins raids, account 2 farms solo | point each account's `R` (or `bookmark_url`) at its own page — the mode follows the page |
| Find a raid's id | look up its `"id"` in `data.json` |
| Use my own skill rotation | `"full_auto": false` and put the steps in `manual.json` (copy `example.json`) — or use the step editor in the GUI |
| Skip long skill animations | `"full_auto": true`, `"fast_refresh": true` |
| Leave finder raids on party wipe (no revive) | `"revive_finder": false` |
| Join the raid with the most HP left first | `"hp_priority": "most"` |
| Clear Fate Episodes | `"mode": "fate"` — mouse mode: `R` = `#quest/fate` |
| Farm raid A ×20 then raid B ×10, then stop | `"mode": "skyscope"` + `"skyscope"` queue |
| Run 2 accounts on different raids | `"accounts": 2`, `"raid_id": [118, 119]` |
| Bot only account 3 (background) | `"background": true`, `"accounts": [3]` |
| Stop after 3 hours of running | `"timer": true`, `"timer_seconds": "3 * 60 * 60"` |
| Run unattended for a long time | `"humanizer": true` |
| Bot while I keep using my PC | `"background": true` + a browser shortcut per account (see [Background mode](#background-mode-background-true)) |

### Troubleshooting

| Problem | Check |
|---------|-------|
| The bot doesn't find any button | Window Size = Medium, dark theme, `R` bookmark visible, game tab active and not covered, resolution 1920 × 1080 |
| It keeps resetting to the bookmark | `R` opens the wrong page for the mode (see [Browser](#browser)) |
| `Akun N: ga ada browser di port …` | Background mode: that account's browser isn't open, or was opened without its shortcut (`--remote-debugging-port`) |
| `browser di port … jalan, tapi ga ada tab granbluefantasy.jp` | Background mode: open the game in that browser |
| `browser di port … ga merespons` | Background mode: the bot window was minimised, or the game tab isn't the active tab |
| `config.json minta N akun, tapi ketemu M jendela` | Number of open game windows ≠ `accounts`; the message lists the windows it found — close or minimise the extra ones |
| `config.json: "…" harus …` | That key in `config.json` is missing or has the wrong format; the message says what is expected |

## Project structure

```
gbf-tani/
├── main.py                  # entry point (single or multi-account loop + optional timer)
├── gui.py                   # GUI entry point (also the .exe); `--bot` runs the bot without GUI
├── build.ps1                # builds the shareable bundle (PyInstaller)
├── config.json              # bot settings (copy from config.example.json)
├── data.json                # raid list + reference image per raid (+ Settings tab "type" & "tile")
├── manual.json              # step list for manual mode
├── assets/                  # reference images (buttons, pages, party, raids)
└── gbf_tani/
    ├── config.py            # loads config.json + data.json
    ├── assets.py            # every reference-image path in one place
    ├── session.py           # start time, run time, captcha stop (prints GMT+7 time + run time)
    ├── cdp.py               # background mode: screenshots & clicks through browser DevTools
    ├── context.py           # per-account context: window region, mouse lock, account state
    ├── windows.py           # finds the game browser windows (multi-account)
    ├── log.py               # print with [Akun N] prefix in multi-account mode
    ├── humanizer.py         # random work / rest sessions
    ├── raids.py             # raid of the current account (per-account raid_id / Skyscope queue)
    ├── skyscope.py          # Skyscope queue per account: runs per raid, next raid, done
    ├── vision/              # low level, knows nothing about the game
    │   ├── capture.py       # screenshot
    │   ├── matcher.py       # template matching
    │   └── mouse.py         # clicking
    ├── game/                # game-specific actions
    │   ├── buttons.py       # reload, bookmark, auto, OK, quick summon, wait for auto
    │   ├── popups.py        # raid popups, pending battle, captcha, result, summon select
    │   └── party.py         # skills & summons (pixel offsets)
    ├── gui/                 # GUI (CustomTkinter)
    │   ├── app.py           # main window: modes, Accounts / Battle / Setup + log
    │   ├── theme.py         # colours and styled widgets
    │   ├── widgets.py       # searchable picker (raid list)
    │   ├── model.py         # config.json ⇄ form, log → run count per account
    │   ├── runner.py        # runs the bot as a separate process, Start / Stop
    │   ├── browsers.py      # your DevTools shortcuts + installed browsers, opens one per account
    │   └── checks.py        # setup guide + checks
    └── flows/               # bot flows
        ├── navigator.py     # check_tab: detects the page (finder / solo / battle) and routes
        ├── finder.py        # find & join a raid
        ├── finder_page.py   # back to a clean Finder tab: Recent → Finder, popup → reload
        ├── raid_hp.py       # pick the raid row by HP bar (most / least HP)
        ├── finder_filter.py # put the raid in a Finder slot (Settings) and make it active
        ├── battle.py        # handle_battle + full auto
        ├── revive.py        # party wipe → Salute / Rejoin revive (full auto)
        ├── fate.py          # Fate Episodes: screen → button, picks episodes by reward icon
        ├── manual.py        # manual mode driven by manual.json
        └── pending_battle.py
```

---

## Limitations

- Template matching is sensitive to resolution, DPI scaling and colour profile changes.
- The tool controls the real cursor and keyboard, so it requires an active, unobstructed display.
- No OCR — states must be distinguishable by image, not by text content.

## Disclaimer

This project was written as a personal exercise in computer vision and automation design.
Automating third-party software may conflict with that software's terms of service. Anyone
using or adapting this code is responsible for ensuring their use complies with the terms of
the application they are automating. It is provided for educational purposes, without warranty.

## License

MIT
