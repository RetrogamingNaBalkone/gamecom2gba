# Sonic 3: complete ordinary campaign

Current accepted emulator candidate (2026-11-30): SHA-256
`dc8a354a0ff3ee24093e71a5f40230fcd8a51bd7ea3553238bae4c6b992b6ebd`.
The final section records the complete rerun; earlier candidates below are
historical evidence. Physical GBA acceptance remains pending.

The US cartridge route selects Tails through the normal character carousel and
completes acts `00`–`03`, the result screen and a fresh A return to the animated
title. It uses controller input only, without a password, pause code, level
selection patch or RAM injection. One natural death in act `01` reduces lives
from three to two. All source assets and captures remain in ignored directories.

## Cartridge evidence

The canonical original tape is
[`reference/sonic3-campaign.txt`](../../scripts/sonic-jam/reference/sonic3-campaign.txt).
It was independently replayed in Tigerbyte from cold boot. Its first 10,801
update snapshots exactly reproduce the original route-search capture. The search
used host models as route-finding tools; the acceptance replay uses only the
recorded controller tape and the unmodified cartridge.

| Event | Logical update | Original display period | Boss HP |
|---|---:|---:|---:|
| Act `00` start | 0 | 2383 | — |
| Act `00` arena | 1577 | 11876 | 6 |
| Act `00` scripted exit | 1805 | 13285 | 6 |
| Act `01` start | 2064 | 13605 | — |
| Natural death/respawn | 2373 | 15492 | — |
| Act `01` arena | 4249 | 26075 | 6 |
| Act `01` victory | 4730 | 28758 | 0 |
| Act `02` start | 4993 | 29106 | — |
| Act `02` arena | 5889 | 36179 | 6 |
| Act `02` scripted exit | 6413 | 39462 | 6 |
| Act `03` start | 6668 | 39769 | — |
| Act `03` arena | 8860 | 52007 | 6 |
| Act `03` first-phase HP zero | 9106 | 53730 | 0 |
| Act `03` second phase | 9147 | 54007 | 1 |
| Act `03` second-phase HP zero | 9390 | 55703 | 0 |
| Act `03` victory | 9408 | 55830 | 0 |
| Final level ID `04` | 9441 | 56140 | — |
| Result prompt ready | 9682 | 56180 | — |

Acts `00` and `02` exit through cartridge scripts with HP still six. This is
completion of those encounters according to the cartridge, rather than a claim
that every boss was defeated by depleting HP. Act `03` verifies both boss phases.
The route also traverses the rising column and the animated waterfall area near
camera X `9000`–`9850`; their dedicated graphics checks are documented separately.

Reference captures: `build/sonic-jam/reference-sonic3-campaign` and
`reference-sonic3-final-return`. Selected final images are
`056550-final-prompt.png` and `056678-final-return.png`. No capture or extracted
resource is stored in Git.

## Integrated emulator acceptance

Candidate `build/sonic-jam/final/sonic-jam.gba`, SHA-256
`4c0ebe41e106574c8ab86ad9a58cb5311aa0d2a0554ca30a56570832f7442689`,
8,197,500 bytes, was tested in Windows mGBA libretro. These numbers identify this
candidate specifically; a later clock-only revision requires a new hash and rerun.

The normal-menu guide uses the cartridge input sequence per logical update and
records a static GBA tape. The independent fixed replay then uses that tape alone,
without a guide or RAM writes. The canonical tape is
[`sonic3-campaign.txt`](../../scripts/sonic-jam/sonic3-campaign.txt), SHA-256
`cf20dbd82425e66f0d2f989fff3d3ef7245fdff8baef45cc310dd2b916d27e28`.
It includes 120 neutral periods, eight A periods and 120 neutral periods after
its final-prompt checkpoint. Total duration is 50,066 display periods; final
native diagnostic update is 9681 and level ID is `04`. The final wait uses a
blocking handler, so its diagnostic counter need not match the original's
continued terminal snapshot counting.

The separate original-input/clock diagnostic compared 8,809 observed player and
`027C`–`02E2` enemy/boss states through original update 10800: zero differences and
zero missing gameplay updates. This diagnostic writes only the explicit test
input/clock mailbox and does not establish ordinary real-time pacing; the fixed
controller replay supplies that acceptance evidence.

Complete display-period work peaks at 277,164 / 280,896 cycles, at update 1724.
VBlank work peaks at 65,478 / 83,776 cycles. There are zero OBJ allocation
failures, OAM drops or terrain failures; peaks are 864 OBJ tiles and 127 OAM
pieces. The measured free stack margin is 2,248 bytes. Audio IRQ peaks at 2,215
cycles. The same ROM and tape are used for the progression and performance gate.

The native final picture differs from the original in 41 pixels, all within the
changed score digit rectangle; every other LCD pixel matches. The canonical
fresh A returns to the animated title. Its title-zero image matches all 32,000
pixels of the corresponding original title-cycle picture. Comparing different
animation phases would give 563 differing pixels. Independent BIOS scanner and
raw-poll timing can also carry the same physical press into Game Select; the
shared presentation tests cover both natural branches, without a game-specific
return rule. No opening is replayed.

Reports retained outside Git under `build/sonic-jam/final/`:
`sonic3-performance.json`, `sonic3-trace.txt`, `sonic3-score.json`,
`sonic3-pixels.json`, `sonic3-effect-dispatch.json` and selected
`sonic3-images/` snapshots. Physical GBA acceptance is separate and remains open.

## Clock and score accounting

The cartridge awards `(9 - minutes) * 5` time-bonus units, each worth 100 points.
The native free-running clock and the cartridge emulator do not advance at the
same host display pace; the initial bonus at each act was read directly from RAM.

| Act | Original minutes:seconds | Native minutes:seconds | Original bonus | Native bonus |
|---|---|---|---:|---:|
| `00` | 3:36 | 3:21 | 3000 | 3000 |
| `01` | 4:26 | 4:22 | 2500 | 2500 |
| `02` | 3:25 | 2:38 | 3000 | 3500 |
| `03` | 5:21 | 5:05 | 2000 | 2000 |

The final original score is `012100`, native `012600`. The extra 500 points are
entirely the act `02` minute bracket. Ring/enemy scoring and the other three time
bonuses match. The clock-fed state comparison checks the same gameplay states
independently of this ordinary wall-time difference.

## Required effect dispatch

[`check-effect-dispatch.py`](../../scripts/sonic-jam/check-effect-dispatch.py)
compares actual ordinary effect events with the original `20:488A` event hook.
It verifies jump `89` in player update 64, rings `80` in completed drawing passes
72 and 77, and pause-code confirmation `8A` at frozen boundary 77. The original
snapshot hook at `23:6053` describes the preceding completed update; the native
counter can still precede the deferred drawing pass when the audio IRQ observes
a request. The report explicitly normalizes these phases.

The static GBA approach holds Right for 60 periods after its jump, versus 100 in
the cartridge tape, to pause at the same logical boundary. The documented third
sequence then sets flag `020A.0`, timer bytes `02C0/02C1 = 01/C8`, and dispatches
`8A` while the logical counter remains 77. The comparison does not infer dispatch
correctness from isolated PCM playback or from selector injection. Later flight
input in that short tape is outside its update-parity assertions.

## Reproduction

```powershell
py scripts/sonic-jam/milestone.py build/sonic-jam/final/sonic-jam.gba --capture build/sonic-jam/reference-sonic3-campaign --tape scripts/sonic-jam/sonic3-tails.txt --until-final --check-byte de:04 --record build/sonic-jam/final/sonic3-campaign.txt
# Append 120 neutral / A8 / 120 neutral, then replay independently:
py scripts/sonic-jam/performance.py build/sonic-jam/final/sonic-jam.gba scripts/sonic-jam/sonic3-campaign.txt --check --expect-level 04 --details
py scripts/sonic-jam/trace.py --rom build/sonic-jam/final/sonic-jam.gba --tape scripts/sonic-jam/sonic3-tails.txt --capture build/sonic-jam/reference-sonic3-campaign --reference-tape scripts/sonic-jam/reference/sonic3-campaign.txt --feed --ram 027c:02e3 --to 10800 --check
py scripts/sonic-jam/campaign-score.py build/sonic-jam/final/sonic-jam.gba scripts/sonic-jam/sonic3-campaign.txt --reference build/sonic-jam/reference-sonic3-campaign --report build/sonic-jam/final/sonic3-score.json
py scripts/sonic-jam/check-effect-dispatch.py build/sonic-jam/final/sonic-jam.gba --reference build/sonic-jam/check-special-mode --report build/sonic-jam/final/sonic3-effect-dispatch.json
```


## Clock correction audit, 2026-11-30

Clock-only candidate `build/sonic-jam/final-clock/sonic-jam.gba`, SHA-256
`b168657a22d9c59c2fc2eba7a6dd863dd2af758e970b9fd2a4dc9e1eb4062499`,
8,197,624 bytes, retains the same canonical controller tape and progression.
Its full state comparison through update 10800 again observes 8,809 states with
zero differences or missing gameplay updates.
`campaign-score.py --check-clock` passes: all four original and native tally
intervals have zero clock changes, including entry from the preceding action.
The ordinary native final-act clock is now 5:04; all four bonus amounts remain
30/25/35/20 units, so the final score remains `012600`. Final artwork still has
41 differing score pixels and zero differences outside the digits; the returned
title-zero picture remains an exact 32,000-pixel match. Required effects
`80/89/8A` dispatch checks also pass on this hash.

The fixed replay exposes a performance regression on this candidate: 297,056
work cycles at update 1730, exceeding the 280,896-cycle limit. Resource checks
still report zero failures/drops and VBlank peaks at 50,457 cycles. This candidate
is not a passing final delivery; allocator optimization and a fresh acceptance
run are required. Its reports are retained under `build/sonic-jam/final-clock/`.

## Allocator acceptance, 2026-11-30

The subsequent immutable candidate `build/sonic-jam/final-render/sonic-jam.gba`,
SHA-256 `43ff80042f307176ac82d6311a9b4e6e68b321574214ad913a6a9ca652fb7b3f`,
8,197,644 bytes, passes the complete four-act fixed-controller performance gate.
It retains the clock correction and changes only renderer lookup/scan cost:
first-fit owner-span skipping, eviction-range skipping, aligned packed metadata
and a 24-byte IWRAM piece-size lookup. Allocation choices and game logic are
unchanged.

The same canonical tape completes all 50,066 periods at level `04`, update 9681.
Maximum work is 280,761 / 280,896 cycles at update 1730; the margin is 135 cycles.
Maximum VBlank work is 63,417 / 83,776 cycles. There are zero OBJ allocation
failures, OAM drops or terrain failures, peaks of 864 tiles / 127 pieces, and
2,256 bytes of measured free stack. Later act `03` waterfall/boss scenes remain
below that peak. Report: `build/sonic-jam/final-render/sonic3-performance.json`.

The full state, clock-freeze, score, effect and selected-pixel reports above were
run on the preceding clock-corrected `b168...` game implementation. They are
retained under that exact hash rather than relabeled as new runs. Physical GBA
acceptance remains open; the small worst-case emulator margin does not establish
acceptance on an untested device.


## Accepted integrated candidate, 2026-11-30

ROM `build/sonic-jam/accepted/sonic-jam.gba`, SHA-256
`dc8a354a0ff3ee24093e71a5f40230fcd8a51bd7ea3553238bae4c6b992b6ebd`,
8,197,848 bytes, supersedes all candidates above. The same canonical ordinary
controller tape independently completes all four acts, the final prompt and a
fresh-A return to the animated title: 50,066 display periods, native update 9681,
final level ID `04`. No guide, injected gameplay state or RAM writes are used in
this fixed replay.

Complete frame work peaks at 278,657 / 280,896 cycles at update 5961, a margin of
2,239 cycles. VBlank peaks at 63,417 / 83,776 cycles. OBJ allocation failures,
OAM drops and terrain failures are all zero; peak usage is 864 tiles / 127 pieces
with 2,216 bytes of free stack. The separate original-input/clock mailbox test
again compares 8,809 observed player and `027C`?`02E2` states through update
10800 with zero differences and zero missing gameplay updates. These tests were
rerun on this exact accepted hash.

`campaign-score.py --check-clock` passes on all four original/native tally
intervals: zero entry changes and zero clock changes while tallying. Native
initial bonuses remain 30/25/35/20 units, with clocks 3:21, 4:22, 2:38 and 5:04.
The final score remains `012600`, versus original `012100`, entirely the act `02`
time bracket documented above. The new-hash final artwork has 41 differing
pixels, all in that score digit, and zero outside the digit rectangle. The
returned title-zero picture matches all 32,000 original LCD pixels. The required
ordinary effect-dispatch check for `80/89/8A` also passes on this hash.

Final UTF-8 reports under `build/sonic-jam/accepted/` are
`sonic3-performance.json`, `sonic3-state-check.txt`, `sonic3-score-clock.json`,
`sonic3-effect-dispatch.json` and `sonic3-pixels.json`, with selected final images
in `sonic3-images/`. The emulator gate is complete; physical GBA acceptance is
still separate and unverified.
