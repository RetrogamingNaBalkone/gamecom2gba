# Ground movement and flight

## Tails ground trial, 2026-12-12

Tails now shares the Sonic and Knuckles rules for walking, running,
slopes, braking, skids and camera stops. The change removes the character
checks in `normal_stride` and `skid_done`. Flight, fatigue, air control
and rolling retain their existing handlers.

Run `python scripts/sonic-jam/check-uphill.py ROM` in mGBA. All three
characters leave the left edge on the first Right update and reach the
crest 18 updates after X=609 (update 140 of the full test). The Tails
route also checks takeoff after reversing, repeated strokes, fatigue,
landing and a second reversal. The flight comparison in `abilities.py`
matched Tigerbyte for 231 updates. With ordinary input from
`tails-flight.txt`, all 214 recorded states matched the braking trial.

Ground movement changes the timing of the cartridge input recordings.
Replay the following tapes from `scripts/sonic-jam/` with
`performance.py ROM TAPE --check --expect-level HEX` from cold boot.

| Tape | Character | HEX | Peak work cycles |
|---|---|---|---:|
| sonic2-braking-campaign.txt | Sonic | 08 | 210247 |
| sonic3-tails-ground-campaign.txt | Tails | 04 | 262921 |
| sonic-knuckles-tails-ground-campaign.txt | Tails | 0c | 253149 |

Both new Tails recordings reached the final confirmation, in 49,318
and 72,235 display frames respectively including the menu and return.

Windows mGBA candidate SHA-256
`0f5f482cbe1971c8a0a9446486f2b8d3f29f5c48b441a54bf6a54b3737d1df0e`.
Physical GBA testing is pending. The entries below describe earlier builds.

## Braking trial, 2026-12-12

The cartridge clamps the player column at the camera limit (23:7C2B,
left clamp 23:7C79), but keeps accelerating. The neutral and ordinary
reverse paths at 29:67BA and 29:67FC both call 29:6850, removing just one
speed unit per update. A new opposite press at full run on level ground
instead triggers action 0B. This makes turning after a shorter run-up
take longer than turning at full speed.

Cold boot Sonic 2 Act 1, select Sonic, wait 286 display periods, then
hold Left for 125 and reverse. Tigerbyte and the downhill GBA trial both
reach X=20 with speed magnitude 24 and spend 24 updates at X=20 after
the reversal before moving right. At 150 periods Left in the downhill
trial, the first rightward step takes 157 display periods after the
input change. At 300 periods Left the skid cuts that delay to 40.

Sonic and Knuckles now discard outward walking and running momentum
at either camera boundary. A stationary character accepts a reversal on
the first update. In open space releasing the pad removes five speed
units per update. A reversal removes eight and caps remaining speed at
eight. On level ground, a fresh reversal from speed 16 or higher uses
the first two steps of the skid and its original sound. Air control,
rolling and special tracks keep their own rules. Tails is unchanged.

| Sonic 2 input after stage entry | Downhill trial | Braking trial |
|---|---:|---:|
| Left 125, 150 or 300 periods, then Right | Delay varies with speed | X=21 on first Right update |
| Right 90 periods, release at X=251 | 136 px coast | 21 px coast |
| Right 90 periods, reverse at X=251 | 136 px overshoot | 5 px overshoot |
| Right 260 periods, release at X=1088 | 424 px including next hill | 81 px on flat ground |
| Right 260 periods, reverse at X=1088 | 7 px overshoot | 5 px overshoot |

Run `scripts/sonic-jam/check-uphill.py ROM` for both characters. The
short approach now uses 140 periods Right, then 240 released to stop at
X=597. Both reach the crest 18 updates after X=609 as before. Windows
mGBA trial SHA-256
`5d80507d87783c541aad7f12d52072ddcb9a9d661961597ba686e74e34bf2d61`.
The [Sonic 2 braking tape](../../scripts/sonic-jam/sonic2-braking-campaign.txt)
reaches 08 in 19,698 display periods including return input. The existing
Tails replays reach 04 in Sonic 3 and 0C in Sonic & Knuckles. Peak costs
were 210,247, 262,909 and 259,854 cycles respectively. The three opening
routes passed original, grayscale and diagnostic palette comparisons.
Physical GBA verification is pending.

## Downhill trial, 2026-12-12

The cartridge and the uphill trial both scale a ground step by
width / (width + absolute rise), even on descents. On the first Sonic 2
Act 1 hill after the starting valley, holding Right from spawn gave
20, 20, 20, 22 and 22 pixels of horizontal travel per update on the
downhill face. The first three steps still carried -1 from the climb.

Sonic and Knuckles now shed opposing drag at a flat crest or on the
first downhill velocity update. When running with the pad held downhill,
they gain one pixel per update up to three above base speed. The terrain
scan checks the signed rise of each segment against travel direction.
It preserves the horizontal step, interpolates foot height on that segment
and checks any remaining distance against the next segment. Releasing
or reversing the pad restores normal braking and terrain scaling. The
change excludes Tails, rolling, air movement and special tracks.

In Windows mGBA, both characters now move 31, 32, 33, 34 and 34 pixels
on the same crossing. On the reverse route (175 display periods Right,
then Left), X goes from 714 to 694, 673, 651 and 629 as Y increases from
414 to 462. Starting from rest at X=598 still reaches (728,410) on
update 136. Run `scripts/sonic-jam/check-uphill.py ROM` for the combined
climb, descent, release, reversal and jump tests.

Trial SHA-256
`57a43b6e14ef4583f314228e109ce807e4543cb4b4072354c9667ced20e9ffb9`,
8,198,764 bytes (+600 over the uphill trial). The three opening routes
passed frame comparisons with original, grayscale and diagnostic colors.
The [Sonic 2 controller replay](../../scripts/sonic-jam/sonic2-downhill-campaign.txt)
uses new jump timings and waits for moving platforms. It reaches 08 in
19,267 display periods including return input. The existing Sonic 3 and
Sonic & Knuckles replays with Tails reach 04 and 0C. Peak frame costs
were 199,071, 262,909 and 259,562 cycles respectively, below 280,896.
Physical GBA verification is pending.

## Uphill trial, 2026-12-12

Sonic and Knuckles can regain speed while holding the uphill direction
on ordinary ground. This deliberately changes the cartridge behavior so a
short approach does not force a second run-up. The port allows one extra
speed unit up to 12, every one, two or three game updates for mirrored
ground classes 1/7, 2/6 and 3/5 respectively. Opposing slope force is
limited to half the speed and at most 2, 4 or 6 units respectively.
Releasing or reversing returns control to the stock slope routine from
the current limited force. Tails, rolling, airborne actions, tracks and
downhill acceleration retain the cartridge rules.

Cold boot Sonic 2 Act 1, wait 286 display periods after character
confirmation, hold Right for 120 periods in mGBA (125 in Tigerbyte),
release for 240 and hold Right again. Both characters stop at X=598.
The US cartridge and previous GBA image (a490653f…) enter at (609,474)
with speed 5, stall at X=641 and roll back to X=542 despite Right.
Their first 68 updates from entry match in position, speed magnitude,
horizontal adjustment, ground class, action and held input.

With the trial ROM both characters reach (728,410) 18 updates after
entry without reversing. A full run-up still takes six updates from
(612,472) to (739,410). Run `scripts/sonic-jam/check-uphill.py ROM`
to check both directions, release, reversal, recovery and jumping
with ordinary controller input. The test reads state without writing it.
Windows mGBA trial SHA-256
`837bba1e41873f37c8d42bf5241d75309bb1252b625e4c661e58ef8309881b76`.
Physical GBA testing is pending.

The original Sonic 2 campaign tape now jumps off the first loop.
Use [the trial tape](../../scripts/sonic-jam/sonic2-uphill-campaign.txt)
for this build. It runs through the loop, adjusts the third boss approach
and waits for the moving platforms in the fourth act. Independent replay
reaches level 08 in 20,470 display periods including the return input.
The existing Sonic 3 and Sonic & Knuckles campaign tapes select Tails
and reach 04 and 0C respectively. Peak frame costs for Sonic 2, Sonic 3
and Sonic & Knuckles were 213,728, 262,909 and 263,305 cycles, all below
280,896. ROM size is 8,198,164 bytes (+228). Original, grayscale and
diagnostic palette frame comparisons passed on all three opening routes.

## Original acceleration comparison

Checked 2026-11-30 after a report that Sonic appeared to accelerate more slowly.

Port image: `dist/sonic-jam.gba`, SHA-256
`1168d836c13a797150b2435c6047e3231b82bba8b38af46edc7d1b373a8c2b0a`.
Reference: supported US cartridge, SHA-256
`72ec035f7225ad962639dbc07a9ad712d1e94a07c30ea7714fc5d772b3f06abe`.
Environments: Windows mGBA libretro and Tigerbyte with the supported US BIOS.
This is emulator evidence; no physical GBA measurement was made.

## Code expectation

The existing Ghidra export `build/sonic-jam/ghidra/SonicJamFlow/listing.txt`
shows the ground acceleration routine at `29:6871-6896`. It checks ground
class and the speed-boost flag, increments the velocity magnitude, and
conditionally caps it. It does not branch on character ID. Its caller at
`29:6807-6813` accelerates walk and fast-walk actions. The port follows these
paths in `gba/sonic-jam/player.c`, `accelerate()` and `frame_velocity()`.
Character action tables can also supply velocity, so the shared routine
alone is insufficient evidence of equal movement.

## Ordinary-input comparison

Both runs start cold, select Sonic 3 through the normal menus, select Sonic
or Tails, wait at stage entry, then hold Right for 180 display frames without
jumping. Tails is selected by one Left press at Character Select. No RAM is
written. Exact input tapes and the compact per-update measurements are in
`build/sonic-jam/acceleration-audit/` (`*-gba.txt`, `*-original.txt`, `report.json`).

Starting world X is 100. The first 21 movement updates precede the first
enemy interaction:

| Movement update | Sonic X | Tails X | Both velocity magnitudes |
|---|---:|---:|---:|
| 1 | 101 | 101 | 1 |
| 2 | 104 | 104 | 3 |
| 7 | 134 | 134 | 8 |
| 14 | 218 | 218 | 15 |
| 21 | 351 | 351 | 22 |

These positions, velocity values, actions and animation-frame indices match
between characters and between cartridge and port. In the port, both
characters also have identical display-frame timestamps (the 21st movement
update completes 113 display periods after the tape begins holding Right).
The original has at most one display period of character-to-character
variation over this prefix. Later enemy contact is outside the isolated
acceleration measurement.

No slower Sonic ground acceleration was reproduced. This result is limited
to the same level, ordinary ground movement and the tested image; it does
not establish equivalence for spin launches, airborne abilities, slopes,
different starting conditions or an older user ROM. No gameplay change or
replacement ROM was made.

## Sonic 2 slopes: Sonic versus Knuckles

The player clarified that the observation concerns the first Sonic 2 levels.
The Sonic 3 flat-ground result above does not answer that report.

Two additional cold-boot ordinary-input routes were checked on the same ROM
and emulator environments, selecting Sonic 2 Act 1 (level `04`):

1. Wait 286 display periods after confirmation, then hold Right for 1,200.
2. Wait 286 periods, hold Right for 90, release for 360, then hold Right for 1,200.

Knuckles is selected by one Right press at Character Select. All other
inputs are identical. Tapes and compact original/native state reports are
under `build/sonic-jam/sonic2-slope-audit/` and
`build/sonic-jam/sonic2-slope-slow/`. Their generator and comparison scripts
are immediately above those directories in `build/sonic-jam/`.

For each route, Sonic and Knuckles have identical action, X/Y velocity,
X/Y adjustment, slope accumulator, movement state, ground class and world
coordinates at shared update numbers, in both original and ordinary port
runs. Each character was additionally compared to its original with the
exact original input/clock supplied per update: no differences in RAM
`00DE-00EA`, `00EC-00EF`, `00F8-00FF`. This diagnostic is separate from the
ordinary controller runs.

On route 1 the initial uphill samples include `(612,472)`, `(632,461)`,
`(652,449)`, `(672,438)`, `(691,427)`, `(710,416)` for both characters in
both versions. On route 2 both enter that uphill at `(613,472)` with velocity
magnitude 14, versus 28 on route 1. This demonstrates different entry
conditions; it does not identify the cause of the player's observation.

Ghidra's original `29:6871` skips ordinary acceleration for nonzero ground
class. `29:68DF-6976` applies the slope accumulator without a character-ID
branch. The walk, fast-walk and run action records are shared by Sonic and
Knuckles (`27:80C9`, `27:852D`, `27:8112`). Thus entry momentum matters,
but there is no reproduced character advantage on these routes.

The reported harder Sonic ascent remains unresolved. These routes cover
the starting terrain of Act 1, not every hill of Acts 1 and 2, jump/landing
paths or the user's unidentified ROM and input sequence. No gameplay fix
or replacement ROM was made.
