# Final-boss positioning fix

This report retains the positioning bug's baseline and first corrected video.
The [enemy combat and clock audit](enemy-combat.md) supersedes its build identity
and gives the current ROM and acceptance route.

On 2026-11-30 the user questioned the apparently safe position in the recorded
GBA campaign. The tested ROM is SHA-256
`3b3acaed214cd0816a15f2bf57c3f338926faa5c4a941b4867fe61a32fdc21ad`.
Environment: Windows, mGBA libretro core `libretro-20261024`.

A fresh replay of the same ordinary-input route confirmed that Leon remained
at 80 HP throughout the final arena. All 42 handgun hits reduced the boss from
125 HP to zero. At each hit Leon was at X=61 on plane 0; the boss was on plane
1. Leon turned between directions 0 and 1 while the boss moved past his X.
The first hit was at post-load period 87517 and the last at 92179. This is
an observed safe tactic in this port replay, not an intentional port feature.

The original cartridge's Ghidra project was opened read-only. Bank 20's
`502A–511C` checks attacks and damage, including the inclusive 25–50 X-distance
window at `5077–5080`. Bank 22's final-boss handler at `708C–722F` also uses
plane differences, proximity and action flags to select its movement. This
logic is more involved than the current native `re2_final_ai` translation.
The distance window alone does not establish a permanently safe location.

A **controlled original-cartridge diagnostic**, not a replay of the exact GBA
fight, loaded the existing arena-entry NVRAM and entered room `04:6B` with
normal input. At period 5300 it cleared pending attack flags and placed Leon
at X=61, plane 0, facing 0, with 80 HP, and the 125-HP boss at X=75, plane 1,
facing 6 in action 3. It then aimed with C and repeated 25 periods C+A and
45 periods C. In Tigerbyte the boss kept pursuing: Leon fell to 60 HP at
5775, 40 at 6265, 20 at 6730, and zero at 7290. The boss still had 110 HP.
The cartridge hash was checked against the supported ROM whitelist.

## Cause and correction

Bank 22's `6761` computes movement flags and `70E5–71CA` selects a direction.
When Leon is on another plane within 40 X units, the boss heads toward X=100:
right from the left half, left from the right half. This keeps room to strike
across planes. Otherwise sensing flags select pursuit, stopping or turning.
`7236–7245` supplies the direction-change table.

The port replaced this decision with pursuit of Leon's X and an invented
two-cycle recovery after attacks. The boss walked inside its minimum strike
distance and repeatedly passed Leon without connecting. `re2_final_ai` now
uses the original centre-seeking branch, activation, turn selection and random
stopping. The artificial recovery was removed. Damage and attack ranges were
preserved.

## Fixed-build verification

The fixed BIOS-font ROM is SHA-256
`a83fa6072d2ef56294fa56f2cc535ea4146f84f6639bc9c9f4ff00dbbdee5b46`.
Verification used Windows mGBA `libretro-20261024` and Tigerbyte with the
whitelisted original cartridge and BIOS files. See the [port status](resident-evil-2.md) for user-reported hardware testing.

- `test_final_boss.py` executed cartridge handler `22:708C` and compared 21,600
  decisions over both arena halves, all plane pairs, facing, prior attack,
  turn and hit poses, activation and RNG rolls. Selected action, facing and
  RNG call counts matched. Animation was at its decision boundary; optional
  lane changes were blocked in the host.
- `test_final_boss_route.py` creates a typewriter save through cartridge input,
  cold-loads an arena-approach fixture in both engines, places the actors as
  above and clears pending attacks once. Only buttons are used afterwards.
  Original first damage was after 475 periods; native first damage was after
  449, with the boss at X=106 and Leon at X=61, inside the original strike
  window. This does not claim identical timing or RNG across engines.
- The exact video inputs are retained in `boss-stationary-gba.txt`. Baseline
  finished at period 92180 with 80 HP and zero boss HP. The fixed ROM killed
  Leon at 89166 with the boss still at 122 HP. A different firing rhythm can
  take damage even on the baseline, so the exact-input regression is needed.
- A new ordinary-input route picks up the shotgun, damages street enemies,
  saves, cold-loads, collects shells and empties/reloads the shotgun. It then
  finishes all seven areas, both bosses, THE END and the opening restart.
  Replay assertions check shell consumption and reload, puzzle items, full
  125-HP boss entry, all 32,000 ending pixels and the clear-time SRAM record.
  The typewriter is reached at 19849; after loading, the crocodile is defeated
  at 66970, the final arena is entered at 89524, the cinematic starts at 95703
  and the opening restarts at 96057. Clear time is 00:24:02.
  In the recorded fixed fight Leon receives two 20-HP hits and finishes with
  40 HP; the position is no longer harmless.
- Inventory, controls, scene overlays and converter checks passed, including
  optional BIOS handling and rejection without replacing valid output. Both
  openings, 38 scene timelines and all 24 PCM samples passed cartridge
  comparisons. FIFO clock error remained at most 1.33 ms.
- ROM size changed from 7,177,176 to 7,177,328 bytes, a 152-byte increase.
  In the same three-spider scene both builds had 51 visible changes in 301
  display periods (10.15/s), with 17 turns and a median interval of 17 periods.

```powershell
py -3 scripts/resident-evil-2/reference/test_final_boss.py
py -3 scripts/resident-evil-2/reference/test_final_boss_route.py --rom dist/resident-evil-2.gba
py -3 scripts/resident-evil-2/reference/test_gameplay.py --rom dist/resident-evil-2.gba --bios-font --campaign
```

Add `--baseline <pre-fix-ROM>` to the route test for the video regression.
Tests remove temporary ROMs, BIOS files, images and traces on exit. The
read-only Ghidra export is `RE2FinalBossAudit.java`. Retained local reports
are `final-boss-route.log`, `final-boss-acceptance.log`, `final-boss-scenes.log`,
`final-boss-converter.log` and `final-boss-performance.log` in
`build/resident-evil-2/`. The deferred intermittent post-grab weapon-graphics
report remains open.

Local evidence is under `build/resident-evil-2/`: `audit-final-video.py`,
`final-video-state.json`, `final-safe-original.txt`, `final-ghidra.log` and
`final-safe-original-clean/`. The retained original frames show the setup,
first damage and defeat. The user-facing MP4 remains in
`dist/resident-evil-2/playthrough.mp4` as reported evidence. The updated video
is `dist/resident-evil-2/playthrough-fixed.mp4`, with a JSON manifest.
