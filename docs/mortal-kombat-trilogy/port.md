# Mortal Kombat Trilogy

The USA game.com cartridge converts into a native GBA game with tournament and two-player cable modes. The two dragon emblems in the middle row select Ermac (left) and Noob Saibot (right) from the first visit.

The opening story stays at full contrast for 12 seconds so there is time to read it. Press A or Start to go straight to the menu.

Special moves now deal 8 to 18 HP according to reach, timing and risk. See the [move list and balance results](specials.md) for all 26 commands and the remaining repeat strategies.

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
| Forward, release, hold Forward | Run toward the opponent. Release to stop. Motaro and Shao Khan can only walk. |
| A | Confirm or punch |
| B | Back in menus or high kick in combat |
| L | Block |
| R | Low kick |
| Start | Skip the introduction or pause and resume combat |

On the original selection grid the dragon emblems remain visible after both unlock codes. The name and animated model identify the highlighted fighter.

A is the single punch button. Distance selects a close or standing punch. Press Down + A for an uppercut, Down + B or R for a crouching kick, or Back + R for a sweep. You can press the direction and attack together. Crouch first and hold Down + L for a low block. Press A in the air to punch or B or R to kick. You can press the attack together with Up. For a diagonal jump, hold a side and press Up, or hold Up and add a side within five ticks (about 83 ms). Motaro and Shao Khan have no air attacks on the cartridge. B and R select high and low kicks. During **Finish Him** or **Finish Her**, the winner can still move, jump, crouch, block and attack. Releasing all controls for 15 refreshes clears partial finishing commands in the port.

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
| [Special damage build](specials.md) | 2,981,004 bytes, original palette. SHA-256 6e3335690395177ad3e0654e2fb88ae81a913b9e3de2f38aba4a6ffddb19360b. |
| Attack and knockout build | 2,980,664 bytes, original palette. SHA-256 `0c34dda937238d6aa16f2957155892a206df2d028e70826f0acaad9a9f6fb903`. |
| Jump attack build | 2,979,232 bytes with the default palette. SHA-256 `620c5f6d2ca2015c11ae5723045149c49ce9a4f6bcb9c85024e1e152a19f9d15`. |
| [Palette build](../palettes.md) | 2,978,028 bytes with the default palette. SHA-256 `a19f572eec596609a27735fc39e5c9ba8364e8cb65f85bf168fa4808d5de8277`. |
| Pre-palette control | 2,977,576 bytes. SHA-256 `4ffc94b15e184d04a6a9c3f9f891130b611844ba1296cbc4598515dbadedf9f1`. |
| Opening story | Cold boot, no input after launching the cartridge. Tigerbyte showed full contrast at refresh 2125 and the menu at 2172. The previous mGBA build (`152ed206`) switched at 663 and 709. The port deliberately extends the hold to 720 refreshes (663 through 1382). A and Start each reached the menu when pressed after 800 refreshes. |
| Low-health victory | In silent mGBA, `test_finish.py ROM 12` wins as Noob Saibot with 12 HP by keypad. DANGER remains during FINISH HIM and clears on the first WINS frame for all four finishes and the timeout. The previous build (`a08054d8`) retained it. Physical GBA verification is pending. |
| Running | Tigerbyte and mGBA, Reptile on Novice. Both covered 16 pixels in 16 refreshes. The GBA test covers all 13 fighters and eight special commands containing a double forward. |
| Ermac and Noob Saibot | Both reached the first bout from independent cold starts. Their selected names matched cartridge LCD masks, names persisted into the HUD and both sides dealt damage. Foreground floor and rear masonry sample regions were compared against the original. |
| Special commands | Ermac action 29 produced the first effect after 33 refreshes on game.com and 34 on GBA. Noob Saibot action 28 produced it after 32 on game.com and 34 on GBA. |
| Presentation cadence | With Ermac and Noob, 49/59 frame pairs changed during the interrupted walk and 59/59 during a forward jump. Ermac moved eight pixels over the same 16-refresh interval on both systems. Timer 2 schedules combat independently of presentation. A separate two-console test measures SIO simulation ticks during simultaneous projectiles. |
| Tournament | The cartridge Novice replay reached Victory with Noob Saibot. The four mGBA keypad replays won 6, 8, 10 and 12 bouts through Victory. The test checks the opponent's last health bar after every bout and identifies the last Victory animation frame in OAM. |
| Cable | Two mGBA 0.10 cores used the native multiplayer SIO driver. The test brings the second console into VS after the first, selects both hidden fighters, checks a missed attack at starting distance and compares health after both players hit. Both consoles agreed on 70/70 health. Simultaneous projectiles remained visible for 92 refreshes and the simulation advanced on 120 consecutive refreshes. |
| Hardware | Physical GBA frame pacing, audio and cable operation await verification. |

Run the ladder test with `python scripts/mortal-kombat-trilogy/test_tournament.py ROM --ladder N` where N is 0 through 3. For the two-console test, set `MGBA_BUILD` to an mGBA 0.10 CMake shared-library build on Linux and run `python3 scripts/mortal-kombat-trilogy/test-link.py ROM`.

## Combat regression checks

Run `py scripts/mortal-kombat-trilogy/test_combat.py dist/mortal-kombat-trilogy.gba` from the repository root. Each replay boots into Novice using keypad input. The test reads the combat state in Tigerbyte and mGBA and checks the GBA guard tiles during recoil. Refresh indices start at zero after the opening wait. Opponents and attack times can vary between systems.

| Input | Result on both systems |
|---|---|
| Night Wolf, hold block or crouch for 6 refreshes then hold Down + block | The first low kick (15) takes 75 HP to 74 and causes recoil (34) in both stances. Ermac hits at 96 standing and 95 crouching on game.com. Jade hits at 84 in both GBA trials. |
| Reptile vs Noob, hold block | The first punch costs 1 HP. Reptile keeps his guard up while moving from X 40 to 29 over 18 refreshes, returns to idle and blocks again. Contact starts at 86 on game.com and 82 on GBA. |
| Reptile, Down for 6 then Down + block for 320 | Low guard persists to contact at 150 / 256. The recoil lasts 14 / 18 refreshes. Both resume standing guard after recovery. |
| Reptile, Down for 8 then press each action button for 6 | Keeping Down held selects the uppercut, either crouching kick or low guard. Releasing Down on the button press lets the crouch finish without triggering those actions. |
| Rayden and Jade, Forward for 55, Down for 6, Down + either kick for 5 | Each unblocked kick against a grounded opponent away from the wall takes 75 HP to 72 and triggers reaction 34. |
| Ermac and Noob projectiles, 5 refreshes per step | The first clean hit takes 75 HP to 57 on the cartridge or 67 on GBA and raises the shooter's Aggressor meter from 0 to 7. |

Standing guard can block low kicks on the USA cartridge. Low guard can prevent contact outright on the lower-body path at `22:6881` and `22:69A3`. Once a hit connects, `22:69E9-69F9` routes either guard to the same damage calculation. Both take one point before bonuses at `22:6B1E`.

Bank `22:6431` checks Down again on the attack sample. The branches at `22:6AA5–6B22` distinguish a crouching kick, a hit near the arena boundary and a blocked hit. On block, `22:6AF2` and the pose override at `20:56E5` combine reaction 34's motion with the standing or crouching guard art from `22:6C35 + 10 × ID + 6/8`. Projectile contact at `22:6746` passes the fighter to the meter update at `22:6B22`.

The previous image (`41d2e566`, 2,958,228 bytes) and this build both showed 459 visible changes over 680 refresh intervals on the Cyrax vs Ermac replay below. Hits one and six still landed at 478 and 815. The finish test now reads the winner's facing from the sprite flip after the knockout because the two torsos can overlap. Rain's opening Fatality pose receives its full duration before the second pose starts.

The two-console run dispatched all 26 commands for both players. The keypad and both diagnostic runs completed all 33 finishing sequences and the two boss victories. In the first diagnostic run, Reptile's Brutality against Sektor still gives eight contacts instead of nine. With nine extra refreshes before command entry both machines give eight. See the timing and reaction audit below for the recovery boundary.

## Cartridge comparisons after player reports

### Double forward

The previous 2,958,380-byte image (`7703d591`) kept walking after a second forward press in regular combat. The cartridge arms bit 6 of the fighter flags on release at `22:6204–621F`. The branch at `22:6393–63B7` checks the fighter and remaining stamina before starting action 16. The port now uses the same input handler during combat and manual movement in Finish Him.

From a cold boot choose Reptile and Novice. Wait 278 refreshes after ladder confirmation on game.com or 160 after leaving the tower on GBA. Hold Right for eight refreshes, release for eight, hold Right for 18 and release for four. Both versions show the first two running poses and stop on release. The GBA test matches the visible OBJ tiles and subtracts each pose's horizontal offset before measuring travel. On this route a gap of 52 refreshes still starts a run and 53 gives a walk.

The cartridge counts CPU passes at `22:61EB` and drains two stamina units at a time at `22:6454`. Its timing varies with scene load. The port approximates the measured window with 52 simulation ticks, budgets 80 ticks of running and restores the budget after 116 ticks of rest. Exhaustion prevents a new start. Exact recovery timing across scenes and physical GBA input remain unverified.

The previous GBA image had SHA-256 `516ea86421a839e0e6f04142b23b2fb65cb9c47455d7ff82e8d09bfa5c559bcf`. Tests used fresh Tigerbyte and mGBA sessions.

* On an uninterrupted boot, the original uses page `2A` at LCD y=40 with palettes `A4`, `64` and `24` at frames 2011, 2067 and 2125. The port changes one palette entry for the lettering. The two opening samples are IDs 24 and 25. During a complete Novice replay register `40` was either `00` or `88` after launch. The cartridge used DAC samples with no continuous fight music on this route.
* On the original Cyrax vs Ermac Novice route, press Right four times and Down twice from Reptile, wait 42 refreshes after the last direction, confirm twice and wait for combat. A forward jump caught by Ermac at frame 3254 changed Cyrax from action 10 to 38 with health 75 to 70. In a separate run, walk 40 refreshes and punch. Ermac entered 38 and then 37. The GBA comparison uses 83 refreshes on the ladder selection, 72 moving right and Up for an interrupted jump. AI timing differs. The port follows the airborne branch at `22:6A03` and recovery at `20:5227`.
* Accessory slots at `20:4BE5` and `20:4D1B` use offset 9 for Jade and Ermac and 6 for the other fighters. The same alignment flags as the torso apply. The test replays Cyrax vs Ermac with 28 refreshes on the ladder selection and 65 moving right. Repeated punches previously exposed a partial redraw on frames 393, 461, 529 and 597. The updated BG1 is committed at VBlank. Ten hits advanced damage and Aggressor together, and AGGRESSOR remained legible over Cyrax.
* After the second round on the original Noob route, walking toward the dizzy opponent and pressing A triggered action 22, then victim actions 35 and 25. The GBA Cyrax replay covers crouching, jumping, walking and punching during Finish Him. A separate Noob replay triggered the first finishing animation. Full victim-specific finishing effects remain under comparison.

## Animation and performance review

The comparison used fresh Tigerbyte and mGBA sessions. Run `test_art.py ROM`, `test_animations.py ROM` and `test_ai.py ROM` from the scripts directory for this game. All timing figures count display refreshes.

* The independent pixel decoder compared 637 populated action entries across 13 fighters, including effects and repeated references. All 2,695 converted poses matched the source ink, masks and offsets. Mileena's effect 44, poses 4–6, exceeded the signed X range. Bit 15 of the tile index now distinguishes positive offsets of 128 and 160. Rain's effect 45 and Night Wolf's effect 44 extend above Y −128. Y offsets now use the full byte as distance above the feet. GBA OAM already wraps vertically at 256, but collision coordinates need the full distance.
* The 65 live comparisons cover the selector and four opening moves per fighter. On the selector, the LCD crop at x=0–42, y=42–136 matched for every stable pose. Typical poses now last 29 refreshes instead of 38. Motaro's last 19 instead of 25. For the first Novice fight, wait 278 refreshes after confirming the ladder on game.com or 160 after leaving the tower on GBA. Hold Up, A, B or D (GBA R) for six refreshes. The test compares action and pose order in RAM CB/CE against the displayed OBJ blocks, accounting for poses with identical art. Duration differences were at most four refreshes and vertical jump peaks differed by at most three pixels. The two timers at `20:5131` and `20:52C2` limit action and pose duration separately.
* Compared with the previous 2,853,312-byte GBA image (`655777acc0c4c5be93307e6e031492edadc105e0f4f16972e02db6c02b984864`), the extra victim tracks, timing code and expanded directory cost 104,356 bytes. Cyrax vs Ermac uses the same 28-refresh ladder wait, 65 moving right and repeated punches. Visible changes fell from 299 to 292 over intervals 370–790 and from 468 to 459 through 1050. The opponent now opens with a jump. First damage shifted from 394 to 478 and sixth from 734 to 815. The first six hits span 340 and 337 refreshes respectively. The HUD check covers ten hits and the test still jumps during Finish Him. The pose fixes add 424 bytes over the 2,957,668-byte build (`36a8fbc1`). The same replay still shows 292/420 and 459/680 visible changes, with damage at refreshes 478 and 815 for hits one and six. The second timing pass adds 288 bytes over `382ec210` with the same visible counts and hit timings.
* OAM and changed OBJ blocks now publish together. Each actor has twelve 512-byte blocks, and unchanged parts stay in place. The converter rejects oversized poses. A meter-only change restores and publishes 4,800 bytes of BG1 instead of 19,200. Changes to the lower AGGRESSOR text still refresh the entire layer. Both health bars use one packed word per four pixels across all eight scanlines.

## Opponents and special moves

The difficulty selector at `23:76B0` writes RAM 0271. The native CPU uses the four thresholds, floor and health adjustment at `22:6EAD`. The timer sum at `23:7E8B`, accumulator at `22:6ED1` and repeated long-range choices at `22:6FD9` mean the opening walk can turn into a forward jump or a jumping kick. All 32 stationary Reptile replays showed a jump. The port approximates the decision rate with up to four draws per refresh and rechecks the long-range choice during the walk.

Run `test_ai.py ROM --sweep`. With Reptile standing still on Novice, start observation after 268 cartridge refreshes following confirmation (previously 278, which missed some openings) and 150 on GBA. Sample every two refreshes on Tigerbyte and every refresh on mGBA for 730 refreshes. The first pair uses the same CPU. The sweep varies ladder waits by 0–7 and can change opponents. Times are original / GBA. An attack means a cartridge action ID or a distinguishable GBA attack pose. A shared pose can delay detection.

| Difficulty | CPU | First attack | First damage | Median attack | Median damage |
|---|---|---|---|---|---|
| Very Easy | Night Wolf | 136 / 134 | 242 / 375 | 144 / 137.5 | 224 / 218.5 |
| Easy | Noob Saibot | 4 / 102 | 162 / 102 | 53 / 62.5 | 116 / 147 |
| Medium | Cyrax | 102 / 101 | 126 / 115 | 102 / 98 | 111 / 116 |
| Hard | Cyrax | 104 / 101 | 106 / 115 | 104 / 98 | 122 / 116 |

Previous GBA median damage times were 270.5, 198, 177 and 177. The new results still differ across individual bouts. Damage can follow a missed first attack. The matched Medium and Hard openings still have identical GBA timing.

Run `test_specials.py --diagnose-bd` for the cartridge and `test-link.py ROM --roster` for two mGBA cores. The latter checks action-specific tile data for each player on both consoles, facing opposite ways. All 26 commands showed their expected art on both sides. Mileena's hold command now requires 18 refreshes of A before release and another press. On the original 16 failed and 20 succeeded on the sampled route.

Stock Tigerbyte dispatched 24 of 26 commands. Cyrax requires B+D (GBA B+R) after Back, neutral, Back or Forward, neutral, Forward. The checks at `22:7853` and `22:787B` require EF=09. Stock Tigerbyte returned 01. A temporary diagnostic host accepted the D scan at FFFE with B held. Both commands then gave 09 and actions 29 and 28 on the unchanged cartridge. This test leaves the installed emulator untouched.

## Finishing moves

The port intentionally clears DANGER for both sides when WINS appears. On the USA cartridge in Tigerbyte, replaying `original-finish.txt` with Noob's HP set to 12 in RAM at 0x0272 on frame 5650 and releasing the keys after frame 5802 left DANGER partly covered by NOOB SAIBOT WINS at refresh 6302.

Run `test_finish.py ROM`. Each fighter starts from a cold boot and wins two rounds using keypad input. The test restores the second knockout in memory for each command. F means toward the opponent and a dash means release all buttons.

| Action | GBA input |
|---|---|
| Fatality (30) | F, –, F, Down, Down+A |
| Friendship (31) | Down, F, –, F, –, F, L |
| Babality (32) | F, �, Back, �, Back, A |
| Brutality (33) | A, –, A, L, R, B, L, R, B, L, A, L |

Back means away from the opponent. With One Button Fatality enabled, press B for Fatality, L for Friendship, R for Babality or A for Brutality. All eleven regular fighters have all four options. Babality leaves the defeated fighter as a baby until the scene changes.

The previous GBA image (2,961,644 bytes, `0a6c1ffc`) showed only WINS on the Noob Saibot replay. The current keypad test checks all 44 finishes and eleven no-command timeouts in silent mGBA. It compares the final overlay tiles against independently decoded cartridge masks and checks the stereo output for both announcer samples. Noob's Fatality and Brutality scored 0.964 and 0.999 respectively against a 0.85 threshold. Neither voice matched on the previous build. The new image adds 15,952 bytes, including 15,360 bytes for the four masked banners.

The diagnostic Tigerbyte replay below uses the USA cartridge with Reptile vs Sektor and Noob vs Kitana. At `23:64E6�6520` the cartridge selects graphic 13, 14, 12 or 11 for actions 30 through 33. The four stages reveal masked artwork from pages `0x16/0x17` at LCD y=50. Only Fatality and Brutality call `20:5936` here, with voice 16 and 17 respectively. Noob triggered these calls at refreshes 6042 and 6417 in separate runs. Reptile entered victory at 6307 after the uppercut and requested Brutality at 6425. The port uses that 118-refresh delay and approximate reveal intervals. The original timing comparison uses a diagnostic emulator modification. Physical GBA verification is pending.

The earlier 33-branch animation comparison covers Fatality, Friendship and Brutality. The test checks the uninterrupted attacker pose sequence, victim reactions and effect completion. Noob's Fatality has a slot for effect 44 but no launch marker. Friendship can continue its effect during victory. Native slots 46–54 carry cartridge victim actions 42–50 separately from effect slots 42–45. Actor-specific reaction cues and idle intervals use measured estimates. Motaro and Shao Kahn have empty finishing slots. Both won directly in mGBA. The cartridge also excludes matches against them at `22:60A9–60B6`.

Action 33 is a command marker. Bank `23:6528` or `23:65B4` walks to within 16 pixels, increments 02BB and selects sixteen actions from file offset `0x46593`. Repeated hit reactions (35), a return to dizzy (25) and the final tumble (38) replace the former single-hit approximation. The two-tick override at `20:529B` only applies to the first fifteen attacks. The port carries fractional refreshes between poses using measured per-fighter periods. Each marked pose can cause one hit. The final uppercut (18) runs at normal speed and shows its third pose before victory (`23:649B`).

The cartridge command matcher starts at `22:733D`. On the Noob Novice replay, wait 100 refreshes after frame 5802 and hold each step for three refreshes. Stock Tigerbyte set F7 to 10, 40 and 20 hex for the three inputs, but the comparison at `22:6005` branched to ordinary control at `61C5`. These runs verify recognition only. The mGBA checks do not establish frame parity with a complete original finisher.

For a controlled comparison, use the following commands at the repository root.

```powershell
py scripts/mortal-kombat-trilogy/diagnostic_finish.py build/mortal-kombat-trilogy/matched.jsonl
py scripts/mortal-kombat-trilogy/test_finish.py dist/mortal-kombat-trilogy.gba --reference build/mortal-kombat-trilogy/matched.jsonl
py scripts/mortal-kombat-trilogy/test_finish.py dist/mortal-kombat-trilogy.gba --reference build/mortal-kombat-trilogy/matched.jsonl --fixture
```

The diagnostic host uses byte indirection for opcode 5A at 6005 when a finishing request is present or latched, following the [MAME indirect comparison implementation](https://github.com/mamedev/mame/blob/master/src/devices/cpu/sm8500/sm85ops.h). It replays the Noob knockout, then swaps both fighter IDs, banks and action directories at refresh 5902 to match each GBA pairing. This changes the reference environment. The ROM and installed emulator are unchanged. Timings are conditional on this fixture.

The keypad test wins two rounds, releases for 24 refreshes and holds each command step for four. The optional `--fixture` run releases for 100 and holds each step for three. It sets positions (22, 88), facing and the initial dizzy pose in temporary mGBA RAM before entering the command. Neither run forces the finishing action.

The old port held a ten-tick dizzy pose for 42 refreshes instead of 32 and inserted idle between loops. Double forward now uses the run at `22:63B7` when approaching the required distance. At the stage edge only the remaining backward displacement moves the victim (`22:6F21`, `6F41`). Fatality poses carry fractional refreshes forward. Brutality advances the previous reaction before testing the next hit, preventing a held pose from hitting again on recovery.

Both runs checked all 33 finishes and both boss victories. For each finisher the test looks for each distinct reference action and pose in OBJ tiles, excluding idle and looping dizzy. It found all 320 attacker and 97 victim entries summed across cases. The final tumble may continue into victory. This presence check allows 45 extra refreshes for Brutality and three for Fatality.

The stricter comparison aligns the first attack and counts matching OBJ tile payloads at the expected pose index until reference victory, excluding out-of-range indices. Each cell gives attacker / victim agreement. The baseline is build `36a8fbc1`.

| Move | Matched start before | Matched start now | Keypad before | Keypad now |
|---|---|---|---|---|
| Fatality | 90.6% / 59.8% | 93.9% / 93.6% | 90.6% / 59.3% | 93.9% / 60.4% |
| Friendship | 91.2% / 48.3% | 92.9% / 93.7% | 91.2% / 42.5% | 92.9% / 34.6% |
| Brutality | 60.9% / 35.2% | 84.6% / 79.5% | 60.9% / 35.2% | 84.6% / 79.2% |

Shared artwork can hide a state transition. These tests do not establish full frame parity, positioning, palette or effect composition.

### Timing and reaction audit

Repeat the diagnostic capture with a later command, then use the same delay on the port.

```powershell
py scripts/mortal-kombat-trilogy/diagnostic_finish.py build/mortal-kombat-trilogy/second.jsonl --lead-in 9
py scripts/mortal-kombat-trilogy/test_finish.py dist/mortal-kombat-trilogy.gba --reference build/mortal-kombat-trilogy/second.jsonl --fixture --lead-in 9
```

The added nine neutral refreshes follow actor setup. Both diagnostic captures use the same knockout, opponent IDs, positions and three-refresh key holds. The keypad-only GBA run keeps its own initial positions, release delay and four-refresh holds. The table compares exact victim tile matches before and after this pass (baseline `382ec210`). Attacker results did not change.

| Move | Matched start | Nine extra refreshes | Keypad |
|---|---|---|---|
| Fatality | 92.2% → 93.6% | 93.6% → 94.1% | 59.1% → 60.4% |
| Friendship | 93.7% → 93.7% | 93.8% → 93.8% | 34.6% → 34.6% |
| Brutality | 73.1% → 79.5% | 73.0% → 79.6% | 73.1% → 79.2% |

* **Fatality.** With the first attack at zero, victim actions 42–45 began at 10/10, 37/38, 19/18 and 91/94 in the two captures. The port now uses 10, 37, 19 and 93. Rain's victim improved from 238 to 256 matching refreshes out of 273 on the first run. His last victim pose starts at 249 and 244 on the two references. One fixed duration cannot reproduce both timings.
* **Friendship.** In ten cases the only victim action is looping dizzy. Starting the attack at different distances changes how far the loop has progressed. Of 1,045 victim mismatches on the keypad route, 1,034 are in this loop. In the remaining case (Ermac), ten of eleven misses show the expected tiles within two refreshes. Resetting the loop on command entry would erase the phase observed on the cartridge.
* **Brutality.** Attack and reaction pose boundaries now share the two-tick attack clock. Previously a reaction which began one refresh after a hit could end one refresh too late for the next contact. Sektor against Noob now produces eight reactions and matches 240/291 victim refreshes instead of 48/291. The port preserves the incoming dizzy phase, checks the first contact after loading the first pose and selects reaction 36 on a high kick. The fixture checks victim action IDs and step indices in RAM because actions 35 and 36 can share tiles.
* **Reptile against Sektor.** At refresh 183 of the first reference Sektor recovers while Reptile still has the active high kick pose. Reaction 36 starts at 184. With the extra delay Sektor recovers as the attack advances, so there is no extra hit. The series lasts 272 and 265 refreshes respectively. The port advances both together and follows the eight-hit branch in both cases. This is the one remaining contact sequence difference across 22 comparisons. The test reports it explicitly. Rechecking every held pose for a hit on recovery introduced spurious hits in other fights.

The test classifies misses without adding them to the exact score. At the matched start, 78/105, 88/114 and 419/484 attacker misses respectively show the expected tiles within two refreshes. The remaining 27, 26 and 65 are outside that window. For victims the breakdown is as follows.

| Move | Dizzy | Other pose within two refreshes | Outside that window |
|---|---:|---:|---:|
| Fatality | 88 | 19 | 3 |
| Friendship | 89 | 10 | 1 |
| Brutality | 79 | 432 | 132 |

Variable cartridge pose intervals, the fixed native clock and the extra Reptile hit leave residual timing differences. For example, Sektor’s first four pose transitions occur at 6, 13, 22 and 30 refreshes in the first reference and 8, 16, 24 and 32 in the port. No per-frame replay overrides are used. The remaining misses have not all been attributed individually.

## Additional voices

The [cartridge audit](cartridge-audit.md) found no requests for these samples. The port plays the cartridge audio at events based on PlayStation Trilogy. No PlayStation disc was available for timing measurements.

* **Toasty (10)** can follow a connected, unblocked uppercut. The [PlayStation notes](https://www.ggmania.com/gimmecheat.php?cheat=3321) associate the cue with successful uppercuts. The port uses a frame-based one-in-four approximation independent of AI randomness. It replaces that impact sound on the single sample channel.
* **Shao Kahn's laugh (20)** uses Down, release, Down, A. The [PlayStation guide](https://www.scribd.com/document/777904612/PlayStation-Player-s-Guide-2-Douglas-F-Arnold-September-1996) specifies Down, Down, Low Punch. A is the only punch button on this port. Two PlayStation FAQs by [DMarsh](https://gamefaqs.gamespot.com/ps/197997-mortal-kombat-trilogy/faqs/2153) and [WorknMan-rat](https://gamefaqs.gamespot.com/ps/197997-mortal-kombat-trilogy/faqs/2158) list High Kick instead. The GBA binding remains A. Automatic announcer and CPU triggers are unconfirmed and not implemented.
* **Flawless Victory (22)** plays once for a round won with all 75 HP, after the finishing window where applicable. It waits for the current sample to end.

The USA cartridge's Shao Kahn directory at `0x4FB57` has 26 populated slots and 29 distinct poses. The hands-on-hips pose at `0x4FCA0` is action 27, shared by selection confirmation and victory (`23:7339`, `7349`, `7DC5`, `7DD6`). The AI at `22:71AC–71DA` selects attacks and specials 28 and 29. No separate taunt was found. Replaying Noob's Novice route in stock Tigerbyte through refresh 20,614 and releasing all buttons for 3,600 refreshes showed action 27 only after Noob lost the round. Selection and victory retain their existing audio.

`test_voices.py ROM` matches PCM from the mGBA libretro stereo stream at 65,536 Hz against the converted clips. An uppercut that reduced 75 HP to 67, the laugh command and a 75–0 win scored 0.942, 0.991 and 0.995 respectively. A miss, a single Down and a 65–0 win all scored below 0.54.

## Fidelity limits

The native AI uses distance, stance, projectile and attack rules from the inspected handlers. Its decisions and the tournament order can differ from a cartridge replay. Exact timing of all special moves, finishing effects and victim reactions across all 13 fighters has not been established. Some menu transitions and sound triggers still differ.

## Jump attack regression

Run `python scripts/mortal-kombat-trilogy/test_combat.py dist/mortal-kombat-trilogy.gba` with the original cartridge and BIOS archives installed. The tests use silent Tigerbyte and mGBA sessions. Physical controls remain unverified.

Bank `22:624C` routes jumps 4, 5 and 10 to `6487` or `64D7`. The cartridge selects replacement body pieces through `22:6C35` and `20:52CC`. The port keeps the jump clock and direction and uses the active attack pose for both OBJ tiles and collision boxes. It maps the diagonal punch (CB=FC) to punch 6. The GBA buffers early taps, allows a five-tick roll onto the diagonal and spreads the floor correction over the descent, including a knockdown after an aerial hit. The cartridge can ignore early input before C5 reaches 110, locks direction at takeoff and can snap to ground at timeout. Pose timing and CPU contacts can differ.

Cold boot as Reptile on Novice. After the last ladder confirmation wait 278 refreshes on game.com or 160 after leaving the tower on GBA. Count the first Up sample as zero and hold each attack for six refreshes.

* Hold Up for 30 refreshes and press B. The previous GBA image rose again to Y=20 and went from Y=59 to 155 at refresh 79. Both the cartridge and the corrected GBA image return to idle at 43. The new GBA image passes Y=141 at 40. The first 41 frame pairs all changed on both GBA builds.
* Hold Up+Left for 22 refreshes and press B. The previous port reversed toward the opponent. Both new and original runs keep moving left until the stage edge. The GBA returns to idle at 62 and the cartridge at 60.
* Hold Up+Right for 26 refreshes and press B. On mGBA the visible kick connects with Noob Saibot at 39. Health goes 75, 70, 70 over refreshes 38-40 and Noob enters tumble 38. The observed cartridge opponent avoided the hit. The first 41 frame pairs changed 41 times before and 40 times after the fix. Over 90 refreshes the counts were 90 and 87 as the new jump ends at 62 instead of 92.
* A one-refresh tap of A, B or R after 16 refreshes of Up, Up+Left or Up+Right activated the attack in all 99 mGBA combinations across the 11 non-boss fighters. The automated test also checks simultaneous inputs, late direction changes, repeated buttons, boss exclusions and a punch interrupted by an airborne hit.

## Attack timing, landing and knockout

These are deliberate changes to the cartridge controls. Keypad attacks work on either side in a linked fight. Computer decisions and scripted finishing sequences keep their previous attack timing. Physical GBA and cable verification are pending.

* On the Reptile Novice opening, hold Down or Back for eight refreshes, then add the attack. In Tigerbyte the first marked uppercut pose (18) followed the action change by about nine refreshes. The sweep (3) took 31. The previous mGBA build used 12 and 42 ticks. The sweep uses 12 ticks on GBA. Down + A follows the [individual uppercut timings](#uppercut-timing). Back + B and the marked crouching kicks also use 12. Cyrax action 19 now uses the same 12-tick startup with a [corrected third pose](combat-rules.md#cyrax-crouching-kick). The cartridge requires a previous stance at `22:640B` or `22:6431`. Its simultaneous Down + A selects a standing punch.
* A marked pose can connect for up to 12 ticks. Missing prevents a special cancel. Starting out of range, Reptile can guard again at tick 36 after Down + A and 74 after Back + R (tick zero is the attack input). The port retains the damage rules. Walking for 43 refreshes before the voice test gives the grounded 75 to 67 hit and Toasty cue.
* At `20:49EA` the cartridge checks positions at motion completion and resolves equal coordinates at `20:4A18`. Walk right for 40 refreshes, jump forward for six and release. In mGBA Reptile lands at x=129 with Noob at x=85, both previously facing away. Both now face each other on landing. The test checks the OAM flip bits too. On the equivalent cartridge route the CPU interrupted the jump.
* With Ermac idle on the cartridge, the first loss ran reaction 41 while the winner entered 27. The second loss kept dizzy action 25 even through victory. On GBA, a zero-health round loss or an expired Finish Him window now plays the loser's cartridge collapse (26) through its last pose. The camera makes room for the fallen body near a wall. Finish Him still permits commands, and completed finishers retain their own victim poses. The idle Reptile regression checks two losses, including the displayed tiles at the edge of the arena.

Compared with the jump attack build, the ROM grew by 1,432 bytes. In silent mGBA the 40-refresh approach and forward jump changed 103 of 117 frame pairs (previously 104). The opening sweep changed 87 of 103 (previously 65). The two idle losses changed 1,597 of 4,359 (previously 1,555). These counts include stationary poses. Noob and Ermac still show 59 changes in 59 forward jump intervals.

## Holding Down

On the USA cartridge, `22:6431` routes held Down through `22:653C` and `22:65CD`. Action 17 contains both the crouch and the rise. The keypad now holds the first pose. Pressing Down again during the rise immediately restores the low pose.

Cold boot, Reptile, Novice, first fight. Count the first Down sample as zero, hold for 44 refreshes and release for 36. The previous mGBA build (`0c34dda937238d6aa16f2957155892a206df2d028e70826f0acaad9a9f6fb903`) rose at 16 and crouched again at 33. Tigerbyte rose at 55 and returned to idle at 68. The corrected mGBA build (`396e3282687aa81c46e1685961697e64c5ce9b0200330b77170e0f153020228a`) rose at 54 and returned to idle at 68. The combat regression checks the action, pose and OBJ tiles for all 11 fighters with crouch animations. Physical GBA testing is pending.

See the [combat rules audit](combat-rules.md) for the Aggressor timer, projectile limits, CPU reactions and Hard ladder replay.

## Round transitions and the opening sound

The reference is the USA cartridge in Tigerbyte. The silent mGBA comparison used the previous GBA image (SHA-256 `6e3335690395177ad3e0654e2fb88ae81a913b9e3de2f38aba4a6ffddb19360b`, 2,981,004 bytes) and the updated original-palette image (`c476ce985a7cdf6edf275beee43d3ae89d81811fe2314bd2aca420c3c48a047f`, 2,981,056 bytes).

* **Opening sound.** On the Noob Novice cartridge replay, writes to 02A9 at refreshes 3202 and 3307 select IDs 14 and 1. In the port, round ticks 28 and 128 trigger those clips independently of input. With the opening of gba-first-fight.txt and neutral input, the short cue matches Sound Test entry 2 (ID 1, correlation 0.998). Audio buffers 264 through 278 contain the cue. The CPU takes off around refresh 289. Pressing Start after 113 additional refreshes following the 20-refresh round marker freezes the CPU on the ground and preserves the cue. See test_voices.py.
* **Round victory.** Bank 20 at 5234 and 564D stops movement when the result bit is set. Noob's action stayed at 27 after the pose index reached zero at 4418. The port holds the final victory pose until round reset.
* **Ordinary hits during Finish Him.** Bank 20 at 503F sets bit 2 of 02BC. Bank 26 at 8029 through 8060 checks the reaction flags in 0256 and clears that bit on the first eligible hit. The next eligible contact enters 810A and sets the result bit at 8130. In the Noob replay, after refresh 5802 wait 100, tap Right for four, release for four, hold Right for 80, then repeat four A and four neutral. At 5994 action 35 consumed the flag. At 6018 action 25 resumed. At 6050 the second punch changed F9 from 4 to 5 and the winner entered action 27. The victim held the last hit pose. The port counts two successful unscripted contacts and then plays the full collapse described below. Scripted finishers keep their own endings. The regression route in test_finish.py checks the displayed reactions and victory with fighter 4.
* **Ladder.** All five Novice transitions move the portrait up ten four-pixel steps over about 60 refreshes. The first starts at y=124 and ends at 84, the second ends at 44 and subsequent climbs end at 4. On the first transition the reference changes only x=69 through 95 during the climb. The GBA uses the player OBJ at x=89 with the 20-pixel bezel. A still skips the tower.

The updated image passed all 44 finishing commands, both boss routes, all four tournament lengths, the opening combat and voice tests and the original, grayscale and diagnostic palette frame comparisons. Physical GBA verification is pending.

### Rayden holding Down after a low kick

Cold boot, Rayden, Novice, no movement toward the opponent. Hold Down for eight refreshes, add D on game.com or R on GBA for five, then release only the button and keep Down for 70. Count from the first Down sample. In Tigerbyte bank 20 at 524C selects action 0 after action 20 ends. Bank 22 at 653C selects action 17 again on held Down. The original LCD shows crouch, idle, crouch on refreshes 49–51. The original state change precedes LCD presentation by one refresh. The same three images appear on refreshes 61–63 in silent mGBA with the round-transition build above. The previous build reproduced the cartridge's single standing frame.

The updated port deliberately returns straight to crouch after Down + R, Down + B and Down + A while Down remains held. It preserves the original GBA attack lengths. The Rayden replay checks the displayed tiles, release during recovery and a second kick. Silent mGBA passed the combat and opening routes, Mileena and Noob finishes, Novice tournament and original, grayscale and diagnostic palette checks. The original-palette image is 2,981,092 bytes, SHA-256 `d886ec25c35f38e60ef0ee074fb97f886504094c03ed82832b1fa05b295ec132`. Physical GBA verification is pending.

See [attack timing](attack-timing.md) for all 13 fighters, including contact, recovery and differences from the cartridge.

## Attack timer verification

The current original-palette image is 2,980,516 bytes, 576 bytes smaller than the held-crouch build. SHA-256 `fbf74f73b2fcc5d0a745995d91a4a44776894541c955c8ec6fb577c6330730d8`.

From the Novice opening with Rayden, hold Down for eight refreshes, add R for five, then keep Down held for 91. Tigerbyte recorded 40 refreshes in action 20, followed by one idle refresh. Silent mGBA recorded 53 in the previous port and 36 with the timer. The new port returns directly to crouch. The shortest measured cartridge trial for this attack lasted 36 refreshes.

The [timer audit](attack-timing.md) covers 954 controlled runs and 438 opening replays. Emulator checks also covered the opening, combat and guard transitions, animation sequences, special damage, voices, AI, finishers, all four tournament ladders and the original, grayscale and diagnostic palettes. Some keypad replays now need a different approach distance because the CPU recovers earlier. Exact contact timing and CPU decisions still vary from game.com. Physical GBA verification is pending.


## Last hit and fall

On the original Ermac Novice route with neutral input, the opponent switched from action 29 to victory (27) on refresh 4555, the same refresh that took Ermac from 12 HP to zero. Ermac stayed in reaction 41. The second ordinary punch during Finish Him can also leave the loser kneeling until the ladder appears.

The GBA port deliberately shows the connecting pose for eight ticks and lets the winner continue moving for eight more. Damage applies once. The result or the full Finish Him command window begins after these 16 ticks. A second ordinary hit during Finish Him now leads to the same fall as a first-round knockout. A timeout with health remaining skips the impact sequence.

Run `test_defeat.py ROM` for all 13 cold starts with neutral input after selecting Novice. The test checks the contact interval, displayed OBJ tiles, pose order, floor height and final hold. In mGBA the 11 human fighters showed the two intermediate poses for 11 and 12 refreshes, down from 24 and 26. Motaro showed one intermediate pose for 14 refreshes. Shao Khan has only the final pose. Run `test_finish.py ROM 4` to check two ordinary punches, the subsequent fall, ladder movement and scripted finishes.


## Projectile contact, Motaro and Up input

* **Contact.** On Novice, use Noob's Down, Down+Right, Right, L (five refreshes each). Tigerbyte keeps the effect active through the hit at tick 62. The old port applied damage at 48 and kept moving the shot past the target. On GBA a connected projectile now stops and normally disappears after three simulation ticks. The remaining effect time still prevents a second cast. Knockouts use the last-hit hold. Night Wolf against Jade with Instant Aggressor takes 3 damage guarding with L at tick 108 and 14 without guard at tick 105, unchanged from the previous build. The CPU chose a different attack on the stock cartridge.
* **Motaro.** The USA cartridge has 16,384 zero bytes at file offset 0x1A4000 (mask page 0x69). This leaves holes in the light areas of pieces on page 0x68. They are visible on the Tigerbyte walk. The converter reconstructs narrow highlights from nearby ink and adds hand-drawn patches in the first game shade. The reconstruction covers 16 pose entries including reused pieces. It is an approximation. Action 25's separate dissolving pose and other fighters are unchanged.
* **Jump.** Bank 22 at 653C checks the direction when movement is allowed. As Reptile, tap A for one refresh, release for 12, then hold Up. The cartridge jumps at tick 52. The previous port ignored Up until a new press. The port now takes off at tick 43 when recovery ends and repeats on held Up. A fresh tap can wait up to eight ticks for landing, recovery or the start of the round. Down or guard cancels the queued jump. The buffer does not shorten recovery.

Run `test_contact_input.py ROM` with original, grayscale and diagnostic palettes. The test checks projectile OBJ positions and disappearance, the eight-tick input boundary, diagonal taps, guard cancellation and the four repaired forward walk poses in VRAM. `test_art.py ROM` checks original ink, permitted mask additions and all other converted poses. In silent mGBA, Motaro's 45 Right and 40 Left replay changed 78 of 84 frame pairs on both builds. His position at tick 40 remained x=60. Jade's blocked and unblocked routes changed 116 and 122 of 164 pairs, previously 120 and 132 with the extra projectile movement. ROM size went from 2,980,556 to 2,980,888 bytes.


## Uppercut timing

Down + A now uses each fighter's first damage tick from the USA cartridge. With the opponent stationary at a 20-pixel gap, hold Down for eight refreshes, then add A for five. Count from the first A sample as tick zero. The same timing applies to a simultaneous Down + A on GBA. The overall action deadline, 12-tick contact window, damage, AI choices and scripted Brutality sequence are unchanged.

| Fighter | First damage tick |
| --- | ---: |
| Mileena | 1 |
| Jade | 2 |
| Rayden | 3 |
| Kitana | 4 |
| Rain | 7 |
| Ermac, Noob Saibot | 8 |
| Reptile, Cyrax, Night Wolf | 9 |
| Sektor | 10 |

Motaro and Shao Khan have no crouching uppercut. The previous port used eight ticks for everyone else. All 11 first-hit times matched fresh staged Tigerbyte trials. Actual contact still depends on distance, stance and movement.

Run `test_uppercut.py ROM` to check both input sequences and Jade versus Sektor on Novice. On GBA, confirm the ladder after 11 refreshes, wait 169 after the tower confirmation, walk right for 44, crouch for six and press A while holding Down. Sektor starts kick 20 three ticks before A. Previously Jade lost three HP at +6. She now launches Sektor at +2 and takes him from 75 to 67. Crouching without A still costs three HP at +6. On the stock cartridge the same combat input caught a different attack at +3. Walking for 55 refreshes caught Sektor's low kick at +2.
