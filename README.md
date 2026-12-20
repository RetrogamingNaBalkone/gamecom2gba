# gamecom2gba

Play Tiger game.com games on the Game Boy Advance.

![Duke Nukem 3D running on the GBA](docs/images/duke3d/duke-nukem-3d.jpg)

gamecom2gba turns your own game.com cartridge dump into a native GBA ROM. You can open the resulting game in a GBA emulator or copy it to a flash cart for a real console. The original picture keeps its 200 × 160 size, framed by side panels in the colors of the game.com case.

No game data is included. You supply the ROM, and the converter checks that it is a supported cartridge before it does anything.

## Games

| Game | Status |
|---|---|
| **Duke Nukem 3D** | Complete. Tested in mGBA and on real GBA hardware. → [How to play](docs/duke3d/duke-nukem-3d.md) |
| **Resident Evil 2** | Complete. Tested on real GBA hardware. The full campaign was completed in mGBA. → [Port status and controls](docs/resident-evil-2/resident-evil-2.md) |
| **Batman & Robin** | [Controls and verification](docs/batman-robin/port.md). Play as Batman or Robin through all four levels, including the first-person rooms, ice climb, final fight and ending. Both heroes finished all four difficulty settings in mGBA on three palettes. Options now opens at the cartridge timing. Running kicks to the left land at the corrected distance. Menu and combat effects play over the six music tracks. Some combat and animation timings still differ from the cartridge. |
| **Indy 500** | Complete. Tested on real GBA hardware. Qualifying, the race and standings pass on all three difficulties in mGBA. → [Port status and controls](docs/indy-500/indy-500.md) |
| **Mortal Kombat Trilogy** | Complete. Tested on real GBA hardware. All four tournaments and two-player cable battles tested in mGBA. Ermac and Noob Saibot are unlocked from the start. [Controls and current limits](docs/mortal-kombat-trilogy/port.md) |
| **Sonic Jam** | Complete. Tested on real GBA hardware. All twelve acts were completed in mGBA. → [Port status and controls](docs/sonic-jam/sonic-jam.md) |

## Quick start

1. Download and extract the [Windows release ZIP](https://github.com/RetrogamingNaBalkone/gamecom2gba/releases/latest). It contains `gamecom2gba.exe` and the [player guide](docs/README.txt) with controls, extras and differences from the cartridges. To build it yourself, see the [development notes](docs/duke3d/duke-nukem-3d-development.md#build-the-converter-on-windows).
2. Drag one game.com ZIP, TGC or BIN onto the EXE, or run it from PowerShell. For example:

   ```powershell
   .\gamecom2gba.exe "Duke Nukem 3D (USA).zip"
   ```

3. The `.gba` files appear next to `gamecom2gba.exe`. Copy one to your flash cart or open it in an emulator.

Duke Nukem 3D writes one `duke3d.gba`. Press **Left/Right** on the episode screen to switch between **Original (12 maps)** and **Extended (15 maps, default)**. The choice carries across episodes and restarts. Each campaign keeps its own checkpoint. Both use calibrated music. See the [audio comparison](docs/audio-audit.md) for what changes in each game. Hardware testing of the new mixes is pending.

For Batman & Robin, use your US cartridge dump. Add the US external BIOS to preserve the original system lettering on stage cards, pause, Game Over and Continue. Without it, the converter uses lettering from the cartridge. The single `batman-robin.gba` starts with [Original music](docs/batman-robin/port.md#audio-variants). In **Options**, highlight **Music** and press **Left/Right** for **Original** or **Arranged**. The game remembers your choice. Hold **R** at power-on to hear the other mix for one session, including the intro. Both use the same corrected effects and play the original system beep with the US external BIOS and a synthesized approximation without it. In combat, press A to jump, B to strike, L to switch equipment, R to use it and Start to pause. See the [verified build](docs/batman-robin/port.md#verified-build) for the ROM size, SHA-256 and remaining timing differences.

```powershell
.\gamecom2gba.exe "Batman & Robin (USA).zip" "[BIOS] Tiger Game.com (USA) (External).zip"
```

For Resident Evil 2, the US cartridge alone creates `resident-evil-2.gba`. The optional US external BIOS supplies the original document font. The supported ROM is 2,097,152 bytes with SHA-256 `80d449b89d02ba07ec386c54724e02033eb5373cb6621d5762f7184029ff2cac`. Check the extracted file, not the ZIP.

For Indy 500, pass your US cartridge dump and US external BIOS, in that order. The converter writes one ROM, `indy-500.gba`, with calibrated sound. [Build and input details](docs/indy-500/indy-500.md#native-rewrite)

For Mortal Kombat Trilogy, pass your US cartridge dump to create `mortal-kombat-trilogy.gba`. [Controls and verification](docs/mortal-kombat-trilogy/port.md)

For Sonic Jam, pass your US cartridge dump. No BIOS is required. The converter writes one ROM, `sonic-jam.gba`, with calibrated music. See the port guide for the isolated Sonic build and current verified ROM.

## If conversion fails

When you drag a file onto the EXE, the error window stays open until you press a key. The message tells you which step failed.

- **Unsupported dump** — compare the displayed size and SHA-256 with your original dump. Renaming a file does not change its hash.
- **Multiple games in one ZIP** — extract the game you want and drag that file onto the EXE. For an unreadable archive, try extracting it first.
- **Cannot save** — close any emulator using the old GBA file and check its Read-only setting. Try a short, writable folder for the EXE and the input files.

For a bug report, include the latest `gamecom2gba-error.log` beside the EXE. If that location is unavailable, the converter prints the alternate log path in the Windows temporary folder. Review the log for private paths before sharing it. Please leave out ROMs and BIOS files.

## Choose a palette

Every ROM includes all ten presets. Hold **Select** and tap **Right** or **Left** to cycle through them, or **Up** to return to `original`. You can change colors during play and in menus. Release the D-pad before using it again for movement. The side panels and logos keep their own colors.

The first launch uses `original` unless you specify `--palette`. A preset name sets the starting palette. Four custom colors add an eleventh palette and select it on first launch. Changing colors saves your choice in the game's SRAM. A saved choice takes priority on later boots. If the saved custom slot is missing, the ROM uses its starting palette.

In Resident Evil 2, **Start** opens and closes the inventory. The **L + Select** input for the ammunition code still works. In Duke Nukem 3D, release **Select** between taps when entering the pause code.

Preset names ignore case. Put `--palette` anywhere, keeping the cartridge before the BIOS. Use `--list-palettes` without any game files.

```powershell
.\gamecom2gba.exe --list-palettes
.\gamecom2gba.exe "Sonic Jam (USA).zip" --palette olive
.\gamecom2gba.exe "Duke Nukem 3D (USA).zip" --palette gb
.\gamecom2gba.exe --palette amber "Indy 500 (USA).zip" "[BIOS] Tiger Game.com (USA) (External).zip"
.\gamecom2gba.exe "Sonic Jam (USA).zip" --palette "FFFFFF,AAAAAA,555555,000000"
.\gamecom2gba.exe "Resident Evil 2 (USA).zip" --palette "#9bbc0f, #8bac0f, #306230, #0f380f"
```

For custom colors, supply exactly four comma-separated `RRGGBB` values in order from the lightest game shade to the darkest. Each color may start with `#`. Quote the list when using spaces or `#`. Mixed hues, reversed brightness and repeated colors work as entered. The GBA keeps the top five bits of each channel, so nearby colors can look identical.

| Preset | Look | Lightest | Light | Dark | Darkest |
|---|---|---|---|---|---|
| `original` | game.com | `DFFF8F` | `6F8F4F` | `0F4F2F` | `000000` |
| `olive` | Classic Olive Green LCD | `B9C48A` | `84915A` | `4C5931` | `192310` |
| `grayscale` | Neutral gray | `FFFFFF` | `AAAAAA` | `555555` | `000000` |
| `gb` | Game Boy DMG green | `C4D64A` | `8BAC0F` | `306230` | `0F380F` |
| `pocket` | Game Boy Pocket | `A7B19A` | `86927C` | `535F49` | `2A3325` |
| `light` | Game Boy Light backlight | `92F4EB` | `32C6CD` | `187D90` | `00394C` |
| `amber` | Amber monitor | `FFE399` | `FFAC32` | `A25209` | `261200` |
| `sepia` | Warm sepia | `FFEFD0` | `CBA678` | `815B40` | `321F19` |
| `blue` | Cool blue | `E0F6FF` | `87BCE8` | `425F9E` | `101932` |
| `highcontrast` | Unlit screens | `FFFFFF` | `C8C8C8` | `383838` | `000000` |

The `olive` preset uses the four colors from [Cub Spiele.Com’s Original Olive Green palette](https://github.com/ONLYUSEmeFEET/Cub-Spiele.Com/blob/HEAD/src/emulator/types.ts).

### Same frame in all palettes

Duke Nukem 3D, Hollywood Holocaust, frame 1,438 in mGBA. Each screenshot comes from a separate conversion.

| original | olive |
|:---:|:---:|
| ![original](docs/images/duke3d/palette-original.png) | ![olive](docs/images/duke3d/palette-olive.png) |

| grayscale | gb |
|:---:|:---:|
| ![grayscale](docs/images/duke3d/palette-grayscale.png) | ![gb](docs/images/duke3d/palette-gb.png) |

| pocket | light | amber |
|:---:|:---:|:---:|
| ![pocket](docs/images/duke3d/palette-pocket.png) | ![light](docs/images/duke3d/palette-light.png) | ![amber](docs/images/duke3d/palette-amber.png) |

| sepia | blue | highcontrast |
|:---:|:---:|:---:|
| ![sepia](docs/images/duke3d/palette-sepia.png) | ![blue](docs/images/duke3d/palette-blue.png) | ![highcontrast](docs/images/duke3d/palette-highcontrast.png) |

## Packaging a Windows release

Build with `scripts/build.ps1 -OutputDirectory build/release`. After testing that converter, run `scripts/package-release.ps1 -OutputDirectory build/release` and upload the resulting ZIP. Update `docs/README.txt` for player-facing changes and add the converter version to `CHANGELOG.md` before packaging.

## Cartridge research and port verification

[Palette tests and build comparisons](docs/palettes.md)

- **Duke Nukem 3D** — [Bonus maps and digitized sound samples](docs/duke3d/duke-nukem-3d-original-assets.md) · [Rendering, timing, and Ghidra notes](docs/duke3d/duke-nukem-3d-development.md)
- **Resident Evil 2**
  - [Cartridge research](docs/resident-evil-2/cartridge.md) covers camera records, graphics, audio, and saves. The [unused weapons audit](docs/resident-evil-2/unused-weapons.md) documents the Desert Eagle, VP70 Burst, MAC-11, and M79 ammo entries.
  - [Campaign and cartridge replays](docs/resident-evil-2/reference.md) · [Enemy combat](docs/resident-evil-2/enemy-combat.md) · [Zombie pursuit and street collisions](docs/resident-evil-2/enemy-pursuit.md) · [Final-boss positioning](docs/resident-evil-2/final-boss-position.md) · [Rendering and timing measurements](docs/resident-evil-2/performance.md)
- **Indy 500** — [Cartridge research](docs/indy-500/cartridge.md) covers menus, road rendering, race state, sound, and the secret area that unlocks cars D and E.
- **Sonic Jam**
  - [Cartridge research](docs/sonic-jam/cartridge.md) covers ROM banks, all twelve acts, and game logic. The [presentation and resource audit](docs/sonic-jam/presentation-and-content.md) traces the opening, menus, and character abilities, and records the evidence for hidden content such as the `PASSWORD` string.
  - [Cartridge audio formats and sound effects](docs/sonic-jam/audio.md) · [Track identification and tempo comparison](docs/sonic-jam/music-tempo.md) · [Character acceleration and slopes](docs/sonic-jam/acceleration.md) · [Scenery, transitions, and boss comparisons](docs/sonic-jam/scenery.md)
  - Campaign replays for [Sonic 3](docs/sonic-jam/sonic3-route.md), [Sonic 2](docs/sonic-jam/sonic2-route.md), and [Sonic & Knuckles](docs/sonic-jam/sonic-knuckles-route.md) · [Earlier verification and performance measurements](docs/sonic-jam/verification-history.md)
- **Across the game.com library** — [Unlock codes for 21 audited game ROMs](docs/gamecom-unlock-codes.md) · [Tiger Web Link PC protocol, high scores, and saves](docs/tiger-web-link/README.md)

## AI disclosure

This project is developed with the help of AI coding assistants, currently Anthropic's Claude and OpenAI's Codex. They are used for research, code, and documentation. A human maintainer directs the work, tests the results, and decides what gets merged.

## License

The project's code and documentation are released under the [MIT License](LICENSE). Game.com games, BIOS images, and their contents belong to their respective owners and are not part of this repository.
