# Duke Nukem 3D: development notes

How to build and verify the converter, how the GBA runtime draws the game, and where to find the original game logic in Ghidra. For playing the port, see the [player guide](duke-nukem-3d.md).

## Build the converter on Windows

```powershell
.\scripts\duke3d\build.ps1
.\scripts\duke3d\test-reference.ps1
```

The build uses Zig 0.13.0, `gbafix`, and the Windows .NET Framework C# compiler. The build script accepts `-ZigExe` and `-GbaFix` and also searches PATH and the per-user tools directory under `%LOCALAPPDATA%\Programs`. It produces the standalone Windows converter at `dist/duke3d/gamecom2gba.exe`. [devkitPro gbafix source](https://github.com/devkitPro/gba-tools/blob/master/src/gbafix.c)

The converter accepts only cartridges from its whitelist:

| Supported cartridge | Unpacked size | SHA-256 |
|---|---:|---|
| Duke Nukem 3D (USA) | 2,097,152 bytes | `faf6912c5094477fa83a19864f43eb2acd5929166d8b9267689d6661f5ceb5bd` |

## Verify

The reference test builds `analysis/duke3d/reference.c` against a local Tigerbyte installation. Put the two BIOS archives in `originals/` as `[BIOS] Tiger Game.com (USA) (Internal).zip` and `[BIOS] Tiger Game.com (USA) (External).zip`. The script accepts `-PythonExe` and `-Tigerbyte`. Set `MGBA_LIBRETRO` to the mGBA core path if needed. [Tigerbyte](https://github.com/codingncaffeine/Tigerbyte)

For GBA-only verification after building the converter, run:

```powershell
py scripts/duke3d/test_preview.py "originals/duke3d/Duke Nukem 3D (USA).zip"
```

The tests compare ZIP and raw cartridge inputs, check that an unsupported ROM leaves the previous output intact, and exercise the opening, both campaign routes, pickups, combat, death and retry, password continuation, and audio in mGBA. The game.com reference also checks the first 150 lines of the initial gameplay frame. The bottom 10 lines include numeric HUD fields and the system font. [Test suite](../../scripts/duke3d/test_preview.py)

## Rendering and timing

The Duke runtime draws walls and the bezel on BG0, doors on BG1, and scenery on BG2. It draws pickups, enemies, and weapon frames with hardware sprites. The converter shares pixel rows across the graphics. During play, the runtime updates changed groups of three background tiles. A hardware timer drives movement and weapon cadence independently of redraws. The palette follows the game.com LCD mode and the bezel lettering was redrawn from the original console. [GBA runtime](../../gba/duke3d/duke.c) В· [MAME video driver](https://github.com/mamedev/mame/blob/master/src/mame/tiger/gamecom_v.cpp) В· [Bezel reference](https://www.zaonce.com/images/consoles/game.com.png) В· [Console photograph](https://commons.wikimedia.org/wiki/File:Tiger-Game-Com-FL.jpg)

On the original opening street, the reference measured 16вЂ“17 display intervals between pistol shots and 78 across a reload. In the one-step-forward combat replay, both versions matched the damage from all 11 hits and the 50-frame interval between the first two hits. The first GBA hit arrived nine frames later in that replay. The port has also been checked on physical GBA hardware.

### Enemy death after a fatal hit

In bank 22, `69FE` applies damage and `6A23` selects action 1. Once its last phase expires, `6191` checks the remaining health and `61BB` selects action 0 for a kill. Only after that sequence does `618C` call `6D2F` to replace the enemy with a pickup. The four type tables at `70F6` give one death pose for types 0?2 and two for type 3, at all four distances. The port now displays these poses and gates pickup collection until they finish. Nonfatal recovery and the timing of the kill credit are unchanged.

Start Hollywood Holocaust on Let's Rock, step forward once and hold pistol fire. The first enemy (type 1, distance four) took the fatal hit on Tigerbyte frame 4695, changed hit pose at 4724, entered action 0 at 4749 and left the actor list at 4786. The GBA test uses gameplay frames 137, 163, 191 and 227. From the fatal hit, the reaction lasts 54 refreshes on both. The fallen pose lasts 36 on GBA versus 37 on game.com. Earlier GBA builds went directly to the pickup after 24 refreshes. The engines reach the fatal hit at different times.

`check_enemy_death` in `scripts/duke3d/test_preview.py` compares active OBJ tiles with the cartridge graphics and verifies the pickup follows the last pose. Type 1 uses normal input. For types 0, 2 and 3 the test substitutes the type, X coordinate and health before firing to isolate the graphics from the street lamp. Timer 2 approximates actor update times for those types. Their exact durations on game.com have not been measured individually.

The original-palette image grew from 4,574,732 to 4,574,964 bytes. In silent mGBA, gameplay frames 104?353 had 89 visible changes before and 87 after. All 12 pistol shots occurred on the same refreshes, including the 78-refresh reload interval. In the separate stationary firing test, the sixth ammo change moves from frame 202 to 201. The next shot still occurs at 279. Subtracting the carried Timer 2 ticks gives the same 4,470-tick shots and 21,395-tick reload within one tick. Physical GBA verification is pending.

### Damage flash (issue #3)

Start a new game with the default episode and skill, skip the level card and stand still. In Tigerbyte, the first strike (`22:649D`, damage calculation at `22:6B3E`) takes health from 100 to 91 at frame 4667. At 4668 the cartridge copies the entire 200Г—160 display to the other VRAM page and back with DMA palette `90` on both passes. Each pass maps shade indices to `0,0,1,2`. Together they produce `0,0,0,1`. Normal drawing resumes at 4693. Picking up armor gives the same 25-frame effect at 4456вЂ“4480 (95 health, 96 armor). The two simultaneous hits at 5372 produce one flash. The fatal pair at 5473 produces none.

The GBA runtime remaps BG and OBJ colors during VBlank. It leaves transparency and both side strips intact. In the mGBA gameplay replay, health drops at frame 461 and the flash is visible at 463вЂ“487. The previous build kept all four shades. The test in `scripts/check_palette_frames.py` checks both campaigns with the original, grayscale and diagnostic palettes. Physical GBA verification of this effect is pending.

## Inspect the original cartridge in Ghidra

Install the partial `SM8500:BE:16:cart` processor module from `analysis/SM8500` in Ghidra's `Processors/SM8500` directory. Compile `data/languages/sm8500.slaspec` with Ghidra's `sleigh` tool, placing the compiled `sm8500.sla` next to `sm8500.ldefs`. From the repository root:

```powershell
.\analysis\duke3d\import-duke.ps1 "originals/duke3d/Duke Nukem 3D (USA).zip"
```

The script imports the cartridge's bank-switched startup window into `build/duke3d/ghidra/DukeStartup.gpr` and reopens that project on subsequent runs. Use `-View Actors` for frame tables in banks 22 and 26 or `-View Menu` for password, bonus-flag, and pause routines.

| CPU bank and address | Verified behavior |
|---|---|
| `20:4020` | Startup dispatcher maps banks `21` and `26` into the `6000` and `8000` windows for gameplay. |
| `21:65B9`, `65C6`, `65CD` | Read rectangle parameters and eight-byte scene entries. |
| `24:82C4` | Points to the opening background entry list. The high bit of the final entry's last byte terminates the list. |
| `26:86C2` | Idle pistol descriptor. The neighboring graphics page supplies the light pixels of the mask. |
| `22:649D`, `6B3E`, `6B94` | Compute damage from skill and enemy type. Armor absorbs half, rounded down, up to the remaining armor. Health takes the remainder. |
| `21:60F7`, data bank `27` | Select the level and room through two 16-bit pointer tables. Hollywood Holocaust has 13 room entries. Its opening area is 11 positions wide and 9 deep. |
| `21:6621`, `6718`, `67A8`, `67F9` | Movement handlers. RAM locations `C4` and `C6` hold the player's position in the room. |
| `20:43BE`, `21:69A2`, `23:6EC7` | Collision checks use the scenery or a table of blocked cells, depending on the room. |
| `21:6A18`, `23:62B0` | Select the next map using the episode and bonus flags. |
| `23:628A`, `6B87`, `6CB2`, `6CD7` | Read system record flags and handle pause secrets. |
| `21:6D4D`, `70BF`, `712B` | Weapon damage, weapon cycling, and attack and reload frame tables. The boot reaches one cell and firearms reach four. |

The [original cartridge findings](duke-nukem-3d-original-assets.md) cover the bonus maps and the digitized sound bank.

### Hollywood Holocaust exit wall (issue #9)

The 37 black rows to the right of the exit also appear on the US
game.com cartridge. From a new game follow the test_preview route
`R6 F8 B F R5 F9 L8 R8 F2 B2 F6 B F9`. Move left twice for lane 8
or four times for lane 6 in room 8, depth 8. The wall is visible
under a partial strip at lane 8. The strip spans all 200 pixels at
lanes 4 through 7.

Room 27:831A selects scenery set 3. At 22:608F the distance table
79E1 selects variant zero for distance four. The records at
28:92A5, 92C3, 92DB and 92E7 place copies of 26:803C at X values
-76, 5, 86 and 167 on lane 6. The 81 by 37 source rectangle at
(105,214) on page 3C is solid black. The cartridge draws it over
the wall. Earlier builds reproduced the strip exactly.

The port now omits 26:803C from the visible scenery in
room 27:831A at depth 8 only. Collision tests retain the cartridge data.
The regression test checks the exposed wall separately and compares
all unaffected pixels in the first 150 rows with the original.
At lanes 4 and 6 only 7,020 pixels change, all within rows 0 through
36. At lane 8 only 330 pixels change in the leftmost 10 columns.
Silent mGBA checks against Tigerbyte captures passed at all three
positions in both campaigns with original, grayscale and diagnostic
palettes. Physical GBA untested.

Original palette SHA-256 hashes

- 12 maps `a1e4a1af2d197ded51df4a5d3be6a532542b7452760bc011b35737dcb66e6694`
- 15 maps `c944c9e826d6c87fd955ed012a9c64fcc1dfabfdcd6e4ccb960f8ec704379add`
