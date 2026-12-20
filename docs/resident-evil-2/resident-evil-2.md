# Resident Evil 2

**Port status: Complete.** The user confirmed testing on real GBA hardware.

Build the shared Windows converter and give it your US game.com cartridge dump to play the campaign on GBA.

```powershell
.\scripts\build.ps1
.\dist\gamecom2gba.exe ".\originals\resident-evil-2\Resident Evil 2 (USA).zip"
```

The converter accepts the ZIP or the extracted 2 MiB ROM. It verifies the cartridge SHA-256 before reading the asset catalog and writes `dist/resident-evil-2.gba` when run from the build shown above.

To use the original font in the Files menu and document reader, pass your US external BIOS as the second input. The converter verifies its SHA-256 before reading the font. A cartridge-only build uses the built-in replacement font.

```powershell
.\dist\gamecom2gba.exe ".\originals\resident-evil-2\Resident Evil 2 (USA).zip" ".\originals\[BIOS] Tiger Game.com (USA) (External).zip"
```

## Controls

| GBA | game.com action |
|---|---|
| D-pad | Turn left or right, move forward or backward, or highlight a menu option |
| A | Confirm, interact or use the drawn weapon |
| B + forward | Run above 60 HP. At 60 HP or below, Leon walks with a limp. |
| R | Raise or lower the equipped weapon, or push away an enemy that grabbed Leon |
| Start | Open the inventory and pause play, or close it and resume |

Down makes Leon back up while keeping his facing. Holding B during a backstep keeps the same gait.

R works like C on the US cartridge. Press it once to raise the weapon, then press A to fire or swing the knife. The weapon stays raised after you release R. Press R again to lower it.

During a sustained grab, press R twice quickly while Leon is taking damage. A press during the initial grab animation does not count. This also applies to the Licker's tongue and the spider's sustained grab. See the [enemy combat comparison](enemy-combat.md) for damage values and verified differences.

The GBA inventory also serves as the pause screen. Opening it freezes the room and the game clock. Use the D-pad and A to select FILE, MAP, ITEM or QUIT. The Files list shows the titles of all twelve documents and highlights the selected row. Use Up and Down to select a document and A to read it. Use Left and Right or Up and Down to turn pages, and B or A to return to the list.

The D-pad moves through the bag grid the same way in the inventory and in Combine. From the handgun ammunition, press Up to select the handgun.

### Unlimited ammunition

Open the inventory with Start. On the main inventory screen, hold L and tap B five times, then Select, then B. A sound confirms the code. Release L and press Start to resume. The gun keeps one round loaded after each completed shot and stops consuming reserve ammunition. On the original game.com cartridge, enter B five times, then D and B in the separate Pause screen.

## Development

The current engine lets surviving zombies follow through the cartridge's camera links, retaining their HP. It also checks their street obstacles and prevents a grab from changing Leon's scale before a depth step lands. See the [build verification and limits](enemy-pursuit.md).

The port centers the original 200 × 160 picture between the shared game.com and Tiger side panels. GBA backgrounds display the room and its foreground scenery. Hardware objects display Leon, enemies and items. Room backgrounds share a tile dictionary, and animated actors reuse pieces from their cartridge animation sequences. Direct Sound plays the 24 cartridge samples at their original rate. The display refreshes at 59.73 Hz. Game actions and scene changes use separate timers.

## Verification

Tigerbyte and mGBA both reached the first police-station typewriter from a new game. Leon picked up handgun ammunition on the street, collected four ink ribbons in the station and spent one to save. After a cold restart, Load Game restored the room, the remaining ribbons and the ammunition from each run. The two runs used different tactics. A separate matched street fight checked six shots and the magazine and reserve counts after switching to the knife and back.

The current build's mGBA campaign replay picks up the shotgun, damages street enemies with it, saves, cold-loads, collects shells and empties/reloads the shotgun. It then solves the police-station puzzles, uses the two stones, visits all seven areas and defeats both bosses. Leon uses a storage-box spray before the sewers, lures the alligator to the gas cylinder and fires a single handgun shot. In the full 125-HP final encounter he receives a natural boss strike before continuing with the handgun. The palette-switching build displays 00:26:05 followed by THE END and restarts the opening. The replay uses controller input and observes progress in memory. Reproduce it with `py -3 scripts/resident-evil-2/reference/test_gameplay.py --rom dist/resident-evil-2.gba --campaign`. Add `--bios-font` when testing a ROM converted with the external BIOS. The [enemy combat comparison](enemy-combat.md) documents health, damage, corrected contact and tongue timing. See [palette verification](../palettes.md) for the current ROM hash. The updated video is `dist/resident-evil-2/playthrough-enemy-audit.mp4`; `playthrough-fixed.mp4` retains the earlier boss-positioning test.

The original cartridge replay starts at BIOS power-on and uses the game.com buttons and touchscreen. It also defeats both bosses, displays 00:51:00 and returns to the title after 236,588 display periods. Both endings have the same 32,000-pixel THE END picture. The routes use different inputs and spend different amounts of time in rooms. The matched camera traversals below compare gameplay pace.

The campaign replay covers one route through the game. A separate graphics audit compared the backgrounds and foregrounds for all 415 camera records reachable through the transition tables. The camera directories contain 420 slots in total, including five records outside that graph. [Cartridge camera catalog](cartridge.md#campaign-and-saves)

The scene tests replayed both complete opening sequences against the cartridge, compared every picture change and checked all 38 subsequent scene timelines. Four opening pictures and the first page of each of the twelve FILE documents matched across all 32,000 LCD pixels in mGBA. Separate comparisons checked the crane behind an actor, the death overlay above the street, the ending time and the final picture.

All 24 sounds matched the cartridge DAC output sample for sample. The scene tests compared PCM requests in slot order, including requests rejected by the cartridge's priority rule. The GBA FIFO playback position was within 1.33 ms of the corresponding Tigerbyte sample timestamp at VBlank. The full original route used 20 PCM IDs. The knife and defeat route added two more. The use of IDs `11` and `17` (hexadecimal) remains unconfirmed. Through the ending and return to the title, the cartridge made zero pitch-register writes and never enabled its two-voice score player.

In mGBA, the two street benchmarks produced about 48 visible updates per second while running. The first camera traversal took 119 display periods compared with 118 in Tigerbyte. The second took 119 compared with 123. The [performance measurements](performance.md) give the original and port timings, ROM sizes and VBlank results.

The headless original capture is documented in [reference notes](reference.md). See the [cartridge analysis](cartridge.md) for Ghidra imports, resource tables and reachability. Working captures and Ghidra projects belong in `build/resident-evil-2/`.
