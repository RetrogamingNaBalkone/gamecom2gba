# Historical Sonic Jam verification

These measurements describe earlier candidates. They retain the evidence behind the implementation; current acceptance and remaining differences are in [the port status](sonic-jam.md). Statements about missing features below apply only to their named historical ROM.

## First integration candidate, 2026-11-29

The hardware-test candidate is `build/sonic-jam/integrated/sonic-jam.gba`,
8,349,280 bytes, SHA-256
`cf4d2fda067ee003bac88e50be5f88da1a00b40f487fe2976765e55805907a10`.
It remains a work in progress; the original `dist` image has not been replaced.
The user will test this candidate on a physical GBA. No hardware result is
recorded yet.

Validated in mGBA libretro against Tigerbyte cartridge captures:

- Cold opening/menu comparisons and ordinary GAME OVER return: 32 exact LCD
  checkpoints, including all game/character pictures, three skip buttons,
  immediate return to Game Select and its following Character Select.
- Ordinary controller replay `stage-clear.txt`: level `00` through the boss
  and tally to `01`, frame 12637/update 2370. The separate fed-input/clock
  comparison covers 2,198 observed updates with no differing player fields
  or missing gameplay updates.
- Ordinary `sonic2-stage-clear.txt`: level `04` through its scripted boss
  exit to `05`, three lives. The original script exits with boss HP still 2;
  this is cartridge behavior. Player and enemy RAM `027C–02E2` match through
  reference updates 1–1588. This route exposed two fixes: the four-byte
  secondary-sprite table stride (`26:7785`) and terminal fall speed 64h
  (`29:69E0`).
- All twelve same-RAM boss arena diagnostics: 9,469 passes without a
  mismatch. These are injected arena diagnostics, not twelve ordinary wins.
- Natural column contact in `01`: 118 matching updates, full drop to state
  46h. Cloud, waterfall and two column-only pixel regions match exactly.
  These crops do not establish a whole-frame match of other moving actors.
- Tails/Knuckles, pause/codes, all 23 extracted effects and cold-boot music
  regressions pass. Complete two-channel music diagnostics cover 840 events.

Actual complete frame work, including camera updates, sprite construction,
audio IRQ time and VBlank commits, peaks at 275,408/280,896 cycles on the
`00` route and 246,941/280,896 on `04`. Commit peaks are 50,770/83,776 and
35,809/83,776 cycles. Neither route loses OBJ pieces or terrain tiles.
The measured stack margins are 1,676 and 1,736 bytes; maximum OBJ use is
738 tiles/128 pieces and 726 tiles/46 pieces respectively. Reports are
`build/sonic-jam/performance-final.json` and `sonic2-final-performance.json`.
Earlier part-counter estimates below omit camera work and describe older
candidates. They must not be used as the complete-frame acceptance metric.

The empty far layers are detected from their actual block entries at level
load; animated far maps remain enabled. Skipping those empty layers reduced
the `04` camera-jump case from 282,754 to below 247,000 cycles. The final
image is 296 bytes larger than the pre-optimization integrated candidate
(8,348,984 bytes); that difference includes the timer snapshot fix and
menu-return correction. Audio profiling now checks cascaded timer carries,
so an interrupt crossing timer 2's wrap cannot produce a bogus 2^32-cycle
maximum.

## Timing details

The picture refreshes at 59.73 Hz. Game logic runs separately from it. The original level update takes five or six display periods on flat ground. Tigerbyte shows 7 to 11 in some jumps, depending on the DMA load. The port alternates 5 and 6 periods, an average of 5.5. Between updates it interpolates the camera and the player's position, so scrolling is smooth while positions per update stay those of the original. The clock adds a second every 48 display periods (16 BIOS ticks of three periods), as in the capture. The death sequence advances one step per update; on the cartridge each step is one drawing pass. The drawing pass of an update (objects, enemies, rings) runs one display period after the player part, so the two never take the same period. The update numbers and their order of operations stay those of the cartridge. The picture of the update period shows the previous position, as before.

After the stage clear tally, Tigerbyte spends 94 display periods in the update that ends the tally (`23:7F72`) and in the pass that starts the next level (`20:4D33`, `23:7F39`). Between them the 240 passes of `23:6062` with the stage clear picture take 22 periods, eleven per period. The port waits the same times; the pass that loads the next level gets a period of its own, so that a finished pass is always counted.

The clock depends on the update pace: in the stage clear capture the cartridge takes 6.4 display periods per update on average during level `00`, the port 5.5. Played in real time, the port therefore reaches the boss with fewer minutes on the clock and a larger time bonus. This difference is intended; matching the cartridge's slowdown would mean emulating its CPU load.

## Verification

Environment: mGBA libretro core for the port, Tigerbyte for the original. No physical GBA has been used yet.

[`trace.py`](../../scripts/sonic-jam/trace.py) compares the player state at every level update. With `--feed`, the harness gives the port the input that the original read in the same update (`00EA`) and the clock `020E`/`020F` after it, so the comparison does not depend on the update pace. `--ram FIRST:END` also lists the differing RAM bytes of a range. With `CAPTURE_TRACE`, the capture tool starts the trace of the update with the external RAM `E000-FFFF`. Captures made with the current [capture tool](../../scripts/sonic-jam/reference/capture.py) record the RAM at each entry into `23:6053` (`updates.csv`).

```powershell
py scripts/sonic-jam/reference/capture.py scripts/sonic-jam/reference/sonic3.txt build/sonic-jam/reference-sonic3-full
py scripts/sonic-jam/trace.py --feed --from 1 --to 100 --capture build/sonic-jam/reference-sonic3-full
```

**Sonic 3 route** ([reference](../../scripts/sonic-jam/reference/sonic3.txt), [GBA menus](../../scripts/sonic-jam/sonic3.txt)), clean state, Sonic: the capture contains updates 1–92, which match in every field compared by `trace.py`. The route runs, jumps, lands, collects two rings, and the first Rhinobot hits the player at update 79. The rings scatter, the hurt action and its arc match, and a lost ring is collected again at update 92. An earlier RAM comparison also found that enemy state `027C–02B1` matched byte for byte.

**Long jump route** ([reference](../../scripts/sonic-jam/reference/long.txt): after the Sonic 3 stage entry, 150 cycles of 40 periods Right and 25 periods Right+A), clean state, Sonic. The capture holds updates 1–1376, and all compared fields match. On the way the player lands on slope sides in the air (update 217), is stopped by a rock of record +9 (225), pushes against a wall (406), rides a turning platform (558–576), runs off it, crosses the steep slope at 582, skids on a slope (795–799), and at 1112–1376 runs into the first loop and jumps out of it again and again. Two cartridge details were found this way: the wall stop of `23:7139` adds two pixels going right, and on the grab `29:7763` reads the platform state through `rr6` as `29:7225` left it, that is from the RAM at a Y coordinate. The port reproduces both. Run on the tape alone, the port kills enemies, loses a life and continues without errors.

**Stage clear route** ([reference](../../scripts/sonic-jam/reference/stage-clear.txt), found by a search on Tigerbyte), clean state, Sonic: the whole of level `00`, the boss (arena from update 1856, beaten at 2083), the tally (2092-2125, score 300 to 2,800 with 25 time steps and no rings) and the start of level `01` at 2366. The corkscrew has to be ridden without input. The capture holds updates 1-2416; all compared player fields match, and so does the boss RAM `027C-02E2` except `02C5`, a counter of the far scenery (`25:6799`, not drawn yet). The player is hit by the boss at 1970 and loses 31 rings. LCD pictures of the cartridge and the port at updates 1960, 1995 and 2030 show the boss, its bombs and the explosion clouds at the same places, and the stage clear picture matches; the far clouds behind level `00` are missing in the port. Two differences were found and fixed on this route. The lost rings of time 20 read the word after the table `24:63DA`, CPU `F6CE` in the external RAM, which is 0 in the captures, so no ring is collected then (the port read bank 24 and collected two). The drawing pass of the boss explosion needed 237 OAM pieces of 128, which the sprite conversion now fits in 120 (see Performance).

**Lift route** ([reference](../../scripts/sonic-jam/reference/lift.txt): the loop route to frame 10109, then 70 periods Right over the ramp and 60 periods Left in the air), clean state, Sonic. The capture holds updates 1–1170. At update 1132 the player lands on the lift of record +3 entry 4 (X 3785, top 880 + `02B2`/1Eh = 924). A trace shows `23:79EF` and the lift carry `23:7A19` in that update. The player then walks off it. All compared fields match. LCD pictures of the cartridge and the port show the player on the lift with the next lift platform above, at the same place.

**Loop route** ([reference](../../scripts/sonic-jam/reference/loop.txt): 110 cycles of the long route, then Right held), clean state, Sonic. The capture holds updates 1–1363. The player gets on the first loop of level `00` (record +7 entry 3) at update 1099, goes round it, changes halves at 1105 (`0241` bit 2), leaves it at 1110, and pushes against a wall at X 4031. All compared fields match. In LCD pictures of the loop, the player is drawn over the terrain on the cartridge and in the port, tilted on the sides and upside down at the top.

The ground movement of `23:6D4A` and the tracks are transcribed instruction by instruction. Three earlier differences from the cartridge were found and corrected. A reconstruction of `23:6D4A` moved the player 132 pixels too far at update 582. The port reset `00F7` to the whole step when `23:6BA3` scanned the terrain again. The port also skipped the facing update for eight actions, where the cartridge skips it for action 13 only (`23:613B`). The checks of 2026-11-29 (second session) used the candidate `build/sonic-jam/candidate/sonic-jam.gba` (SHA-256 `07a40c1b15edbb8ee4eb3a4ea22cb3f5ac6fed4b861e1bdbe993763f4bfd21a8`) in the mGBA libretro core dated 2026-10-24, with `trace.py --feed` against the captures `build/sonic-jam/reference-long2` (1-1376), `reference-loop` (1-1363), `reference-lift` (1-1170) and `reference-stage-clear` (1-2416): no difference in any compared field. On the same ROM, the Sonic 3 route matches on updates 1-92. Open differences on the milestone route: no sound, no tally words (BIOS font), no screen flashes, no far clouds, and the clock pace described under Timing. The 0.2.0 converter produces the same ROM. A [GBA controller replay](../../scripts/sonic-jam/stage-clear.txt) in mGBA also takes Sonic from a cold boot through the menus, defeats the first boss and enters level `01`. The replay uses controller buttons and reads RAM only to verify progress.

The additional checks of this session are recorded below; earlier measurements above describe the earlier ROM and remain historical evidence.

## Performance and ROM size

Measured in mGBA on the long route played from the GBA tape (CPU cycles from timers 0/1, `shared.cycles`; a display period has 280,896). Before the enemies, the update spent up to 75,000 cycles in the player part. With enemies, objects and blocks, the heaviest update takes 118,000 cycles for the player and objects, 68,000 for the drawing pass and 30,000 for the sprites of a frame. The update pace stays at five or six periods. ROM wait states 3/1 with prefetch (`start.S`) and a cached pointer to the cartridge banks (`sonic.h`) lowered the drawing pass from 138,000 to 47,000 cycles. Without the culling of sprites far off the LCD (`world_sprite`) and of blocks more than 200h from the player, the same route peaked at 188,000 + 71,000 + 80,000 cycles.

The converted image is 7,594,740 bytes (7.6 MB), against 7,574,860 bytes before the enemies and objects. Tasks of 2026-11-29 changed it as follows: the transcribed `23:6D4A` and the tracks added 5,100 bytes (7,591,732 before). The lifts, now sprites instead of part of the terrain, removed 3,004 bytes net, and the slope frames added 912. The player part looks up the tracks three times per update as the cartridge does (`23:67C9`, `23:67E3`, `23:6687`). In the air, `23:6283` tries up to 4Bh positions of each loop. The port reads these positions from a copy of the loop points made at the level start, and bisects the quarter range, which is monotonic. Record +3 and the lift list are read once per level. On updates 1–1098 of the loop route with the fed input, the player part took at most 162,871 cycles before (mean 90,393) and 184,609 after (mean 102,581). The drawing pass took at most 79,259 before (mean 64,362) and 83,098 after (mean 69,439). With both in one display period, 6 of these updates exceeded it (at most 285,248 cycles of 280,896), against none before. Since the drawing pass now runs in the next period, the heaviest period takes 227,272 cycles with the slope frames, and no period of the long, loop or lift route exceeds one display period. Levels with longer track lists (11 entries in level `0A`) have not been measured.

The bosses, 2026-11-29. On the stage clear route with the fed input (updates 1-2125), the heaviest period took 260,319 cycles (drawing pass 177,742 at most, sprites 87,229), within one display period. The first transcription took 359,800 for the drawing pass in the boss explosion: its parts search the lists of bank 2E for every part, 2,558 table reads per pass. Reading the five hot lists directly brought it to 190,873, a direct loop for the 78 explosion clouds (`26:7A02`) to 177,742. The explosion then drew 237 OAM pieces, and 109 were dropped, the player among them. The sprite conversion now covers a sprite with the fewest pieces (blocks of up to 64x64 with transparent padding) unless that more than doubles its tiles: about 2,779 pieces become 1,724, the clouds take one piece instead of two to four, and the explosion needs at most 120 pieces. Sprites then took 161,774 cycles per frame. The OAM buffer, the sprite cache, the sprite lists and the boss registers moved to IWRAM, and the descriptor number is computed without a division, which brought it to 87,229. On the loop route (1-1098) the heaviest period is 206,481 cycles. The image is 7,861,072 bytes, 266,332 more than before the bosses: about 235,000 for the padded sprite tiles, the rest for the boss and stage clear code.
