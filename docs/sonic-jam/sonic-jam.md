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
- Sonic, Knuckles and Tails run on their action tables from bank 27. The port implements input transitions, animation, frame velocities, walking and running speeds, slope acceleration, steering and gravity in the air, landing, walking off ledges, ceilings, slope sides in the air (`23:6C7E`), looking up and down (`23:7DBB`) and the cartridge's camera rules.
- Enemies from bank 26 (`26:602E`): the per-level lists of bank 2B, their scripts, movement, attached sprites and the projectiles and other second sprites (`26:7774`). An attack (jump or roll) destroys them for 100 points. Four armoured kinds take two hits (`26:7256`).
- Damage (`20:4FE6`, `20:506C`): enemy contact and fixed hazards. The player loses the rings, which scatter and can be picked up again (`24:6307`). Without rings the life is lost. The hurt action and the time without damage come from `23:7FA4`, including the blinking (`25:603D`).
- Losing a life (`23:7EBD`): the player rises and falls off the LCD, then restarts at the last checkpoint. Checkpoints are passed as on the cartridge (`29:6F94`). With no lives left, GAME OVER is shown for F0h updates, then the title returns.
- Placed objects (banks 29 and 25): vertical, sideways and diagonal springs, poles to swing around, hanging bars, rope lifts, handles, turning platforms, bumpers and corkscrews (`29:71F5`), the animation counters (`29:7267`), the resets of distant objects (`29:6DEA`) and the path switches (`29:6D69`). Their sprites use the four layers of `25:638E`: under the terrain, under the player and over the foreground.
- Blocks of record +9 (`20:4E8A`, `23:757D`, `23:7A92`): spikes, rocks and monitors are walls and floors. A fast roll or an attack from above breaks the breakable ones; rocks leave debris (`24:66C6`), monitors give a life, ten rings, invincibility, speed shoes or a shield (`29:7997`).
- Solid objects: spring sides are walls (`23:74E5`); drop platforms, falling bridges, seesaws and the rising pillars of type 14h carry the player and start their sequence when stepped on (`23:7655`).
- Placed rings with their four-frame animation and pickup. The hundredth ring gives an extra life.
- The HUD: score, clock, rings and the character icon.

## Not yet implemented

- Surface tracks such as loops and ramps (`23:67C9`, `23:67E3`, record +7) and the list of `23:78BA` (record +3).
- Movement along steep slopes (`23:6D4A`) is a reconstruction; it separates from the cartridge on the long route (see below).
- Bosses (`26:602E` with `029E` bit 5, `26:6792`). The ordinary enemies continue past the boss position.
- Object type 14h, which `25:665F` draws from terrain tiles of page 48. It is animated but not drawn.
- The pause codes' gameplay effects beyond the timers of `29:6E93`.
- Stage clear, the level progression and the ending.
- Sound and music.
- The pause dialog and the lives number. Both use the BIOS font, which the converter does not read. Pause freezes the game without a box.
- The player frames for slopes (`25:61FA`, `25:6251`). The port draws the action's own frames.
- The screen flashes after a lost life (`23:7F72`, `23:7F39`).
- Animated scenery: the waterfalls in levels `02`/`03` (`20:4D9D`), the list that 02B2 moves (`20:4E35`) and the clouds behind level `00` (`25:6751`, `25:674C`). Scenery groups gated by a RAM flag are left out; the converter lists them with `GAMECOM2GBA_NOTES=1`.

## Timing

The picture refreshes at 59.73 Hz. Game logic runs separately from it. The original level update takes five or six display periods on flat ground. Tigerbyte shows 7 to 11 in some jumps, depending on the DMA load. The port alternates 5 and 6 periods, an average of 5.5. Between updates it interpolates the camera and the player's position, so scrolling is smooth while positions per update stay those of the original. The clock adds a second every 48 display periods (16 BIOS ticks of three periods), as in the capture. The death sequence advances one step per update; on the cartridge each step is one drawing pass.

## Verification

Environment: mGBA libretro core for the port, Tigerbyte for the original. No physical GBA has been used yet.

[`trace.py`](../../scripts/sonic-jam/trace.py) compares the player state at every level update. With `--feed`, the harness gives the port the input that the original read in the same update (`00EA`), so the comparison does not depend on the update pace. Captures made with the current [capture tool](../../scripts/sonic-jam/reference/capture.py) record the RAM at each entry into `23:6053` (`updates.csv`).

```powershell
py scripts/sonic-jam/reference/capture.py scripts/sonic-jam/reference/sonic3.txt build/sonic-jam/reference-sonic3-full
py scripts/sonic-jam/trace.py --feed --from 1 --to 100 --capture build/sonic-jam/reference-sonic3-full
```

**Sonic 3 route** ([reference](../../scripts/sonic-jam/reference/sonic3.txt), [GBA menus](../../scripts/sonic-jam/sonic3.txt)), clean state, Sonic: updates 1 to 93 match in every compared field. The route runs, jumps, lands, collects two rings, and the first Rhinobot hits the player at update 79. The rings scatter, the hurt action and its arc match, and a lost ring is collected again at update 92. The enemy state `027C–02B1` matches byte for byte. The remaining differences are in BIOS, sound, LCD and scenery-animation bytes that the port does not model.

**Long jump route** (a Tigerbyte tape of 60 cycles of 40 periods Right and 25 periods Right+A after the Sonic 3 stage entry), clean state, Sonic: updates 1 to 581 match. On the way the player lands on slope sides in the air (update 217), is stopped by a rock of record +9 (225), pushes against a wall (406), rides a turning platform (558–576) and runs off it. Two cartridge details were found this way: the wall stop of `23:7139` adds two pixels going right, and on the grab `29:7763` reads the platform state through `rr6` as `29:7225` left it, that is from the RAM at a Y coordinate. The port reproduces both. At update 582 the player reaches a steep slope (ground class 7) and the reconstructed `23:6D4A` moves it 132 pixels too far. Run on the tape alone, the port kills enemies, loses a life and continues without errors.

Still to check: a route with an object contact on the cartridge, Sonic 2 and Sonic & Knuckles routes, Knuckles and Tails, deaths and game over against the original, and physical hardware.

## Performance and ROM size

Measured in mGBA on the long route played from the GBA tape (CPU cycles from timers 0/1, `shared.cycles`; a display period has 280,896). Before the enemies, the update spent up to 75,000 cycles in the player part. With enemies, objects and blocks, the heaviest update takes 118,000 cycles for the player and objects, 68,000 for the drawing pass and 30,000 for the sprites of a frame. The update pace stays at five or six periods. ROM wait states 3/1 with prefetch (`start.S`) and a cached pointer to the cartridge banks (`sonic.h`) lowered the drawing pass from 138,000 to 47,000 cycles. Without the culling of sprites far off the LCD (`world_sprite`) and of blocks more than 200h from the player, the same route peaked at 188,000 + 71,000 + 80,000 cycles.

The converted image is 7,590,440 bytes (7.6 MB), against 7,574,860 bytes before the enemies and objects. Level tile dictionaries take the most space. Level `00` has 5813 unique tiles, mostly because the foreground grass is placed at arbitrary X positions.
