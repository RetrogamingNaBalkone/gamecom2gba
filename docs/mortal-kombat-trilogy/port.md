# Mortal Kombat Trilogy

The USA game.com cartridge converts into a native GBA game with tournament and two-player cable modes. The two dragon emblems in the middle row select Ermac (left) and Noob Saibot (right) from the first visit.

## Build and play

The tested image is `dist/mortal-kombat-trilogy.gba`. To regenerate it, pass the USA cartridge to `dist/gamecom2gba.exe`. To build the converter from source, run these commands from the repository root on Windows.

```powershell
.\scripts\build.ps1 -OutputDirectory build/mortal-kombat-trilogy/candidate
.\build\mortal-kombat-trilogy\candidate\gamecom2gba.exe "originals\mortal-kombat-trilogy\Mortal Kombat Trilogy (USA).zip"
```

Open `build/mortal-kombat-trilogy/candidate/mortal-kombat-trilogy.gba` in mGBA or copy it to a flash cartridge. Conversion accepts a raw dump or its ZIP archive. The input is 2,097,152 bytes with SHA-256 `8b7a4382d1a4042b5d693a0b6694d949c3f818ca762d713c4b7b7659a8ba3044`. Conversion requires only the game cartridge. The original-system comparison also uses the two game.com BIOS archives in `originals/`.

| GBA input | Action |
|---|---|
| D-pad | Navigate menus, move, jump or crouch |
| A | Confirm or punch |
| B | Back in menus or high kick in combat |
| L | Block |
| R | Low kick |
| Start | Skip the introduction or pause and resume combat |

On the original selection grid the dragon emblems remain visible after both unlock codes. The name and animated model identify the highlighted fighter.

A is the single punch button. Distance selects a close or standing punch. Crouch first and press A for the uppercut, or press A in the air for a jumping punch. B and R select high and low kicks. During **Finish Him** or **Finish Her**, the winner can still move, jump, crouch, block and attack. Releasing all controls for 15 refreshes clears partial finishing commands in the port.

Select **Mortal Kombat**, choose a fighter and confirm a ladder. The floor display shows the upcoming opponents. Win two rounds to advance. After a loss, press an action button during the countdown to return to fighter selection. Winning the last bout plays the cartridge's Victory animation.

For a cable match, run the same ROM on two GBAs connected by a GBA multiplayer cable. Choose **VS Kombat** on both machines, pick a fighter on each and press A on each roster. Both controls use the same mapping. Start pauses both machines. Cable bouts currently use the standard match settings.

For Ermac's projectile, enter Down, Down + Back, Back, L. For Noob Saibot's projectile, enter Down, Down + Forward, Forward, L. Forward always points toward the opponent. The diagonal is a distinct step.

## Cartridge implementation

The converter reads the 13 banked fighter action directories at file offset `0x041A39`. The name directory at `0x041AE2` connects the fighter IDs to their cartridge spellings. Each motion record supplies upper and lower body images, frame durations and displacement. The original stores separate alignment, graphics-page and mask information for the body pieces. The converter builds a shared directory of 32 × 32 GBA sprite blocks. The game positions those blocks with OAM and uses separate tile backgrounds for the arena and interface. The 200 × 160 playfield uses the shared case bezel.

The original fighting code reads the two poses at CPU `20:5692` and consumes the displacement fields at `20:5720` and `20:5744`. The body rectangle pairs in RAM start at `0234` and `023C`. The original checks the attack marker in the upper pose at `22:6793`. On the recorded Reptile route a close punch reduced the opponent's health from 75 to 70. The high-kick and regular punch paths set base damage at `22:6A72` and `22:6A86`. The native collision check evaluates four ordered body-rectangle pairs, facing direction and relative reach using the branches at `22:67A3-6854`. A punch at the initial separation missed on the original cartridge and in the two-console GBA test.

## Hidden content and resource audit

| Category | Cartridge evidence and verification status |
|---|---|
| Fighters and graphics | IDs 11 and 12 are Ermac and Noob Saibot. The original code sets bits 6 and 5 of RAM `02D4` at file offsets `0x04F691` and `0x04F63C`. Both fighters have names, portraits, action directories and working selection paths. The original comparison enters each code separately. The GBA route uses the emblems directly. The fighter table has 13 entries. A separate Scorpion selection path remains unconfirmed. |
| Sound | Sound Test entries 1 through 10 play IDs 0 through 9. The original Novice tournament dispatched 15 distinct IDs. See the [cartridge audit](cartridge-audit.md) for all 26 samples, save-dependent damage bonuses and graphics outside the arena lists. |
| Ladders and arenas | CPU `23:73F5` fills the tournament opponent list in RAM `0285–0290`. It reserves the last two slots for Motaro and Shao Khan. Confirming Novice moves them into the fifth and sixth slots. The four ordinary ladders are reachable. All ten entries in `27:8199` contain two layers. The Champion GBA replay traverses all ten. The original Novice replay reached arena IDs 1 through 6. Additional layout records outside this directory have no confirmed use. |
| Menus | On the original, **Up, C, D, B** in Options unlocks the question-mark menu. Its switches cover one-button finishing moves, instant Aggressor and low damage. The corresponding GBA sequence is **Up, L, R, B**. The GBA accepts both finishing sequences and the one-button option. Individual victim reactions remain under comparison. |

## Verification

The two reference tapes boot a fresh Tigerbyte machine, select the cartridge, enter the corresponding original code and confirm the fighter. Each mGBA run starts from a fresh machine, opens the ordinary selector, chooses the emblem, confirms Novice and enters the arena. The test compares the displayed name against the original LCD, checks the selected name tiles again in the fight HUD, checks audio output and observes both health bars lose health.

```powershell
python scripts/mortal-kombat-trilogy/test_port.py build/mortal-kombat-trilogy/candidate/mortal-kombat-trilogy.gba
```

Use `--screenshots DIRECTORY` to retain comparison images. Tests otherwise remove their workspace. The Ghidra scripts for the unlock sites and combat listings are in `analysis/mortal-kombat-trilogy/`. The project and exported disassembly are private build artifacts.

| Check | Result |
|---|---|
| Candidate | 2,853,312 bytes. SHA-256 `655777acc0c4c5be93307e6e031492edadc105e0f4f16972e02db6c02b984864`. |
| Ermac and Noob Saibot | Both reached the first bout from independent cold starts. Their selected names matched cartridge LCD masks, names persisted into the HUD and both sides dealt damage. Foreground floor and rear masonry sample regions were compared against the original. |
| Special commands | Ermac action 29 produced the first effect after 33 refreshes on both machines. Noob Saibot action 28 produced it after 32 on game.com and 33 on GBA. |
| Presentation cadence | All 59 consecutive frame pairs in each 60-refresh approach differed. Ermac moved eight pixels over the same 16-refresh interval on both systems. Timer 2 schedules combat independently of presentation. A separate two-console test measures SIO simulation ticks during simultaneous projectiles. |
| Tournament | The cartridge Novice replay reached Victory with Noob Saibot. The four mGBA keypad replays won 6, 8, 10 and 12 bouts through Victory. The test checks the opponent's last health bar after every bout and identifies the last Victory animation frame in OAM. |
| Cable | Two mGBA 0.10 cores used the native multiplayer SIO driver. The test brings the second console into VS after the first, selects both hidden fighters, checks a missed attack at starting distance and compares health after both players hit. Both consoles agreed on 70/70 health. Simultaneous projectiles remained visible for 92 refreshes and the simulation advanced on 120 consecutive refreshes. |
| Hardware | Physical GBA frame pacing, audio and cable operation await verification. |

Run the ladder test with `python scripts/mortal-kombat-trilogy/test_tournament.py ROM --ladder N` where N is 0 through 3. For the two-console test, set `MGBA_BUILD` to an mGBA 0.10 CMake shared-library build on Linux and run `python3 scripts/mortal-kombat-trilogy/test-link.py ROM`.

## Cartridge comparisons after player reports

The previous GBA image had SHA-256 `516ea86421a839e0e6f04142b23b2fb65cb9c47455d7ff82e8d09bfa5c559bcf`. Tests used fresh Tigerbyte and mGBA sessions.

* On an uninterrupted boot, the original uses page `2A` at LCD y=40 with palettes `A4`, `64` and `24` at frames 2011, 2067 and 2125. The port changes one palette entry for the lettering. The two opening samples are IDs 24 and 25. During a complete Novice replay register `40` was either `00` or `88` after launch. The cartridge used DAC samples with no continuous fight music on this route.
* On the original Cyrax vs Ermac Novice route, press Right four times and Down twice from Reptile, wait 42 refreshes after the last direction, confirm twice and wait for combat. A forward jump caught by Ermac at frame 3254 changed Cyrax from action 10 to 38 with health 75 to 70. In a separate run, walk 40 refreshes and punch. Ermac entered 38 and then 37. The GBA comparison uses 83 refreshes on the ladder selection, 72 moving right and Up for an interrupted jump. AI timing differs. The port follows the airborne branch at `22:6A03` and recovery at `20:5227`.
* Accessory slots at `20:4BE5` and `20:4D1B` use offset 9 for Jade and Ermac and 6 for the other fighters. The same alignment flags as the torso apply. The test replays Cyrax vs Ermac with 28 refreshes on the ladder selection and 65 moving right. Repeated punches previously exposed a partial redraw on frames 393, 461, 529 and 597. The updated BG1 is committed at VBlank. Ten hits advanced damage and Aggressor together, and AGGRESSOR remained legible over Cyrax.
* After the second round on the original Noob route, walking toward the dizzy opponent and pressing A triggered action 22, then victim actions 35 and 25. The GBA Cyrax replay covers crouching, jumping, walking and punching during Finish Him. A separate Noob replay triggered the first finishing animation. Full victim-specific finishing effects remain under comparison.

## Animation and performance review

The comparison used fresh Tigerbyte and mGBA sessions. Run `test_art.py ROM`, `test_animations.py ROM` and `test_ai.py ROM` from the scripts directory for this game. All timing figures count display refreshes.

* The independent pixel decoder compared 542 populated action entries across 13 fighters, including effects and repeated references. All 2,050 converted poses matched the source ink, masks and offsets. Mileena's effect 44, poses 4–6, exceeded the signed X range. Bit 15 of the tile index now distinguishes positive offsets of 128 and 160. Rain's effect 45 and Night Wolf's effect 44 extend above Y −128. Y offsets now use the full byte as distance above the feet. GBA OAM already wraps vertically at 256, but collision coordinates need the full distance.
* The 65 live comparisons cover the selector and four opening moves per fighter. On the selector, the LCD crop at x=0–42, y=42–136 matched for every stable pose. Typical poses now last 29 refreshes instead of 38. Motaro's last 19 instead of 25. For the first Novice fight, wait 278 refreshes after confirming the ladder on game.com or 160 after leaving the tower on GBA. Hold Up, A, B or D (GBA R) for six refreshes. The test compares action and pose order in RAM CB/CE against the displayed OBJ blocks, accounting for poses with identical art. Duration differences were at most four refreshes and vertical jump peaks differed by at most three pixels. The two timers at `20:5131` and `20:52C2` limit action and pose duration separately.
* The original GBA image was 2,853,984 bytes, SHA-256 `a4576efffdd538c770367337c7272285a948da2d0351231a348f8b9f47baf6bc`. Cyrax vs Ermac in `test_port.py` used the same 28-refresh ladder wait and repeated punches. Between mGBA frames 370 and 790, visible changes rose from 294 to 299 of 420 intervals (41.8 to 42.5 changes/s). First and sixth damage appeared at refreshes 394 and 734 on both builds. Through 1050 the counts were 474 and 468 of 680. The CPU now counters after the seventh hit. The tenth hit moved from 1007 to 1193. The test follows the second knockout at 3681 and checks jumping during Finish Him. Visible changes depend on action and idle holds.
* OAM and changed OBJ blocks now publish together. Each actor has twelve 512-byte blocks, and unchanged parts stay in place. The converter rejects oversized poses. A meter-only change restores and publishes 4,800 bytes of BG1 instead of 19,200. Changes to the lower AGGRESSOR text still refresh the entire layer. Both health bars use one packed word per four pixels across all eight scanlines.

## Opponents and special moves

The difficulty selector at `23:76B0` writes RAM 0271. The native CPU uses the four thresholds, floor and health adjustment at `22:6EAD`, ranged defense at `22:6D34`, and the special-move branch after a health deficit at `22:6F6B`. The timing of decisions and random draws is approximate. With Reptile stationary on Novice, `test_ai.py` matches the first opponent by varying the ladder wait. It samples the cartridge every four refreshes and GBA every refresh. The observation window is 720 refreshes.

| Difficulty | 0271 | CPU | First damage, original / GBA | Original special actions | GBA 18-HP hits |
|---|---|---|---|---|---|
| Very Easy | 00 | Night Wolf | 232 / 572 | 29 | 676 |
| Easy | 30 | Noob Saibot | 152 / 256 | 29 | 691 |
| Medium | 90 | Cyrax | 116 / 125 | none | none |
| Hard | F0 | Cyrax | 96 / 125 | 28 | none |

An 18-HP hit indicates a successful special. A miss or block can hide an attempt in this measure. In a separate sweep varying ladder waits by 0–7 refreshes with unrestricted opponents, median first damage was 214/270.5, 108/198, 102/177 and 112/177 respectively. Medium and Hard had the same first-hit times in this small GBA sample. The original sometimes opens with a jumping kick. The port still tends to walk in and can wait longer on Very Easy.

Run `test_specials.py --diagnose-bd` for the cartridge and `test-link.py ROM --roster` for two mGBA cores. The latter checks action-specific tile data for each player on both consoles, facing opposite ways. All 26 commands showed their expected art on both sides. Mileena's hold command now requires 18 refreshes of A before release and another press. On the original 16 failed and 20 succeeded on the sampled route.

Stock Tigerbyte dispatched 24 of 26 commands. Cyrax requires B+D (GBA B+R) after Back, neutral, Back or Forward, neutral, Forward. The checks at `22:7853` and `22:787B` require EF=09. Stock Tigerbyte returned 01. A temporary diagnostic host accepted the D scan at FFFE with B held. Both commands then gave 09 and actions 29 and 28 on the unchanged cartridge. This test leaves the installed emulator untouched.

## Finishing moves

Run `test_finish.py ROM`. Each fighter starts from a cold boot and wins two rounds using keypad input. The test restores the second knockout in memory for each command. F means toward the opponent and a dash means release all buttons.

| Action | GBA input |
|---|---|
| Fatality 1 (30) | F, –, F, Down, Down+A |
| Fatality 2 (31) | Down, F, –, F, –, F, L |
| Brutality (33) | A, –, A, L, R, B, L, R, B, L, A, L |

All 33 branches showed the expected attacker pose sequence and reached victory. The test checks victim movement and effect completion. Noob's first Fatality has a slot for effect 44 but no launch marker. The victory transition now waits for an active effect. Brutality closes to approximately 22 pixels and triggers a hit reaction on the first marked pose. These spacing and reaction choices are estimates. Motaro and Shao Kahn have empty finishing slots. Both won directly in mGBA. The cartridge also excludes matches against them at `22:60A9–60B6`.

The cartridge command matcher starts at `22:733D`. On the Noob Novice replay, wait 100 refreshes after frame 5802 and hold each step for three refreshes. Stock Tigerbyte set F7 to 10, 40 and 20 hex for the three inputs, but the comparison at `22:6005` branched to ordinary control at `61C5`. These runs verify recognition only. The mGBA checks do not establish frame parity with a complete original finisher.

## Additional voices

The [cartridge audit](cartridge-audit.md) found no requests for these samples. The port plays the cartridge audio at events based on PlayStation Trilogy. No PlayStation disc was available for timing measurements.

* **Toasty (10)** can follow a connected, unblocked uppercut. The [PlayStation notes](https://www.ggmania.com/gimmecheat.php?cheat=3321) associate the cue with successful uppercuts. The port uses a frame-based one-in-four approximation independent of AI randomness. It replaces that impact sound on the single sample channel.
* **Shao Kahn's laugh (20)** uses Down, release, Down, A. The [PlayStation guide](https://www.scribd.com/document/777904612/PlayStation-Player-s-Guide-2-Douglas-F-Arnold-September-1996) specifies Down, Down, Low Punch. A is the only punch button on this port.
* **Flawless Victory (22)** plays once for a round won with all 75 HP, after the finishing window where applicable. It waits for the current sample to end.

`test_voices.py ROM` matches PCM from the mGBA libretro stereo stream at 65,536 Hz against the converted clips. An uppercut that reduced 75 HP to 67, the laugh command and a 75–0 win scored 0.948, 0.992 and 0.994 respectively. A miss, a single Down and a 41–0 win all scored below 0.54.

## Fidelity limits

The native AI uses distance, stance, projectile and attack rules from the inspected handlers. Its decisions and the tournament order can differ from a cartridge replay. Exact timing of all special moves, finishing effects and victim reactions across all 13 fighters has not been established. Some menu transitions, story text timing and sound triggers still differ.
