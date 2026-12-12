# Batman & Robin (USA)

The development build of gamecom2gba accepts the original 2 MiB cartridge as a raw file or ZIP. It writes batman-robin.gba next to the converter. No BIOS is required for conversion. The preview ends at main menu navigation. Start, Options and Exit do not activate yet. Audio, hero selection and gameplay remain open.

Press A during the title or signal animation to skip to the menu. Left and Right move the signal between Start, Options and Exit. Selection stops at either edge. The original also accepts A to confirm. Preserve native button paths wherever available. For touch-only choices, use a visible focus indicator, D-pad movement and A to confirm. Free positioning needs a separate control decision.

## Cartridge research

The accepted SHA-256 is `30b889c30ede7f5994d96cf6a4cccbb5bc2b78864758f0a3ed5147555c768c47`. Run py analysis/batman-robin/banks.py to prepare the private inputs. Import startup.bin at 4000, intro.bin and menu.bin separately at 6000 using Ghidra BinaryLoader, SM8500:BE:16:cart, -noanalysis and the Batman.java post-script with the output directory as its argument. Use build/batman-robin/ghidra for the project and exports. Cross-bank calls and BIOS services appear unresolved in isolated bank decompilations. Follow bank writes and check assembly before using pseudo-C.

- Bank 20 dispatches requests at 402F. At 4091 it selects bank 2B and uses descriptor 9 at 9DD9. BIOS service 56 expands the license card. Bank 24 at 7E61 selects descriptor 0 at 9DBE for the title.
- Bank 24 at 7C87 dispatches through 7C97. The timer path at 7D77 advances 0210 through 40 steps. The table at ROM 057DDC selects one of eleven signal positions. Source rectangles start at 047EDA and destinations at 047F2A. The GBA uses separate 4bpp tile maps for the foreground, signal and sky. The foreground combines masked buildings with the common bezel and menu lettering. Timing follows Tigerbyte update intervals at 59.73 Hz, including the longer middle interval. The preview omits the BIOS boot and progressive card decompression.
- Bank 20 at 444C selects bank 28 and calls 71B1. The dispatch table at 71DF selects the main menu, options, hero selection or a fourth handler. At 71E7, 85/86 change 0222 through 7E7F/7E8B and 8B confirms. Touch pairs 1C/1D, 20/21 and 24/25 select or confirm the current choice. At 72CE the menu uses signal indices 1, 4 and 8.

## Content audit in progress

| Category | Evidence and open questions |
|---|---|
| Sound | 24:7CBE and 24:7DA8 request ID 12 hex via 20:4AD3. 20:4619 requests ID 11 hex on a menu code match. Sound Test is visible in Options. Unreferenced sound IDs remain unconfirmed. |
| Graphics | The opening references all 16 rectangle records at 047EDA. Use of compressed cards 1 through 8 in the table at 057DBE remains unconfirmed in this pass. |
| Levels | No unused level confirmed. The bank dispatch at 20:411B uses 4020 and 4025. Stage reachability still needs tracing. |
| Menus and secrets | The input history at 02CD is checked at 20:45C4 against tables at 040671–040682. The handlers at 4629, 4637 and 464F grant 30 lives, initialize ammunition state and branch to the ending. See [original codes](../gamecom-unlock-codes.md). No hidden menu confirmed. |

## Validation

The original-palette candidate is 120548 bytes, SHA-256 `6af9564bfa7a604bbf83cc87a80fe56dd433097bf6641aaa548112b257ab7fd8`. It remains under build/batman-robin/candidate. No physical GBA test or release build has been made.

Tigerbyte cold boot used the US BIOS, 1200 idle frames and 8 frames touching cell (2,2). With no further input, compare frames 1550 and 1740, then six frames after each signal update and menu entry. The 43 phase samples use a 1521-frame offset from mGBA. For navigation on the original, wait 670 frames after the launch touch, hold A for 5 and release for 85. Press Right, Right, Right and Left for 5 frames each with 20 released after each. The same navigation after 1460 idle frames in silent mGBA matched all five LCD images, including the right edge. The original also reached hero selection with A, and Options with Right then A. Down and Right changed BGM 1 to BGM 2.

Run scripts/batman-robin/check_opening.py with the candidate EXE and original-palette GBA image. It checks all 48 samples against the combined Tigerbyte hash. The shared test_palettes.py and check_palette_frames.py accept --game batman-robin. Twelve converter cases and both emulator routes passed with original, grayscale and FF0000,00FF00,0000FF,FFFF00.

The next playable check starts from a cold boot, skips the title, enters Options, changes BGM, returns to Start, selects each hero on separate runs and compares the first stage through movement, a near miss and contact. Check input, HUD, animation cadence and sound against the cartridge.
