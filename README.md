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

Then create your own `config.json` from the example:

```bash
cp config.example.json config.json
```

## Setup (before the first run)

The bot recognises the game by comparing the screen with reference images in `assets/`.
Those images were captured with the setup below — if yours differs, the bot won't find
the buttons.

### Game

- In the game settings, set **Window Size** to **Medium**.

  ![Window Size set to Medium](docs/window_size_medium.png)

### Browser

- Use the browser's **dark theme**. The bookmarks bar in the reference images is dark.
- Show the **bookmarks bar** and add a bookmark named exactly **`R`** that opens the page the
  bot should work from. The bot clicks `R` to reset after every battle and whenever it gets lost.
  - **Finder mode** (`"finder": true`): the raid **Backup Requests** page. The bot switches to the
    Finder tab by itself.
  - **Solo mode** (`"finder": false`): the **summon selection** page of the quest you want to farm
    (the page with *Auto Select* and the *OK* button).

  ![Bookmark named R on a dark bookmarks bar](docs/bookmark_r.png)

- Any browser works (Chrome, Iron, …). The game tab must be the active tab and must not be
  covered by another window.
- **Multiple accounts:** do this for every browser window (dark theme + its own `R` bookmark).

### Screen

- If the bot still doesn't detect anything, set the Windows display resolution to
  **1920 × 1080**.

## Configuration

| File | Purpose |
|------|---------|
| `config.json` | Which raid to run and how (see below) |
| `data.json` | State definitions and their associated reference images |
| `assets/` | Reference images used for template matching |

### `config.json`

```json
{
    "raid_id": 163,
    "finder": false,

    "full_auto": true,
    "fast_refresh": false,

    "accounts": 1,

    "timer": true,
    "timer_seconds": "1 * 60 * 60",
    "humanizer": true
}
```

| Group | Key | Value | Meaning                                                                                                                                                                                    |
|-------|-----|-------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Raid | `raid_id` | number or list | Raid `id` from `data.json`. Multi-account: one per account, e.g. `[118, 119, 120]` (see below)                                                                                             |
| Raid | `finder` | `true` / `false` | `true` = join raids from the Finder tab, `false` = solo / repeating quest like box event                                                                                                   |
| Battle | `full_auto` | `true` / `false` | `true` = full auto, `false` = run the steps in `manual.json` (start from `example.json`)                                                                                                   |
| Battle | `fast_refresh` | `true` / `false` | Full auto only. `true` = press back 0.5–1 s after pressing auto, without waiting for the attack button to disappear (faster for setups with long skill animations). Ignored in manual mode |
| Accounts | `accounts` | number ≥ 1 | How many game accounts to run at once (see [Multiple accounts](#multiple-accounts))                                                                                                        |
| Session | `timer` | `true` / `false` | `true` = stop automatically after `timer_seconds` of running time, `false` = run until stopped manually                                                                                    |
| Session | `timer_seconds` | number or `"a * b * c"` | Running time in seconds when `timer` is `true`, e.g. `3600` or `"1 * 60 * 60"` (1 hour)                                                                                                    |
| Session | `humanizer` | `true` / `false` | `true` = run 30–60 min, rest 30–60 min, repeat (random each time)                                                                                                                          |

`finder`, `full_auto`, `fast_refresh`, `accounts`, `timer` and `humanizer` must be written without quotes. JSON cannot hold a formula,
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

### Common setups

Only the keys that matter are shown; keep the rest of `config.json` as it is.

| I want to… | In `config.json` |
|------------|------------------|
| Farm a solo quest on full auto | `"finder": false`, `"full_auto": true` — `R` = the quest's summon selection page |
| Join raids from the Finder tab | `"finder": true`, `"raid_id": 163` — `R` = Backup Requests page |
| Find a raid's id | look up its `"id"` in `data.json` |
| Use my own skill rotation | `"full_auto": false` and put the steps in `manual.json` (copy `example.json`) |
| Skip long skill animations | `"full_auto": true`, `"fast_refresh": true` |
| Run 2 accounts on different raids | `"accounts": 2`, `"raid_id": [118, 119]` |
| Stop after 3 hours of running | `"timer": true`, `"timer_seconds": "3 * 60 * 60"` |
| Run unattended for a long time | `"humanizer": true` |

### Troubleshooting

| Problem | Check |
|---------|-------|
| The bot doesn't find any button | Window Size = Medium, dark theme, `R` bookmark visible, game tab active and not covered, resolution 1920 × 1080 |
| It keeps resetting to the bookmark | `R` opens the wrong page for the mode (see [Browser](#browser)) |
| `config.json minta N akun, tapi ketemu M jendela` | Number of open game windows ≠ `accounts`; the message lists the windows it found — close or minimise the extra ones |
| `config.json: "…" harus …` | That key in `config.json` is missing or has the wrong format; the message says what is expected |

## Project structure

```
gbf-tani/
├── main.py                  # entry point (single or multi-account loop + optional timer)
├── config.json              # bot settings (copy from config.example.json)
├── data.json                # raid list + reference image per raid
├── manual.json              # step list for manual mode
├── assets/                  # reference images (buttons, pages, party, raids)
└── gbf_tani/
    ├── config.py            # loads config.json + data.json
    ├── assets.py            # every reference-image path in one place
    ├── session.py           # start time, run time, captcha stop (prints GMT+7 time + run time)
    ├── context.py           # per-account context: window region, mouse lock, account state
    ├── windows.py           # finds the game browser windows (multi-account)
    ├── log.py               # print with [Akun N] prefix in multi-account mode
    ├── humanizer.py         # random work / rest sessions
    ├── raids.py             # raid of the current account (per-account raid_id)
    ├── vision/              # low level, knows nothing about the game
    │   ├── capture.py       # screenshot
    │   ├── matcher.py       # template matching
    │   └── mouse.py         # clicking
    ├── game/                # game-specific actions
    │   ├── buttons.py       # reload, bookmark, auto, OK, quick summon, wait for auto
    │   ├── popups.py        # raid popups, pending battle, captcha, result, summon select
    │   └── party.py         # skills & summons (pixel offsets)
    └── flows/               # bot flows
        ├── navigator.py     # check_tab: routing per mode
        ├── finder.py        # find & join a raid
        ├── battle.py        # handle_battle + full auto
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
