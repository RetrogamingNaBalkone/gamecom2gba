# Sonic & Knuckles campaign route

The fixed [cartridge campaign](../../scripts/sonic-jam/reference/sonic-knuckles-campaign.txt) starts cold, selects Sonic & Knuckles and Tails, clears levels 08–0B and reaches the final score with two lives. Its independent replay is retained in `build/sonic-jam/reference-sk-campaign-release`. Host searches supplied input leads for difficult loops and fights; acceptance uses ordinary fixed buttons without RAM writes.

The matching [native campaign](../../scripts/sonic-jam/sonic-knuckles-campaign.txt) is recorded from a controller guide and then replayed independently. It waits 120 display periods on the final prompt, presses A for eight periods and releases all buttons for 120 periods. The early/menu prefix is [sonic-knuckles-tails.txt](../../scripts/sonic-jam/sonic-knuckles-tails.txt); use that prefix with `milestone.py`, rather than its compressed output tape.

| Cartridge checkpoint | Update | Display period |
|---|---:|---:|
| Level 08 starts | 0 | 2522 |
| Level 08 arena / scripted exit | 2236 / 2309 | 14647 / 14909 |
| Level 09 starts | 2572 | 15237 |
| Level 09 arena / second phase | 5626 / 5796 | 34034 / 34868 |
| Level 09 boss exit | 5994 | 36035 |
| Level 0A starts | 6270 | 36409 |
| Level 0A arena / boss exit | 7621 / 8998 | 46196 / 53239 |
| Level 0B starts | 9256 | 53555 |
| Level 0B arena / second phase | 9987 / 10037 | 58025 / 58355 |
| Level 0B boss exit | 12019 | 70881 |
| Final score | 12071 | 71256 |

Level 08 follows the authentic scripted exit with two HP remaining (`26:65C8`). Level 09 starts its second phase with six HP; level 0A depletes six HP; level 0B depletes its first HP and then six second-phase HP. Level 09 loses one life on the ordinary route; both versions finish with two. The level-0A loop lead begins at update 7141, X4001/Y193, and reaches the arena after 480 further updates. Ghidra `23:67E3/69EC` explains the airborne track-entry path. Its boss script also exercises the C8h camera-origin shift at `26:6601–660B`.

## Checked candidate

Final acceptance: 30 November 2026.

SHA-256 `dc8a354a0ff3ee24093e71a5f40230fcd8a51bd7ea3553238bae4c6b992b6ebd`, 8,197,848 bytes (`build/sonic-jam/accepted/sonic-jam.gba`). Environment: Windows mGBA libretro. The canonical native tape SHA-256 is `54c3cc87fb8ec19ac8a0070474a50ba30deb40a391135e0f12fce926164df989`.

Independent full-campaign replay passes: maximum actual work 268,052 / 280,896 cycles, VBlank 41,120 / 83,776, zero OBJ allocation failures, dropped OAM pieces or missing terrain tiles, peak 752 OBJ tiles / 53 OAM pieces, and 2,268 bytes of stack margin. Report: `accepted/sk-performance.json`. The ordinary final prompt is reached at display period 64471 / update 12313 (reference update 12311); the guide calibrates later input at each completed level load.

With original input and clock fed per update, player fields and enemy/boss RAM 027C–02E2 match through update 12071: 11,417 compared gameplay states, zero differing or missing states (`accepted/sk-ram-check.txt`). This diagnostic is separate from the ordinary fixed-controller replay.

## Clock, score and return screen

| Completed act | Original frozen clock / score | Native frozen clock / score |
|---|---|---|
| 08 | 4:09 / 003300 | 4:17 / 003300 |
| 09 | 5:20 / 006400 | 4:56 / 006900 |
| 0A | 5:36 / 009100 | 5:03 / 009600 |
| 0B | 5:47 / 013900 | 5:07 / 014400 |

The 500-point difference first appears in level 09. At initialized tally entry the cartridge has minute 5 and 20 time-bonus steps; the ordinary native route has minute 4 and 25 steps. The cartridge formula `(9 - minutes) * 5` awards 100 points per step. Subsequent act score gains agree. Reports retain the actual clocks and remaining bonus at initialized `DF=24`, `0239` bit 7; the overlapping track byte at `023A` before initialization is excluded.

The original freezes the clock during the entire action-24 tally. `20:4C4B` latches timer expiry into C8 bit 0 before player logic. `23:7E24` clears that bit, including on the first 0E→24 transition, before `23:7E33` reads minutes for the bonus. HUD clock update `24:68B0` runs afterward through `23:61D7`. Death entry `23:7EBD` also clears the bit. The port now latches expiry before player logic and commits the clock after tally suppression; timer reset, input, drawing and player/boss step cadence remain intact.

The ordinary regression proves the old ROM `4c0ebe41…` fails `--check-clock`: act 08 drifts 4:17→4:19 over 93 periods, and act 09 drifts 4:56→5:00 over 165. Candidate `b168657a…` holds both values unchanged with the same initialized bonuses. Selected before/after reports are `clock-gate/old-clock.json` and `new-clock.json`. The complete new campaign holds all four tally clocks over 93, 165, 66 and 258 display periods, with no entry or in-tally changes (`accepted/sk-clock.json`).

This native tape naturally returns to the animated title. Its LCD matches original `reference-title-cycle/002139-title-0.png` at all 32,000 pixels. The original fixed campaign returns to Game Select; both branches depend on the independent BIOS event-scanner phase, as documented in [presentation-and-content.md](presentation-and-content.md). The final result differs at 90 pixels, confined to the two different score digits (original 013900, native 014400); every pixel outside that numeric rectangle matches. Evidence: `accepted/sk-pixels.json` and the three selected native PNGs in `accepted/sk-images`. Physical-GBA acceptance remains separate.

```powershell
py scripts/sonic-jam/milestone.py build/sonic-jam/accepted/sonic-jam.gba --tape scripts/sonic-jam/sonic-knuckles-tails.txt --capture build/sonic-jam/reference-sk-campaign-release --until-final --check-byte de:0c --record build/sonic-jam/sk-guide.txt
py scripts/sonic-jam/performance.py build/sonic-jam/accepted/sonic-jam.gba scripts/sonic-jam/sonic-knuckles-campaign.txt --check --details --expect-level 0c
py scripts/sonic-jam/trace.py --rom build/sonic-jam/accepted/sonic-jam.gba --tape scripts/sonic-jam/sonic-knuckles-tails.txt --capture build/sonic-jam/reference-sk-campaign-release --reference-tape scripts/sonic-jam/reference/sonic-knuckles-campaign.txt --from 1 --to 12071 --feed --ram 027c:02e3 --check
py scripts/sonic-jam/campaign-score.py build/sonic-jam/accepted/sonic-jam.gba scripts/sonic-jam/sonic-knuckles-campaign.txt --reference build/sonic-jam/reference-sk-campaign-release --check-clock --report build/sonic-jam/accepted/sk-clock.json
```
