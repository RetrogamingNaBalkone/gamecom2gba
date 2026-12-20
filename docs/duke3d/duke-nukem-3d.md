# Duke Nukem 3D for Game Boy Advance

This in-development port of Tiger's game.com cartridge runs natively on GBA. It keeps the original's three episodes, four skill levels, and step-by-step first-person combat. Duke moves forward, back, and sideways through rooms and corridors. The weapons are the boot, pistol, shotgun, and RPG.

## Build a playable ROM

From the repository root on Windows, run the converter with your own **Duke Nukem 3D (USA)** cartridge dump. It accepts a ZIP or a raw ROM and checks the cartridge revision before converting it. The cartridge alone is enough.

```powershell
.\dist\gamecom2gba.exe ".\originals\duke3d\Duke Nukem 3D (USA).zip"
```

If you are starting from a source checkout, [build the converter first](duke-nukem-3d-development.md#build-the-converter-on-windows). The converter writes `duke3d.gba` next to `gamecom2gba.exe`.

Press **Left/Right** on **Select an Episode** to switch campaigns. **Extended** (default) visits all 15 maps. **Original** follows the 12-map route of a fresh game.com record. The selected route stays active across episode boundaries, retries and restarts. **Select + Left/Right** changes the palette independently.

Each route has its own checkpoint and password in `duke3d.sav`. To resume the other campaign, change the route on the episode screen, press **B** and open **Options ? Password**. To import a previous save, copy either old save as `duke3d.sav` before first launch. Keep backups. The converter does not merge separate saves.

Both routes use the final calibrated mix, with the cartridge waveform and volume envelope. The music level matches the last `-calibrated.gba` builds. Speech and effects use the same 27 samples at their previous gain. See the [audio tests and limits](../audio-audit.md).

Copy the `.gba` file to a flash cart for a real GBA, or open it in an emulator such as mGBA. [Bonus maps and routes](duke-nukem-3d-original-assets.md#bonus-maps)

## Play

Press **A** or **Start** to advance one screen at a time through the logo, copyright notice, Duke title animation, and main menu. The opening also plays automatically. Choose **New Game**, then pick an episode and skill level with the D-pad. Press **A** or **Start** to confirm, or **B** to go back. **Options → Sounds** lets you mute or unmute the game. **Quit** returns to the opening animation.

| GBA control | Action during play |
|---|---|
| D-pad | Move forward, back, left, or right |
| **A** | Use the door or exit in front of you. Away from a door, cycle through available weapons. |
| **B** | Attack straight ahead |
| **L** / **R** | Attack to the left or right |
| **Start** | Pause or resume |

At a locked door, the first press of **A** uses the key and the second opens the door. Move forward to pass through. The pistol reloads after six shots. Weapon cycling skips empty guns.

Press **Start** when the pause screen reads “Press PAUSE to continue.” The death screen shows your four-character checkpoint password. Keep the corresponding GBA save file. To resume after restarting, open **Options → Password**, select each character with the D-pad, and press **A** to enter it. **B** deletes the last character. **Start** or **R** submits the four characters. The game resumes at the start of the saved map with the stored skill level and loadout. At the death screen, **A** immediately retries the same map with the starting pistol and full health.

While paused, **A, L, B, L, Select, Select** gives you a key and 100 armor. Each **Select** tap counts on release. Holding **Select** to change colors leaves the code sequence intact. **R, A, B, A, B, B** grants the weapons and replenishes ammunition.

## Differences from the game.com cartridge

| Feature | game.com | GBA port |
|---|---|---|
| Display | 200 × 160 LCD | The original playfield stays at 200 × 160, centered on the 240 × 160 screen. The side panels carry the game.com and Tiger logos. GBA background layers and sprites draw the scene. |
| Doors and combat | Four face buttons handle the three attack directions and weapon cycling. Up plus **D** operates doors. | **A** operates doors by itself. **B** attacks forward and the shoulder buttons handle side attacks. |
| Pause secret | The key-and-armor code ends with two touches in the lower-right corner. | The code ends with two separate **Select** presses. |
| Bonus maps | A fresh system record takes the 12-map route. Three flags control access to the additional maps. | The episode screen selects the route. In Extended, regular exits lead through all 15 maps and Launching Facility sits between Toxic Dump and Abyss. |
| Passwords | The game.com system memory stores the checkpoint. The original password screen submits with **C**. | The GBA save stores the checkpoint and the current password. Submit it with **Start** or **R**. |
| Sound | Two music voices and sampled effects run through the cartridge's sound driver. In episode 2, the second voice reads into episode 3's score before the shared repeat. | The port keeps the cartridge's 25 ms music duration unit and ends each voice at its score boundary. The second voice in episode 2 rests until both voices restart together. Gunfire can play over Duke's speech. |

The original control and password instructions are in the [Tiger game.com manual](https://messui.polygonal-moogle.com/mess/gcom_dukenukem.pdf). The [original cartridge notes](duke-nukem-3d-original-assets.md) describe the bonus maps and sound samples in more detail. The [development notes](duke-nukem-3d-development.md) cover building, tests, rendering, and the Ghidra research.

The unified ROM (4,574,964 bytes, SHA-256 `2b4c8a20e92d0b87fa7cfa44f01e7509c1041352af4ce2ff2da504431f3c192f`, original palette) completed 12 and 15 exits in silent mGBA and returned to Hollywood Holocaust on each run. Enemies now finish their [death animation](duke-nukem-3d-development.md#enemy-death-after-a-fatal-hit) before dropping an item. Only earlier builds have been played on physical GBA hardware. Continuing with a password on a fresh GBA save is still open.
