gamecom2gba | Player guide
==========================
https://github.com/RetrogamingNaBalkone/gamecom2gba

Getting started on Windows
--------------------------
Extract the ZIP to a writable folder. Drag one supported US game.com
cartridge dump (.zip, .tgc or .bin) onto gamecom2gba.exe. The converter
checks the dump and writes one .gba file beside the EXE. Open it in mGBA
or copy it to a GBA flash cart. Keep the matching .sav file when moving
a game. Back up existing saves before upgrading.

Indy 500 requires the US external BIOS. Batman & Robin and Resident Evil 2
can use it too. In PowerShell, give the game first and the BIOS second.
For example, with both files in the converter folder, run

  .\gamecom2gba.exe "Indy 500 (USA).zip" "[BIOS] Tiger Game.com (USA) (External).zip"

Supply your own files. No games or BIOS images are included. If conversion
fails, read the message and check gamecom2gba-error.log beside the EXE.
For an archive with several games, extract just the one you want.

What changes on GBA
-------------------
The games run directly on GBA. The original 200 x 160 picture sits between
two side panels on the 240 x 160 screen. Buttons take over touch actions.
There is no game.com system menu. The games use GBA save memory, so enable
SRAM saving if your flash cart needs it. Animation, input timing and sound
can differ from the original hardware.

Change colors in any game, even in menus
----------------------------------------
  Hold Select and tap Right or Left   Next or previous palette
  Hold Select and tap Up              Restore original game.com colors

Release the D-pad before moving again. The frame keeps its colors.
The game remembers your choice. All ten palettes are built in.

  original    olive    grayscale    gb       pocket
  light       amber    sepia        blue     highcontrast

To start in a different palette or add an eleventh one, use PowerShell.

  .\gamecom2gba.exe "Sonic Jam (USA).zip" --palette olive
  .\gamecom2gba.exe "Sonic Jam (USA).zip" --palette FFF8DB,CCA875,705030,201810
  .\gamecom2gba.exe --list-palettes

Enter four six-digit RGB colors in order from lightest to darkest.
The GBA rounds each channel down to five bits. A saved selection takes
priority over the starting palette. Cycle to reach your custom colors.

Duke Nukem 3D | duke3d.gba
--------------------------
On Select an Episode, tap Left or Right without Select. Original follows
the usual 12-map route. Extended (default) includes the three bonus maps
through normal exits, without needing the original system unlocks.
The choice carries across episodes and retries.

Each route has its own checkpoint and password in duke3d.sav. To import
one old save, copy it as duke3d.sav before first launch. Keep both backups.
The game cannot merge the two files. To resume, select the matching route,
press B and open Options > Password. Enter letters with the D-pad and A,
delete with B and submit with Start or R. A password needs its save file.

Move with the D-pad. A uses doors and exits or cycles weapons elsewhere.
At a locked door press A twice to use the key and open it. B attacks ahead,
L attacks left and R attacks right. Start pauses. While paused, enter
  A, L, B, L, Select, Select   Key and 100 armor (release each Select tap)
  R, A, B, A, B, B             Weapons and ammo

The two Select taps replace screen touches. The wall beside the first
exit no longer has the cartridge's black strip. Episode 2 music stops at
its own score boundary instead of playing into Episode 3. Gunfire can
overlap speech. Enemies finish falling before items appear.

Batman & Robin | batman-robin.gba
----------------------------------
Press A at the title to watch the Bat-Signal. Release and press A again
to skip it. The original skipped both with one press. Exit stays visible
but does nothing. In Options > Music, press Left or Right to save Original
(the default, tuned to the cartridge) or Arranged (the older port sound).
Hold R while booting for the other mix just this once. Both use the same
six tunes and effects. The optional BIOS supplies the original system
fonts and beep. Without it, you get cartridge lettering and a recreated beep.

A jumps, B strikes, L cycles gear, R uses it and Start pauses. Tap A just
before landing to jump again or B late in a flying kick to punch on landing.
Street fights and elevator scrolling look smoother. Combat timing can vary,
and a running kick can sometimes hit a guard twice.

High jumps and tunnel entrances no longer scramble scenery. Level 3,
Scene 3 skips a redundant equipment menu and refills both items. In the
third first-person room you can now break the left panel for automatic
fire and smash the crate to reveal the fence. The cartridge ignored these hits.

Enter these in the main menu and listen for confirmation.
  L, Left, Down, R, Right      30 lives (Continue restores normal lives)
  B, Up, Left, Left            All five items and unlimited throws
  R, B, R, B, R, B             Watch the ending, then press A to return

Resident Evil 2 | resident-evil-2.gba
-------------------------------------
Start opens the inventory and freezes the clock. Press Start to resume.
This combines inventory and pause. Use the D-pad and A for items, files
and maps. The optional BIOS restores the document font. Otherwise the
game uses a replacement. Typewriter saves use the matching .sav file.

Up walks forward, Down backs up, Left and Right turn. Hold B to run above
60 HP. R raises or lowers your weapon. A interacts or fires. During a
sustained grab, tap R twice quickly once damage starts.
For unlimited ammo, open the inventory, hold L and tap B five times,
then Select, then B. Listen for the sound, release L and press Start.
This replaces the code on the cartridge's separate pause screen.

Indy 500 | indy-500.gba
------------------------
Cars D and E are available immediately. Cycle with Left and Right without
using the hidden touch area. A confirms or accelerates, B brakes, Up changes
camera and Start pauses. With manual gears, L shifts up and R shifts down.
The original touch exit to the BIOS is unavailable. Engine and crash tones
use the BIOS waveform. Traffic, impacts and race times can differ from
the cartridge even with the same steering and throttle.

Mortal Kombat Trilogy | mortal-kombat-trilogy.gba
-------------------------------------------------
Choose the left or right dragon in the middle row for Ermac or Noob Saibot
without codes. The opening story stays readable for 12 seconds. A or Start
skips it. For VS Kombat, use the same ROM on two GBAs with a GBA link cable.

A punches, B kicks high, R kicks low, L blocks and Start pauses. Tap forward,
release, then hold forward to run. Press Down + A together for an uppercut
or Back + R for a sweep. Holding Down keeps you crouched after low attacks.
You can queue a jump near recovery, attack as you jump and add a direction
just after takeoff. Attack startup, hit windows, landing and knockout poses
differ from the cartridge. Release all buttons briefly to clear a partial
finisher command.

Damaging specials now take 8 to 18 HP based on reach, speed and risk.
On the cartridge all took 18. Blocking an Aggressor-enhanced attack costs
at most 2 HP for a normal hit or 3 for a special. Motaro's missing highlights
are restored and DANGER clears before the winner appears.

Three unused cartridge voices are active. An unblocked uppercut can trigger
Toasty. Win with full health for Flawless Victory. As Shao Kahn, press
Down, release, Down, A to laugh. These triggers were added for the port.

Sonic Jam | sonic-jam.gba
--------------------------
Play all twelve acts. Use the D-pad to move or choose a game and character.
A or B confirms and jumps. As Tails, release and tap jump again in midair
to fly, then keep tapping to climb. Start pauses or confirms. For original
pause codes, A, B, L and R stand for game.com A, B, C and D.

The GBA draws intermediate positions between game updates for smoother
movement and scrolling. Clouds move independently of the terrain.
The music keeps the game.com arrangements at tempos based on the Mega Drive
themes. This changes music speed independently of gameplay. Small differences
in act times can change the time bonus even on similar runs.

For detailed comparisons, move lists, test results and known differences,
see the game guides linked from the project page above.
Olive colors come from Cub Spiele.Com by ONLYUSEmeFEET.
Game and BIOS contents belong to their respective owners.
