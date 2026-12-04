# Enemy combat comparison

Reference: supported US game.com cartridge, SHA-256
`80d449b89d02ba07ec386c54724e02033eb5373cb6621d5762f7184029ff2cac`.
The original runs in Tigerbyte; the native port runs in Windows mGBA.
Ghidra bank exports identify the handlers executed by the differential tests.
See the [port status](resident-evil-2.md) for user-reported hardware testing.

Current verified BIOS-font ROM: 7,179,488 bytes, SHA-256
`aeba1835aa73bb0ab0aa190cf5ba7bd39d65657a020c0e1dcfa275db1601b1ad`.
The cold-boot/save/load campaign returned to the title with TIME 00:26:02.
The tongue-timing checks below are required before replacing this build.

## Health and damage

| Enemy | Initial HP | Damage to Leon | Handgun / knife / shotgun damage |
|---|---:|---:|---:|
| Zombie, type 1 | 2, 15, 20 or 25, from the room record | 10 | 6 / 3 / 20 |
| Zombie, type 3 | 15, 20, 21, 23, 25 or 30 | 10 | 6 / 3 / 20 |
| Dog, type 9 | 80 | 15 | 6 / 3 / 20 |
| Licker body, type 10 | 110 | 20 | 3 / 1 / 10 |
| Licker tongue, type 11 | 1 | 5 | A hit destroys it |
| Final boss, type 12 | 125 | 20 | 3 / 1 / 6 |

These are cartridge values. The zombie handler at `22:68BC` makes the next
hit lethal when its starting HP is ten or less. A hit leaving 1–10 HP can
also knock it down. Licker and final-boss damage rounding is intentional.
Damage is charged at the recoil animation's third displayed frame
(`23:6EE1–6FAB`), rather than at initial contact.

Load Game restores Leon to 100 HP in the original and the port. It is not
a port-only healing feature. Saving and the final fight do not heal him.

## Confirmed corrections

Zombie contact at `22:7BFF–7D38` runs independently of the enemy's animation
counter. The port previously skipped it during horizontal turns and used an
overly uniform range. It now checks turns too, with same-plane reaches of
35, 27 and 20 pixels. Cross-plane contact retains the cartridge's adjacent-
plane restriction, random roll and unusual byte-indexed sector table.
Grab placement uses the recorded sector, including the centered vertical grab.

The original C escape handler at `23:624E–6329` accepts two presses during
damage poses `72–75`, within ten scene ticks. An early press in initial
grab poses `6E–71` does not count. The port previously accepted one press
immediately and only for zombies. It now uses the original window and also
supports the Licker/tongue and the spider's sustained grab. Vertical escapes
use Leon's `78/79` poses; side escapes use `76/77`. Spider and Licker recoil
poses come from `22:7942` and `22:7329` respectively.

Dog contact at `22:76CF–7736` is also independent of its animation counter.
The port's old test only ran during selected walking frames. The original
20-pixel near limit and 50/45/40-pixel far limits are retained. The separate
turning table at `22:76C2` uses 50/40/35; it is not the attack table.

Licker sensing at `22:7D86–7E92` can create auxiliary actor 11. Its moving
tip then checks contact at `20:4FDE–5029`. The port previously omitted that
actor and grabbed Leon directly from the body's tongue pose, charging 20 HP.
It now creates and draws the tip, advances its original five-tick animation
counter, checks its own 15-pixel reach, and charges 5 HP while it holds Leon.
The body can subsequently take over the grab and charge 20 HP. Contact
interrupts the relevant actor/player counters, as in the original.
The cartridge's retained low X bit in the tongue-choice calculation is preserved.
Shooting the tip selects its own destruction sequence, and removing it does
not prevent the room encounter from being marked cleared.

The [final-boss positioning correction](final-boss-position.md) remains in
place. Its center-seeking branch and weapon recoil/death poses were checked
again alongside the other enemies.

## Avoidance and coverage

The matched first-street scenarios begin at Leon X=100, front plane,
100 HP, and a 25-HP zombie at X=30. They use New Game and ordinary buttons;
no actor placement or HP edits are involved.

* Waiting on any of the three planes eventually lets the zombie catch Leon.
* Walking or running directly past it on the front plane results in a grab
  on both engines. The old port incorrectly allowed the run through its turn.
* Moving to the far plane and running past succeeds without losing HP on both.
* Waiting for the grab, pressing escape twice and passing succeeds at 90 HP
  on both.

Longer button-driven street routes also reach camera `0D` on both engines,
but their contact counts and remaining HP differ with timing and random rolls.
They do not prove that every zombie or every room can be bypassed unharmed.
The port still has measurable residual timing differences; this audit does
not claim cycle-identical simulation of an entire enemy encounter.

Reproduce the focused checks from the repository root:

```powershell
py -3 scripts/resident-evil-2/reference/test_zombie_contact.py
py -3 scripts/resident-evil-2/reference/test_encounters.py --rom dist/resident-evil-2.gba
py -3 scripts/resident-evil-2/reference/test_final_boss.py
py -3 scripts/resident-evil-2/reference/test_enemy_frames.py --rom dist/resident-evil-2.gba
py -3 scripts/resident-evil-2/reference/compare_zombie_routes.py --rom dist/resident-evil-2.gba
py -3 scripts/resident-evil-2/reference/compare_enemy_fights.py --rom dist/resident-evil-2.gba
py -3 scripts/resident-evil-2/reference/compare_enemy_fights.py --rom dist/resident-evil-2.gba --lethal
py -3 scripts/resident-evil-2/reference/test_licker_timing.py --rom dist/resident-evil-2.gba
```

The comparisons cover 77,760 zombie contact decisions, 14,904 Licker/tongue
creation decisions, 4,212 dog and 4,212 tongue contacts, 8,100 incoming-damage
states, 6,480 zombie weapon/recoil states, 1,320 dog/Licker weapon/recoil states,
21,600 final-boss decisions and 750 final-boss weapon/recoil states.
The frame renderer compares all 2,845 ordinary enemy poses, including the
runtime-created tongue, at the center and three edge positions. Perspective
movement remains covered by the separate gameplay pose regressions.
Default tests delete working files; route images/events require `--evidence`.

The idle dog test ends with 25 HP on both engines after five 15-HP hits.
The lethal-shot fixture first verifies the normal 80/110-HP spawn, then
explicitly gives the dog 20 HP or the Licker 10 HP to isolate one shotgun
hit and the complete death sequence. Both engines select the cartridge's lethal
and final resting poses. These are controlled last-hit tests, not full-health victories.
Full-health weapon damage is covered independently by the cartridge CPU matrix.
`--fight` is an optional simple controller diagnostic; it does not assert that
its tactics win or that two independently timed encounters have the same outcome.
A camera transition is never counted as a kill.

The tongue-tempo defect was subsequently traced and corrected. A body pose
selected by sensing could advance past frame zero before the next audio pass,
losing the launch cue. Its startup counter also differed from the cartridge.
The original body handler starts a pose with counter 3 (four ticks), then
reloads 2; the tip reloads 4 (five ticks). The native countdown now preserves
these distinct startup and subsequent intervals, including a forced contact.
The tip also applies the first 20-pixel retract displacement on a missed grab.

More fundamentally, a fixed delay for any active PCM did not reproduce the
cartridge's clock. At `21:62A6` the scene waits eleven BIOS units. During PCM,
one unit advances per forty DAC values, so every observed full PCM scene tick
contains exactly 440 DAC writes. Early and final source banks decode at different
rates. The port now follows the actual cascaded sample counter, retains clock
phase across sample changes, and accounts for the idle remainder when PCM ends
between VBlanks. The idle clock runs at 200 Hz. Both gameplay and the saved clock
use this shared clock; rendering remains independent.

`test_licker_timing.py --rom <ROM>` cold-loads and enters with three different
neutral delays, then checks tongue-frame intervals against the cartridge within
one LCD period, early and late PCM phases, and forward/retract displacements.
It also verifies the 440-DAC-value clock relationship directly in the original.
The FIFO diagnostic checks the production game clock during all 24 sounds and
after playback ends. This closes the measured 17-versus-20-period tempo defect.

## Recorded boss health

In `playthrough-fixed.mp4` (ROM `a83fa607...`), Leon enters with 80 HP,
takes two 20-HP hits and wins with 40 HP. There is no healing during that
fight. The video's initial 80 HP is separate from the 100 HP restored by
the earlier cold load.

The current acceptance route also collects and uses an original storage-box
spray before the sewers, retains the shotgun pickup/fire/reload exercise,
and waits for one natural final-boss strike before continuing the fight.
The encounter starts at the full cartridge value of 125 HP. The winning
input search changes buttons only; it does not change health or enemy records.

In `playthrough-enemy-audit.mp4` on the corrected clock, Leon enters at 70 HP
and receives two 20-HP strikes, at post-load periods 95136 and 96159. He wins
with 30 HP; his health never increases during the encounter. The full route
returns to the title at period 102103, and the complete recording lasts 34:54.51.
