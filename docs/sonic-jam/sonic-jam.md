# Sonic Jam

Work in progress. The port reimplements the cartridge on the GBA. It is not an emulator or a recompiled copy of the original code. The converter reads your US cartridge dump and writes `dist/sonic-jam.gba`. The repository holds none of the game's graphics, levels or tables.

```powershell
.\scripts\build.ps1
.\dist\gamecom2gba.exe ".\originals\sonic-jam\Sonic Jam (USA).zip"
```

The converter accepts the ZIP or the extracted 2 MiB ROM. It checks the SHA-256 listed in [the cartridge notes](cartridge.md) before reading anything else.

## Controls

| GBA | Original | Action |
|---|---|---|
| D-pad Left/Right | Left/Right | Walk and run. In the menus, move through Game Select and Character Select. |
| D-pad Up/Down | Up/Down | Look up, crouch (the action table's transitions) |
| A or B | A | Jump. In the menus, confirm. |
| Start | PAUSE | Pause and resume. In the menus, confirm. |

The cartridge's menus also accept touches. Every route that was checked can be completed with buttons, so the port has no touch controls.

## What runs

- The boot picture, the animated title, Game Select and Character Select. Each is composed with the cartridge's own draw lists. Game Select starts level `00`, `04` or `08`.
- All twelve levels as three GBA backgrounds: far scenery, terrain and the foreground. They are drawn with the same placement records as the original. Tiles stream into VRAM as the camera moves.
- Sonic, Knuckles and Tails run on their action tables from bank 27. The port implements input transitions, animation, frame velocities, walking and running speeds, slope acceleration, steering and gravity in the air, landing, walking off ledges, ceilings, movement along sloped ground (`23:6D4A`), the surface tracks of record +7 (loops, the corkscrew, hills and vertical paths, `23:6387`–`23:6B9E`, `23:6687`), slope sides in the air (`23:6C7E`), looking up and down (`23:7DBB`) and the cartridge's camera rules. With action flag bit 6 the frame follows the slope class and direction, or the direction of the last step when rolling in the air, and sets the flips in `00EC` bits 6–7 (`25:61FA`, `25:6251`). On a loop the player is drawn tilted and upside down.
- Enemies from bank 26 (`26:602E`): the per-level lists of bank 2B, their scripts, movement, attached sprites and the projectiles and other second sprites (`26:7774`). An attack (jump or roll) destroys them for 100 points. Four armoured kinds take two hits (`26:7256`).
- Damage (`20:4FE6`, `20:506C`): enemy contact and fixed hazards. The player loses the rings, which scatter and can be picked up again (`24:6307`). Without rings the life is lost. The hurt action and the time without damage come from `23:7FA4`, including the blinking (`25:603D`).
- Losing a life (`23:7EBD`): the player rises and falls off the LCD, then restarts at the last checkpoint. Checkpoints are passed as on the cartridge (`29:6F94`). With no lives left, GAME OVER is shown for F0h updates, then the title returns.
- Placed objects (banks 29 and 25): vertical, sideways and diagonal springs, poles to swing around, hanging bars, rope lifts, handles, turning platforms, bumpers and corkscrews (`29:71F5`), the animation counters (`29:7267`), the resets of distant objects (`29:6DEA`) and the path switches (`29:6D69`). Their sprites use the four layers of `25:638E`: under the terrain, under the player and over the foreground.
- Blocks of record +9 (`20:4E8A`, `23:757D`, `23:7A92`): spikes, rocks and monitors are walls and floors. A fast roll or an attack from above breaks the breakable ones; rocks leave debris (`24:66C6`), monitors give a life, ten rings, invincibility, speed shoes or a shield (`29:7997`).
- Moving platforms of record +3 (`23:78BA`): the player lands on them when falling and rides them. The descending lifts of levels `00` and `02` follow `02B2` and are drawn from the scenery list of `20:4DF5` (`20:4E35`). The other platforms swing with `02B4` and are drawn over the foreground (`24:6657`).
- Solid objects: spring sides are walls (`23:74E5`); drop platforms, falling bridges, seesaws and the rising pillars of type 14h carry the player and start their sequence when stepped on (`23:7655`).
- Bosses (`26:602E` with `029E` bit 5, [boss.c](../../gba/sonic-jam/boss.c)): the arena of the level is entered when the camera reaches it (`26:6792`), the camera locks and follows the boss (`26:6757`, `23:7D7D`, `23:7DDA`), the boss runs its script on up to three channels with word offsets (`26:60DC`), its attached parts and second sprites (`26:74A7`, `26:7823`), the hits of an attack (`26:7118`, `26:71CA`: the player bounces off, 100 points) with the light blink of DMA palettes 90h/40h (`26:72EE`, `26:733E`), and its explosion. The routines are transcribed register by register; the table searches of the parts read their tables directly. Verified against the cartridge for level `00`.
- Stage clear (`29:7A1B`, `23:7E1F`, `23:6062`, `25:6DB5`): after the boss the player poses (action 0E, then 24), the tally moves the rings and `(9 - minutes) x 5` time steps to the score at 100 points each (a new A press moves the rest at once), then SONIC GOT THROUGH ACT n is shown and the next level starts (`20:4D33`). After the fourth level of a game, A returns to the title.
- Placed rings with their four-frame animation and pickup. The hundredth ring gives an extra life.
- The HUD: score, clock, rings and the character icon.

## Not yet implemented

- The bosses of levels other than `00` run on the same transcription but are not yet compared with the cartridge. For levels `04`, `08`, `09` and `0B` the table at `26:7B04` holds 0 for the end of a sub-object frame in a fight; the cartridge would jump to address 0 there, the port does nothing.
- The tally words TIME BONUS and RING BONUS with their numbers (`25:6CE9`, BIOS font), and the music at the end of a game's fourth level (`20:48E9`).
- Object type 14h, which `25:665F` draws from terrain tiles of page 48. It is animated but not drawn.
- The pause codes' gameplay effects beyond the timers of `29:6E93`.
- The ending after the last level of a game (scene `8003`).
- Sound and music.
- The pause dialog and the lives number. Both use the BIOS font, which the converter does not read. Pause freezes the game without a box.
- The screen flashes after a lost life and around the stage clear (`23:7F72`, `23:7F39`); the port keeps their duration (see Timing).
- Animated scenery: the waterfalls in levels `02`/`03` (`20:4D9D`), the clouds behind level `00` (`25:6751`, `25:674C`). Scenery groups gated by a RAM flag are left out; the converter lists them with `GAMECOM2GBA_NOTES=1`.

## Timing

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

Still to check: the bosses of the other levels, a route with an object contact on the cartridge, Sonic 2 and Sonic & Knuckles routes, Knuckles and Tails, deaths and game over against the original, and physical hardware.

## Performance and ROM size

Measured in mGBA on the long route played from the GBA tape (CPU cycles from timers 0/1, `shared.cycles`; a display period has 280,896). Before the enemies, the update spent up to 75,000 cycles in the player part. With enemies, objects and blocks, the heaviest update takes 118,000 cycles for the player and objects, 68,000 for the drawing pass and 30,000 for the sprites of a frame. The update pace stays at five or six periods. ROM wait states 3/1 with prefetch (`start.S`) and a cached pointer to the cartridge banks (`sonic.h`) lowered the drawing pass from 138,000 to 47,000 cycles. Without the culling of sprites far off the LCD (`world_sprite`) and of blocks more than 200h from the player, the same route peaked at 188,000 + 71,000 + 80,000 cycles.

The converted image is 7,594,740 bytes (7.6 MB), against 7,574,860 bytes before the enemies and objects. Tasks of 2026-11-29 changed it as follows: the transcribed `23:6D4A` and the tracks added 5,100 bytes (7,591,732 before). The lifts, now sprites instead of part of the terrain, removed 3,004 bytes net, and the slope frames added 912. The player part looks up the tracks three times per update as the cartridge does (`23:67C9`, `23:67E3`, `23:6687`). In the air, `23:6283` tries up to 4Bh positions of each loop. The port reads these positions from a copy of the loop points made at the level start, and bisects the quarter range, which is monotonic. Record +3 and the lift list are read once per level. On updates 1–1098 of the loop route with the fed input, the player part took at most 162,871 cycles before (mean 90,393) and 184,609 after (mean 102,581). The drawing pass took at most 79,259 before (mean 64,362) and 83,098 after (mean 69,439). With both in one display period, 6 of these updates exceeded it (at most 285,248 cycles of 280,896), against none before. Since the drawing pass now runs in the next period, the heaviest period takes 227,272 cycles with the slope frames, and no period of the long, loop or lift route exceeds one display period. Levels with longer track lists (11 entries in level `0A`) have not been measured.

The bosses, 2026-11-29. On the stage clear route with the fed input (updates 1-2125), the heaviest period took 260,319 cycles (drawing pass 177,742 at most, sprites 87,229), within one display period. The first transcription took 359,800 for the drawing pass in the boss explosion: its parts search the lists of bank 2E for every part, 2,558 table reads per pass. Reading the five hot lists directly brought it to 190,873, a direct loop for the 78 explosion clouds (`26:7A02`) to 177,742. The explosion then drew 237 OAM pieces, and 109 were dropped, the player among them. The sprite conversion now covers a sprite with the fewest pieces (blocks of up to 64x64 with transparent padding) unless that more than doubles its tiles: about 2,779 pieces become 1,724, the clouds take one piece instead of two to four, and the explosion needs at most 120 pieces. Sprites then took 161,774 cycles per frame. The OAM buffer, the sprite cache, the sprite lists and the boss registers moved to IWRAM, and the descriptor number is computed without a division, which brought it to 87,229. On the loop route (1-1098) the heaviest period is 206,481 cycles. The image is 7,861,072 bytes, 266,332 more than before the bosses: about 235,000 for the padded sprite tiles, the rest for the boss and stage clear code.
