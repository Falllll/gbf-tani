# Solomonis research notes — Evoking Solomonis / Allotropic Microcosm
Runs 1–3 on 24 Dec 2026, account 1, Iron CDP port 9222, Medium window (page 638×910), Fraux (fire).
Rules marked **(Faldi)** came from Faldi. Per-run decisions: run2_log.md, run3_log.md.

---------------------------------------------------------------------------------------------------
## 1. Pages and flow
- Top page `#arcarum3`: data in `Game.view.rawResponseData.option` (aap / max_aap, dungeon_list, last_used_deck_id).
  A run costs 100 AAP (auto refills). Allotropic (190,510) → party screen OK (409,780) → loading is long.
- Run start: "Blank Guidebook" inheritance page (`#arcarum3/book`): pick 1 book from the previous run, Confirm (304,800).
- Map `#arcarum3/dungeon` · battle `#raid/<id>` · result `#result/<id>` · run end `#arcarum3/dungeon_result`.
- Expedition Ended page: "Explore Again" (198,718) restarts the same dungeon; "Evoking Solomonis" (409,718) → top menu.
- Every battle in/out is a full page load (in-page JS hooks are lost).

## 2. Map data (read data, not pictures)
`Game.view.rawResponseData.option.dungeon` — only fresh right after a map page load:
**after any event/battle, reload `#arcarum3/dungeon` before reading it.**
- `current_node_id, total_turn, possession_arcarum3_dungeon_point` (coins), `dungeon_status`, `map_id`, `difficulty`
- `node_list[]`: `node_id, node_type, position_x/y, adjacent_node_ids, is_visited, is_shrinking, special_incident_id`
- `miasma_info.after`: `is_miasmic, miasma_stop_countdown, level, step, center_position_x/y`
- node_type: 0 empty/cleared, 1 Boss, 2 Battle, 3 Strong Foe, 4 Ruler, 5 Event, 6 Chest, 7 Heal, 8 Shop,
  9 Teleporter, 10 Special (via special_incident_id), 11 Terrifying Foe
- special_incident_id: 8 Floating Castle Researcher · 5/6/7 Floating Castle Portal · 1 Cult Founder · 2/3 Cultist · 4, 9–18 Special Event
- dungeon_status: 2 idle on map · 3 event running · 4/8 after battle/book · 7 just moved to event · 9 run start
- Map ids seen: run 1 = 4, run 2 = 1, run 3 = 3. Node layout, spawns and special events change every run.

## 3. Moving on the map
- Clicking an adjacent node moves at once. Event/battle nodes start immediately. Each move = 1 turn.
- Strong/Terrifying/Boss/Teleporter/Portal nodes show a popup: Remain (198,575) / main action (410,575) / View (304,636).
- **Locating the player:** the camera is not reliably centred (Find Me (517,458) puts the player at varying y).
  Use the marker template `samples/player_marker.png`: player node = match top-left + (11,81).
  Then screen(node) = player + 0.5684·(node_pos − player_pos). One move per screenshot; chaining blind fails.
- Never click while an event/transition is finishing (a click once landed on a Terrifying Foe).
- Hint box: click "Hint" (490,151) to hide it.

## 4. Miasma and phases
- Phase 1: miasma appears around turn 9–11 (white circle = where it stops), countdown ~20. Run 3: centre (1912,673).
- After it stops, `is_shrinking = true` marks nodes inside the miasma. Safe zone = `is_shrinking false`.
- Phase 2 starts around turn 38–42: boss node (type 1) and rulers appear, miasma level 2 with a new centre near the boss,
  countdown ~20 again. All heal nodes can end up inside the miasma → heal before phase 2.
- Battle header "Turns until the miasma arrives: N" → battle turns also count.
- **(Faldi)** Crossing 1–3 miasma nodes is fine, but check party HP each step. To leave miasma: fastest route or a teleporter.
- Cult Founder / Cultists (phase 2 specials) spawned inside the miasma in run 2 → skipped.

## 5. Route planning (Faldi)
1. Floating Castle Researcher first (even at the map edge). If it is far: take the **fastest** route there.
2. It reveals the correct portal. After a fresh map load the real portal keeps node_type 10, fake ones become 0.
   If the portal is far: compare a teleporter vs a new walking route with many events/battles that stays out of the miasma.
3. Otherwise: route with the **most battles and events**, not the shortest. Early run = collect as many books as possible.
4. Never backtrack through cleared/empty nodes when avoidable. Never route back through a used shop (no restock).
5. Shop only when coins ≥ 1000 **and** it is close / on the route.
6. Teleporters come in pairs; don't take one whose partner is in the miasma.
7. Teleport events (e.g. "gap in space" → nearest chest): check the destination first (Map button / data); skip if it lands deep in miasma.
- Bot planner: beam search over node_list, score battles/events/chests high, cleared −1, revisits −3,
  strong/terrifying/ruler only when strong enough; respect the miasma countdown (moves + battle turns).

## 6. Battles
- State: `stage.gGameStatus` (boss.param[].hp/hpmax/name.en, player.param[].hp, turn).
- ATTACK (430,390) · FULL auto toggle (113,420) — yellow = on, brown = off; it does NOT persist and a click can miss → check colour.
- **Animation skip (Faldi):** press ATTACK, wait ~3 s (button gone), reload. If the foe died the reload lands on `#result`.
  Check state after every reload (a 2nd blind ATTACK can land on the result page).
- Result: popups (EXP, "New Extended Mastery Level") → OK (304,434) → Expedition (304,443). Wipe page: Expedition (304,276).
- **Decision rules (Faldi):**
  - HP-1 foes (Death blessing) and any **Lvl 30** foe (even in events, even full HP) → ATTACK + reload.
  - Normal map battles Lvl 50/95/150: if one ATTACK turn removes ≥30% HP → keep ATTACKing; else Lvl 95 = auto 1 turn then ATTACK, Lvl 150 = full auto.
    Measure from the last battle: dmg% = (hp_before − hp_after)/hpmax per turn.
  - Event-battle foes Lvl 50+ (gate, reaper, old woman, …) are tanky → skills / full auto.
  - After Orologia is unsealed: full auto 1 turn → reload → ATTACK, except against hard foes.
  - Poll every turn; stop waiting the moment party HP is all 0.
- Party wipe in any battle = run over.
- Death blessing (from some books/events) makes battle-space foes start at HP 1 — it was active in run 2, not in run 3.

## 7. Bosses (can't be seen before the fight — don't plan around one)
- With a good book set the boss should die in 2–4 turns (Faldi). Record each boss's condition.
### Lvl 120 Infernobringer (331.3M HP) — runs 2 and 3 · `samples/boss_infernobringer_status.png`
- Passive: end of turn with NO ally charge attack → Furious Flames +1 (max 5; ATK/DEF/TA up + plain DMG to all allies) and skill DMG down.
- Singed (max 10): HP loss every turn.
- Need a CA every turn → charge-bar books (40% at start, charge gain, uplift) help; CA Reactivation is weak (once).
- Run 2: lost at t18 (boss 22%). Run 3: lost at t5 (boss 57%) with 3 members at 30–50% HP.

## 8. Guidebook picks
- Book cards at y 270 / 395 / 520 (x 300), Select (303,630), close tap (300,660).
  Tap (300,580) selects card 3 if the book screen is already open — check the screen first.
- **Priority (Faldi):**
  1. Special/economy: crests at battle start, coins per battle/event, "coins + 1 book per battle", etc.
  2. Universal damage: amplify DMG, ATK boost, "elemental DMG treated as superior", amplify MC/SSR (stackable).
  3. Specific: normal attack (hit count, NA amplify, multiattack) > skill > charge attack (last).
  - Gold (yellow) books are good — take them. Turn-cut (cooldown cut) books are always good.
  - **Never** books with a drawback ("50% hit to DMG dealt…", "chance to miss…"), except the miss book when
    "Allies' attacks won't miss" is already owned (combo).
  - Combo: "all allies gain all weapon specialties" + weapon-specialty damage books.
  - Ruler-area books (Forest/Volcanic/Lake ruler +30%): only if fighting that ruler; low value when botting.
- **Inheritance book (Faldi):** coins per event/battle first, else ATK or amplify.

## 9. Allies
- Ally pick: 4×3 grid per page, card 1 (144,244), step 107; swipe » (525,350) — **check every page**; Confirm (408,603).
- "Receive an Effect Instead" (304,673) gives a random book — **not while a member is dead: replace the dead ally** (Faldi).
- **Phase 1 recommendation (Faldi):** take these two allies, any order — portraits in `samples/allies/ally_pick_1.png`
  (red-haired man) and `samples/allies/ally_pick_2.png` (white-haired). Run 3 got both (gate pick row2 col2, reaper pick row1 col1).
  Also good for phase 1: `samples/allies/ally_pick_3.png` (blonde woman, smiling) — take her too.
  Phase-1 main party is enough with: the starter ally next to Fraux + any 2 of these 3 (red-haired, white-haired, blonde).
- If phase-2 allies show up before the phase-1 ones, take them anyway → they go to the sub slots.
- Party swap timing (Faldi): after clearing the FIRST boss, do NOT move the phase-2 allies into the main party yet;
  move them to main only at the LAST boss (phase-2 boss).
  After both joined: move Fraux back to the sub slot (slot 2) via the Party menu (UI steps not mapped yet).
- **Phase 2 (Faldi):** take any of these when offered (no order): `samples/allies/ally_phase2_a.png` (pink-haired woman),
  `ally_phase2_b.png` (two portraits: blonde woman, red-haired woman), `ally_phase2_c.png` (dark-haired man). 4 candidates total.
- Default priority: `ally_tier_list.jpg` (per element; incomplete — fill from gbf.wiki for the bot). Names aren't in Game.view on that screen → need the XHR hook.

## 10. Unsealing (Faldi; hardcoded now, GUI-configurable in the bot)
`samples/weapon_grid.png`, `samples/summon_grid.png`. Unseal screen Confirm (408,574).
- **Weapons:** Additional row left→right (242,475) (350,475) (458,475) → top-right (458,280) →
  middle row (242,345) (350,345) (458,345) → bottom row (242,410) (350,410) (458,410).
- **Summons:** Sub Aura leftmost (Orologia) first → main summon grid top-left → top-right → bottom-left → bottom-right →
  then Sub Aura slots to the right of Orologia, left to right. (Summon unseal screen coordinates not seen yet.)

## 11. Shops
- Book tab items are one-time (Sold Out after buying). Re-entering a used shop reopens it (Finish Shopping (162,693)).
- Item list from DOM leaf text. Purchase buttons (455,381) / (455,530); confirm (409,600) or (409,653); OK (304,565)/(304,593).
- Seen: ATK +20% 75 · Max HP +30% 75 · Multiattack +20% 75 · Healing specs 75 · Charge bar +20% 150 ·
  Elemental skill enhancement +180% 750 · DMG-taken element conversion 750 · Erase a book 150.
- Items tab: Ruborite 150 · Weapon Scroll 300 · Summon Scroll 750 · Fellowship Scroll 450. A scroll opens the unseal screen right away.

## 12. Events (choice buttons x 140, y = 287 + 87·(i − (n−1)/2); text tap (300,580); wait ≥1.5 s for buttons)
choice_id = 10 EE CC NN → event number EE; choice_id 1 = Leave.
| Event | Choices → rule |
|---|---|
| Floating Castle Researcher | Pay 100 / fight Lvl 30 Rock Winger (3.66M, ATTACK) → ally pick + marks real portal. Fighting also triggers battle rewards. |
| Floating Castle (portal) | "Receive wisdom" → pick 1 of 3 unique gold books |
| Reaper | **Resist** (fight, easy; can give gold books) — contract = revive book, not worth it |
| Ominous Gate | Fight Lvl 50 gate (13.4M) → ally pick (+gold book offer) |
| Old Woman | Fight Lvl 50 (23.4M) → ally/effect + ruler-area book pick |
| Mushroom field | Exterminate (Lvl 30 Myconid ×2 → ATTACK) → book / Talk = full heal + curse |
| Weapon graveyard | Unseal + curse, can repeat once (max 2) |
| Crystal cave | One person's blood (ally HP→1, book of choice) / everyone −30% (2 random) / Leave |
| Gap in space | Teleport to nearest chest (check destination) |
| Dog / bird | Dog = "every 3 skills: 3-hit elemental AoE / ATK-DEF down / amplify DMG taken" |
| Goblin | Offer = re-roll a random owned book → Refuse when the set is good |
| Information seller | **Punish the man** (fight) (Faldi) |
| Fortune teller | Take it — usually good (run 2 drew a 2-KO card) |
| Mana spring | Rest = revive all + full HP (take when hurt) / Absorb = Regen book |
| Altar | Use the scroll = ally pick |
| Ominous pen | Take = DMG taken +20% → 20% reduction after 3 battles |
| Apothecary | Drink once, then Leave (2nd drink gave a curse) |
| Mine | Mine (+30), keep mining once (75%), then stop |
| Dubious Concoction | Pay 200 / fight 3× Lvl 30 → chain-burst book + pick |
| Academy of Magic | Scroll 100 = unseal weapon, 150 = ally |
| Impaled weapon | −10% HP all, 30% unseal 2 — skip when HP is low |
| Lake boat | Fight Lvl 50 Lakelord (17.6M) / turn back |
| Ruby Turtle | 3× Lvl 50; must all die the same turn; skip unless strong (few books/weapons/summon not ready → skip) |

## 13. Tools used during research (cloud workspace, not on the laptop)
- `tools/remote_bridge.py` on the laptop: polls `debug/bridge/cmd.json` (click, wait, eval, scroll, navigate, reload, screenshot, inject).
- Workspace helpers: nc.py (marker → node coords), mv.py (move), bt.py (battle node), atk.py / win.py (ATTACK + reload), route.py (planner).

## 14. Bot design (summary)
1. Read map/events/books/party from data; screenshots only for marker location and canvas screens.
2. Planner per section 5, re-plan after every reload.
3. Event policy table keyed by event number + choice_id (section 12); book priority (section 8) with drawback/combo rules.
4. GUI priority lists: allies per element (SSR, gbf.wiki), weapons and summons (section 10); replace dead allies first.
5. Battle per section 6 with ATTACK + reload, per-turn polling, damage measurement per foe level, boss condition reading.

## 15. Bot GUI spec (Faldi, 24 Dec)
Reference look: `samples/ref_party_scan_1.png`, `samples/ref_party_scan_2.png` (another tool's party/grid/summon view).
1. **Scan first:** before a run the bot reads the Solomonis party (Evoker/MC + allies), the weapon grid and the summon grid
   and shows them like the reference images (portrait cards with ATK/HP, sealed/unsealed state).
   Data source: the deck data the game already sends (e.g. `deck_weapon.weapons{"1".."13"}` with `master.name`,
   `is_position_locked`; same idea for summons / npc) — no image matching needed.
2. **Ideal party per phase:** the user builds an "ideal party" for phase 1 and for phase 2; the bot recruits from it.
   Each slot has **alternatives** (if A is not offered, take B, then C…).
3. **Unseal order by clicking:** after the scan, the user clicks weapons / summons in the shown grid; each click
   puts a number 1, 2, 3… on the card = unseal order. (Default = section 10 order.)
4. **Book priority editor:** the user chooses which guidebook effects to take and their order.
   Effect list + icons from gbf.wiki — Faldi asked, using gbf.wiki assets is allowed (Mizako helped build that data).
   Default = section 8 rules (economy > universal > NA > skill > CA, gold first, no drawback books, combos).
5. Character data/portraits for the ally lists: gbf.wiki (SSR, per element).

### 15b. Setup flow (Faldi)
1. Before starting, the player must be on the Solomonis page in the browser (or open the bot's app/exe).
2. The player opens the Party, Weapon and Summon tabs in the game; the bot scans each as it is shown,
   until everything is scanned.
3. Then the player sets the priorities (ideal party per phase + alternatives, unseal order by clicking, book priority).
4. When the setup is done → Start.
5. **Setups are saved locally** with a name the player types (e.g. "Fraux setup", any free text);
   next time: Load setup → Start. Multiple named setups (one per Evoker/element).
- GUI naming (Faldi): show real character/weapon/summon names + portraits from gbf.wiki data (never descriptive labels like 'rambut pink'). The mockup labels are placeholders.
- Fallback at phase 2 (Faldi): at the last boss, when swapping in the phase-2 party, if a phase-2 ally (and its alternatives) was never obtained, the bot must NOT stop — put one of the sub members in that slot, or just start the boss with the current party.
- Book icons/images (Faldi): use the real images from gbf.wiki when available; fallback to a generic icon only if missing. Mockups: solomonis_setup_mockup.jpg, solomonis_books_mockup.jpg (in chat outputs).
- Books tab — **conditional rules (Faldi):** the user can add rules "take book X only if book Y is already owned".
  Example: 'chance to miss / ATK +100% / cap +50%' requires 'Allies' attacks won't miss…' first.
  UI: in the priority list each book gets a "Syarat: butuh [book] dulu" field (pick from the gbf.wiki list);
  the bot skips X until Y is owned, then X moves to its normal priority. Combos can also work the other way
  (owning X raises Y's priority).
- TODO data (24 Dec 18:51): gbf.wiki search didn't surface an Evoking Solomonis / guidebook-effect page yet (only general
  status-effect pages). Next session: get the exact gbf.wiki page URL from Faldi (or open gbf.wiki in his Chrome profile)
  for (1) Solomonis guidebook effect list + icons, (2) SSR characters per element with portraits, (3) weapon/summon names.
  Alternative source for effects: the game's own data (status_list in action_scenario_list, shop DOM text) logged during runs.
