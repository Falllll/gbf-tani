# Solomonis run 2 — decision log (for Faldi's review)
Each line: turn / node / what happened / my choice / why. Flag anything odd.

- t5–7: battles 35, 62 (HP-1, ATTACK only). Picks: book "Bonus Elemental DMG 20%"? (no — took 5 crests? see below), ally top-left; chest 58 → book "not entering battle 3 spaces: amplify +50% / mitigation".
- t9: Researcher 55 — coins 92 < 100 → fought Lvl 30 Rock Winger (3.66M HP, full auto, won). Ally pick: row2 col1. Correct portal = 79.
- t9–17: walked back 55→58→61→62→68→2→35→76→79 (shortest; Faldi later: prefer routes with more battles/events).
- t17: event 76 crystal cave → "Offer one person's blood" (one ally HP→1) → picked Multiattack rate +20%.
- t18: portal 79 → Floating Castle → unique book #2 (Faldi's call): CA → 2-turn skill cooldown cut.
- t20: chest 78 → gold book "2nd+ attack: sharp ATK boost / 3rd+: superior elemental DMG 100%".
- t21: event 95 impaled weapon → Leave (ally at HP 1, only 30% chance).
- t22: chest 147 → "At battle start: C.A. Reactivation" (MISTAKE vs Faldi's priority: CA is last).
- t24: battle 148 Lvl 50 Gorilla HP 1 → ATTACK. Next button slow (>9 s). +80 coins, no pick.
- t25–26: event 26 'gap in space' → Enter → teleported to chest 154 (did NOT check the Map first — Faldi rule came after) → book "damage skill: plain DMG based on foe current HP" (skill tier; options were miasma -20% / dispel cancel).
- t29: event 140 Reaper → Form the contract (special: death's blessing). Miasma stopped at t29.
- t31–32: event 135 ominous pen → Take → "Amplify DMG taken +20% → 20% DMG reduction after 3 battles".
- t33: heal 134 (+30%). Teleporter 133 skipped (partner 100 in miasma).
- t35: event 138 old woman → Receive training → battle Lvl 50 Sephira's Esoteric Old Woman, 23.36M HP.
- t35: Old Woman battle: turn-1 ATTACK did 22.7% (<30% rule) → full auto, won <30 s.
- t35: Old Woman reward → 'Amplify normal attack DMG +30%' (NA tier; others mitigation 500 / regen 1000). Coins 303.
- t38: extra gold pick right after (probably phase-2 start): "On <Forest/Volcanic/Lake> Area ruler spaces: amplify +30% / bonus <Wind/Water/Earth> DMG 20% / easier omen cancel". Took FOREST because the only ruler (node 7) sits in the forest part near node 148. Our party is fire, so only the amplify part helps. ← check this.
- t38: miasma level 2 started: new centre (2311,829), stop countdown 20. Boss node 34 (type 1) appeared at (2267,743), inside the new centre.
- t38: plan 138→139→19→33(ev)→152(ev)→151→93(shop), then to boss 34. Planner now models the miasma circle moving from the old centre to the new one over the 20-turn countdown.
- t41: event 33 fortune teller (only option 'Have your fortune told') → BAD card: allies 2 and 3 KO'd (0 HP), others down to ~45-50%. Unavoidable once entered — the bot should treat this event (single forced choice, fortune card) as risky and avoid the node.
- t43: event 152 spring → Rest (revive all + full HP) — fixed the fortune-teller KOs. (Other option: Regeneration 1000 HP book.)
- t45: shop 93 (303 coins): bought Multiattack +20% (75) and Max HP +30% (75). Items tab: Ruborite 150, Weapon Scroll 300, Summon Scroll 750, Fellowship Scroll 450 — could not afford scrolls; kept 153 coins. Skipped Erase (150) and Healing specs.
- t46: route to boss avoiding Strong Foe 150: 93→151→152→33→153(battle)→149→147→95→34 (8 moves, countdown 12).
- t50: battle 153 Lvl 50 Devilish Knight 14.85M (no HP-1): ATTACK turn 1 = 44% (6.54M) → keep pressing ATTACK.
- t51: won (3 ATTACKs). +75 coins (228). Book → 'Chance for all attacks to miss / ATK +100% / DMG cap +50%' (universal dmg, Faldi's tier 2; others: dodge/counter 3 hits, undying 1x at battle start).
- t54: at node 95 next to boss 34 (miasma countdown 4; almost whole map is miasma now). Going into the boss.
- t55: BOSS Lvl 120 Infernobringer, 331.3M HP (fire boss, our fire party). UI has per-char OFF toggles, FC bar, 'Auto C.A.' button.
- Boss: ATTACK turn 1 = 1.5% (4.9M of 331M) → full auto.
- Boss full auto is slow: ~1 turn/min, ~3-4%/turn (79% at turn 5, 4 min in). Party HP fine.

## Turns per battle (run 2)
| Node | Foe | HP | How | Turns |
|---|---|---|---|---|
| 35 | Lvl 30 rabbit | 1 (death blessing) | ATTACK | 1 |
| 62 | Lvl 30 Mighty Rabbit | 1 | ATTACK | 1 |
| 55 (researcher) | Lvl 30 Rock Winger | 3.66M | full auto | not counted (won in <25 s, so 1–2) |
| 148 | Lvl 50 Gorilla | 1 | ATTACK | 1 |
| 138 (old woman event) | Lvl 50 Sephira's Esoteric Old Woman | 23.36M | ATTACK t1 (22.7%), then full auto | ~3 (not exactly counted) |
| 153 | Lvl 50 Devilish Knight | 14.85M | ATTACK only | 3 |
| 34 (boss) | Lvl 120 Infernobringer | 331.3M | ATTACK t1 (1.5%), then full auto | LOST at turn 18 (boss 19.9% at t15) |
- Boss result: party WIPED at turn 18, boss at ~22%. Cause: Infernobringer's passive stacks Furious Flames every turn nobody charge-attacks (reached IV) + Singed HP drain. I only checked every ~4 min, so I didn't react (Faldi: "ini mati ngapain nungguin" — should poll each turn and stop waiting once the party is dead).

## Faldi's review
1. CA Reactivation: low value (once only); charge-bar / uplift books are OK when the boss needs a CA every turn.
3. Ruler-area book: only useful if fighting that region's ruler; skip when botting.
4. Reaper: Resist (fight), it's easy; revive book not useful.
5. Fortune teller: take it, it's usually good.
6. Shop: only at 1000+ coins and when nearby / on the way.
