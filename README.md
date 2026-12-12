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
| Batman & Robin | Planned |
| Castlevania | Planned |
| Fighters Megamix | Planned |
| **Indy 500** | Complete. Tested on real GBA hardware. Qualifying, the race and standings pass on all three difficulties in mGBA. → [Port status and controls](docs/indy-500/indy-500.md) |
| Jurassic Park | Planned |
| **Mortal Kombat Trilogy** | Playable on GBA. All four tournaments and two-player cable battles tested in mGBA. Ermac and Noob Saibot are unlocked from the start. [Controls and current limits](docs/mortal-kombat-trilogy/port.md) |
| **Sonic Jam** | Complete. Tested on real GBA hardware. All twelve acts were completed in mGBA. → [Port status and controls](docs/sonic-jam/sonic-jam.md) |

## Quick start

1. Get `gamecom2gba.exe` (Windows). To build it yourself, see the [development notes](docs/duke3d/duke-nukem-3d-development.md#build-the-converter-on-windows).
2. Run it with your cartridge dump. A ZIP or a raw ROM both work:

   ```powershell
   .\gamecom2gba.exe "Duke Nukem 3D (USA).zip"
   ```

3. The `.gba` files appear next to `gamecom2gba.exe`. Copy one to your flash cart or open it in an emulator.

For Resident Evil 2, pass your US cartridge dump to the same converter. It writes `resident-evil-2.gba` next to the executable. See the game guides for controls and tested routes.

For Indy 500, pass your US cartridge dump and US external BIOS, in that order. The converter writes `indy-500.gba`. [Build and input details](docs/indy-500/indy-500.md#native-rewrite)

For Mortal Kombat Trilogy, pass your US cartridge dump to create `mortal-kombat-trilogy.gba`. [Controls and verification](docs/mortal-kombat-trilogy/port.md)

For Sonic Jam, pass your US cartridge dump. No BIOS is required. The converter writes `sonic-jam.gba`; see the port guide for the isolated Sonic build and current verified ROM.

## Cartridge research and port verification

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
