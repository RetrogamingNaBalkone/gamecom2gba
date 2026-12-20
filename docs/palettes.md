# Palette verification

## Reproduce the checks

Use the full converter, local cartridge ZIPs under `originals/<game>/`, the US external BIOS ZIP in `originals/`, Python with NumPy and the mGBA libretro core. The harness discards audio without opening a playback device. Set `MGBA_LIBRETRO` to override the local default. Build before running the native race tests so that the ELF symbols match.

For routine CLI and frame checks, run `py -3 scripts/check_palette_frames.py build/palette/gamecom2gba.exe` after building the converter. Add `--game batman-robin` to test one game. The script removes its temporary ROMs on success or failure.

The full suite below shares a matrix across several programs. The explicit `--keep` retains it for reuse. Remove the matrix directory when finished.

```powershell
.\scripts\build.ps1 -OutputDirectory build/palette
.\scripts\build.ps1 -IndyCompatibility -OutputDirectory build/palette-compat
py -3 scripts/test_palettes.py build/palette/gamecom2gba.exe --keep build/palette/matrix
py -3 scripts/test_palette_switch.py build/palette/matrix
py -3 scripts/check_palette_frames.py build/palette/gamecom2gba.exe build/palette/matrix --compat build/palette-compat/gamecom2gba.exe
py -3 scripts/indy-500/test_native.py build/palette/matrix/original
py -3 scripts/mortal-kombat-trilogy/test_port.py build/palette/matrix/original/mortal-kombat-trilogy.gba
```

Omit `--keep` for a disposable CLI test. Pass `--gallery` to the frame test to regenerate the README images. Historical `--baseline` comparisons predate the runtime picker and require the matching converter revision. The frame test also accepts `--short` to skip the full race. Register new outputs in `GAMES` and add cold-boot input to `routes()`. Each preset listed by the converter participates in the binary checks.

## Color and layout decisions

[The converter](../converter/Palette.cs) supplies the four LCD colors in order. The standard block uses entries 1 through 4, with case and logo in 5 and 6. Index zero remains transparent for objects. The visible backdrop uses the first shade for native Indy and the last for Mortal Kombat and the Indy debugger. Indy entry 7 aliases the second shade. Sonic and Resident Evil still remap BG and OBJ colors from their original tables. The Mortal Kombat story text still switches entry 7 between two selected shades.

The common default follows the existing Duke, Resident Evil, Sonic and Mortal Kombat images. The [MAME LCD driver](https://github.com/mamedev/mame/blob/master/src/mame/tiger/gamecom_v.cpp) maps four pixel codes according to LCDC. The Indy debugging build retains its reverse lookup layout with two slots sharing one color. No intermediate shade is calculated.

The [Gambatte handheld palettes](https://github.com/libretro/gambatte-libretro/blob/master/libgambatte/libretro/gbcpalettes.h) guided the Game Boy presets. Pocket uses its reference colors. DMG and Light use wider brightness ranges for legibility on GBA. These are visual approximations.

`olive` uses the four RGB values from [Cub Spiele.Com’s Original Olive Green preset](https://github.com/ONLYUSEmeFEET/Cub-Spiele.Com/blob/HEAD/src/emulator/types.ts) without contrast or ghosting effects. The converter discards the low three bits of each RGB channel. All ten presets retain four distinct hardware values.

## Runtime palette selection, 2026-12-20

The GBA header ends at offset `0xC0`. The next 92 bytes contain a little-endian 16-bit count and starting index followed by eleven four-color RGB555 slots. The converter reserves the last slot for custom colors. The order in `Palette.cs` defines the persisted indices. Keep that order stable when adding presets.

The byte-wide SRAM record at `0x7FF8` holds the commit byte `P`, version 1, index and inverted index. A change invalidates the record before writing and commits it last. Empty, damaged or out-of-range records use the ROM default. Duke and Resident Evil store progress separately. The optional slot refers to the custom colors in the current ROM.

Hold Select and tap Right, Left or Up for next, previous or original. Each new direction press counts once. The input filter consumes the entire D-pad until the held directions are released, including when Select comes up first. A standalone Select tap counts on release during Duke's pause code. Resident Evil uses Start for inventory and retains L + Select in the ammunition code.

### Candidate checks

Windows mGBA libretro 20261024, silent playback. The frame comparison covered 112 routes and 189,689 frames per palette with `original`, `olive`, `grayscale` and the diagnostic custom colors. The compatibility build passed its separate 5,500-frame route with all four choices. The switch test checks both ends of the cycle, holding buttons, a cold boot with a saved selection, invalid records, and the same scene with a live change versus a preset loaded from SRAM. It runs with the default bank and the diagnostic custom slot. No physical GBA test was performed.

The last 181 frames of each sampled route matched the preceding local ROM byte for byte with no palette input. The counts below are visible changes over 180 intervals. Samples use the street route in Batman, the first route in Duke, Resident Evil and Sonic, the first fight in Mortal Kombat and 180 periods of acceleration after `AT_LAUNCH` in Indy. These short comparisons do not establish full campaign timing.

| ROM | Previous bytes | New bytes | Changes before / after | SHA-256 |
|---|---:|---:|---:|---|
| `batman-robin-arranged.gba` | 3,343,572 | 3,344,636 | 105 / 105 | `5d0118bc4eb5d587d52ff621e3dd858dc87f18f82e92acaabe6c29bb6a8c993c` |
| `batman-robin.gba` | 3,343,584 | 3,344,640 | 105 / 105 | `dd255068b20b96b77964774630201ccd7501c8fbbeb7b093406a4096894410c0` |
| `duke3d-12-maps.gba` | 4,573,356 | 4,573,688 | 54 / 54 | `9d539c4b8f557d2d486937a57e8bbf31af51a32cc9aeccca24bde44e245c6513` |
| `duke3d-15-maps.gba` | 4,573,356 | 4,573,688 | 54 / 54 | `10106f239a0bd9749a00e5601e1cb6610fbb6ae92979683be6186f8fe5e805a1` |
| `indy-500.gba` | 939,548 | 940,204 | 180 / 180 | `42f8f4e7beb13efcebb74fb3408a47cf8e12cde4c71baf7c1b583e8ac7ed7207` |
| `mortal-kombat-trilogy.gba` | 2,980,920 | 2,981,220 | 131 / 131 | `048b53374ca57481aab30145c45009686a9a10066c77766efb1fd4fb4b09ca86` |
| `resident-evil-2.gba` | 7,179,488 | 7,179,848 | 15 / 15 | `57f9eaa4cec490272d62714a2d8d6d879cb5a5b151ac6872b287b32a39cf7934` |
| `sonic-jam.gba` | 8,199,724 | 8,200,208 | 126 / 126 | `38ed5a8c8885e791d03d9e0d1f566bf1d6ffe35b1d183c5c9fb36cebc9d7fc42` |

In Resident Evil 2 the earlier campaign tape still finished on the previous ROM after substituting Start for Select, but lost its route in the police station on this build. The adaptive first-checkpoint run reached the typewriter at frame 22,705 versus 22,975 previously. The regenerated button tape cold-loaded the save, visited all seven areas, defeated both bosses and matched THE END. The new route recorded 00:26:05 in SRAM versus 00:26:02 previously. The routes use different inputs. The Licker attack comparison with Tigerbyte stayed within one frame at all three entry delays.

The Duke pause sequence accepted a palette change between code inputs. Resident Evil retained its L-held ammunition code. Live changes during Duke's damage flash and Batman's pause matched the corresponding preselected colors. Indy completed all three race difficulties and retirement. The Mortal Kombat tests selected Ermac and Noob and exercised movement, combat and specials.

## Local acceptance, 2026-12-12

Controls were rebuilt from source before editing. The default and explicit `original` outputs matched byte for byte. All nine presets, a four-hue diagnostic, an inverted gray ramp and four identical colors passed whole-file comparison against the expected hardware palette substitution. No preset changes the ROM length. The two Duke campaigns, Resident Evil and Sonic also match the controls byte for byte.

| Image | Control bytes | Final bytes | Control SHA-256 | Final SHA-256 |
|---|---:|---:|---|---|
| `duke3d-12-maps.gba` | 4,573,008 | 4,573,008 | `5eece8b33c28019338bc0af40f1c2196f3152e456bc0ca0ea540ca40ab4304f7` | `5eece8b33c28019338bc0af40f1c2196f3152e456bc0ca0ea540ca40ab4304f7` |
| `duke3d-15-maps.gba` | 4,573,008 | 4,573,008 | `7786a66e8dc34369416f68943ec7d1a7dc541b57d026ea4fb8325a0531ca57f3` | `7786a66e8dc34369416f68943ec7d1a7dc541b57d026ea4fb8325a0531ca57f3` |
| `indy-500.gba` | 939,548 | 939,548 | `970386be51d8c2866e93dce035fbc09feacbd5b775a9c5a66ff6450061e260ee` | `23246865d91fce0c78916bb1790c308de81be77348a073b3374b2f0a6a739dd2` |
| `mortal-kombat-trilogy.gba` | 2,977,576 | 2,978,028 | `4ffc94b15e184d04a6a9c3f9f891130b611844ba1296cbc4598515dbadedf9f1` | `a19f572eec596609a27735fc39e5c9ba8364e8cb65f85bf168fa4808d5de8277` |
| `resident-evil-2.gba` | 7,179,488 | 7,179,488 | `f18749150a5ed7ffe808edf305e31ca110ab9243ea8adc1f7122feb3a106a6d4` | `f18749150a5ed7ffe808edf305e31ca110ab9243ea8adc1f7122feb3a106a6d4` |
| `sonic-jam.gba` | 8,197,936 | 8,197,936 | `a490653ff798f9a033dcf6721676d1464aa27fe2569c88dfcba72835a097237a` | `a490653ff798f9a033dcf6721676d1464aa27fe2569c88dfcba72835a097237a` |
| `indy-500-compat.gba` | 1,367,244 | 1,367,252 | `6a6e89a233d3c73f563fdb0e1ff2d75012fc65ee6a0b95c28ecff6f4f69fcd9a` | `a13419e14573be06db5c5cfb7a750cbe60bd7ede405d80fdd0fc1294def30659` |

The compatibility image is a separate debugging target. The six standard images use the default build and Resident Evil uses the built-in font. The external BIOS font variant also passed the palette checks.

| Cold-boot route in mGBA libretro 20261024 | Frames per palette | Checks |
|---|---:|---|
| Duke 12 and 15 | 1,588 each | Opening, menus, stage card, HUD, pause, movement and combat |
| Resident Evil | 2,827 | Cinematic, menu, street, inventory and resume |
| Native Indy | 39,224 | Opening, Options, D and E, transmission, camera changes, pause, wall crash, qualifying and full ranked race |
| Sonic Jam | 4,540 | All three selections, character choice, stage entry, running, jumping, HUD and pause |
| Mortal Kombat | 3,572 | Story fade, menu, Ermac and Noob, tower, combat, pause, HUD and effects |

All 53,339 frames per palette matched across original, grayscale and the red, green, blue, yellow diagnostic after mapping the LCD back to four indices. The side panels were compared literally. Full-width forced blank scanlines, including Sonic mode changes, were compared separately. No physical GBA test was performed for this change. These routes do not cover every ending, move, level or cable session.

* Native Indy now uses the common four shades. Only palette entries 2, 3, 4 and 7 differ from the control. The 34,500-frame race replay matched the control after remapping. The first place gain occurred at frame 7,243 and a direct stop at 8,024. The ranked section took 26,986 periods with 198 rolling image changes and a peak of 26,792 GBA cycles on all four runs. The native suite also passed all three difficulties, retirement, wet manual driving and the 180/180 acceleration check.
* Mortal Kombat exposes the backdrop in the bottom four menu rows. BG3 now keeps the case visible while arena graphics replace the tower. All assets match the control. The 452 additional bytes are runtime code and alignment. In a 1,403-frame fight the LCD was identical on every frame with 795 visible changes in each build. Only the side panels differed on frames 137 and 138. The separate cartridge tests still measured Ermac and Noob effect onset one and two refreshes later than the cartridge, respectively.
* The Indy compatibility runtime now enables the screen at VBlank and keeps its DMA fill word in memory. This removes stray indices during the logo transition. The first 5,500 frames matched across the three palettes. Both control and candidate took 2,827 GBA frames and 30 visible updates to advance 180 game.com periods from 60 to 226 mph, reaching lap two on the same schedule.
