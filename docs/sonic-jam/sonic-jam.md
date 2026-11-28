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
- Sonic, Knuckles and Tails run on their action tables from bank 27. The port implements input transitions, animation, frame velocities, walking and running speeds, slope acceleration, steering and gravity in the air, landing, walking off ledges, ceilings and the cartridge's camera rules. Walls and walking along slopes (`23:6D4A`, `23:7092`) are reimplemented but not yet compared with the original.
- Placed rings with their four-frame animation and pickup. The hundredth ring gives an extra life.
- The HUD: score, clock, rings and the character icon.

## Not yet implemented

- Enemies, monitors, springs and every other object from the bank 25/26 lists (`20:4FE6`, `29:7267`, `29:70CD`). In the Sonic 3 route the first Rhinobot does not hit the player, so the ring count is never lost.
- Surface tracks such as loops and ramps (`23:67E3`, bank 2E list at descriptor `+7`), and slope sides in the air (`23:6C7E`).
- Sound and music.
- The pause dialog and the lives number. Both use the BIOS font, which the converter does not read. Pause freezes the game without a box.
- Checkpoints, the stage-clear sequence, death, game over, level progression and the hidden pause codes.
- Animated scenery: the waterfalls in levels `02`/`03` (`20:4D9D`) and the list that 02B2 moves (`20:4E35`). They are drawn at rest. Scenery groups gated by a RAM flag are left out; the converter lists them with `GAMECOM2GBA_NOTES=1`.
- The parallax clouds behind level `00`.

## Timing

The picture refreshes at 59.73 Hz. Game logic runs separately from it. The original level update takes five or six display periods on flat ground. Tigerbyte shows 7 to 11 in some jumps, depending on the DMA load. The port alternates 5 and 6 periods, an average of 5.5. Between updates it interpolates the camera and the player's position, so scrolling is smooth while positions per update stay those of the original. The clock adds a second every 48 display periods (16 BIOS ticks of three periods), as in the capture.

## Verification

Environment: mGBA libretro core for the port, Tigerbyte for the original. No physical GBA has been used yet.

Scenario: [the Sonic 3 reference route](../../scripts/sonic-jam/reference/sonic3.txt) and [the GBA tape](../../scripts/sonic-jam/sonic3.txt) with the same timing after the title. Both start with a clean state. They choose Sonic 3 and Sonic, wait 286 periods, hold Right for 60 periods, jump and keep running.

Result: [`trace.py`](../../scripts/sonic-jam/trace.py) compares the player state at every level update. From the first step to the landing, the port matches the cartridge update by update: actions `00 → 01 → 1A → 07 → 08 → 20 → 01`, X from 100 to 281, the jump arc 834 → 762 → 834, the velocity bytes and the first ring at X 281. The second ring comes one update later than on the original, at X 312 instead of 311, because update boundaries drift relative to the tape. The HUD shows RINGS 002 at the snapshot taken in both runs. After that the original player is hit by a Rhinobot and loses the rings. Objects are not implemented in the port, so it keeps running.

```powershell
py scripts/sonic-jam/trace.py --from -10 --to 200
```

Still to check: Sonic 2 and Sonic & Knuckles routes, Knuckles and Tails, slopes against the original, and physical hardware.

## ROM size

The converted image is 7.5 MB. Level tile dictionaries take the most space. Level `00` has 5813 unique tiles, mostly because the foreground grass is placed at arbitrary X positions.
