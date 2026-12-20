# Changelog

## 0.5.2

Download the Windows ZIP and extract it. The new README.txt covers controls, extras and differences from the original cartridges. Back up your `.sav` files, then use the new converter on each of your game.com dumps to get in-game color switching in all six games.

### All six games

Hold **Select** and tap **Left** or **Right** to cycle through ten palettes, including the new **Olive** LCD colors. **Select + Up** restores the original colors. Your choice survives a restart. Supply four colors with `--palette` to add your own as an eleventh choice.

### Duke Nukem 3D

- One `duke3d.gba` now contains both campaigns. Press **Left/Right** on the episode screen for **Extended** (15 maps, default) or **Original** (12 maps). Each has its own checkpoint. To carry over an old save, copy one of your previous saves as `duke3d.sav` before first launch. The two files cannot be merged.
- Enemies finish falling before they drop items. The music now sounds closer to the cartridge. Release Select between taps when entering the pause code.

### Batman & Robin

- Choose **Original** for the corrected music or **Arranged** for the previous sound in **Options → Music**. Press **Left/Right** to change it. Hold **R** at startup to try the other version just for this session, including the intro.
- Defeated street guards now land on the ground instead of floating above it. The hero's feet stay on the balcony as the camera settles.
- Fixed a flying kick that could hit above a running guard's head on the first street, leaving Robin too far away to land a punch. Several sound effects also play more faithfully.

### Sonic Jam and Indy 500

Corrected the sound of the music in Sonic Jam and the engine and crashes in Indy 500.

### Resident Evil 2

Use **Start** to open and close the inventory. **Select** now controls colors. The unlimited ammo code still works. See the included README for the button sequence.

## 0.5.1

### Batman & Robin

- Guards stay in view when you jump or use the grappling hook near the rooftops and upper platforms in Levels 1 and 2. Previously, a guard could disappear and still hit you.
- On the first street, the heroes, enemies and projectiles move more smoothly. Batman and Robin no longer shift sideways as they start a flying kick or recover from it.
- The elevator shaft scrolls more smoothly during fights. The timing of stops and guard arrivals stays the same.
- Batarang throws and cries of pain are quieter for both heroes, so you can hear the music more clearly.
- The opening theme and the sounds you hear when choosing a hero or equipment have a softer start and less noise at the end.
- Audio keeps playing as the streets in Level 2 load.

### Duke Nukem 3D

- Removed the black strip that covered part of the wall beside the exit in Hollywood Holocaust. The strip also appears on the original game.com cartridge. The fix applies to both the 12-map and 15-map campaigns.

### Updating from 0.5.0

Download `gamecom2gba.exe` and drag your original game.com dumps of **Batman & Robin** and **Duke Nukem 3D** onto it one at a time. Replace the old `.gba` files with the new ones. You can keep your existing builds of the other games.

## 0.5.0

### Batman & Robin

Play as **Batman or Robin** through all four levels on Easy, Normal, Hard or Nightmare. Fight your way through Gotham, take aim in the first-person sections and climb the ice wall to reach the final showdown.

**What changed from the game.com version?**

- **More responsive controls.** Tap A just before landing to jump again, or tap B near the end of a flying kick to punch as soon as you land.
- **Watch or skip the Bat-Signal.** Press A on the title screen to watch the animation. Press A again to skip to the menu. A single press used to skip both screens.
- **No extra equipment menu before Level 3, Scene 3.** Your choice had no effect on the attacks in this room. The game now refills both items automatically and takes you straight into the action. You can choose your gear again in Level 4.

**Fixes for bugs on the original cartridge**

- Jumping high near the rooftops could replace the building with scrambled graphics. The building now stays in view.
- Stray graphics from the street no longer flash on screen as you enter the tunnel.
- In the third first-person room of Level 3, the original game ignored hits on the scenery. On GBA you can break the left panel to uncover automatic fire and smash the crate to reveal the fence. Both are optional.

Some attacks and animations still differ slightly in timing, and the music sounds a little different on GBA. [Controls and cheat codes](docs/batman-robin/port.md#controls)

### Duke Nukem 3D

The screen now briefly brightens when an enemy hits Duke and he survives. This restores the original damage flash in both the 12-map and 15-map campaigns. The flash uses your chosen palette.

### Converter

If you drag a file onto the converter and something goes wrong, the window stays open. It now tells you which step failed, suggests what to try and saves a log for bug reports. [Troubleshooting](README.md#if-conversion-fails)

## 0.4.0

### Mortal Kombat Trilogy

Play all four tournaments or choose **VS Kombat** for a two-player match. For VS, run the same ROM on both GBAs and connect them with a GBA link cable. **Ermac and Noob Saibot** are available without codes. Pick the left or right dragon emblem in the middle row, respectively.

The GBA port makes several changes to the game.com original.

- **Blocking is more effective.** On the cartridge, a full Aggressor bar adds six damage even through a block. On GBA, a blocked enhanced attack costs at most 2 HP for a normal move or 3 HP for a special.
- **Special moves deal 8–18 damage** based on reach, speed and risk. The cartridge used 18 for every damaging special. Noob Saibot’s projectile now takes 8 HP, while Motaro’s slow close-range strike still takes 18.
- **Jumps are easier to time.** Tap Up just before landing or finishing an attack and your fighter will jump as soon as recovery ends.
- **Graphics fixes** fill in missing highlights on Motaro and clear the DANGER warning before the winner’s name appears.

[Controls and current limits](docs/mortal-kombat-trilogy/port.md) · [All 26 special moves](docs/mortal-kombat-trilogy/specials.md)

### Sonic Jam

**Sonic and Knuckles have new ground physics.** We changed how they handle slopes and momentum compared with the game.com cartridge.

- **Uphill**, keep holding the D-pad toward the top to regain speed. You can now climb the first hill in Sonic 2 Act 1 with a short run-up, where you used to stall and roll back.
- **Downhill**, keep running to pick up speed as you come over the crest.
- **Braking and turning** are quicker. Release the D-pad to coast a shorter distance, or press the opposite direction for a tighter turn with a shorter skid. At the edge of the screen, you can turn back immediately.

Tails uses the same ground physics. His flight and fatigue are unchanged. Clouds now scroll smoothly without jumping backwards as you run or jump. [Sonic Jam guide](docs/sonic-jam/sonic-jam.md)

### Palettes for every game

Choose from nine presets or supply four custom `RRGGBB` colors, from lightest to darkest. All games use `original` by default. The side panels and logos keep their own colors.

```powershell
.\gamecom2gba.exe --list-palettes
.\gamecom2gba.exe "Sonic Jam (USA).zip" --palette gb
.\gamecom2gba.exe "Sonic Jam (USA).zip" --palette "FFFFFF,AAAAAA,555555,000000"
```

The converter saves the palette in the ROM. Rename the first file before converting again to keep both versions. [Compare all palettes](README.md#same-frame-in-all-palettes)

### Indy 500

Race graphics now use all four shades correctly. Crash graphics use the darkest shade of your chosen palette, so they no longer turn black when you choose a palette such as `gb` or `amber`.

## 0.3.0

- **Sonic Jam** is now playable through all 12 acts across Sonic 3, Sonic 2, and Sonic & Knuckles, including the bosses and final scores. The port now plays music and sound effects together and restores the animated opening, character selection, and scenery such as waterfalls and parallax clouds. Tails can fly, and the original pause codes work with GBA buttons. [Controls and game guide](docs/sonic-jam/sonic-jam.md)
- **Resident Evil 2** brings enemy behavior closer to the cartridge. Zombies can follow Leon between camera views and keep their remaining health. Enemy grabs, the Licker's tongue attack, and the final boss's movement are corrected. To break a sustained grab, tap **R** twice quickly while Leon is taking damage. [Controls and game guide](docs/resident-evil-2/resident-evil-2.md)

## 0.2.0

- Added **Indy 500**. Qualify and race with your choice of camera and transmission. Cars D and E are available from the start.
- Added **Resident Evil 2**. Play Leon’s campaign with GBA button controls and save at typewriters.
- Added very early **Sonic Jam** support (pre-alpha). You can try the opening stages. Sound and music are still missing, and gameplay is incomplete.

Use your own US game.com cartridge dumps. Indy 500 also requires the US external game.com BIOS.

## 0.1.1

Duke Nukem 3D fixes since v0.1 apply to both campaign builds.

- Restored the cartridge music tempo of 25 ms per note unit. In episode 2, the second voice now rests until the music loops instead of playing notes from episode 3.
- Corrected the timing of the first enemy strike when Duke closes to melee range in a corridor, including after an enemy recovers from a hit.
- Fixed missing graphics in the Duke title animation. Pressing A or Start now advances the opening one screen at a time through the logo, copyright notice, title animation, and main menu.
- Restored the original pause prompt, “Press PAUSE to continue.” Press Start on the GBA to resume. The checkpoint password appears on the death screen.
- Changed the internal GBA ROM title from `DUKE PREVIEW` to `DUKE-GAMECOM`.
