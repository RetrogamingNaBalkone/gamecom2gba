# Changelog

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

The converter saves the palette in the ROM. Rename the first file before converting again to keep both versions. [Compare all nine palettes](README.md#same-frame-in-all-nine-palettes)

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
