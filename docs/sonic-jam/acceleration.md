# Sonic and Tails ground acceleration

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
