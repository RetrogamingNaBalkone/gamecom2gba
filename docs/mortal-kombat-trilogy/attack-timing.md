# Attack duration on game.com and GBA

## Per-fighter attack timer

The [controlled results](attack-clock.csv) cover 258 fighter and input combinations across all 13 fighters. Each of the 477 setups runs twice, once with release and once with guard. All 954 completed within the shortest measured cartridge duration for that fighter and input. In the release trials 368 matched that limit and 109 finished one to six refreshes earlier. The largest reduction from the previous port was 23 refreshes for close A with Cyrax and Sektor.

With [normal AI](attack-clock-live.csv), 403 of 438 trials completed on both machines. No GBA attack exceeded its paired duration. Another 23 completed only on GBA, ten only on game.com and two on neither machine. Blank durations mean no completed action. The bounds apply to these inputs and timer phases. A different jump entry, CPU workload or interruption can change the comparison.

The countdown advances once per simulation tick. Each fighter has an independent deadline for the selected action. The converter stores the sum of the original pose weights with each sequence. The game rounds cumulative pose boundaries within the deadline, keeping the keypad startup and contact rules. Motion and recovery share the same deadline. A jump attack uses the remaining flight time. Scripted finishers have their own timing.

Ground limits use the minimum completed duration for each fighter and action across both input tails, distances and CPU settings, retaining faster previous GBA timings. The three flight limits group attacks by jump direction and include elapsed takeoff time. The deadline covers the attack state. A subsequent guard may take another tick and a projectile can remain active after recovery.

Run `py scripts/mortal-kombat-trilogy/test_attack_clock.py dist/mortal-kombat-trilogy.gba` for controlled trials and add `--live` for normal AI. Use `--csv PATH` to export either run. The reference columns in attack-timing.csv include separate guard replay durations. Preserve that baseline when testing a new image.

## Before the timer change

Each cell gives **game.com / GBA (GBA minus game.com)** in display refreshes. A positive number means the GBA fighter stays in that action longer. One refresh takes about 16.7 ms. The [detailed results](attack-timing.csv) include input latency, attack markers, damage and the first subsequent guard. These are individual replays. Opponent behavior, impact and cartridge timer phase can change the result.

* **No suffix** means both opponents used normal AI in the opening bout. **s** marks a controlled pair with a stationary opponent. This covers close attacks and interrupted opening attacks. **m** pairs a live cartridge move with a staged GBA move because the GBA attack was interrupted and the staged cartridge command did not start.
* **!** means only one side dealt damage. Compare those rows cautiously. The target's movement and the duration of a hit reaction can affect the result. A dash means that the fighter lacks that move.
* Inputs use GBA labels. R corresponds to D on game.com. Back and forward are relative to the starting position. The air rows distinguish vertical, forward and backward jumps and both kick buttons even where they share an action. [Special commands](specials.md) use cartridge IDs 28 and 29. Cyrax 29 is a relocation. Finishing sequences use their own [separate tests](port.md).
* All 11 fighters with crouching attacks took longer on GBA for missed Down + R (7 to 15 extra refreshes, median 12) and Down + A (7 to 16, median 11). Down + B was shorter for Cyrax, Sektor and Night Wolf. All 39 standing attacks at opening distance were within five refreshes. Close A showed a larger difference for Sektor and Cyrax in the staged trial.

## Measurement

The USA cartridge SHA-256 is `8b7a4382d1a4042b5d693a0b6694d949c3f818ca762d713c4b7b7659a8ba3044`. The original-palette GBA image is 2,981,092 bytes, SHA-256 `d886ec25c35f38e60ef0ee074fb97f886504094c03ed82832b1fa05b295ec132`. Tigerbyte and silent mGBA libretro ran the Novice opening. The Tigerbyte input shim recognizes the B+D strobe for Cyrax. Physical hardware remains untested.

The timer starts on the first sampled attack action and ends at its first transition to idle or guard. Bank 20 at 5131 loads the cartridge action deadline separately from pose durations. The port advances poses to the end of the sequence. In fight.h, frame_duration uses approximately 3.2 refreshes per duration unit for standing attacks and 4.17 for many other actions. The port also assigns keypad startup and a limited hit window to actions 2, 3 and 18-20. Consequently one global speed adjustment cannot align the timings. The results describe attack states, not the lifetime of a projectile after its owner recovers.

The CSV contains 219 live routes and 477 controlled routes, each replayed with neutral input and again with guard after the command. The first 120-pixel trials start at the normal positions. Controlled trials set positions before input and suppress CPU decisions at 22:6CB7 or via the GBA think countdown. This changes game.com polling speed. In 44 controlled special trials the original command did not start. All 26 special actions started with live AI. An interrupted or unrecognized action has no full duration. Opponents can differ between emulators.

* **start** counts from the beginning of the input sequence, including preparatory movement. Directions precede grounded attacks by eight refreshes, vertical jumps by 18 and diagonal jumps by 22. Regular attack buttons stay down for five refreshes.
* **duration** counts consecutive samples in the selected action. **delta** uses only completed pairs. Diagonal punch FC on game.com maps to action 6 on GBA.
* **marker** is the first sampled active body piece or effect relative to action start, following 22:6793 and the GBA pose flag. An effect can appear before it deals damage. **hit** identifies the first opponent HP loss, including delayed projectiles. Empty fields mean no observation.
* **guard** is the offset of the first guard state in the independent replay holding C on game.com or L on GBA. This tests when normal blocking resumes. It does not measure special cancels.

Rayden's Down + R lasts 38/53 with release and 46/53 on the staged 20-pixel hit. Keeping Down pressed throughout a separate opening replay gave 40/53. The previous image displayed its standing flash on refresh 62 compared with 50 on game.com. This 12-refresh difference measured presentation from the first Down sample, not the length of the attack state.

## Reproducing the previous build measurements

Run audit_timing.py with the previous GBA ROM and an output path under build/mortal-kombat-trilogy. Use neutral.json with default options, guard.json with --guard, normal.json with --live and block.json with --live --guard. Use --serial if multiprocessing is unavailable. Then run summarize_timing.py with the folder containing the four traces and the documentation output folder. The latter writes attack-timing.csv and updates the tables below.


## Ground attacks

| Fighter | A | B | R | close A | close B | close R |
|---|---:|---:|---:|---:|---:|---:|
| Kitana | 32/31 (-1) | 35/35 (+0) | 26/25 (-1) | 48/57 (+9)s | 15/16 (+1)s | 15/16 (+1)s |
| Rain | 47/47 (+0) | 25/25 (+0) | 24/25 (+1) | 49/57 (+8)s | 42/49 (+7)s | 42/49 (+7)s |
| Rayden | 38/38 (+0) | 36/35 (-1) | 25/25 (+0) | 31/32 (+1)s | 43/50 (+7)s | 42/50 (+8)s |
| Reptile | 51/47 (-4) | 27/25 (-2) | 28/25 (-3) | 48/57 (+9)s | 41/49 (+8)s | 41/49 (+8)s |
| Mileena | 32/31 (-1) | 37/35 (-2) | 27/25 (-2) | 67/83 (+16)s | 16/16 (+0)s | 17/16 (-1)s |
| Jade | 31/31 (+0) | 34/35 (+1) | 25/25 (+0) | 65/83 (+18)s | 14/16 (+2)s | 14/16 (+2)s |
| Cyrax | 18/18 (+0) | 23/25 (+2) | 24/25 (+1) | 81/103 (+22)s | 13/16 (+3)s | 13/16 (+3)s |
| Sektor | 39/38 (-1) | 26/25 (-1) | 25/25 (+0) | 88/111 (+23)s | 17/16 (-1)s | 17/16 (-1)s |
| Night Wolf | 38/38 (+0) | 29/25 (-4) | 27/25 (-2) | 55/67 (+12)s | 43/49 (+6)s | 43/49 (+6)s |
| Motaro | 31/31 (+0) | 34/35 (+1) | 35/35 (+0) | 37/41 (+4)s | 36/46 (+10)s | 36/46 (+10)s |
| Shao Khan | 30/28 (-2) | 29/29 (+0) | 30/29 (-1) | 33/37 (+4)s | 33/38 (+5)s | 34/38 (+4)s |
| Ermac | 49/47 (-2) | 27/25 (-2) | 26/25 (-1) | 49/57 (+8)s | 43/49 (+6)s | 43/49 (+6)s |
| Noob Saibot | 52/47 (-5) | 28/25 (-3) | 28/25 (-3) | 47/57 (+10)s | 41/49 (+8)s | 42/49 (+7)s |

## Directional attacks

| Fighter | back B | back R | down A | down B | down R |
|---|---:|---:|---:|---:|---:|
| Kitana | 60/65 (+5) | 68/53 (-15)! | 31/45 (+14) | 57/66 (+9) | 41/53 (+12) |
| Rain | 59/65 (+6) | 77/74 (-3) | 37/45 (+8) | 57/66 (+9) | 42/53 (+11) |
| Rayden | 50/45 (-5) | 65/74 (+9) | 33/49 (+16) | 54/66 (+12) | 38/53 (+15) |
| Reptile | 61/65 (+4) | 86/74 (-12)! | 38/45 (+7) | 55/66 (+11) | 42/53 (+11) |
| Mileena | 61/65 (+4) | 62/53 (-9) | 31/45 (+14) | 59/66 (+7) | 46/53 (+7) |
| Jade | 58/65 (+7) | 70/53 (-17)! | 32/45 (+13) | 59/66 (+7) | 42/53 (+11) |
| Cyrax | 30/41 (+11) | 30/41 (+11) | 34/45 (+11) | 71/66 (-5) | 46/61 (+15) |
| Sektor | 31/41 (+10) | 58/70 (+12) | 43/50 (+7) | 73/66 (-7) | 40/53 (+13) |
| Night Wolf | 51/45 (-6) | 50/62 (+12) | 63/79 (+16) | 73/66 (-7) | 44/53 (+9) |
| Motaro | - | - | - | - | - |
| Shao Khan | - | - | - | - | - |
| Ermac | 61/65 (+4) | 86/74 (-12)! | 35/45 (+10) | 53/66 (+13) | 38/53 (+15) |
| Noob Saibot | 60/65 (+5) | 80/74 (-6) | 37/45 (+8) | 54/66 (+12) | 39/53 (+14) |

## Air attacks

| Fighter | UP A | UP B | UP R | UP RIGHT A | UP RIGHT B | UP RIGHT R | UP LEFT A | UP LEFT B | UP LEFT R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Kitana | 25/25 (+0) | 24/25 (+1) | 25/25 (+0) | 42/43 (+1)s | 41/43 (+2)s | 46/43 (-3) | 43/43 (+0) | 44/43 (-1) | 44/43 (-1) |
| Rain | 25/25 (+0) | 25/25 (+0) | 25/25 (+0) | 39/40 (+1)s | 40/40 (+0)! | 41/40 (-1)! | 40/40 (+0) | 42/40 (-2) | 41/40 (-1) |
| Rayden | 24/23 (-1) | 24/23 (-1) | 25/23 (-2) | 43/43 (+0)s | 43/43 (+0)! | 43/43 (+0)! | 43/43 (+0) | 44/43 (-1) | 42/43 (+1) |
| Reptile | 22/25 (+3)s | 24/25 (+1) | 26/25 (-1) | 38/40 (+2)s | 40/40 (+0)! | 40/40 (+0)! | 38/40 (+2)s | 40/40 (+0) | 40/40 (+0) |
| Mileena | 24/25 (+1) | 26/25 (-1) | 27/25 (-2) | 47/43 (-4)! | 44/43 (-1)s | 43/43 (+0)s | 44/43 (-1) | 44/43 (-1) | 45/43 (-2) |
| Jade | 25/25 (+0) | 24/25 (+1) | 24/25 (+1) | 42/43 (+1)s | 42/43 (+1)! | 43/43 (+0)! | 44/43 (-1) | 46/43 (-3)! | 44/43 (-1)! |
| Cyrax | 26/25 (-1) | 26/25 (-1) | 26/25 (-1) | 41/40 (-1)! | 40/40 (+0)! | 40/40 (+0)! | 40/40 (+0) | 41/40 (-1) | 41/40 (-1) |
| Sektor | 26/25 (-1) | 26/25 (-1) | 26/25 (-1) | 37/40 (+3)s | 42/40 (-2) | 42/40 (-2) | 40/40 (+0) | 40/40 (+0) | 40/40 (+0) |
| Night Wolf | 25/25 (+0) | 24/25 (+1) | 24/25 (+1) | 40/40 (+0)! | 37/40 (+3)s | 38/40 (+2)s | 39/40 (+1) | 39/40 (+1) | 41/40 (-1) |
| Motaro | - | - | - | - | - | - | - | - | - |
| Shao Khan | - | - | - | - | - | - | - | - | - |
| Ermac | 25/25 (+0)s | 25/25 (+0) | 26/25 (-1) | 40/40 (+0)s | 41/40 (-1)! | 41/40 (-1)! | 40/40 (+0)s | 40/40 (+0) | 40/40 (+0) |
| Noob Saibot | 26/25 (-1) | 25/25 (+0) | 26/25 (-1) | 37/40 (+3)s | 44/40 (-4) | 45/40 (-5) | 39/40 (+1) | 41/40 (-1) | 42/40 (-2) |

## Special moves

| Fighter | special 28 | special 29 |
|---|---:|---:|
| Kitana | 85/99 (+14)! | 87/95 (+8)m |
| Rain | 73/74 (+1) | 60/58 (-2) |
| Rayden | 80/83 (+3)! | 104/112 (+8) |
| Reptile | 140/158 (+18) | 88/94 (+6)! |
| Mileena | 56/54 (-2)m | 54/50 (-4) |
| Jade | 40/41 (+1) | 52/55 (+3) |
| Cyrax | 69/74 (+5) | 84/102 (+18)m |
| Sektor | 54/49 (-5) | 85/88 (+3) |
| Night Wolf | 95/101 (+6) | 99/104 (+5)! |
| Motaro | 66/74 (+8)! | 53/53 (+0) |
| Shao Khan | 58/58 (+0) | 65/62 (-3) |
| Ermac | 54/58 (+4)! | 75/74 (-1) |
| Noob Saibot | 75/74 (-1) | 111/125 (+14)m |
