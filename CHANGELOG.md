# Changelog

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
