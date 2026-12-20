# Batman & Robin (USA)

gamecom2gba accepts the original 2 MiB cartridge as a raw file or ZIP. It writes `batman-robin.gba` next to the converter. Supply the US external BIOS as the second argument for the original 16x16 system font on the stage card and GAME OVER, plus the 8x16 pause and Continue messages. With only the cartridge the converter substitutes 8x16 letters from the cartridge at the original spacing and uses uppercase lettering on pause. The cartridge menu alphabet leaves the question mark blank and does not include a period. The converter draws these two punctuation marks in the outlined style of the uppercase letters when running without the BIOS. Options and HUD graphics come directly from the cartridge in both cases.

Run `py scripts/batman-robin/check_fonts.py build/batman-robin/candidate --matrix build/batman-robin/run-pose-matrix` to compare both font paths on all three acceptance palettes. The script builds temporary cartridge-only images and plays the pause and Nightmare loss tapes. It checks each non-space cell for ink, compares repeated letters, checks the two text rows on the level card and verifies that the areas outside text cells match the BIOS build. The same check covers GAME OVER, the Continue prompt and its YES and NO choices.

## Audio variants

The second row in **Options** selects **Music**. Press **Left/Right** to switch mixes and restart the current track. The choice is saved immediately in SRAM. Hold **R** at boot to invert the saved choice for this session only, starting with the opening music. **BGM Type** selects a track and **Sound Test** plays it with **A**. The four rows are 25 pixels apart. Exit remains in its original position.
Both versions share the same 20 effects, system sounds and music ducking.
Only music playback differs. Original (default) uses the calibrated tuning
and signed four-bit waveform for all six scores. Arranged keeps the earlier
port waveform, pitch and gain. The notes and arrangements are unchanged. Both versions use the cartridge and
optional BIOS. The recording is a measurement reference.

The reference is the 720p Yahweasel Longplays recording of Batman & Robin
on Tiger game.com, including the opening text. The following peaks are in Hz.
The mGBA columns use 16-refresh windows from controller replays.

| Recording time | Sound | Recording | Arranged | Main (calibrated) |
| --- | --- | --- | --- | --- |
| 00:41.90, 00:42.20, 00:42.50 | Menu melody | 620, 781, 737 | 614, 776, 731 | 620, 781, 737 |
| 00:47.90 | Options | 696 | 695 | 695 |
| 00:55.95 | Start | 670 | 669 | 669 |
| 01:50.42, 01:52.52, 01:55.91, 02:11.08, 02:15.78 | Equipment | 572 to 578 | 575 | 575 |

For a score period P, the calibrated oscillator uses 5000000 / (32 * (P + 1)).
This is an empirical fit to the menu notes. It does not establish a hardware
clock frequency. The same note table serves all six scores. The low nibble plays first. Values 8 through 15
represent -8 through -1. Subtracting 8 from every nibble introduced a sharp
jump at the zero crossing. In mGBA the ratio of the third harmonic to the
fundamental at 781, 737 and 620 Hz fell from about 1 to 0.047, 0.040 and
0.038. The recording gave 0.016, 0.022 and 0.046. The mixer lowers the
music by half during selected effects while the score continues. Cue 14 uses 7975 samples/s for Options, 7680 for
Start and 6600 for the first normal hero selection and equipment screen.
The recording mixes music with effects, so these are approximate pitch targets.

For effect 8 (throw), fitting the decoded waveform at 02:47.89 and 02:55.07
gave 7441.8 and 7442.1 samples/s. Effect 19 (damage) at 02:28.55 and 03:15.85
gave 7441.7 and 7443.1. These rates refer to the original 32-step model.
The shared mixer plays 34 samples in that interval at 7442 * 34 / 32
samples per second. A separate playback cursor preserves the earlier timing
of the cartridge counter and game events.

The cartridge sets levels 31 and 2 at 20:5DA2 and 20:5DA5. The handler at
20:5E33 writes the previous DAC byte, loads two sets of 32 four-bit values,
and writes the next DAC level before restoring 88h. The reconstruction places
byte 32 before the wave and byte 33 after it, with both bytes centered at 128.
It reads the low nibble first and sign-extends each nibble independently.
Each wave sample is (31 * A + 2 * B) / 2. Gains are 0.58 for the first-person
impact (2), 0.56 for the throw (8) and 0.73 for damage (19). This model fits
the recording. Exact DAC timing and speaker response remain unverified.
Four first-person impacts at 48:23.76, 48:35.92, 50:28.05 and 50:42.95
match effect 2. Correlation with the isolated decoded sample rose from
0.184-0.196 to 0.948-0.964. Four complete FIFO streams matched the new
decoder on a shortened vault replay.

The cartridge sets the ADPCM starting index to 55h at 20:58B5. All 17
streams now follow that rule, including 14 and 18. The final six samples
are silent to avoid decoding the following record. Gains apply only to the
output, leaving the predictor intact. Effects 1, 14 and 18 use gains of
0.48, 0.50 and 0.60. Rates for 1 and 18 are 7100 and 7958 samples/s.
Use in play remains unconfirmed for decimal IDs 3, 4, 5, 6, 10, 12, 13,
15 and 16. Their decoded data was checked independently.

The US external BIOS supplies 638 key samples at offset 0x3FDC6, decoded
with index 7Fh and the table at 0x56D4. Without the BIOS the converter
synthesizes a rising chirp. The opening ends with one beep when allowed to
finish and two when skipped. Continue responds to individual key presses.

Absolute normalized cross-correlation with the full mGBA mix after onset
alignment, at fixed playback speed

| Sound | Recording time | Correlation |
| --- | --- | --- |
| Opening | 00:26.30, 00:33.64 | 0.945, 0.974 |
| System key with BIOS | 00:40.76 | 0.983 |
| Melee | 03:11.85, 03:30.94, 03:36.41 | 0.647, 0.684, 0.694 |
| Throw | 02:47.89, 02:55.07 | 0.854, 0.834 |
| Damage | 02:28.55, 03:15.85 | 0.792, 0.802 |
| First-person impact | Four excerpts above | 0.726-0.889 |

Relative to menu RMS, the first key, throw and damage windows measured
1.66, 1.45 and 1.47 in mGBA versus 1.59, 1.22 and 0.98 in the recording.
Damage remains louder. Music overlap, the speaker and camera gain limit
how precisely the levels can be matched.

Run `py scripts/batman-robin/measure_recording.py "<path to MP4>" --image dist/batman-robin.gba`
with NumPy and imageio-ffmpeg for the opening, menus and street measurements.
Run `py scripts/batman-robin/check_calibration.py dist --full` for the
cartridge and mGBA checks. Use `--fallback` with a cartridge-only directory.
Both modes matched frame images outside the mix label and every FIFO A effects block over
8695 frames with and without the BIOS, including 1252 frames of gas
grenades and equipment switching. Two loops of each score passed voice and FIFO checks
against the port timeline. Cartridge timing still differs, particularly
in the ending where the fourth restart falls on frame 2157 versus 2208
in Tigerbyte. See the [other ports audit](../audio-audit.md).

The combined ROM with the US external BIOS and original palette is 3,352,424 bytes (SHA-256 `7798f086edebb933adcb956cd901e67c3b722c6d7b228c11743f437b190dbda7`). The previous separate images were 3,344,640 and 3,344,636 bytes. The two mixes share effects and the BIOS chirp. Only the alternate music data is added.

Silent mGBA checks cover the saved choice, temporary R override, both mixes on FIFO B across six tracks and the original Options input timing. The opening test compares the new Options layout against GBA snapshots. The Music row and its navigation are additions to the cartridge menu. Compared with the preceding palette-enabled ROM (`dd255068`), 23 routes per hero matched frame images, poses, state and both FIFO buffers. The street-prop replay had 1,575 visible updates in 2,332 gameplay refreshes for Batman and 1,529 for Robin in both builds. The earlier unsmoothed lift build uses a different soundtrack and fails the old byte-for-byte audio comparison. Physical GBA verification is pending.

### Balcony camera on the first street

After the first two Down+A drops at world X 214 the original driver
reaches camera Y 81 and 155. Releasing Down and crouching again for the
third drop reaches 239 in Tigerbyte. Holding Down across the second
landing could strand the port at 149, then 229 on the street. Only
some idle and damage poses applied the remaining one-pixel corrections.
The release timing matters for starting another crouch on the cartridge.

The port now sets the camera to floor Y minus 150 on a Down+A landing
and scrolls the display into position within two more refreshes. This
keeps the feet on the platform while crouching or taking a hit. It does
not change jump or collision timing. Run
`py scripts/batman-robin/check_balcony_camera.py dist` for both audio
versions, three palettes and held or released Down. Starting with the
`balcony-drop` route, the landings are on refreshes 1971, 2061 and
2197 or 2212. Both versions agree on all frames of the held route.
The legacy guard test counts each distinct image on the original LCD.
It fails on the previous smoothed ROM as well (153 vs 76 on platform-drop
and 814 vs 368 on balcony-drop). Compared with that ROM the new camera
changes only four refreshes on each of the two single-drop tapes, starting
at 992 and 1971 respectively. The final images match.

## Verified build

See [Audio variants](#audio-variants) for current hashes. The following measurements cover earlier builds.

The street 1-1 pose fix (`dist/batman-robin.gba`, US external BIOS) is 3340564 bytes. Its SHA-256 is `047540ae161f4e15949e95271d67b390f20b19e121d968a6645f96ba42d972c9`. Jump kicks and recovery poses now start at the cartridge sprite anchor. When a running step changes the horizontal anchor, the new pose goes directly to its target. The last buffered stride before a kick uses the same camera as the hero.

On the first street, the two background planes, projectiles and walking actors can move between game ticks. The display can take two more refreshes to reach a confirmed position. A hit immediately shows the tested positions. The poses, input polls and game clock keep their previous timing.

Run `py scripts/batman-robin/check_motion.py build/batman-robin/smooth11/e219efe1.gba dist` with the unsmoothed lift build as the first argument. The test compares game state, audio, completed images and two cartridge encounters. Add `--poses` for the two-hero check of intermediate sprite coordinates. Intermediate images intentionally differ from the original full-frame sequence used by older visual tests. See [measurements](performance-2026-12-17.md) for the routes and remaining pauses. Physical GBA verification is pending.

### Previous lift build

The lift scroll build was 3337872 bytes. Its SHA-256 is `e219efe1a7dce715f07df09192f482601390d1153393d7dfbb4fa94d475e5ac2`. The US external BIOS was supplied for the original system fonts. The cartridge hash and the Ghidra import procedure are under [Cartridge research](#cartridge-research).

Both Level 2 streets now load their two background layers over four refreshes behind the closed wipe. This keeps the audio buffers running. After the first guards drop into the elevator, the shaft scrolls one pixel at a time on a separate display clock. The cartridge moves it five pixels every five actor ticks. The port retains that schedule for the doors, stops and guard arrivals. The museum still requires a fresh direction press when the same direction was held at the previous exit.

On the Easy Batman route, visible updates during the three moving fights rose from 14.4–15.9 to 23.8–24.3 per second. Fighter animation speed is unchanged. The repeated-punch timing still differs from the cartridge. See [measurements and remaining differences](performance-2026-12-17.md). Batman completed Easy and Normal in silent mGBA on original, grayscale and diagnostic palettes. Physical GBA verification is pending.

### Previous Level 3 build

The title and searchlight now take separate A presses. Holding A
through the first 80 refreshes of the searchlight produces the same
images as automatic playback. A second press skips the searchlight.
The port waits two refreshes before starting effect 18 on a manual
transition so a fast double tap does not start a clipped sample.
With no input, all 1457 opening frames matched the US cartridge.
See [Controls](#controls) for code entry in all four menus and
[the upper museum route](#hockey-stick-reach-and-the-upper-museum-route)
for the invisible guard fix.

The previous 3337220-byte image and this build (+1300 bytes) matched
on all 2332 street-prop frames from mGBA refresh 687, with 703 visible
updates and 731 counter advances. The old tape pressed A at 221.
The new tape presses A at 219, releases at 220 and presses again at 221.
Both reach the menu with the same timer phase. The code, opening,
ending, gallery and palette checks use silent mGBA and Tigerbyte.
Batman finished Normal on original, grayscale and diagnostic palettes.
Each run matched 1987 frames of the ending, title reveal and searchlight.
The earlier 24-campaign result below belongs to a previous build.
This build has not been tested on physical hardware.

### Earlier build results

The [Options screen](#screen-timing-after-the-options-fix) now opens and accepts input 13 refreshes later, matching both cartridge visits. The first step of a running kick to the left now lands both heroes at the correct distance. Three [sound effects](#paired-wave-effects-on-wave-dac) use revised DAC timing. See [Controls](#controls) for the full button mapping.

A [running kick](#running-input-and-kick-distance) now inherits the unspent horizontal distance, including zero. Pressing Down and jump together during a run starts a crouch. Both heroes can [walk crouched](#walking-while-crouching), turn and strike low. They can [throw or use the hook while crouching](#items-while-crouching-and-controls-after-a-hit) and act as soon as they stand after a hit. The [HUD](#equipment-and-ice) shows the intermediate hook icon during Batman's double press. Rapid presses of L select each item in order, even during jumps and punches. Simultaneous L and R select without activating the item. Choosing one item grants the [automatic second item](#equipment-and-ice). The [opening equipment flash and first card](#start-flash-and-first-level-card) match the reference on four standard routes. The second yard accepts the last throw toward the truck before turning left. The reticle stays on the rear truck after the [return sweep from the tractor](#destroying-both-vehicles-in-one-visit). Switching tracks in Sound Test preserves the phase of both voices. The [first Level 4 card and selector](#first-level-4-card-and-selector) match the cartridge frame by frame from the closing wipe through the fifth pose on all three acceptance palettes. The [Level 3 scenery tests](#level-3-destructible-scenery-audit) cover all three rooms. All 79 checks passed in one run, including 24 controller campaigns and the 1987-frame ending comparison for each campaign. Testing used silent mGBA and diagnostic Tigerbyte runs with the US BIOS. No physical handheld was tested.

The local ROM grew by 1076 bytes from kick-stride. The new build, kick-floor and wave-dac produced identical 240 by 160 images on all 2332 street-prop refreshes starting at 687, with 703 visible updates and 731 counter advances. The yard measurements below include the truck and both projectile slots.

Every refresh of all 24 campaigns passed the [bezel check](#bezel-regression), including the interior scroll and the final transition. The [replacement guard tests](#guard-replacement-after-repeated-throws) cover simultaneous hits, recoil outside the camera and the arrival of the next enemy. Both life digits now update together. The [standing kick comparison](#standing-kick-input-between-movement-ticks) matched all 44 LCD sequences and four additional takeoff times on each of three palettes. The [opening throw tests](#first-street-throws-with-both-heroes) cover both slots and both heroes on all three palettes. In the previous build the [30 lives code](#cartridge-codes) added 260 bytes to the 3319260-byte build. On the street-prop tape all 2332 consecutive 240 by 160 images starting at mGBA refresh 687 matched that build, with 703 visible updates and 731 counter changes on both runs.

Earlier builds introduced the following changes. The music preserves the position of both oscillators on repeat. The first street uses a revised estimate of the equipment menu timer. The ROM shrank by 520 bytes from the 3254456-byte build. On the street-prop tape in silent mGBA, all 2332 consecutive frames from refresh 687 matched the previous build. Both runs showed 703 visible updates and 731 changes of the gameplay counter.

The previous changes restored both column transfers on startup, the two passes of EXIT, the timing of the cold signal sweep, screen-relative shading on the gallery stairs and the guard's decision during a throw from the initial stance. The ROM grew by 2620 bytes from the 3251836-byte build. Both produced identical game-area images for all 2332 refreshes of the street-prop comparison starting at mGBA refresh 687, with 703 visible updates and 731 counter changes.

Both heroes finished the four difficulty settings in silent mGBA on `original`, `grayscale` and `FF0000,00FF00,0000FF,FFFF00`. These 24 runs used only controller input from cold boot. Each run checked the counters, transition sounds, music changes, life and health checkpoints, and all four targets in the final room. The table gives the mGBA refresh when the game schedules sound 14 with a nine-block delay for the final transition from the ice wall. Continue locations describe the test route.

| Difficulty | Batman | Robin | Continue location |
| --- | ---: | ---: | --- |
| Easy | 75503 | 77342 | Neither hero used Continue |
| Normal | 79503 | 87643 | Robin used Continue at the first elevator stop |
| Hard | 100238 | 101210 | Vault for both |
| Nightmare | 125808 | 125750 | Vault for both |

The entire 200 by 160 game area matched all 1987 consecutive Tigerbyte frames from 13113 through 15099 after each victory. This comparison covers the ending, return to the title and signal animation. The cartridge reference uses a shortened route. Earlier scenes have separate comparisons, including captures before and after combat contacts. In the Nightmare runs both heroes reach the upper street with one life, clear both groups of 40, refill behind the railing and collect the extra life after the plants. Both enter the boss room with ten throws of each kind.

Run `py scripts/batman-robin/check_all.py dist` for the palette matrix and 79 emulator checks. Add `--list` to print the routes. The runner creates a private matrix in `build/batman-robin` and removes it on exit. The checks include cold boots and isolated tests with relocated entrances or objects. Those isolated tests are identified in the research notes.

The first-street kick and return hit tests cover 2574 input timings. The gallery regression checks a separate [running jump onto the stairs](#running-jump-onto-the-gallery-stairs). The music tests compare both voices through two loops of every track and verify uninterrupted playback during menu input, throws and melee contacts.

### Street guards falling on either side

The cartridge adds 20, 21 or 26 pixels to the final fall anchor for guard
types 1, 2 and 3 respectively (26:694A/6963, 6B38/6B4C and 6C23/6C3B).
Both edge slots now restore that offset when drawing from the floor height.
Fixed patrols already store the change in their Y coordinate.

`check_guards.py` replays the first 45 lines of `rear-twice.txt` from cold
boot, turns left for 45 refreshes, then repeats six refreshes of punch and
33 of rest seven times. The heavy guard on the right matches the entire
cartridge screen at GBA refresh 2975. The left guard falls later in Tigerbyte
and four pixels farther right. Comparing pose 18 at 3358 in the reference
and 3278 in mGBA gives rows 128 through 148 on both. The old port drew
rows 108 through 128. Only refreshes 3267 through 3287 changed in the
recorded fight. A separate diagnostic at the end of the route forces both
final poses of each type in the left slot and checks their visible bounds.

### Robin's opening fight on Normal

The first guard can be one of three types. The earlier kick sweep counted
kick poses and return hits. It could pass even when Robin stopped outside
punch range and never defeated the first opponent. The new
`check_guards.py --robin-contact` route boots both systems without memory
edits, selects Robin, keeps the default difficulty and tests all three
types. The regular guard suite runs it automatically.

At 26:67CA the cartridge loads FE from byte 6 of the current guard pose.
At 7417 and 74AF the upper edge is F4 minus FE. The 31 at 741C extends
only the lower edge. The earlier GBA melee check extended both edges
by 31. In the failing tape Robin's kick ends at world Y 331. The sprinting
type 2 guard in pose 6 starts at 358 Р Р†РІвЂљВ¬РІР‚в„ў 19 = 339. The old check used 327,
registered a hit above his head and left him 30 pixels away. A standing
punch reaches 20 pixels plus the guard's 7-pixel half width. Repeated
attacks from this position missed while the guard kept hitting Robin.
Each loss of health started effect 19 again.

For Level 1 Stage 1 the port now reads the pose anchor when a jumping
kick crosses a sprinting type 2 guard (poses 5Р Р†Р вЂљРІР‚Сљ10). Other melee windows
remain unchanged. The projectile path already used the pose anchor.
On the type 2 tape Robin takes one hit and lands two punches for 750
points. The type 1 and 3 tapes require a kick followed by a punch for
500 points. The checks compare both health changes, the bar, defeat
quota, score and sound starts. Differences of up to seven refreshes in
contact timing remain across the three tapes.

An independent case remains open. With 29 refreshes of running before
the jump, a type 3 guard can take both hits from one kick on GBA.
The cartridge arms the kick at 21:727A and consumes D2.0 at 26:68E0.
Use `check_guards.py <exe> <rom> --repeat-kick` to reproduce the
discrepancy against the cartridge expectation of a kick and a punch.

### Known differences

- A short tap during recovery can queue the next action. This intentionally improves responsiveness. The GBA does not use Select for sound or Start + Select for the system menu.
- Some attack, throw and animation changes differ by several refreshes. The timer that selects guard actions is estimated. A different input history can change an encounter.
- The [equipment flash](#start-flash-and-first-level-card) can shift with additional waits. Single taps near a transition can register on different refreshes, especially when pausing. The Hard approach with Robin still differs at 76Р Р†Р вЂљРІР‚Сљ80 and 166Р Р†Р вЂљРІР‚Сљ170. The cartridge redraws only part of the screen at 4983. Protection blinks follow the local timer in each version.
- The ending score repeats faster than in Tigerbyte. The GBA retains the 200 Hz music clock. Changing interrupt handling in a diagnostic Tigerbyte build reduced the drift over four repeats from 51 to 8 refreshes. Timing on a physical game.com remains unknown.
- The six tracks follow the original note sequences. The synthesized waveforms still differ from the cartridge.
- Physical GBA performance, input feel and sound have not been verified.

## Controls

- Press A on the title to start the moving searchlight. Release A and press it again to open the menu. Holding A lets the animation play. The cartridge skips both screens with one press. Left and Right move the cursor and A confirms. Exit stays on screen and does not quit the game.
- Enter codes in the main menu, Options, hero selection or equipment selection. Directions also move the cursor or change the highlighted setting. Wait for the confirmation sound before continuing.
- **30 lives** ? L, Left, Down, R, Right. From Start, press Left once afterwards to return to Start. At Exit you can still use A instead of L. Continue restores the normal lives for the difficulty.
- **All five items and unlimited throws** ? B, Up, Left, Left. Enter this before equipment selection to skip that screen. If you enter it on the equipment screen, confirming Start replaces the items with your selected pair, as on the cartridge. Both bonus codes work together.
- **Ending animation** ? R, B, R, B, R, B. Press A during playback to return to the menu where you entered the code.
- In Options, use Up and Down to move and Left and Right to change difficulty or BGM number. Press A on difficulty or Exit to return. Press A on Sound Test to play the selected BGM.
- Select Batman or Robin with Left and Right. Wait for the light to settle and press A. Move through equipment with Up and Down, toggle up to two items with A and confirm Start with A. With no selection you get the standard throwing item and grappling hook. Select just one item to keep it and fill the other slot automatically. Press L to switch between them.
- In gameplay use Left and Right to move and Down to crouch. To [walk crouched](#walking-while-crouching), hold Down and then press forward, or add Down while running. Tap the opposite direction to turn, then press it again to walk. Press B for a low strike. The mapping below applies after the menus. Select has no function. Start with Select held behaves like Start alone. The handheld system menu and sound toggle are omitted.

| GBA | game.com | Action |
|---|---|---|
| A | C | Jump |
| B | D | Strike |
| L | A | Cycle equipment |
| R | B | Use equipment |
| Start | Pause | Pause or resume |

You can tap A just before landing to jump again. Tap B near the end of a descending kick to start a punch on landing. A short tap during the last two ticks of hit recovery queues a jump. For a running jump, take a stride before pressing A.

Menu confirmations and combat effects play over the background music. Opening Options keeps the title track playing. Pause silences both channels until you resume.

Select Ice Blast Cape or Ice Blades on the equipment screen. Use L to cycle and R to activate. The cape protects you for 40 actor ticks. You can switch items during protection. Pressing R on the cape again does not extend it. Activating the blades ends the cape and prevents the slide after running on ice. Selecting the blades alone leaves the slide active. Activate them again after changing rooms.

### Equipment and ice

When you choose one item, the game adds Batarangs for Batman or Throwing Birds for Robin. Choosing only the throwing item adds the Grappling Hook. The throwing item is active when the street opens.

| Single selection | First L press | R after switching |
| --- | --- | --- |
| Batarangs / Throwing Birds | Grappling Hook | Grappling pose 28 |
| Grappling Hook | Grappling Hook | Grappling pose 28 |
| Ice Blast Cape | Ice Blast Cape | Protection pose 99 |
| Gas Grenades | Gas Grenades | Throw pose 59, ammunition drops from 10 to 9 |
| Ice Blades | Ice Blades | Standing pose 1 with CF bit 0 set |

At 28:7C92 a single selection occupies the low nibble of 0220. Removing one of two items at 7CC1 leaves the other in the high nibble. At 7C3B either case gets a partner. The first menu row gets row 2 and all others get row 1. The previous port filled only a vacant low nibble. With a single fresh selection the extra bit in the inventory was bit 0, which the cycle routine never visits. At 28:7C4F the cartridge sets the ammunition bytes 0208 and 020A and the equipment flags in 0209. The initial selection at 20:4A00 and the cycle at 21:6D86 visit the two ammunition slots before the three flags.

Run `py scripts/batman-robin/check_equipment.py <candidate> --matrix <matrix> --single` to check all five rows with each hero both directly and after removing a neighbouring item. Each of the 20 controller routes starts cold and confirms Start, waits 295 refreshes after releasing A, switches three times with five refreshes held and 22 released, then uses the active item for five refreshes. The test compares four HUD icon and ammunition samples per route on each palette, checks the active item before and after each switch and verifies the activation pose and relevant flags or ammunition. The previous ROM failed on row 1 with inventory mask 03 instead of 06.

At 21:6057 the cartridge checks selection before use, jump and strike. The jump and attack handlers also reach 6116 through 6E76 and 719C. A new L press can therefore change the item during a punch, jump or cape effect without cancelling that action. The hook sets CF bit 3 until 756B. The port blocks selection during the hook and throw poses. Simultaneous L and R select only. Pressing L first then adding R on the next refresh uses the new item. Reversing the order starts the original throw.

Run `py scripts/batman-robin/check_equipment.py <candidate> --matrix <matrix> --combat` for twelve cold starts per hero on each palette. On the first street with row 1 selected, simultaneous L and R leave the hero in pose 53 with slot 2 selected. The test compares the selected slot on every refresh, ammunition transitions within four refreshes, the initial pose sequence and the final icon. It checks row 3 separately for the cape. Batman selects on refresh 17 of the jump and refresh 11 of the punch on both machines. The previous build took two additional refreshes in both cases.

At 21:6D86 the cartridge changes 0216 before the next LCD update. Waiting for the movement tick to process L merged two distinct presses. After the 295-refresh wait, leave one refresh idle, then alternate L, release, L, release for one refresh each. Hold R for six refreshes. Slot 2 appears in RAM on refresh 2 and slot 0 returns on refresh 4. Both heroes use one charge of their first throwing item. An additional route delays the first press by one refresh. Both routes require the exact selection sequence.

For the double press followed by R the test also compares the four distinct images in the player area X 43 through 109 and Y 64 through 155. Batman's three visible throw changes occur at 9, 18 and 31 on the cartridge and 7, 16 and 28 on GBA. Robin's occur at 8, 17 and 29 versus 9, 18 and 30. The final HUD matches. Batman's intermediate hook icon is visible on both machines at refreshes 3 through 5. Robin skips it on both systems. The combat check compares each icon pixel through refresh 6 on this route and throughout the second double press without R. It also checks the first six refreshes of simultaneous selection and use, jump or punch.

At 28:6E44 the HUD reads 0216 and uses the five-byte entry at 29:87A6 indexed by the slot plus 13. At 28:6E6E the inventory code skips the ammunition digits. Normal play reads the slot again at 28:6E77. Selection and drawing therefore have separate timing. In the initial stance the GBA estimates the drawing time relative to the actor tick. The estimate uses the same patrol split as the first street reveal. An early trial moved the default Batman hook icon to frame 777. The cartridge and current build show it at 778 on street-prop.

Run `py scripts/batman-robin/check_equipment.py <candidate> --icon-sweep` to measure the HUD on the original palette. Select row 1 or confirm Start without changing the inventory. After the 295-refresh wait, add zero through ten idle refreshes and hold L for five refreshes followed by six released, seven times. Each of the 44 cold starts checks the initial icon and seven new ones. The comparison below counts exact refresh matches and sums absolute offsets in refreshes. The previous ROM was `2c4612806142d50738b19e2c36cfadd3cb5dfe98dc2e5f10ef339c26d371dcfd`.

| Hero and loadout | Previous exact | Current exact | Previous total offset | Current total offset |
| --- | ---: | ---: | ---: | ---: |
| Batman row 1 | 13 | 34 | 88 | 61 |
| Batman default | 42 | 51 | 66 | 40 |
| Robin row 1 | 10 | 52 | 79 | 34 |
| Robin default | 23 | 45 | 66 | 41 |

All 308 changes match in pixel content. The largest timing error fell from four refreshes to three. Short taps can still produce different results during continuous rapid input. The port retains distinct sampled presses to keep the controls responsive.

### Running input and kick distance

The tested image in `build/batman-robin/kick-stride` is 3321784 bytes, SHA-256 `f6a8413040ee7367143660eabbdd2c2755cd473e669b6b0be8483ab1c8f9e8df`. It adds 120 bytes to the previous build `2795ee58d8cd56d07ad38d1196e4e846e05e5b046fe3bef31409fed7416ee889`. Silent mGBA produced identical 240 by 160 images on all 2332 street-prop refreshes, with 703 visible updates and 731 counter advances in both builds.

The running handler dispatches a fresh Down at 21:7088 before testing jump at 70A6. The GBA input loop now resolves simultaneous edges before its movement and jump latches can split them. In the running entry below, add C on game.com or A on GBA on the same refresh as Down and hold all three for 30 refreshes. The old port jumped. Tigerbyte and the new build both enter a low walk. The 15 Batman and 16 Robin images and final positions match on all three acceptance palettes.

For the running kick, 21:70AC enters 7264 before the horizontal continuation at 72E7. Pose 52 renews its 20-pixel stride through 22:8EAF only if the running jump continues. The kick row at 22:8CFC uses 80h for each axis. At 21:6D42 it copies the remaining horizontal distance from 021B, including zero. The earlier GBA code had already reloaded it.

The first step of a running jump has a different sign rule. For poses 15Р Р†Р вЂљРІР‚Сљ22, 21:7295 selects ROM 044EA5, which supplies a positive distance of 20. The call at 72B9 reads that literal at 6D31. Pose 52 moves four pixels right even when facing left. The following steps use CF.2 at 72DF to move left. Applying the facing direction immediately put the GBA hero eight pixels too far left.

On the first street, choose row 1 and hold Left for 12 refreshes. Keep holding Left with jump for 12 or 15, release both and strike for six. With the shorter jump the attack ends at X 50 and both heroes land there. With the longer jump the attack ends at X 46 and the heroes continue to X 34. Batman's rectangles are (20Р Р†Р вЂљРІР‚Сљ50, 323Р Р†Р вЂљРІР‚Сљ343) and (16Р Р†Р вЂљРІР‚Сљ46, 319Р Р†Р вЂљРІР‚Сљ339). Robin's are (18Р Р†Р вЂљРІР‚Сљ50, 313Р Р†Р вЂљРІР‚Сљ343) and (14Р Р†Р вЂљРІР‚Сљ46, 309Р Р†Р вЂљРІР‚Сљ339). The kick-left build matches these cartridge coordinates. The left-facing LCD sequences match within one refresh, while the landing state in RAM trails by one refresh for Batman and two for Robin.

Run `py scripts/batman-robin/check_equipment.py <candidate> --matrix <matrix> --stride`. Use the same row 1 start as the walk test. Hold Right for ten refreshes with Batman or twelve with Robin. Add jump for twelve, release both, strike for six and release for 49. In both emulators pose 52 reaches X 86, 90, 94, 98 for Batman and 88, 92, 96, 100 for Robin. The kick, recovery and landing (10, 55, 54, 1) stay at the last X on all three palettes. The comparison checks the horizontal path. Batman enters pose 1 after 57 refreshes on the cartridge and 61 on GBA. Robin enters it after 61 and 66. With ten refreshes of running and eleven of jumping Robin lands at X 100 in Tigerbyte, 118 in the previous port and 98 in the new build. Timing differences around the stride boundary remain open.

The controller routes now use different timing for the return to the gallery switch, patrols, elevator and plant approach. Earlier routes could use the additional 20 pixels to reach the next guard. The validation still checks health, lives and both elevator stops. The [Nightmare double hit](#nightmare-double-hit) occurs earlier and the first three scenes now have separate score checks.

#### Running kick timing candidate

The next image is in `build/batman-robin/kick-lcd`, 3321964 bytes, SHA-256 `d79c669457d8db3d57f811c43ab06108dda5c5093364edadca8c133cf714a460`. The extra 180 bytes leave all 2332 street-prop images unchanged in silent mGBA, with 703 visible updates and 731 counter advances. This image has not replaced the build in dist.

On the first street, Tigerbyte shows 0210 counting down while Y stays at 321. At 21:72E7 the handler clears C9 bit 0 one update after 021B reaches zero. The pose 10 row at 22:8EAF has no continuation. At 21:732E both deltas are cleared for this update. The two recovery rows at 21:73EE and 73F4 specify zero horizontal travel. The GBA code now handles this timer step, cancels remaining travel on recovery and keeps the last running jump image when 21:727A arms the kick after the display transfer.

The expanded `check_equipment.py --stride` varies the time holding Right and jump from 8 to 15 refreshes. It compares 399 ordered reference images per palette in X 61 to 129 and Y 32 to 139. All matched within one refresh, including recovery and landing, for original, grayscale and the four diagnostic colors. With Batman the first GBA frame precedes the comparison by one refresh. At delay 8 one more idle image arrives at the end of the GBA recording. The RAM traces match all 16 landing positions and recovery heights within two refreshes. At delay 12 the original and GBA landing times are 57 and 58 for Batman, 61 and 63 for Robin. At delays 9 and 15 Batman's first GBA logic sample already contains the second movement of the kick. The previous internal position was not visible on the cartridge LCD either.

The release checks above refer to kick-stride before the expanded timing test. The changed running kick affects the timing of guard contacts on longer routes. New controller routes still need full validation before release.

#### First patrol and the running kick

The `kick-contact` candidate is 3322408 bytes, SHA-256 `a1b03d1536d1aadccf019af328e12c2834dcdac63faf056d1556bf4bea54b7ee`. The increase from the verified build is 624 bytes. All 2332 street-prop images matched that build in silent mGBA, with 703 visible updates and 731 counter advances.

At 21:727A the cartridge calls 76AA once before moving the hero. The pose table starts at 23:9E03 for Batman and 23:9E3A for Robin. The flag at 0289 is written at 21:76E8, followed by the world rectangle at 028A through 0291. A capture can split those writes. The guard handler at 26:74AF and scenery handlers at 24:77E6 and 7840 read the stored coordinates. The port now stores the same origin for a kick against enemies, scenery and Freeze. At delay 15 on the short running route Batman moves from X 104 to 114 while the attack stays at X 102 through 132 and Y 319 through 339. Robin moves from X 108 to 116 while the attack stays at X 104 through 136 and Y 309 through 339.

The extended `--stride` test starts from row 1 and holds Right, adds jump for 15 refreshes, holds strike alone for six and releases for 25. Batman misses after 35, 36 and 38 refreshes of running and connects after 39 and 42. Robin misses after 41, 42 and 45, connecting after 43 and 46. At 42 and 45 Robin strikes before 21:72E7 renews the expired stride, so the hero stays at X 120 and 124 respectively. The test compares the guard reaction, strike origin and three 100 by 115 crops around each encounter. The timing windows for the last ground step and the patrol half-step are estimates from Tigerbyte. Other patrol alignments still need verification.

### Walking while crouching

From pose 23, 21:60AE and 60FD use the two halves of the direction entries at 22:80B4 and 817A. A new forward press with Down starts pose 24. A new backward press turns the hero in place. Pressing Down and a direction together from the initial stance enters a stationary crouch. On a turn that keeps pose 23, 21:748E returns before reloading the anchor. The sprite flips with the old offset until the next pose.

During a run, 21:71B7 enters the crouch through 22:895C and 21:6D42 retains the unfinished half-step. At 21:72C8 each motion update advances two pixels. The continuation at 7336 uses horizontal direction to cycle through poses 24 to 27 with four pixels per pose. Releasing Down alone keeps this motion going. Releasing the direction completes the step and goes to pose 23. The attack path at 7264 uses 22:8CFC to enter pose 48. The converter reads the entry, stride length, cycle, stop and low strike from the cartridge tables.

Run `py scripts/batman-robin/check_equipment.py <candidate> --matrix <matrix> --walk`. After selecting row 1 and confirming Start, wait 295 refreshes. The seven routes for each hero cover a running entry with and without a simultaneous jump press, a stationary entry, turning and moving left, a low strike, stopping and a simultaneous diagonal. Compare the ordered images within X 26 through 127 and Y 78 through 151, then the final world position and direction. The comparison allows three refreshes of timing difference.

For the running entry, hold Right for ten refreshes, Right with Down for 30, then release both for 25. The previous build stopped at X 78 for both heroes. Batman reaches X 98 and Robin X 102 on the cartridge. For the stationary entry, hold Down for eight refreshes, add Right for twelve and release both for 25. Both finish at X 82. The left turn route starts with Down for eight, adds Left for twelve, releases Left for five and adds it again for eighteen. Both finish at X 54.

A separate input sweep varied the initial run from six through seventeen refreshes before holding the diagonal for 30 and releasing for 25. On both heroes all twelve final X positions matched. A Down press one refresh before the movement tick can catch a running half-step already in progress. The hero completes that step while the LCD still shows the running pose. When Down and B arrive together, the current direction matters. On the Hard and Nightmare low-guard routes, release Right after 75 refreshes and hold Down with B. Keeping the old direction here moved the hero to X 126 and made the guard dodge early. The correct positions at the dodge are X 122 and X 148. Down alone still leaves the current movement tick intact on the street-prop route.

### Items while crouching and controls after a hit

At 21:6E86 the timed action handler calls 612E. The throw, hook and cape handlers call 625A. That routine reads 22:9311 with the current pose minus one as its index. The converter copies these flags from ROM 045311. They allow poses 1 through 3, 15 through 29, 53 and 56. The hook lock at CF bit 3 takes precedence. The ice blades follow 21:6209 without this pose lookup. The old port checked the crouch timer before the throw and hook handlers, discarding R in pose 23. The new port checks the cartridge flags before advancing the timer.

Use `py scripts/batman-robin/check_equipment.py <candidate> --matrix <matrix> --stance` for eleven cold starts per hero on each palette. Select the first row and confirm Start, then wait 295 refreshes. Hold Down for ten refreshes and Down with R for five. The cartridge enters 23, 50, 57 and 58 and spends one of ten charges. Both heroes start pose 50 on refresh 11. The GBA starts it at 13 for Batman and 12 for Robin. The five distinct images of each hero match in the player area. Batman's three throw images appear at 13, 22 and 34 on both systems. Robin's appear at 14, 23 and 35 on the cartridge and two refreshes earlier on GBA. After a low strike all seven distinct images match within three refreshes. The checks include releasing Down as R is pressed, throwing immediately after a low strike, using the hook from crouch and refusing throws during a jump, punch or hit reaction.

After natural contact on this route Batman enters hit pose 36 on refresh 130 and returns to pose 1 at 143. Robin enters at 164 and returns at 178. The GBA times are 132 and 145 for Batman and 167 and 181 for Robin. The four standing ticks are interruptible at 21:6E3E. A fresh L, R, A or B after 145 or 181 refreshes now selects, throws, jumps or strikes. The previous port ignored all four inputs. The test compares action order and ammunition. It allows up to three refreshes for the guard moving behind the transparent HUD after contact.

The campaign controller lets the standing continuation finish before resuming the attack pattern. It skips whole taps and retaps on the last tick for buffered jumps and delayed action edges. This keeps the original health, score and life checkpoints. The separate stance test requires actions immediately after recovery.

Bank 21:612E dispatches the selected slot through 6161. For the cape, 61EA and 625A test the pose flags at 22:9311. State 99 uses sprite 72 for the selected hero. Bank 24:766B bypasses ordinary contact damage in this pose. The 40-tick duration has its own continuation, outside the 64-entry attack tables. At 21:6209 the blades set CF bit 0. Bank 21:6DF1 starts timer 02E1 on the transition from running to standing, 20:426A counts it down and 24:75FB moves the hero two pixels per tick in the facing direction. The final room replaces its floor table at ROM 045AA1 after the boss. The upper left platform ends at X 48. A slide can carry the hero past its edge.

Run `py scripts/batman-robin/check_equipment.py build/batman-robin/candidate --matrix build/batman-robin/run-pose-matrix`. From cold boot select rows 3 and 5, then start. Wait 90 refreshes, use the cape twice 45 refreshes apart and let the first guard attack. The test checks the HUD, a sprite crop, continuous protection and the eventual loss of one health. A second run switches to the blades during protection. The last two runs relocate the airborne exit to the vault on both systems. Cycle to the blades, either activate them or leave them selected, hold Right for 15 refreshes and release. Both heroes stop at X 82 with the blades active. Without activation they slide through every even X from 84 to 122 and avoid the first hit.

The cape starts up to three refreshes later in mGBA. Batman now takes the first unprotected hit on refresh 2857 on both systems. Robin takes it on 3044 on the cartridge and 3049 on GBA. At 26:6B54 the moving guard reads 0112. A Tigerbyte CPU trace gives 55 and 225 at X 204 and 188 for the two-item route with Batman. The second sample selects pose 5. Resetting the phase on street entry produced pose 11 and delayed the hit by 27 refreshes. The GBA keeps the menu timer phase until leaving the opening stance. With default equipment the two reads give 107 and 21, or 107 and 29 with pause.txt. Both second reads select pose 11. The GBA suspends the timer during pause. The precise timing of the next enemy attack, blades used in midair, protection against grabs and the wall section still need comparison. The campaign input scripts release directions earlier at the final platforms and space the vault combos and equipment selections to keep Level 2 encounters reproducible. These waits belong to the test inputs.

On the first street, press A while running for a longer jump. Release A and press it again during the rise to jump higher. Press B in the air or while crouched for a different strike. Tap B again during a strike to queue a follow-up. Holding B does not repeat the series. With the default equipment, press L once to select the grappling hook and R to climb to the first platform. Hold Down and then press A to drop through a platform. Crouch over an item to collect it. See the Easy campaign route below for a tested path to the ending.

- In Level 3, move the reticle with the D-pad. R throws a batarang and B punches. The original controller handles all four directions.
- On Continue, choose YES with Left or NO with Right and confirm with A. Press A on the failure screen to return to the title.
- Use the D-pad to move the visible focus and A to activate a menu choice. No free-position touch controls are needed for the campaign.

## Cartridge research

The accepted SHA-256 is `30b889c30ede7f5994d96cf6a4cccbb5bc2b78864758f0a3ed5147555c768c47`. Run py analysis/batman-robin/banks.py to prepare the private inputs. Import startup.bin at 4000, play.bin, intro.bin, actors.bin, menu.bin and stage.bin separately at 6000 using Ghidra BinaryLoader, SM8500:BE:16:cart, -noanalysis and the Batman.java post-script with the output directory as its argument. Use build/batman-robin/ghidra for the project and exports. Cross-bank calls and BIOS services appear unresolved in isolated bank decompilations. Follow bank writes and check assembly before using pseudo-C.

- Bank 20 dispatches requests at 402F. At 4091 it selects bank 2B and uses descriptor 9 at 9DD9. BIOS service 56 expands the license card. Bank 24 at 7E61 selects descriptor 0 at 9DBE for the title.
- Bank 24 at 7C87 dispatches through 7C97. The timer path at 7D77 advances 0210 through 40 steps. The table at ROM 057DDC selects one of eleven signal positions. Source rectangles start at 047EDA and destinations at 047F2A. The GBA uses separate 4bpp tile maps for the foreground, signal and sky. The foreground combines masked buildings with the common bezel and menu lettering. Timing follows Tigerbyte update intervals at 59.73 Hz, including the longer middle interval. The preview omits the BIOS boot and progressive card decompression.
- Bank 20 at 444C selects bank 28 and calls 71B1. The dispatch table at 71DF selects the main menu, options, hero selection or a fourth handler. At 71E7, 85/86 change 0222 through 7E7F/7E8B and 8B confirms. Touch pairs 1C/1D, 20/21 and 24/25 select or confirm the current choice. At 72CE the menu uses signal indices 1, 4 and 8.

- Bank 28 uses lettering on pages 39 and 3A with two font rows. Options strings start at ROM 0516C9. Hero and inventory rectangles follow 28:7F09. The stage text at 2A:6332 uses pointer tables at ROM 054553 and 05456F. On the short Batman route Tigerbyte frame 2201 shows LEVEL 1 and S, 2202 completes STAGE 1, 2351 clears the card and 2355 shows the street.
- Bank 21:6D86 cycles inventory. Hero pose and anchor tables are at ROM 047D3D and 047AF5. Bank 26:6ABD, 6BDA and 71B9 control the guard and patrol. The GBA streams columns from a 2400x400 street and an 800x320 skyline into two tile caches. A separate HUD layer covers the scenery and 32x32 hardware sprites carry the actors. The logic clock uses approximate intervals measured on the first encounter.

- Bank 21 dispatches ground actions at 6027, timed poses at 6F8D and throw handlers through 6161. The converter resolves the transition tables in bank 22. Grounded pose changes preserve the bottom edge at 21:75AE. Jump speed changes at remaining distances 30 and 10 at 21:6BDF. The projectile path at 21:782A uses ROM 047EBC and 047EC8. The guard checks the swept rectangle at 26:74AF. The item appears above the guard in the hit frame, following 28:6D74. The pause service remaps the four shades with F9 and draws text from external BIOS page 6.

- Bank 21:7295 selects action 52 for a running jump. Bank 20:4A27 subtracts 20 pixels from the anchor on the transition to action 94. A Tigerbyte write trace at frame 2484 confirms the adjustment before downward motion. The queued follow-up at 21:6F55 uses the pointer table at 22:8744. Bank 21:7919 blocks forward movement within 20 pixels of a live actor.
- Bank 26:6710 activates patrols within the camera margins. The eight upper patrol records begin at ROM 04AAB2. Bank 26:71B9 reads their endpoints through 25:893E. Guard resistance comes from 25:90A4. Bank 26:68CC clears it for a projectile. For a melee strike, 26:6B8C either returns the guard to idle or starts knockback. The health gauge uses widths from 28:703B and expires after 15 updates at 26:6009.

### Code entry and touch controls

The cartridge checks three sequences at 20:45C4 before 28:7E14
returns to the current menu. The GBA shares one history across these
menus. In menus only, L represents C, R represents B, B represents D
and A confirms. A at Exit remains an alias for C. The cartridge
accepts the lives code from Start without selecting Exit.

In Tigerbyte, Options accepted the lives code (02C1 = 30), the inventory
code (0208?020A = C0 07 C0) and the ending code (track 5).
The equipment handler at 28:7BDE rewrites 0208?020A when Start is
confirmed. It leaves D0.1 set, so 28:6E6E still hides the ammo count.
The GBA tracks this flag separately from the available items.
The code tests compare combined codes on both machines and verify
the menu image before and after the ending on all three GBA palettes.

The following BIOS cell numbers are hexadecimal. In Tigerbyte the
main menu uses 1C/1D, 20/21 and 24/25 (28:722B). Options uses 22Р Р†Р вЂљРІР‚Сљ25,
3CР Р†Р вЂљРІР‚Сљ3F, 56Р Р†Р вЂљРІР‚Сљ59 and 74/81 (28:732F). Repeated taps change difficulty,
advance the track or play it. Hero selection at 28:785F maps the two
portrait regions to Left and Right. Equipment at 28:7B3F maps taps to
five rows and Start. The corresponding GBA actions use the D-pad and A.
Continue uses BIOS service 81 at 2A:6094 and offers Yes and No on GBA.

After the first 17 lines of wall.txt, touch each of the 130 cells in
row order for six refreshes and release for six. Compare with idle
input in Tigerbyte. All 260 samples kept C2/C3 clear, X at 70 and
equipment at 8A 01 00. Eleven pose samples differed in idle or hit
timing. The street reads buttons at 20:4143. Level 3 reads the button
ports at 2A:7C40 for aiming and attacks.

### Landing and damage on the first street

Batman on Normal can fall 315 pixels without losing health. After
`roof-get.txt`, wait 10 refreshes, hold Right for 133 and release for
220. At X 296 the floor changes from 74 to 389. Tigerbyte lands at
4061 and mGBA at 4060, both with 17 HP before and after the fall.
The floor test at 21:68D8 sets C9.3 via 64DE. The handler at 7649
restores the standing pose without subtracting health.

On `platform-drop.txt` at X 70, dropping from floor 300 to 389 costs
one HP at 2659 on the cartridge and 2660 on GBA. At 24:768D the hero
is already standing. The active rectangle at F94F spans X 52Р Р†Р вЂљРІР‚Сљ76 and
Y 358Р Р†Р вЂљРІР‚Сљ368. Its source is F801, the type 2 guard in pose 11 at (90,358).
Insert 36 idle refreshes before the first duck and repeat the same
drop. Both systems retain 20 HP through refresh 2733.

### Hockey stick reach and the upper museum route

On Normal as Batman, use the first 17 steps of `wall.txt`, run right
for 75 refreshes, then crouch and attack. On the cartridge the low
strike at X 122 covers 122Р Р†Р вЂљРІР‚Сљ142. The type 2 guard at X 156 starts at
149 (26:74AF). Both Tigerbyte and mGBA show a miss and a return hit
at a distance of 34 pixels. The stick reaches 38 pixels (26:7343).
Pose 11 has no special immunity at 26:7417.

At the second locked gate, step a little left, hold Down until crouched
and press A (C on game.com). The last drop zone spans X 3012Р Р†Р вЂљРІР‚Сљ3083
on floor 289. At X 3080 both systems landed on floor 389 and spawned
a guard on the left. The preceding platform also allows a drop at
X 2860Р Р†Р вЂљРІР‚Сљ3020 on floor 307. The elevated floors fail the spawn test
at 26:762F. On floor 389 the front slot stops after camera X 2880,
but the rear slot remains available here. Normal requires 25 defeats
in the second area.

The museum diagnostics position the hero directly in Stage 2.
At camera Y -5 the cartridge compares FFFB as unsigned at 26:6748.
Patrol F8F0 at (2600,79) stayed out of the active list with its timer
unchanged for 20 updates. It resumed at camera Y 0. The GBA port
deliberately stops the camera at row zero so the patrol remains visible
and active. In `check_exit.py --gallery`, Batman jumps at X 2620 on
floor 109. The guard misses him in midair at refresh 3428 and hits
him after he lands at 3520, reducing health from 20 to 19.

### Gallery object FA31

The Ghidra export now follows 24:69D9. At 24:65DD the cartridge initializes FA31 to pose 22, world X 1096, Y 140, timer 10 and difficulty-dependent resistance. The dispatch at 26:6330 calls 774E, tests both camera axes and delegates to 20:4577. On expiry the timer reloads to 15. Four eight-byte tables at ROM 04AA6E, 04AA76, 04AA7E and 04AA86 choose poses 22 through 29. Bank 24:620B uses the existing 25:806A sprite list. F965 stores a directional contact rectangle. Bank 24:6ADB starts sound 14 hex, protected by 20:4B18.

The tank gunner now uses eight cartridge sprites on GBA. Run `check_exit.py --gallery` with the candidate and matrix arguments below. The Tigerbyte route uses the left-camera correction. At refresh 67157 the hero is at (1048,223) and pose 25 sets the X 1010-1040, Y 200-269 rectangle. At 67302 the hero is at (1048,131) and pose 23 sets X 1000-1100, Y 79-179. On landing at 67310 the hit consumes the rectangle and health falls from 15 to 14. At 67445 the hero is at (1150,197) and pose 28 sets X 1150-1180, Y 200-269 with the right-facing flag. At 67465 the hero is at (1180,228) and still has 14 health. All three attacks write sound 14 hex at 6AE1.

The shortened mGBA route compares the visible gunner above the tank at refreshes 6876, 7150 and 7191 with cartridge refreshes 67163, 67472 and 67502 in world coordinates. A separate diagnostic moves the player once at 3400. At Y 228 the right attack misses X 1150 and hits X 1152. The center attack hits (1096,228) and the upper attack hits (1048,146). Each hit costs one health. From Y 146, press B twice at X 1070 or throw with R at X 1064. The first punch stuns the gunner. The second punch or a single throw removes him, scores 500 and reduces the first quota from 25 to 24. These stationary tests isolate the hit boxes. The two moving routes have different inputs and attack timing.

## Content audit in progress

| Category | Evidence and open questions |
|---|---|
| Sound | 24:7CBE and 24:7DA8 request ID 12 hex via 20:4AD3. 20:4619 requests ID 11 hex on a menu code match. Sound Test plays all six songs. The 20 three-byte entries at 047E80 point to different sample offsets. Direct nonzero writes to 02C8 in the six code banks cover IDs 01, 02, 07, 08, 09, 0B, 0E, 11, 12, 13 and 14 hex. For 03-06, 0A, 0C, 0D, 0F and 10 hex, use is unconfirmed. The special branch for 14 at 20:4B18 sets C1 bit 4 to keep other requests from interrupting it. |
| Graphics | The opening references all 16 rectangle records at 047EDA. Bank 2A:6225 references the compressed masks at 057DBE via 0544C7 and 0544DF. The [eighth mask](#eighth-transition-mask) is skipped by the transition handler. Use elsewhere is unconfirmed. |
| Levels | No unused level confirmed. The bank dispatch at 20:411B uses 4020 and 4025. The street, tunnel, interior and Level 1 Stage 2 are reachable through normal movement on the cartridge. The 14 entries at 2A:6385 and 2A:63C6 are indexed by C8 at 62D9 and 63BD. All indices 0 through 13 correspond to playable sections in the GBA campaign. Section 9 starts at 63E6, 10 and 11 at 63E2, 12 at 6465 and 13 at 64A1 in the second table. |
| Menus and secrets | The input history at 02CD is checked at 20:45C4 against tables at 040671-040682. The handlers at 4629, 4637 and 464F grant 30 lives, initialize ammunition state and branch to the ending. See [original codes](../gamecom-unlock-codes.md). No hidden menu confirmed. |

### Sound request references

The sound dispatcher at 20:4ADE reads 02C8. Scanning 040000 through 057FFF for the absolute store 39 80 02 C8 gives 25 sites. Two clear the request at 20:42AD and 20:4B05. The other 23 have an immediate ID in the preceding instruction. The apparent references at 20:487E and 4895 start a predecrement read of the score at 02C7. At 20:4EF9 the comparison against 02C8 terminates the score write after 02C7. This audit covers direct stores and leaves computed sound requests open.

The other literal 02 C8 at 053165 sits between 02 46 and 00 C0 in a repeated data record. For indirect playback, 20:4B1D subtracts one from the request, multiplies by three and adds 9E80 in bank 23. The only decoded call to 508C (service 33) is at 4B2A. The other caller of 522C at 2A:664A passes 4 without loading a sample. The apparent second 9E80 at 045E64 belongs to bank 22. At 24:651AР Р†Р вЂљРІР‚Сљ6534 the section index selects a pair of words there for E6 and E8.

Each of the nine unresolved three-byte sample pointers occurs just once in ROM 040000Р Р†Р вЂљРІР‚Сљ057FFF, at 047E86, 047E89, 047E8C, 047E8F, 047E9B, 047EA1, 047EA4, 047EAA and 047EAD in ID order. No second table or computed request was identified. Use remains unconfirmed.

### Section dispatch

At 2A:62B5 the retry flag D2.7 suppresses the increment of C8. The branch at 62C7 sends sections 9Р Р†Р вЂљРІР‚Сљ11 to 4539 before the normal dispatch. The table at 054553 also has 14 words, selected at 6338 and 6359. The flags at 0545FA select sections 0, 5, 9 and 12 at 62E7. Shared addresses in the two dispatch tables therefore do not establish that a section is skipped.

### Eighth transition mask

The only copies of the pointer 66 6B C1 in ROM 040000Р Р†Р вЂљРІР‚Сљ057FFF are at 0544DC and 057DD6. The indexed lookup at 622BР Р†Р вЂљРІР‚Сљ6232 is the only decoded reference to 64DF and 64C7 in the stage bank. No independent use of the last mask was confirmed.

The eight pointers at 0544C7 match entries 1 through 8 at 057DBE. The last points to 66:6BC1 (ROM 0CCBC1). It expands to 31978 pixels of shade 3 and 22 transparent pixels. At 2A:622B the sequence at 0544DF counts from zero to seven and back. The branch at 62A5 takes step seven directly to 62B1, bypassing the draw call at 62AB. The next step uses index six again. Both entry paths at 626C and 6276 use this same decoder.

In check_yard_clear.py the diagnostic records the bank and address at 624C and the switch at 62B1. From section 5 through section 11, all six wipes load indices 0 through 6 and 6 through 0. Both postincrement interpretations give 84 loads and six switches. The adjacent sequence at 057DDC does reach index eight. At 24:7CF7 it supplies a rectangle index for the runner animation. At 7CFB the game maps bank 23 before looking up that rectangle at 047EDA, so this is a different graphic. The direct loads at 20:4099 and 24:7E84 select cards 9 and 0 respectively.

### Cartridge codes

Run `py scripts/batman-robin/check_codes.py build/batman-robin/candidate --matrix build/batman-robin/run-pose-matrix` for cold starts in Tigerbyte and mGBA, including a no-code control. On the main menu press D, Up, Left, Left. Wait for the confirmation, then select Start and Batman. Handler 20:4637 sets D0 bit 1 and stores C0 07 C0 at 0208 through 020A. The equipment screen is skipped at 2A:630B. Bank 28:6E6E hides the ammo count. Both throw handlers at 21:6177 and 61BE test bit 6 before checking or decrementing the low five bits. Twelve presses of B give eleven launches at 21:7012 because Batman is recovering from a hit on the second press. Cycle with A and throw twelve more times. All twelve reach 21:703E. The three inventory bytes stay unchanged. Further A presses visit slots 2, 3, 4, 0 and 1.

In a separate run, C, Left, Down, B, Right invokes 20:4629. Move left to Start and select the default equipment. The first street starts with 30 lives and bytes 8A 01 00. On the final boot enter both codes in succession. The street starts with 30 lives and C0 07 C0. Bank 28:6F0C draws both life digits at X 24 and 30, Y 16. The cartridge test checks these and the ammo area against the control. With only the inventory code, frame 2329 starts the card, 2330 adds the last 387 pixels, 2492 clears the lettering and 2496 reveals the street. With both codes the complete card appears at 2644, clears at 2809 and gives way to gameplay at 2813. Those timings use C from Start on the cartridge.

The GBA maps L to C everywhere in these menus and also accepts A at Exit. Start and Options still confirm immediately with A. On both machines the final Right returns the cursor to Exit. The original handler at 20:4629 sets D0 bit 2 and writes 30 to 02C1. The checks at 24:7E10, 7E1D, 7E2B and 7E37 preserve that count on all four difficulties. The GBA consumes the bonus on the first street. Continue uses the ordinary difficulty counts at 2A:60AA. The test checks each difficulty from Options and a rejected sequence with Up substituted for Down on Nightmare.

On the Exit route, both heroes start with 30 and lose a life to the first guard through controller input alone. The tests read the initial lives, count the confirmation sounds, compare the ammo display and check all 84 pixels of both digits at 30 and 29. They run with and without the inventory code on each acceptance palette. The older RAM override is no longer used. The table gives the inclusive refresh interval for the complete first card. Partial text passes can differ.

| Hero | Equipment | Tigerbyte | mGBA aligned to cartridge |
|---|---|---|---|
| Batman | Default | 2606-2755 | 2607-2755 |
| Robin | Default | 2802-2949 | 2802-2949 |
| Batman | All | 2735-2896 | 2735-2896 |
| Robin | All | 2930-3092 | 2929-3091 |

With the inventory code, select Robin by pressing Right for five refreshes after 100 refreshes on hero selection. Wait another 190 and press A. The complete card appears at 2524, clears at 2687 and reveals the street at 2692. The heavy guard subsequently drifts on the right. All 24 throws launch. The sound commands follow the cartridge sequence. For the standard throw the maximum offsets are four refreshes for Batman and three for Robin. For the alternate throw they are three and two respectively. For Robin after the last throw the cartridge changes slot at 5396 and displays the icon at 5400. The GBA changes both at 5397 for immediate visual feedback. The cartridge comparison with the code enabled covers the opening street.

The same script also runs a controller-only GBA test on Easy for each hero. Enter the code after returning from Options. Clear both quotas of 20, the tunnel and the indoor staircase. The game skips the equipment screen and starts the gallery with slot 0, all five items and both counters at ten. The music follows 2, 3, 2, 3. In the `spawn-guard` build Batman reaches X 132 with 42000 points, three lives and 19 HP. Robin reaches X 128 with 42250 points, two lives and 17 HP. Changes to replacement guards affect the score. Batman earns 45 awards of 500 and 26 of 750. Robin earns 53 of 500 and 21 of 750. The full campaign runs use ordinary equipment.

### Guard replacement after repeated throws

The first twelve presses use six refreshes of B on game.com or R on GBA, then 65 released. Check the front slot at 2800 for all 852 refreshes per hero in `check_codes.py`. The cartridge scores a projectile defeat at the first recoil transition. It can remove the guard before the recoil animation ends. At 26:75B7 through 75F3 the camera-relative anchor must stay between -40 and 240 horizontally and -60 and 220 vertically, inclusive. On Robin's tape the second target reaches X 238 at 2958, X 243 at 2977 and disappears at 2980. The next guard enters at X 220 on 2983. In the previous build the first replacement already differed in type. Correcting just the timer left the second guard at X 243 until 2997.

The first-street entrance now uses the divider at 20:5819 for the replacement roll at 26:60F4. With the inventory code the ammunition redraw is skipped. During repeated throws the original 0112 advances about 153 counts over 41 refreshes of effect 8. The port allows 2.68 refreshes per ten counts and returns to the ordinary cadence after playback even during recoil. The ordinary equipment tapes retain their measured timing. The two diagnostic routes cover 42 and 46 recoil and entry events including ten and eleven replacements. Type, pose and side of the culling boundary must match. Allow at most four pixels of horizontal drift and five refreshes of timing difference.

#### Nightmare double hit

In the kick-stride controller run, Robin releases movement for 27 refreshes at tick 440 of the first street. At tick 735 hold Right for 78 refreshes, tap R once and release for 44 refreshes. The projectile hits the type 2 guard and a fixed patrol at mGBA refresh 1995. Robin stands at X 440, the enemies at 466 and 438. Both timers read 3, 2 and 1 for three refreshes each. At 2004 the enemies move to 486 and 458. The score rises from 2500 to 3750 and the quota drops from 31 to 29. The corresponding Tigerbyte diagnostic uses X 70, 96 and 68, preserving both relative distances. At 2874 it reports X 116 and 88, a quota of 29 and 1250 points. The earlier alignment is still checked separately.

The kick-contact candidate reaches the throw at X 428. A type 3 guard stands at X 450 and a fixed patrol at 440. On all three palettes mGBA shows poses 12 and 11 from refresh 1996 through 2004. Both timers count down from 3 to 1. At 2005 the targets move to 470 and 460 with timers of 7. The quota falls from 31 to 29 and the score rises from 2250 to 3250. Both targets award 500 points via 26:77EA. The third Tigerbyte setup places the actors at X 70, 92 and 82. The original shows the same recoil and timers from 2865 and awards 1000 at 2874. The three diagnostics position the enemies before the hit. No score, recovery or movement is forced after contact.

The shorter running kick changes which encounters occur before the gallery. The Nightmare driver records each 500, 750 and 1250 point change. In the first three scenes Batman receives (73,26,0), (11,3,0) and (13,4,0), totalling 73250. Robin receives (63,24,1), (9,5,0) and (15,2,0), totalling 68000. At 26:6C9C the second quota only decreases beyond the separator, so points can continue to accrue while both quotas remain unchanged. Both heroes still enter the gallery on their last life with 15 and 12 health respectively.

The earlier Nightmare Robin controller run had a double hit at refresh 4960. At world X 432 the same projectile catches the type 2 guard at 434 and a fixed patrol at 454. Both recoil timers start at three. They reach one at 4966. At 4969 the guards move to 454 and 474 and their two awards raise the score from 10500 to 11750. The quota moves from 16 to 14 within one refresh.

The separate Tigerbyte diagnostic in `robin_double_hit` aligns the two enemies with Robin's first inventory throw at 26:6004. The hero stands at X 70. The diagnostic sets the quota and the actors but leaves the hit, timer and score handlers intact. At 2865 and 2871 both timers read three and one respectively. At 2874 both enemies have moved 20 pixels, the counter is 14 and the packed score is 1250. At 26:68CC the projectile clears the low bits of each hit counter. Each defeat calls 26:6C85 independently. The reference isolates this interaction without replaying the entire Nightmare route.

## Validation

The original-palette candidate with the US external BIOS is 3248800 bytes, SHA-256 `5555a47dcdec7c3036b3af8c91aa6c7cc3ab58ca25d66002b81b75e67b482fc4`. Queued stride recovery adds 376 bytes. The plant return fix adds 20 bytes and the mouth bounds correction removes eight. Correcting the Level 2 guard and health bar tables adds 772 bytes. The tunnel guard clock and patrol priority changes add 88 bytes. On the street-prop tape both builds showed 680 LCD changes and 702 game ticks across 2243 refreshes. The fight showed 44 changes and 44 ticks in 146 refreshes. The relocated throw fixture showed 27 changes and 28 ticks in 81 refreshes. The frame hashes matched across builds for each of these three tests. The revised sound timing, transition cues and sprite renderer add 752 bytes. The running landing and apex timer corrections add 104 bytes. The inventory code and its card and HUD changes add 1412 bytes. The pickup timer, revised rates and opening cutoff add 48 bytes. The revised music envelope reduces the previous build by 240 bytes. The tank gunner adds 1092 bytes. The two equipment handlers, ice motion and guard timing add 1412 bytes. Dual Direct Sound output, alternate throw timing, landing and input buffering add 1096 bytes. Standing jump display timing and apex recovery add 652 bytes. The ice wall fall and respawn add 280 bytes. The standing jump adjustment adds eight bytes. The initial turn and Level 2 column changes add 612 bytes. The guard descent fix reduces the previous build by 16 bytes. The two streets' score pickups, conditional rewards and railing variants add 4084 bytes. The fixed first-person run retained all 1701 LCD hashes and 531 logic steps. The eight grilles add 2456 bytes. The preceding kick and score corrections added 92 bytes. The first-room stress run retained all 1701 LCD hashes and the same 531 steps. The ice shards, pose checks and recovery changes add 1200 bytes. The zigzag attack adds 1732 bytes. The fixed first-room stress run retained the same 1701 LCD hashes and the same 531 steps. Sparse room maps save 8364 bytes. The timer divider, flashing digits and Continue selection add 48 bytes. The persistent input counter, spawn selection and extended sprite lookups add 292 bytes. Continue routing, the alternate yard tiles and the music changes add 4008 bytes. The fourth climb still has 213 changes and 54 one-refresh offsets over 687 samples. The two ending paths and the boss-room throw bounds add 684 bytes. Both Level 2 boss handlers and wave graphics add 1900 bytes. The final fight, platform tables, countdown and objectives add 10956 bytes. Wall movement and projectile changes add 648 bytes. Cover, debris and the two pickups add 31372 bytes over the 3189232-byte build. The ending adds 61304 bytes to the 3127928-byte build. The top landing, room, actors and Stage 2 card add 164668 bytes over the 2963260-byte build. The two additional rooms and ice wall add 516832 bytes over the 2446428-byte build. The first-person room adds 166108 bytes over the 2280320-byte build. The fourth climb still shows 213 changes and 54 one-refresh offsets across 687 samples. The boss room and both actors add 175092 bytes over the 2105228-byte build. The two lift layers, 4000-pixel upper street, enemies and transitions add 351560 bytes over the 1753668-byte build. The fourth climb still produces 213 changes across 687 samples with 54 one-refresh offsets. The vault, second street and associated transitions add 129576 bytes over the 1624092-byte build. The two doorway guards add 852 bytes over the 1623240-byte build. Stage 2 patrols, objects and the revised scroll loop add 14184 bytes over the 1609056-byte build. Splitting DMA transfers at the tile cache boundary fixed a 12-pixel row tear at frame 3054. The fourth lift still has 213 changes and 54 one-refresh offsets in 687 samples. The Stage 2 map, card and runtime add 255844 bytes over the 1353212-byte interior candidate. The interior, its first redraw and stair movement added 50704 bytes over the 1302508-byte tunnel prototype. The fourth climb still shows the same 213 changes and 54 one-refresh offsets. The tunnel added 27232 bytes over the 1275276-byte street build. Both versions show 213 changes in 687 fourth-lift samples with the same 54 one-refresh offsets. Caching the map row and tile dictionary addresses before the DMA loop fixed an eight-pixel tear on row 1 at frame 3054. The two limits, GO and the moving cover added 1348 bytes. The street-pickup timing stayed unchanged. Two breakable objects, conditional decoration, the revised strike bounds and rear throws added 5076 bytes over the 1268852-byte recovery build. Both builds showed 567 changes in the 1848 street-pickup samples with 193 one-refresh offsets. Life loss, Continue, both failure screen variants and the alternate balcony tiles added 146488 bytes over the 1122364-byte rooftop build. The same fourth climb still shows 213 distinct LCD updates in 687 samples with 54 one-refresh offsets. Drawing all three rails as objects during the climb added a torn frame at 3054. Keeping the background tiles and replacing only the wall during the wipe restored the original sequence.

The expanded object, combat and movement support added 16716 bytes over the 1105648-byte fourth-lift build. The patrol, balcony and collectible changes added 4228 bytes to the 1101420-byte grappling build. Vertical scrolling, street terrain, extra patrols and grappling added 6552 bytes to the 1094868-byte guard build. Both builds matched the same 159 consecutive fight frames, including both hits. Mixing packed wave pairs on the GBA initially broke the throw comparison. Expanding them in the converter restored all 21 throw checkpoints. The candidate remains under build/batman-robin/candidate. No physical GBA test or release build has been made.

### Sprite transfers

On the 3247728-byte build with the new audio timing, the relocated object test in `check_pickup.py` showed five stale pixels in the first scanline on frame 2499. Reproduce with the target at (74,338), six refreshes of R and 75 idle. The renderer and its tile pointers now run from IWRAM. The linker bounds the combined allocation to 8 KiB at 03000000. DMA3 copies the renderer from ROM at boot. OBJ tiles continue to use individual DMA transfers. All 28 distinct frames now match the cartridge.

The previous 3246800-byte candidate and this build have identical mGBA frame hashes from frame 2444 through the end of each tape. On street-prop there are 680 visible changes over 2243 frames (18.115 per second), 702 logic advances and final world X 567. On fight there are 44 changes over 146 frames and 44 logic advances. On the relocated throw there are 27 changes over 81 frames and 28 advances. The intermediate build also had 28 logic advances but 28 visual changes due to the partial transfer.

### Audio

In Sound Test, 20:5EDC and 5F28 load the same 32 samples into both wave banks. The GBA shares one signed copy. For two loops of every song, `check_audio.py` compares the GBA phase increment of each note with the period written at 20:5BF0 and 5C80 to registers 46..49. Rests have no period write and use a zero increment. A register pair can cross a refresh boundary. Both voices match the pitch and envelope checks. Mean spectral similarity over two loops ranges from 0.938 to 0.980 across the six songs. The final mixed PCM differs.

The music mixer weights the current and previous voice sums 3:1 and rounds positive and negative samples symmetrically. It keeps the previous sum across 304-sample blocks and clears it on a song change. The filter affects FIFO B only. At 16777216/924 samples per second its half-power frequency is about 5.52 kHz.

The Sound Test comparison skips six refreshes at the start of each song. It compares normalized RMS in four bands with edges at 1200, 3500, 5500, 8800 and 15000 Hz. One-second Hann windows give 1 Hz bins in both Tigerbyte (44100 Hz) and mGBA (65536 Hz). Across the six tracks the largest absolute band difference is 0.0237. The largest absolute mean divided by standard deviation is 0.00370 on GBA. This comparison excludes overall gain and does not measure a physical speaker.

Bank 20 dispatches effects at 4AD3 through 20 pointers at ROM 047E80. The interrupt at 5755 streams 17 differential samples. IDs 2, 8 and 19 use 5E33 and consecutive 34-byte wave pairs with two DAC values. The cartridge triggers 18 twice during the opening, 14 on confirmation, 1 on melee contact, 8 or 11 on a throw and 19 on taking damage. Music pointers at 04173D and 041749 select two parts. The player at 57D0 advances the score every five timer events and advances the envelope on four of them. The port uses Timer 0 with 304 samples per refresh. DMA1 supplies effects on Direct Sound A. DMA2 supplies both music voices on Direct Sound B. This is a deliberate GBA change. Confirmation sounds, combat effects and the gap between samples leave the song clock and envelope running. Opening Options keeps the title song playing. Sound Test selects another song, and leaving Options restores the title song if necessary. Pause silences both outputs.

The gallery gunner requests effect 20 at 24:6ADB. Bank 20:4B3B protects playback and 24:769A skips the usual hit sound. On the gallery camera test, Tigerbyte starts DAC output at frames 67158, 67303 and 67446. The 2730 samples span 28.032, 27.953 and 28.034 refreshes from the first write to the last. At 5820 Hz the port spans 28.007 refreshes. Run `check_exit.py` with `--gallery` to compare the sample data, duration and uninterrupted playback during combat on three palettes.

The mix test compares the voice state and every music sample with an idle control run during menu confirmation, Options entry and return, and a throw on the first street. The menu cases have 108 and 60 refreshes with both channels active. The street case has 17 overlapping refreshes in the launch window. Both voice states and every FIFO B block also agree with an idle control through frames 2500 to 2570 on the fight route, including both hits and the gap between them.

The same 5840-byte confirmation sample takes different amounts of time on each screen. The Nightmare again tape checks all five copies against DAC writes at 20:5764. The GBA rates are 5895 Hz for Options, 5741 for Start, 5572 for the first hero selection, 5593 for the equipment Start row and 5869 for Continue. The five durations agree within 0.05 refresh. The largest onset offset is 1.29 refreshes on equipment Start. The estimate of timer 0112 for spawning is independent of these playback rates.

Bank 2A:61CC requests effect 14 at 61F8 before the bat wipe. Continue requests it at Tigerbyte frame 4984 but playback begins at 4994.41. The GBA now waits ten refreshes for this cue and also plays it on scene exits. The cartridge gallery tape reaches 61F8 at 40697, 50411 and 60051. The shortened GBA tunnel test aligns the first command to 40697 and checks sample position through 40707. The campaign test checks the thirteen transitions from sections 0 through 12 plus another in section 6 on Normal or section 4 on Hard and Nightmare after Continue.

On the street pickup route, 20:5764 writes the old accumulator before decoding each nibble. All 69900 DAC writes for effects 1, 7, 9 and 14 match the signed PCM data selected by the GBA before resampling. Effect 19 loads two waveforms at 20:5E52 through 5E9D. The four hits produce 128, 123, 128 and 102 refills. A new effect interrupts two of them. The test checks the converted mix against the wave RAM and DAC writes for every refill. The first 16 samples use neutral DAC 128 on GBA. The cartridge inherits R8, which held 46 or 136 during this replay. The GBA uses the observed first-street rates of 5804 Hz for melee, 6212 Hz for pickup and 7257 Hz for damage. Compare writes using the cartridge cycle within each 82287-cycle refresh and measure GBA sample position increments across 304-sample blocks. The two melee effects differ in duration by at most 0.007 refresh, the pickup by 0.002 and the two complete damage samples by 0.001. The pickup now lasts 32.19 refreshes instead of 35.39. The crouch and score redraw have their own 36-refresh timer. Basing them on the new sound length advanced the next patrol by two refreshes. The separate timer retains all 130 visible updates on the street-prop tape from 4255 onward at the previous times. The hook plays at 6197 Hz. Maximum hook and confirmation duration errors on this route fell from 0.466 and 0.979 refresh to 0.237 and 0.039 respectively. Each of the twelve alternate throws in the inventory replay lasts about 122 refreshes on the cartridge. The GBA now plays effect 11 at 5806 Hz, bringing its duration from about 125 refreshes to 122. The test matches all 142128 DAC values before resampling and measures at most 0.104 refresh of duration error. For the standard throw the test checks all 156 wave RAM refills per hero against effect 8 using the same neutral initial DAC rule as for damage. Batman starts the GBA effect at 2479 and the first cartridge refill is at 2480.212. Robin starts at 3013 and the first refill is at 3014.687. Duration errors across the 155 refill intervals are 0.155 and 0.107 refresh respectively. Channel balance and interruption timing remain approximate.

With no skip input, 24:7DA8 starts the signal sound again after the first sample. The initial 56246 values and the next 55787 match the converted PCM. When the signal counter reaches 40, 24:7DB4 stops the second pass early. With the opening transfer visible, the GBA stops the signal on refresh 1414. The Tigerbyte DAC comparison uses the same 1513-refresh offset as the opening images. The final image stays in place during the 36-refresh wait before the menu.

The note handlers at 20:5BD5 and 5C65 set the initial level to zero. On the following four ticks, 20:5A06 and 5A74 advance the envelope. The fifth tick holds the level or loads a new note. At 20:5ABB and 5AD8 the player divides the product by 255 and halves the capped result. The previous port advanced on key-on and divided by 512. The updated test reads 0171 and 0172 on the cartridge and compares the GBA levels at the same note and envelope index. Each voice matches 5933 samples over all six songs. The first and second passes can have different note lengths because timer 0176 continues through a song change. The test checks the common prefix and uses the longer trace for the last samples. The mGBA stream uses 1097.25 stereo pairs per refresh after its short boot buffer.

Run `py scripts/batman-robin/check_audio.py build/batman-robin/candidate/batman-robin.gba` for opening, pause and hit checks plus a silent Tigerbyte and mGBA comparison. The first 140 frames sampled in each Sound Test song gave normalized magnitude spectrum similarities of 0.943 or better over 41 sounding windows. Both players rest during the other window in song six. The following attack starts about one frame later on GBA. A second run plays two complete loops of each song. 20:446D checks bit 0 of 0169 and restarts both parts when the lead ends. The test compares the final 016A and 016C pointers on each refresh with the two GBA voice pointers, accounting for three bytes per source entry and eight per converted entry. Through the second restart, note indices agree in both voices within one refresh. From the A press the second restarts occur after 1326, 957, 1673, 717, 789 and 478 cartridge refreshes.

At 20:4488 and 4499 the loop reloads the two score pointers. The note handlers at 5BB6 and 5C46 restart the envelopes. In the Sound Test replay the only writes to 0060 through 007F are the 32 bytes loaded on BIOS refresh 61. Both tables match the packed wave at ROM 041F70. Tigerbyte advances the oscillators while the channels run, preserving their positions across score loops. The previous mGBA build reset both oscillators and the fractional clock at each loop. In track 1 the first reset was at Tigerbyte time 2811, after 297 samples of the GBA block.

The loop test now splits each 304-sample GBA block at the first key-on of the next pass. It adds the old and new phase increments for their respective sample counts and compares the result modulo 2^32 to the next oscillator position. All 24 boundaries across two voices, six songs and two loops preserve both phase and fractional time. Selecting another track resets the note clock and envelopes. Both oscillators keep their phase. The regression checks the first 304 samples after each of the six selections. For each voice, the final phase must equal its previous nonzero phase plus 304 times the new increment modulo 2^32. Build 12cbb4b6 started all twelve from zero. The minimum short-window similarity was 0.943 on both builds. The GBA continues playing the music through effects on a separate FIFO.

Mean spectral similarities in the 264 sounding windows are 0.962, 0.980, 0.946, 0.970, 0.964 and 0.959 by song. Build 12cbb4b6 gave 0.963, 0.980, 0.938, 0.969, 0.964 and 0.953. Before filtering they were 0.962, 0.979, 0.937, 0.967, 0.962 and 0.950. Individual windows near attacks and rests can differ substantially. A quiet window can still contain the tail of a preceding note. The test checks the second half of every quiet window for sustained extra sound. Amplitude and sample timing remain approximate.

### Music on kick-left

The two runs of `check_audio.py` used the same ROM and Sound Test inputs. The second run adds an independent sample-clock reconstruction. It uses converted notes, the initial oscillator phases and the table verified against cartridge writes. It checks every sample sent to FIFO B across two loops, before mGBA resampling. The first nonzero sample is indexed from zero. The two high-band columns show normalized RMS from 5500 to 8800 Hz before filtering and in FIFO B. The last column compares the final mGBA output with Tigerbyte in that band and from 8800 to 15000 Hz.

| Song | Two loops, refreshes | Similarity before / after test change | First sample | FIFO samples checked | Raw | Filtered | Final band differences |
|---|---:|---|---:|---:|---:|---:|---|
| 1 | 1326 | .962 / .962 | 92 | 402800 | .2252 | .1427 | Р Р†РІвЂљВ¬РІР‚в„ў.0107 / +.0172 |
| 2 | 957 | .980 / .980 | 91 | 290320 | .2150 | .1342 | Р Р†РІвЂљВ¬РІР‚в„ў.0066 / +.0160 |
| 3 | 1673 | .946 / .946 | 91 | 508288 | .2920 | .1886 | Р Р†РІвЂљВ¬РІР‚в„ў.0200 / +.0184 |
| 4 | 717 | .970 / .970 | 91 | 217664 | .3193 | .2080 | Р Р†РІвЂљВ¬РІР‚в„ў.0219 / +.0187 |
| 5 | 789 | .964 / .964 | 91 | 239552 | .2919 | .1848 | Р Р†РІвЂљВ¬РІР‚в„ў.0139 / +.0152 |
| 6 | 478 | .959 / .959 | 91 | 145008 | .3173 | .2078 | Р Р†РІвЂљВ¬РІР‚в„ў.0219 / +.0071 |

All 1,803,632 FIFO samples matched. The largest DC/RMS was .00168. The 3:1 filter reduces upper harmonics on all six tracks. Tigerbyte applies a one-pole filter at 44100 Hz. The GBA source rate is about 18157 Hz, so most of the upper comparison band lies above its Nyquist limit. The final PCM also includes the core's output conversion. Changing the generator to compensate for that difference would require a separate hardware measurement. The mixer is unchanged.

The following times compare both cartridge score pointers with the first GBA note in each part. Subtract 1513 from the cold cartridge intro and 1668 from the other cartridge routes. These times precede speaker output.

| Route | Tigerbyte | mGBA |
|---|---|---|
| Unskipped intro to song 1 | 1450 | 1451 |
| Nightmare game-over tape, first street song 2 | 863 | 863 |
| Game Over song 6 and restart | 3082, 3314 | 3081, 3314 |
| Ending code, song 5 and repeats | 580, 984, 1392, 1799, 2208 | 580, 974, 1368, 1763, 2157 |
| Back to song 1 | 2268 | 2268 |

The ending music gains 51 refreshes by the fourth repeat. The street also repeats sooner while the GBA keeps music running through effects. On the Nightmare tape the cartridge restarts song 2 at 1484, 2242 and 2968. The port repeats at 1340, 1818, 2296 and 2774. The test checks the four ending repeats in both parts separately from scene changes. These timing differences remain audible even when the Sound Test pitch and envelope checks pass.

On the ending-code route the only effect request is 17 at 452. Between 581 and 2208 all 191 DAC writes come from the note handler at 20:5BF6. The four complete lead cycles each have 49 pointer writes. Their lengths are 404, 408, 407 and 409 refreshes. The GBA intervals are 394, 394, 395 and 394. No effect interrupted those cycles.

The first lead difference is note 5 at 657 versus 656. Bass note 2 starts at 588 versus 589. Each cycle has 48 lead and 38 bass notes, plus the cartridge terminator in each part. The converter preserves the duration byte. At 20:5981 the divider at 0176 counts five timer services per unit. Both parts use that divider. Timer 1 runs at 4915200 / (1024 Р вЂњРІР‚вЂќ 24) = 200 Hz, the same nominal rate as the GBA mixer.

In Tigerbyte, the first ending cycle has 30 gaps longer than 36000 crystal cycles between writes to 0176. The mean is 25191 cycles, versus 24575 with no such gaps for the same song in Sound Test. The timer overflow handler in `src/sys/gcbus.c` tests the source enable, global enable and priority before raising an interrupt. Of the first 5400 overflows with song 5 selected and reload 24, 100 found the source disabled and 49 more found global interrupts disabled. In a disposable emulator build, latching the request through the global mask for that song gave intervals of 401, 401, 398 and 406. Latching through both masks gave 395, 394, 398 and 398. This control experiment changes interrupt delivery and can change the bass terminator timing. It leaves eight refreshes of drift and does not establish how the original handheld handles masked requests. The port retains the 200 Hz clock. The 51-refresh difference against standard Tigerbyte remains audible.

### Paired-wave effects on wave-dac

The previous converter held each DAC level for half a refill. At 20:5E3F, 5ECA and 5ED2 the median write times relative to the first write are 0, 680 and 1306 cycles. The median refill interval is 21503 cycles. The converter now interpolates between these writes and the next R8 value at the midpoint of each 631-cycle wave step. The two levels at 20:5DA2 and 5DA5 are 31 and 2. The relative DAC gain of four follows Tigerbyte. The divisor 5.25 keeps all three converted effects inside signed eight-bit range. Only the PCM payloads changed, with no change to the GBA playback code, music or ROM size.

The independent check compares the converted samples to recorded Tigerbyte audio. It samples 32 values per interior refill at the measured clock, offset by five 44100 Hz samples for the wave write and output latency. The first and last blocks are excluded from correlation because the initial R8 depends on previous activity and the last refill stops playback. GBA keeps the neutral initial value. Effect 8 uses the regular first throw. For 2 and 19 a diagnostic replaces only the request at 20:4ADE. The street damage test also checks 19 under ordinary input.

| Effect | Refills | Correlation on kick-left | Correlation on wave-dac |
|---|---:|---:|---:|
| 2 | 54 | .7006 | .9450 |
| 8 | 156 | .8817 | .9849 |
| 19 | 128 | .8992 | .9752 |

These are emulator measurements. Correlation does not measure loudness. The converted effects have lower RMS than before. On a first-street throw, pause mutes both DMA streams for 36 refreshes. After resuming, both streams and the voice and effect positions match the uninterrupted route for 45 refreshes.

RMS below uses the same interior refills as the correlation test. Tigerbyte values use 16-bit emulator output. The two build columns use 8-bit source samples before interpolation. Each is normalized to its own digital full scale. These figures do not directly measure speaker volume.

| Effect | Tigerbyte | kick-left | wave-dac | FIFO A / B RMS on wave-dac | Mixed peak in mGBA |
|---|---:|---:|---:|---:|---:|
| 2 | .09412 | .39413 | .31186 | 35.325 / 5.970 | 17472 |
| 8 | .10282 | .39080 | .32483 | 38.542 / 6.831 | 22464 |
| 19 | .10294 | .39546 | .32857 | 37.983 / 6.725 | 23040 |

For the mix comparison, start the first street throw at refresh 811. In a private ROM copy substitute the sample offset for slot 8, keeping the throw rate of 7240 Hz for all three tests. The ordinary rate for 19 is 7257 Hz. FIFO A remains about 5.6 to 5.9 times the RMS of FIFO B over those windows. No output clipped. The converted peak of effect 19 reaches 126 out of 127, leaving little room for a common gain increase.

### Start flash and first level card

At 28:7DD4 the equipment menu checks the selected row and bit 3 of 021F. At 7DE4 it advances 0227 by four per redraw. Bit 6 selects the alternate Start image, and overflow ends the sequence. The GBA estimates these redraws in display refreshes. The street starts on the same refresh as before. Later equipment screens retain their previous timing.

The first refresh of A on the Start row is zero. In check_equipment.py the default route waits 100 refreshes on Batman. For Robin, press Right for five and wait 190. Confirm the hero for five, wait 35, press Up for five, wait 25 and confirm. The two-item route substitutes Down, Down, A, Down, Down, A, Down for the Up step, each held five and released for 25. At the final confirmation the test compares 85 consecutive 200 by 160 images with the US cartridge, including every Start flash and the partially drawn BIOS lettering. All 340 images match on each acceptance palette.

| Hero | Items | Start changes | First visible card | Both lines complete |
| --- | --- | --- | ---: | ---: |
| Batman | Default | 14, 29, 43 | 57 | 58 |
| Batman | Two selected | 14, 29, 43 | 58 | 58 |
| Robin | Default or two selected | 14, 28, 43 | 57 | 57 |

The optional `check_equipment.py <candidate> --flash-sweep` repeats these four routes with 0, 1, 7, 12, 13, 14, 15, 16, 17, 20, 30, 60, 100 and 150 extra refreshes before confirming Batman or moving to Robin. Over 4760 original-palette frames, mismatches dropped from 217 to 144. The counts for Batman went from 70 to 36 with default equipment and 46 to 32 with two items. Robin went from 60 to 20 with default equipment but regressed from 41 to 56 with two items. For example, waiting one extra refresh on the two-item Robin route moves the original changes to 15, 30, 44, 58 and 59. The GBA still uses the standard timing. In both original runs the 0112 and B4 pair is (136,5) at 28:7ECC and (12,3) at 20:4A00. These timer samples alone cannot distinguish the two display sequences.

<a id="screen-timing-on-wave-dac"></a>

### Screen timing after the Options fix

The ranges below include both endpoints. For the cold intro subtract 1513 from the Tigerbyte frame. For the menu tapes, refresh 1 is the first input after cartridge frame 1968 or mGBA frame 300. The first table gives the inputs used on the complete routes. The separate tap tests below locate the input boundaries. The music column gives the song or effect at the transition. A delayed song can start after the screen changes.

| Route and screen | Tigerbyte | mGBA | Input and sound |
|---|---|---|---|
| Cold license, including columns | 3Р Р†Р вЂљРІР‚Сљ187 | 3Р Р†Р вЂљРІР‚Сљ187 | Automatic, complete at 11, silent |
| Title before signal | 188Р Р†Р вЂљРІР‚Сљ376 | 188Р Р†Р вЂљРІР‚Сљ376 | Automatic, complete at 195 |
| Signal before first menu lettering | 377Р Р†Р вЂљРІР‚Сљ1449 | 377Р Р†Р вЂљРІР‚Сљ1449 | Effect 18 twice, stopped at 1414 |
| Menu | 1450 first letter, 1451 complete | Same | Song 1 at 1450 / 1451, navigation tested after 1460 |
| Skip with A after 218, 408, 851, 1312 or 1420 refreshes | Menu after 44, 37, 37, 37 or 29 | Title starts the signal. A during the signal opens the menu in one refresh | Separate presses prevent accidentally skipping the signal |
| options.txt, first visit | 39Р Р†Р вЂљРІР‚Сљ345 | 39Р Р†Р вЂљРІР‚Сљ345 | A at 26, Right at 66, A at 346 returns. Effect 14, song 1 |
| Second Options visit | 394Р Р†Р вЂљРІР‚Сљ415, partial return at 416 | 394Р Р†Р вЂљРІР‚Сљ415 | A at 381 and 416. Full menu at 417 / 416 |
| pause.txt, Batman selector | 1Р Р†Р вЂљРІР‚Сљ106 | 1Р Р†Р вЂљРІР‚Сљ105 | A at 1 and 106, effect 14 |
| Batman equipment including flash | 107Р Р†Р вЂљРІР‚Сљ232 | 106Р Р†Р вЂљРІР‚Сљ232 | Up at 146, A at 176, effect 14 |
| Batman card | 233Р Р†Р вЂљРІР‚Сљ382 | 233Р Р†Р вЂљРІР‚Сљ382 | Both lines at 234. Song 2 at 383, street at 387 |
| Same route with Right at 106 for five and 190 released | Selector through 301 | Through 300 | Robin confirmed at 301. Scroll images differ by up to five refreshes |
| Robin equipment including flash | 302Р Р†Р вЂљРІР‚Сљ427 | 301Р Р†Р вЂљРІР‚Сљ427 | Up at 341, A at 371, effect 14 |
| Robin card | 428Р Р†Р вЂљРІР‚Сљ577 | 428Р Р†Р вЂљРІР‚Сљ576 | Clear at 578 / 577, extra cartridge update at 581, street at 582 |
| pause.txt, pause overlay | 483Р Р†Р вЂљРІР‚Сљ518 | 483Р Р†Р вЂљРІР‚Сљ518 | Start at 476 and 512. Both DMA streams muted during pause |
| again.txt, full GAME OVER | 2782Р Р†Р вЂљРІР‚Сљ2959 | 2782Р Р†Р вЂљРІР‚Сљ2959 | Automatic. Song 6, extra GBA redraw at 2781 |
| Continue prompt | 2960Р Р†Р вЂљРІР‚Сљ3014 | 2960Р Р†Р вЂљРІР‚Сљ3014 | Right 2976, Left 2992, A 3008. Music stops at 2960 |
| Restart through wipe | 3015Р Р†Р вЂљРІР‚Сљ3172 | 3015Р Р†Р вЂљРІР‚Сљ3172 | Different first redraw, effect 14, song 2 at 3173 |
| Ending code, animation | 291Р Р†Р вЂљРІР‚Сљ1967 | 291Р Р†Р вЂљРІР‚Сљ1967 | B D repeated three times on game.com, R B on GBA. Effect 17 then song 5 at 280 |
| Menu after ending | 1968Р Р†Р вЂљРІР‚Сљ2000 sampled | Same | Song 1 at 1968 |

At 28:729E the cartridge waits before entering Options at 28:748C. On wave-dac the screen and input became active 13 refreshes early. The GBA now keeps the previous menu visible through that wait. Right on 38 or 393 leaves the difficulty unchanged. Right on 39, 40, 394 or 395 changes it. check_opening.py checks both visits.

For each tap test we replayed the prefix, replaced the remaining input with silence and compared the result of a one-refresh press with an idle run. The preceding refresh failed unless indicated. These are the first successful taps in the tested windows. The cartridge can miss a later single press, for example A on 2962 at Continue.

| Screen and prefix | Tap | Tigerbyte | mGBA |
|---|---|---:|---:|
| Cold menu | Right | 1451 | 1451 |
| Options on each visit | Right | 39, 394 | 39, 394 |
| Hero after Start on 1 | Right | 3 | 2 (1 used by Start) |
| Hero after A on 1Р Р†Р вЂљРІР‚Сљ5 and release | A | 8 | 7 |
| Equipment after Batman on 106 | Up | 109 | 107 |
| Robin after Right on 106Р Р†Р вЂљРІР‚Сљ110 | A | 267 | 268 |
| Equipment after Robin on 301 | Up | 303 | 302 |
| First street after the Batman card | Pause / Start | 383 | 388 |
| Resume after pause on 476Р Р†Р вЂљРІР‚Сљ481 | Pause / Start | 490 | 484 |
| Continue | A | 2961 | 2961 |
| Menu after the ending code | Right | 1968 | 1969 |

At 28:7DD4Р Р†Р вЂљРІР‚Сљ7DF4 the cartridge increments 0227 by four per redraw until carry. The redraw phase varies with time spent in the selector. The GBA estimates that phase from refreshes. Across 14 waits, two heroes and two loadouts, 144 of 4760 images differed. Taking the equipment Start press as zero, 24 differences fell at offsets 14Р Р†Р вЂљРІР‚Сљ15, 42 at 28Р Р†Р вЂљРІР‚Сљ29, 26 at 42Р Р†Р вЂљРІР‚Сљ43 and 52 at 56Р Р†Р вЂљРІР‚Сљ58. These are blink edges and the first card transfer. The flash ignores further selection input. The sweep checks both the total and the allowed offsets. Both default timings and both selected loadouts match all 85 images each without extra delay.

The ending-code comparison covers 1820 frames. The 1987-frame comparison includes the additional return through the title after a campaign victory and remains part of campaign acceptance. For the later cards the following are separate diagnostic timelines, aligned as in the linked tests. All six intervals were checked again after the Options fix. For each pair below the cartridge comes first. Song starts refer to the song ID in memory. The tap column gives the first accepted one-refresh input near the handoff, with the preceding refresh rejected. A tap can register while the final card is still visible.

| Card | Cartridge and aligned GBA span | Following screen, first tap and song start |
|---|---|---|
| [Level 1 Stage 2](#level-1-stage-2-entrance) | 60154Р Р†Р вЂљРІР‚Сљ60303 | Equipment 60304. Up 60303 / 60305. Song 1 at 60303 / 60304, GBA song 3 at 60543 |
| [Level 2](#vault-and-level-2) | 11016Р Р†Р вЂљРІР‚Сљ11164 | Hero 11165. Right 11166 on both. Song 1 at 11165 on both |
| [Level 2 boss room](#level-2-stage-2) | 3355Р Р†Р вЂљРІР‚Сљ3515 | Automatic reveal without a menu. Song 2 at 3555 / 3557 |
| [Level 3](#level-3-opening) | 3878Р Р†Р вЂљРІР‚Сљ4027 | Hero 4028. Right 4029 / 4028. Song 1 at 4027 on both, continues after A at 4084 |
| [Level 4](#level-3-exits-and-level-4-stage-1) | 4946Р Р†Р вЂљРІР‚Сљ5092 | Hero 5093. Right 5093 / 5094. Song 1 at 5093 on both |
| [Level 4 Stage 2](#level-4-landing-and-stage-2) | 5644Р Р†Р вЂљРІР‚Сљ5792 | Equipment 5793. Up 5793 / 5794. Song 1 at 5792 / 5793, song 3 at 5962 / 5966 |

### Visual checks

Tigerbyte starts with the US BIOS, 1200 idle frames and 8 frames touching cell (2,2). With no further input, check_spawn.py compares all 1457 consecutive LCD images from cartridge frame 1516 through 2972 against mGBA refreshes 3 through 1459. The first two mGBA refreshes precede the game display. This covers the full 200 by 160 area on all three acceptance palettes.

The calls to 20:5140 at 20:40A6 and 24:7E91 expand the license and title cards in vertical columns. The GBA uses WIN0 to show 8, 34, 60, 85, 111, 137, 163 and 190 columns before displaying the complete license at 1524. At 1701 the title starts replacing the license. Its first seven widths are 9, 38, 64, 90, 117, 143 and 169 pixels. The complete title appears at 1708. The 40 signal positions begin at 1890. Three changes at 2542, 2619 and 2824 occur one refresh later than the corresponding changes on the return from the ending, which uses a separate timing phase.

At 28:72C8 the menu draws EXIT after the other two labels. The two calls to 20:4F8D at 28:7767 and 28:777D use different font pages. Frame 2963 shows the first pass of the E alone. The second pass changes five pixels in that glyph and the remaining letters complete the menu at 2964. The converter reads the first glyph from the same cartridge string and page 3A. A sparse tile map supplies the intermediate image for one refresh.

Skipping the intro is deliberately faster on GBA. After 218, 408, 851, 1312 or 1420 refreshes from the start of the license transfer, hold A for five refreshes. The cartridge waits at 24:7DB4 for the timer and button release. The complete menu arrives on refresh 44, 37, 37, 37 or 29 after the press. In all five cases GBA draws the same menu on the first refresh and holds it through the test, without activating Start. This is separate from the automatic menu reveal.

For navigation on the original, wait 670 frames after the launch touch, hold A for 5 and release for 85. Press Right, Right, Right and Left for 5 frames each with 20 released after each. The same navigation after 1460 idle frames in silent mGBA matched all five LCD images, including the right edge. The original also reached hero selection with A, and Options with Right then A. Down and Right changed BGM 1 to BGM 2.

Run `scripts/batman-robin/check_opening.py` with the candidate EXE and original-palette GBA image made with the external BIOS. It checks the title against Tigerbyte, the updated Options layout against the GBA menu and the smoothed street against the previous GBA release. In the earlier cartridge comparison, all 1069 samples passed in silent mGBA, including 48 opening samples, 1021 samples across menu, lettering, loading and street routes. Routes overlap. A separate 226-frame comparison of title, menu, hero and equipment screens after a loss matched a fresh GBA boot including both side strips. The shared test_palettes.py and check_palette_frames.py accept --game batman-robin. Twelve converter cases and 48 emulator routes passed with original, grayscale and FF0000,00FF00,0000FF,FFFF00. Palette checks test color substitution independently of cartridge accuracy.

To repeat a cartridge route, pass its text file and a new private output directory to `scripts/batman-robin/replay_cart.py`. Add `--ram` to save a RAM dump for each checkpoint alongside its PNG. After the cold boot and launch above, the input tapes start at Tigerbyte frame 1968 and mGBA frame 300. For contact, choose Batman, go directly to Start in equipment, wait until frame 2443 and hold Right. The first hit at 2525 reduces health from 20 to 19. The contact tape samples every frame from 2516 through 2539. The avoidance tape turns left after 15 frames of approach and releases after 35 frames of retreat. Health stays at 20.

The action tests start from the idle Batman at frame 2443. The tapes retain game.com button names. Only the mGBA runner translates gameplay buttons. The jump and single strike use 12 frames of C and D respectively. The throw starts with six frames of B, reduces ammo to 09, hits the guard at 2491 and adds 750 points. The cycle route switches twice with A. The pause test also repeats with Select held during idle and alongside Start. Both runs produce the same LCD hashes.

The run-jump, jump-strike, low-strike, combo, stagger and fight tapes include every display frame after the idle checkpoint. In the last two tapes, hold Right for 15 frames, jump for 6 and wait 43. The first hit appears at Tigerbyte frame 2519. With no follow-up the guard recovers at 2532. The fight tape queues a second attack, empties the remaining gauge at 2542 and awards 750 points at 2556. All six tapes matched including the second patrol at the right edge. The timing model approximates LCD intervals for these actions. Other input timings, camera positions, difficulty levels and Robin still need independent checks.

The equipment test includes the street at Tigerbyte frame 2638. Robin's test includes the first walk at 2968. At 26:60F4 the cartridge samples byte 0112, incremented by 20:5819. On this stage a value below 50 hex selects type 3, below A0 hex selects type 1, and higher values normally select type 2. At 26:7593 type 3 uses the same sprite table as the upper patrol, with walking transitions at 26:6BDA. The port approximates the counter during effects and spotlight movement. Both long paths now show type 3. All three types have separate poses, approach and attack logic. The spawn counter can drift on other input timings.

The first turn uses 21:60A9 and 21:60F8. In bank 22 the two entries for pose 53 at 815C and 8228 select a turn or a running step according to facing. Left consumes the first half-step turning around. At the first visible frame Batman is at (68,348) and Robin at (68,355) when holding Left. Holding Right takes two steps to X 74. The earlier GBA build left either hero at X 70 for one more tick when turning left. A right start as Batman could also show a partial redraw. Initializing the first unobstructed stride before the HUD upload avoids terrain scans during the reveal.

Run `py scripts/batman-robin/check_spawn.py build/batman-robin/candidate --matrix build/batman-robin/run-pose-matrix`. Hold a direction from Tigerbyte frame 2354 or 2355 for Batman and 2958 or 2959 for Robin. The earlier press for each hero catches the initial movement sample. Starting one refresh later leaves the standing pose on the first LCD frame. The cartridge RAM can already contain the next pose during that transfer. All eight 45-refresh sequences have the same ordered 200 by 160 images on all three palettes. Changes differ by at most one refresh.

For the running jump, replace the last Robin street input with 15 Right, 6 jump, 43, 44 or 45 idle refreshes, then 6 punch. Bank 21:6BDF advances pose 52 by four pixels vertically and pose 94 by eight. The cartridge lands at (154,355) on frame 3010. In the 44-refresh case RAM at CC changes to 2 on 3013 and 4 on 3014 with 0210 equal to 2. The LCD shows pose 2 at 3014 and the wind-up at 3017. The GBA accepts B on 3014 and now retains both ticks of the wind-up, displaying the idle transfer first. The adjacent input cases keep their own timings. Each case checks 18 positions through landing within two refreshes and 25 distinct LCD states within one refresh. The crop follows the jump below the patrol, then covers the punch and the right edge through 3037.

The standing kick test in the same script waits 44 refreshes after the first Batman card tape or 28 after the last Robin idle sample. Hold C for six refreshes, release for 12, 15 or 18, then hold D for six and release. On GBA these are A and B. Compare the height sequence, the attack and recovery poses in RAM and each distinct image in a 75 by 89 region starting at (36,61). That region excludes the patrol above the hero. In bank 21, 748E loads the new pose, 7539 calls 7EF2 to test the floor and 7558 checks bit 0 of the pose flags. Pose 11 has flags 0x01 and pose 12 has 0x10. For the latter the floor limits penetration. It does not pull the new feet down. Robin starts the jump at world Y 351, with the new feet one pixel above the floor. Batman's new pose would cross the floor, so the floor still adjusts his anchor.

In the 15-refresh case, Robin reaches pose 10 at Y 323 on frame 2999. Batman reaches it at Y 319 on frame 2394. At 21:727A the cartridge calls 21:76AA to arm the strike before movement. The previous jumping image stays on the LCD through this first attack position. The next transfer shows Robin at 321 or Batman at 317. The port retains the previous sprite and anchor when a jump from pose 53 crosses this sampling boundary. Collision checks use the current action and coordinates. The handoff phase is measured from the opening street, and its timing in other rooms needs separate verification.

With the 12-refresh release the attack timer expires at the apex. Pose 55 remains visible before descent begins. The apex and landing are Y 315 and 355 for Robin and Y 311 and 348 for Batman. On all three palettes the six cases match the cartridge's sequence without removing any GBA image from the comparison. Batman has 17 distinct images in each case. Robin has 18, 17 and 17 respectively. LCD changes agree within one refresh, RAM positions within two. These checks cover standing kicks with no enemy in reach.

#### Standing kick input between movement ticks

The expanded check_spawn.py route varies the release between jump and punch from 9 to 30 refreshes inclusive. It uses both heroes and the same camera and crop as above. The US cartridge can enter 21:727A before the next 21:645D or 64CD call. On a standing jump from pose 53, the GBA now arms a kick during the pending LCD transfer when the press precedes the movement boundary. The 0210 countdown then advances on the next movement. A late press at the apex can instead display the attack at the top before starting down. The code leaves running jumps and hit recovery alone.

In eleven cases two movements fit between consecutive RAM samples. The test records the Y coordinate on entry to 21:645D or 64CD with CC equal to 10 and 0210 equal to 5. For example, with Robin and 17 released refreshes, the snapshots jump from 329 to 321. The CPU visits 645D at Y 329, 323 and 321 with 6, 5 and 4 ticks left. The observer retains all three positions. It never adds an image to the LCD comparison.

The life-digits image differed on 8 of the 22 Robin sequences and 15 of the 22 Batman sequences. In kick-apex the remaining visual difference was Batman with 23 released refreshes. The cartridge showed an extra kick position 31 refreshes into the comparison. The port reached idle one movement earlier.

Bank 20:41FB clears C0 bit 4 on each input poll and 4223 sets it for a timer update. At 4BCC the same flag permits decrementing 0210. With 22 released refreshes, the US cartridge enters 21:727A at 0112 equal to 113 and C0.4 clear. Two 21:645D steps occur before 28:6133 draws the kick at Y 313 with 5 ticks left. With 23 released refreshes it reaches 727A at 117 with C0.4 set. Only one 645D step occurs before the LCD transfer at Y 315 with all 6 ticks left. Both traces start that attack at Y 317. The missing position is a transfer timing difference.

The kick-draw estimate uses the end of the opening type 2 guard's pose 11 during the slow ascent at 21:6C03. The display retains the pending attack position through descent and gives the landing its own transfer. The collision coordinates stay current. The comparison now checks every distinct image, including Batman's 23-refresh case, with no exception. Four further routes move takeoff later by 3, 6, 9 and 12 refreshes and hold the strike at the same time. The first two still read 117 with C0.4 set. The last two read 115 with C0.4 clear. The guard is in pose 11 in all four cases. The test checks the cartridge flag and timer as well as the RAM trajectory and LCD sequence. These observations cover the opening stance and do not establish cycle accuracy in other rooms.

An earlier input with only eight released refreshes is outside that sweep. It still produces a kick on GBA while the US cartridge ignores it for both heroes. This early input remains available for responsive controls.

#### First-street throws with both heroes

The four check_spawn.py routes include seven idle refreshes before the throw, all LCD changes, the uncut flight coordinates, effect onset and the front guard's pose, X and hit counter. Release and onset refer to the first sweep and the command at 02C8. The first strike against the guard is the start of his reaction. The GBA times below include the 1668-refresh offset between the two boots.

| Hero | Slot | Release on both | Contact on cartridge | Contact on GBA | Target X | Distinct images |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Batman | Standard | 2405 | 2422 | 2422 | 198 | 22 |
| Robin | Standard | 3013 | 3029 | 3029 | 194 | 19 |
| Batman | Alternate | 2660 | 2684 | 2685 | 160 | 25 |
| Robin | Alternate | 3262 | 3287 | 3287 | 176 | 23 |

With Batman, wait 43 refreshes after the first nine lines of jump.txt. The standard projectile covers Y 338 through 348. Before the guard reaches the viewport the cartridge can launch a refresh earlier than on the later throw.txt route. The GBA uses the guard position to estimate this change. Applying the same cadence after he was visible advanced the late throw LCD transfers and added an extra state to the relocated target test. The throw.txt digest, target test and heavy and patrol guard comparisons still cover that later release.

The Robin throw route waits 28 refreshes, holds B (GBA R) for six and releases for 54. At 21:782A the cartridge advances the trajectory table. At 21:786F and 21:787F it writes the world endpoints before clipping the displayed X at 21:788E. At Y 360 the four horizontal intervals are 70 to 90, 90 to 130, 130 to 180 and 180 to 230. The last interval still reaches X 230 even though the sprite is hidden at X 200. The test compares those endpoints with the GBA flight, the first effect 8 command and the complete LCD. Tigerbyte launches on frame 3013 and advances at 3016, 3021 and 3027. The GBA matches these four times. Effect 8 starts at release on both machines. The type 3 guard enters pose 12 at X 194 on 3029 on both systems.

Select equipment rows two and four as Batman to use the alternate projectile. The cartridge enters poses 59, 60 and 61. At 21:7038 the original requests effect 11 and reads the second trajectory at 23:9EC8. The previous port played effect 8 and reached the right edge nine refreshes early. The test checks the launch at 2660, then the four steps at 2664, 2672, 2681 and 2689. The original also uses the full screen height for its hit box at 21:78F7. The center travels through X 90, 120, 150, 180 and 210. At 26:6B54 the guard reads 0112 during wind-up. The port used the gameplay counter after leaving the starting pose, which gave 28 at X 188. This selected pose 11 and put the target at X 176 on impact. Preserving the opening clock during the throw gives 225 and selects pose 5. At 26:68CC the projectile clears the low two bits of the hit counter. The type 2 guard now enters pose 15 at X 160 on 2684 on the cartridge and 2685 in mGBA. Recoil moves him to X 180 in pose 16 on 2697 in both runs.

For Robin use the first ten lines of robin-street.txt and select the same rows. The alternate projectile follows Y 305, 300, 310, 340 and 370. The code at 21:61DB enters pose 59 before the countdown at 20:4BCC. When they coincide, 0210 already holds 3 at the end of the refresh. The port now consumes this input on the current tick. The opening guard reads 123 and 37 at 26:6B54 and picks pose 11 twice. The earlier GBA estimate started with 133, choosing pose 5 before the throw. After the fix the guard enters recoil at X 176 and moves to 196. Both alternate throws span 33 refreshes between the second sweep and removal in all six cartridge runs spaced one refresh apart. The port allows 4.13 refreshes per update during this part of the opening throw. All 89 distinct images across the four routes match within two refreshes. The guard trajectory from the press onward matches within one. Before the press the first Robin guard transition can differ by two.


The two check_spawn.py throw routes compare the guard type, pose, X and remaining hits against the stored actor record at 2800. F1 through F7 hold scratch values for other actors between updates. The LCD comparison covers all 200 by 160 pixels, including the HUD, elevated patrol, projectile, target and hero. Robin has 18 distinct images and Batman has 23.

### Late kick and landing

The kick-left comparison in `check_spawn.py` reads the cartridge's foot position at 02BA and computes the GBA value from each sprite's height and anchor. In the control run, the cartridge has one RAM sample at Y 311 (2480, timer 6, 021D zero) before descent. The first GBA kick sample is at Y 317. The displayed hero matches in both directions within two refreshes. On descent the feet move through 348, 354, 360, 366 and 372 to floor 389. The camera stays at (0,239). With the 107-refresh wait, the feet remain on 389 through the hit and recovery. The health change happens after landing.

On the first street wait until frame 2443, jump for five refreshes, release for 31 and kick for six. On the 3241876-byte build Batman reached Y 395 on frame 2521 and kept falling while the street continued to run. This reproduces the reported failure without an enemy hit. In mGBA the 3242972-byte candidate also passed a sweep of 858 combinations from the same first-street save state. Wait 0 through 114 refreshes in steps of three, hold A for five, start B 6 through 69 refreshes after starting A in steps of three, hold B for six and release for 65. In all runs the hero anchor stayed above world Y 389. Bank 21:7539 calls 7EF2 when switching to an airborne pose. It checks the span from the previous feet to the new feet against the floors. Checking only the subsequent six-pixel step misses the surface when changing from pose 10 to 54. The GBA now tests the pose change before the step, including stair surfaces.

For a kick at the apex, 21:727A arms the action and 20:4BC3 counts down 0210. During descent the cartridge has timer values 5, 4, 3, 2 and 1 at Y 317, 323, 329, 335 and 341. The previous port started at 6 and displayed another kick at 347. The original lands at Y 348 on frame 2496 and mGBA on 2497. With 107 more idle refreshes before jumping, the cartridge lands on 2602, takes a hit on 2608 and returns to standing on 2622. The corresponding mGBA frames are 2603, 2610 and 2623. The hero loses one health point. The 130 by 90 crop includes both combatants. All seven samples at 2598, 2601, 2604, 2607, 2609, 2613 and 2615 match within one refresh, including both standing poses before the hit. Damage still registers two refreshes later in GBA RAM. A one-refresh tap of A or B during the last two actor ticks of a descending kick now starts another jump or punch at the first opportunity after landing. The campaign driver waits for a running stride before requesting the jump over the Level 2 obstacle, and avoids tapping A during descent in the tunnel. This avoids queueing a standing jump there. A also queues during the end of hit recovery. This input buffer is a deliberate change. Held buttons do not repeat.

Run `py scripts/batman-robin/check_kick_sweep.py build/batman-robin/candidate/batman-robin.gba` with the original palette to exercise 2574 first-street cases. mGBA restores the same in-memory state before each sweep of input delays. Batman starts at the end of the opening jump tape prefix. Robin starts after the hero and equipment selections and 28 idle refreshes, then repeats the sweep with another 180 idle refreshes to let the slower guard approach. Across 858 cases per starting point, pose 10 appears in 510, 549 and 518 cases respectively. Of these, 222, 0 and 77 also contain damage pose 36. No hero anchor reaches world Y 389 or leaves the display. This check covers the first flat street. The separate comparison above uses a natural hit on both the cartridge and the GBA.

Extend the final Right press of robin-street.txt to 45 frames to test the first visible run. The LCD changes 14 times including the card. All images match in sequence. Three changes appear one refresh early on GBA at original frames 2974, 2986 and 2992. The regression test reports these offsets separately. Later movement, terrain, enemy attacks and full stage progression remain under investigation.

### Street opponents

Run `py scripts/batman-robin/check_guards.py build/batman-robin/candidate/gamecom2gba.exe build/batman-robin/candidate/batman-robin.gba` with the US BIOS and cartridge available. This test obtains fresh Tigerbyte frames and checks the actor IDs in RAM F800. It compares all 200x160 pixels of each distinct LCD update against mGBA and measures the timing separately. Each tape starts from the same cold boot. Wait 70 frames on equipment Start for type 1 or 50 for type 3.

| Tape | Actor order | Samples | LCD updates | Updates one refresh early or late |
|---|---|---:|---:|---:|
| heavy | 1 | 228 | 65 | 3 |
| heavy-throw | 1, 2 | 153 | 58 | 19 |
| patrol-contact | 3 | 158 | 58 | 10 |
| patrol-throw | 3, 1 | 153 | 56 | 20 |
| ranged | 1 | 253 | 78 | 19 |
| lob-avoid | 1 | 155 | 48 | 13 |
| wall | 2 | 133 | 50 | 2 |
| upper-contact | 2 | 233 | 80 | 11 |
| upper-avoid | 2 | 233 | 78 | 8 |
| fourth-lift | 2, 3 | 687 | 213 | 54 |
| balcony-fight | 2, 3 | 1122 | 344 | 97 |
| balcony-throw | 2, 3 | 1072 | 337 | 88 |
| platform-drop | 2 | 243 | 76 | 16 |
| balcony-drop | 2, 3 | 1206 | 368 | 107 |
| street-pickup | 2, 3, 1, 2, 3 | 1848 | 567 | 193 |
| double-jump | 2 | 146 | 49 | 22 |
| roof-get through frame 3606 | 2, 3 | 1152 | 352 | 97 |
| hook-land | 2, 3 | 399 | 130 | 27 |
| edge | 2 | 243 | 79 | 7 |
| upper-jump | 2 | 217 | 70 | 7 |
| life | 2 | 893 | 248 | 65 |
| game-over from 4750 | 2 | 407 | 15 | 0 |
| again from 4750 | 2, 3 | 411 | 22 | 0 |
| street-prop after 4302 | 2, 3, 1 | 384 | 120 | 28 |
| rear-twice after 4686 | 2, 1 | 213 | 57 | 11 |
| rear-evade after 4686 | 2, 1 | 113 | 29 | 1 |

Across 12455 samples in 26 overlapping routes, 3645 of 3647 LCD updates matched pixel for pixel in sequence. Two known differences are described below. There were 925 changes one refresh early or late. In heavy the attack at frame 2593 matches, including the first health loss. The two throw routes award 500 points each and show the next guard. The original slot opens at 26:60D3 with placement bounds at 26:760E. Bank 24:653A reads the difficulty quotas through 26:90AC. The preview also handles the rear spawn and its approach. Other rear attacks, later areas and the complete enemy roster remain open.

Bank 26:68F1 moves type 1 before the distance check at 737C. At a gap of 25 or less, 2 and 3 lead into strike pose 4. At exactly 100, pose 19 prepares a lob. Bank 26:69CD places the object above the hand, 6F87 advances it, and 24:6313 draws it through 26:88B2. The equivalent type 3 close attack uses poses 9 through 11. Bank 20:4B76 compares the hero anchor with the open horizontal interval and tests the two vertical limits independently. With no movement the lob hits twice at LCD frames 2620 and 2709. Hold Left for 26 frames after frame 2579 to avoid the first hit. The player remains at full health and the projectile reaches its fifth pose.

### Vertical movement and street boundaries

The default pair gives the hero a throwing item and a grappling hook. In hook-land, wait until Tigerbyte frame 2443, tap A on game.com (L on GBA) for six frames, release for 20 and use B (R on GBA) for six. Repeat the use after 138 released frames. Bank 21:6229 selects action 28 and effect 9. Bank 28:7101 draws a two-pixel tether up to the top of actions 28 through 30. The GBA uses vertical OBJ strips. Both 26 by 21 background caches update incoming rows as well as columns. The skyline follows half the horizontal displacement and all the vertical movement.

The first lift covers 120 pixels. The camera moves from Y 239 to 183 and the hero lands at world Y 300. The next lift reaches camera Y 95. With no actor blocking horizontal release, poses 31 to 33 travel five pixels per step. The descent alternates 34 and 35 and ends at street Y 389 with the camera at (58,239). The upper-jump tape returns to the first platform. In edge, start moving left after frame 2585. The hero crosses the edge at X 42 and takes a hit from an active strike upon landing. The wall tape holds Left from the initial street pose. Movement stops at X 26 while the running animation continues.

Bank 21 uses pointers 96CB for floors, 96E7 for ceilings and 9703/971F for directional walls. See 6504, 6667, 676F, 67A6 and 68F5 for the crossing tests. The seven additional patrol slots come from 26:8A8E via 24:6557, with bounds from 26:893E. The active 53 hex item graphics use 20:431D and 28:62E4. Further collection routes, special ceiling grabs, complete upper patrol behavior and routes beyond the first platforms remain unverified.

### Upper platform and collectibles

After the first lift, hold Left from frame 2614 for 27 frames in upper-contact or six in upper-avoid. At frame 2639 the patrol at X 78 changes to pose 11. Bank 26:72D7 uses the preceding pose to position the strike. Bank 20:4B76 excludes the horizontal endpoints. X 52 takes one point of damage, turns right and steps back to X 56 after the reaction. X 66 stays at 20 HP. The reverse-facing attack uses a different interval.

Run `py scripts/batman-robin/check_upper.py dist` with the BIOS image. The acceptance suite also uses grayscale and diagnostic colors. From upper-contact.txt replace the retreat with 15 refreshes of Right, five of Right and Jump, 57 of Right and 90 idle. Stay still for the hit or press Right for three more refreshes for a miss.

The first patrol blocks the entire takeoff. With 021B cleared, 21:72C8 takes 72E7 and bypasses the vertical transition at 738D. Batman stays at (70,222) in pose 52 as 0210 counts from four to one. Bank 20:4BC3 expires the pose and 21:7412 selects the record at ROM 045215. The first six-pixel stride consumes the whole distance. The next update reloads 30 through 21:730A. The original starts descending at (76,210) on refresh 2664 and lands at (118,259) on 2685. The previous port landed at X 112. With the new timing all eight descent anchors match. The delay applies to takeoff blocked by a fixed patrol. Later obstruction by an edge guard, walls and ceilings still need independent cartridge comparisons.

After the crossing, 26:72D7 uses the preceding guard pose at X 98 to set the rightward strike interval (106,126). At 2795 the cartridge changes the guard from 10 to 11. Batman at X 122 enters pose 36 and loses one HP. X 126 is excluded by 20:4B76 and leaves him at 20 HP. GBA RAM changes at 2794 in both cases. The first 150 LCD rows match for 13 consecutive distinct views of the apex, descent and landing, then eight distinct views of the hit or nine of the miss. Timing differences reach four refreshes on descent and five around contact. The bottom ten rows contain part of another moving guard on the lower street. The lower strip has its own comparison because its updates occur on a separate timer. Some poses during the approach still differ.

In that lower strip the type 2 guard at F800 reaches X 50 on refresh 2701. The cartridge sets bit 6 of F807 (26:71FE), moves him to X 52 at 2704 and reaches X 68 by 2728. The prior patrol-arc build continued left to 48 and 32. The edge-order build reaches 52 and 68, then X 112 at 2796, with the camera at (0,183) throughout. The test compares position, type and pose at seven samples and all 34 distinct lower-strip updates from 2690 to 2799. Both the hit and miss routes matched every update with a maximum offset of two refreshes on all three acceptance palettes.

The Tigerbyte hook at 24:7063 reads bank 25 at 0028. The call chain for an edge slot is 26:71DA, 20:4967, 24:7063, then the section handler from 25:9100. Section 0 dispatches to 24:7084 and returns 50 and 2360. Section 1 uses 708B (50 to 730), section 2 uses 7092 (340 to 760). Handlers 7099 and 70CB choose subranges by floor and position. At the left boundary 26:71F0 checks the actor's height against 02B8 and 02BA via 77F8. Here the hero is above him, so 71FE sets bit 6. The case where the hero stands farther left at the same height follows a different branch at 71FC. At 24:6F9B, 6FC7 and 6FE1 the two moving guards resume their slot directions when the hero comes within 20 vertical pixels. This also happens when the slots stay in place. At 26:722C neither moving slot turns to follow the hero in mid-patrol. The turn logic adds 976 bytes over patrol-arc. In silent mGBA all 2332 street-prop frames remain identical with 731 changes of the actor counter and 703 visible updates. The previous image fails this test on refresh 2704 at X 48.

The controller tapes now account for the different encounters. In the gallery the rear actor stops at 325 before the stairs. The door check waits for a clear view of both triggers and turns left after the hit from behind. Both 21-refresh door poses still match within one refresh. The shortened vault route switches to crouching attacks at X 1600, waits for the opening guard and reaches the elevator with six HP. Both stops and the 7428-refresh interval from the broken lock to the upper street are unchanged.

On Easy, Batman takes off at X 316 to reproduce the staircase landing. Both heroes reach the gallery on their second-to-last life. On Normal, Robin waits for the guards at the first elevator stop at Y 964 to test Continue. The test compares four complete frames after the restart. On Hard both heroes use ten throws before the elevator. Batman enters the shaft with three lives and three HP. Robin enters with one life and 13 HP, uses Continue at Y 604 and repeats both stops. Both collect the health refill on the middle floor. Batman approaches the plants with two lives and 18 HP. Robin has one life and 19 HP. These are checkpoints for the GBA controller routes. Earlier HP and score values in the research history belong to older routes.

An early kick still interrupts the jump without waiting for the pose timer. On the street-prop tape the extra 116 bytes in the ROM left all 2332 consecutive frames unchanged, with 731 changes of the actor counter and 703 visible updates.

Bank 24:77FA checks actions 23 through 27 against the seven active 21h entries with sprite 53h. Bank 21:75AE supplies inclusive pose bounds. Handler 24:79CE adds five tens through 20:4F4C and increments 02E2. The port tracks the cleared slots, redraws the original score glyphs and triggers sample 7. Other sources of the 02E2 count remain pending.

Run `py scripts/batman-robin/check_pickup.py build/batman-robin/candidate/gamecom2gba.exe build/batman-robin/candidate/batman-robin.gba` for a controlled test. It relocates record 8 at ROM 046CFB + 8 times 7 in a temporary copy and changes the matching GBA coordinates in memory. At Y 381, X 84 awards 50 once on crouching and X 85 awards nothing. The 19 and 21 distinct LCD updates match pixel for pixel. Timing differs by up to three refreshes on contact and two on a miss. The street-pickup route below tests a different item on the unmodified cartridge.

### Balcony route

In fourth-lift, continue from hook-land at frame 2853. Hold Right for 18 frames, use the hook for six, release for 114, use it for six again and wait for 144. The rear slot F808 opens at camera X 50 at frame 2818. It contains type 1 at X 30, facing right (26:61E3 and 26:6256). At X 204 the third lift ends on the balcony at Y 305. The fourth reaches Y 231 where the guard at F810 strikes in pose 4, leaving Batman at 19 HP by frame 3114.

Bank 20:4E3D reads ROM 057CC4 to select the draw order in 020B. Bank 28:6103 inserts actors between scenery passes. The cartridge changes from 4 to 3 to 2 on these landings. Descriptor 6 at ROM 046387 also appears in lists 1 and 2. All three balcony positions share six 32 by 32 OBJ chunks, stored below the tether in VRAM. Caching unchanged OBJ chunks and updating OAM before scrolling removed partial top rows during the fourth ascent. The same 687 samples showed an extra partial frame at 3053 before this change. The final sequence has 213 updates, matching the original through frame 3141. Hardware timing remains untested.

### Balcony combat and descent

From frame 3141, wait 102 frames, hold R for six and release for 120. At frame 3368 Batman stands at world X 214 on the Y 161 platform with 18 HP. At 21:7045 a hook attempt above the minimum anchor at 9CE4 returns to standing. Both balcony combat tapes include the fifth ascent.

- In balcony-fight, wait 84 more frames, press B for six, release for 33, press B for six again and wait 78. The heavy patrol at F817 hits first. Batman has 17 HP. The blows at frames 3464 and 3505 trigger pose 11. At frame 3516 the second stagger expires and the score increases by 500. Poses 12 and 13 move the guard back and down. The sprite disappears by frame 3561.
- In balcony-throw, wait 30 frames after the climb, hold L for six, release for 12 and hold R for six. At frame 3453 the projectile already spans world X 214 to 234 on creation (21:784F). Bank 26:74AF detects contact and 68BC clears the resistance bits. This single hit also earns 500.
- In platform-drop and balcony-drop, hold Down for 12 frames, add A for six and release for 66. Bank 21:627A checks the landing records at 9D00. The marked balcony entry plays poses 96 and 97 before falling from Y 161 to 231. The lower platform drops straight to the street at Y 389.

### First pickup on the unmodified cartridge

Continue from balcony-fight at frame 3576. Hold Right for 294 frames, use the hook for six, release for 228, use it for six again and release for 120. Hold Left for 30 and Down for 42. The first drop starts at X 286. The balcony rails keep their previous draw order until landing. The guard at X 440 drops six pixels per tick after Batman enters the 50-pixel trigger range (26:6980 and 73CD). Bank 24:6F2E exchanges the street slots when Batman returns to within 20 pixels of their anchor height. Bank 26:7105 checks same-height actors within 25 pixels before movement. A waiting guard continues cycling walking poses.

The hit at frame 4077 leaves 16 HP. The next hook lands at X 463 on Y 280. Batman turns left to X 443 and crouches over record 11 at (432,272). At frame 4260 the score is 500 and 02E2 is zero. At frame 4266 the score is 550 and 02E2 is one. The automated test reads both values from Tigerbyte RAM and checks the visible digits and cleared sprite against mGBA.

Bank 20:431D initializes 17 object slots using ROM 046AF9 and 046CFB. Bank 21:7752 cycles the twelve phases at 046C15 when timer 0288 expires. The port displays the rotating rooftop object and the pickups through hardware sprites. Other object interactions and the purpose of the full pickup count still need verification.

The audio test watches cartridge writes to 02C8 and compares them with the GBA effect ID in EWRAM from frame 2400 to 4302. All seven hook commands (2470, 2614, 2872, 2992, 3244, 3871 and 4105) and the pickup (4261) start on the same refresh. Enemy hits at 3114, 3209 and 3370 and the first punch at 3464 start one refresh later on GBA. The second punch at 3505 and the hit at 4077 match. The port now accepts sounds before the next LCD update. These measurements cover command timing only.

### Object response table

In the first street, 02C2 points to 23:8CB6 (ROM 046CB6). Bank 24:7908 indexes three-byte records by object ID. The first two bytes locate a replacement and the third selects a handler through 24:7986. IDs 8 through 14 share 8CF5 and handler 5. Their three-byte records become zero on collection.

The first rotating target at (223,42) has a second replacement at ROM 046CE6. After a hit, 24:794D searches for ID 7 and writes 21h and 52h to its flags and sprite. The initial slot 20h,52h,07h is disabled. Collecting that item at (232,52) invokes 24:79A6, which adds ten to the low five bits of 0208, caps the value at 31 and increments 02E2. Targets 1 and 2 have only one replacement each. Slots 5 and 6 change to 03h,55h through 046CEF and 046CF2. Their second transition is described below.

To exercise the first target, add `--matrix build/batman-robin/run-pose-matrix` to the pickup test after generating the three palettes. The diagnostic copies place IDs 0 and 7 at (74,338) and (83,348). The cartridge stores 57h,24h,00h at 021E before contact. On frame 2455 the punch replaces that record with 81h,1Eh,00h and activates the item at 0230. Bank 28:7097 counts down four frames at 02CA using descriptors at ROM 051132 in reverse order. On frame 2525 the crouch clears 0230, raises the ammunition from 10 to 20 and increments 02E2. A throw alone passes through the same coordinates. Bank 24:77E6 requires the attack flag set at 21:76EF.

From frame 2444 the 40 punch and collection updates and the 28 throw updates match in sequence within two refreshes. The punch path matches in all three palettes. Moving the objects also changes the timing of the earlier patrol animation at frames 2383, 2413 and 2443. The diagnostic comparison starts with the first button input and excludes those earlier differences. The main routes use the untouched cartridge.

### Double jump and rooftop ammunition

Bank 21:7295 reads 22:8DDA. Actions 12 and 52 select the same five-byte continuation. Action 55 starts with 108 pixels of ascent. The second press can start movement between LCD draws. On the first street, press A for six frames from frame 2444, release for ten and press A for nine more. Batman lands on the first platform at Y 300 with camera Y 179 without using equipment.

The roof-get tape starts with balcony-fight. From frame 3577 hold A for six, release for ten and hold A for nine. Wait 75, hold Right for 12, Down for 12, Down and B for six and Down for 78 more. The second jump reaches world Y 1 at the apex. Batman lands on the Y 74 roof at X 214. At X 226 the crouching strike breaks the first rotating target. The original switches records at frame 3701 and awards ten ammunition at frame 3708. A standing punch at X 214 passed above the target.

The cartridge writes FFFB to the vertical camera coordinate at 3606. On the following LCD update the building gives way to unrelated graphics. The port retains the signed camera coordinate for movement and the original unsigned comparison for patrol activation at 26:6748. It displays the scene and actors relative to row zero to avoid reading past the map. This deliberate visual difference begins at frame 3607. At frames 3654, 3695, 3704, 3712 and 3740 the test compares world coordinates, action, ammunition, broken target and collection state with the original. It checks the GBA image at these points against separate hashes of the corrected view. The post-wrap images are excluded from the pixel-match totals above.

## Life loss and Continue

On Normal, leave Batman standing on the first street after the equipment menu. In life.txt the health byte at 02C0 reaches zero on the hit at frame 4467. Bank 24:76F6 checks the subtraction borrow. The next hit at 4565 costs a life. Bank 24:77AF restores 20 HP and decrements 02C1 from three to two. Actions 46 and 47 each last 40 logic ticks. They appear at 4566 and 4683 on the cartridge. Action 47 appears one refresh earlier in mGBA. At 4803 Batman stands up with 90 protection ticks at 02CC. Bank 28:6120 uses bits 3 and 4 of 0112 for visibility. The earlier comparison at 4994 showed a 754-pixel difference. The current test checks the visibility decision against each timer sample and compares the entire LCD with the matching visible or hidden pose throughout all 90 protection ticks.

Bank 24:7E03 packs credits in the high nibble of BF and difficulty in the low nibble. The initial values are 50, 31, 12 and 13 hex. This gives five, three, one and one continues. Bank 2A:60AA restores five, three, three or one lives respectively, clears the score and consumes one credit at 60C4. The preview has been exercised through the prompt on Nightmare. Other difficulties, exhausting all credits, timeout and restarting after scrolling still need separate cartridge comparisons. A scrolled restart allows seven extra refreshes to refill both GBA tile caches while the panel is blank.

In game-over.txt and again.txt select Nightmare, start as Batman and wait for the last life to expire. Checks for these two branches begin at the first complete GAME OVER frame, 4750. Earlier differences on this difficulty include the approach at 2623, the pose at 4654 and an extra LCD update at 4749. The string at 0544EF stays visible for 178 refreshes. At 4928 the prompt uses the border from 2A:658B, text at 0545EF and BIOS service 81 via 20:5239.

- In game-over.txt Right highlights NO and A confirms. The failure image at 4982 uses page 6A at (32,92). Bank 2A:6196 alternates a 151 by 54 overlay from page 69 every 30 refreshes. A starts the horizontal title reveal. The GBA window shows widths of 28, 54, 80, 107, 133, 159, 187 and 200 pixels.
- In again.txt press Right, Left and A. Frame 4983 shows a partial redraw on the cartridge. The GBA displays both scenery layers together and differs by 1432 pixels for that one refresh. The HUD returns at 4984. Masks close from 5044 and reopen through 5134. At 5141 Batman returns in pose 53. The first type 3 guard appears at 5143. Every sampled frame from 4984 through 5160 matched in both image and timing.

The regression checks report the blink and partial redraw separately. These differences remain open.

Run `py scripts/batman-robin/check_blink.py dist/batman-robin.gba` for the first 90 protection ticks. The test delays confirmation on the hero screen by zero through six refreshes. It compares the first GBA head sprite with the cartridge visibility decision at 28:6123 on every tick, indexed by the remaining protection at 02CC. In the previous build (74fa58fd) the seven runs differed on 1, 47, 47, 45, 45, 47 and 48 ticks. The new counts are 1, 1, 1, 1, 3, 0 and 1.

Bank 20:580F advances 0112 and 20:5819 reloads the divider at B4 after ten interrupts. The first draw at 28:6123 usually reads the clock three counts after the guard spawn at 26:60F4. In the previous build (cb176766) the guard used a separate continuous estimate, so his attack could diverge even with a correct draw clock. The current build uses a shared phase for the spawn, initial guard evasion, approach during pose 53 and first-street protection. The cartridge can sample one count earlier during a draw. Later attacks and rooms still use their own timing estimates.

The estimate comes from tracing 28:7ECC at the confirmation cues, 20:4A00 after equipment selection, and 26:60F4 at entry. The 150-refresh Options detour advances the Start cue by 416 counts. On the direct Batman route the three cue samples are 147, 175 and 87 (modulo 256). Committing the hero and equipment selections generally moves the sample in steps of four. The port rounds this clock to four counts and then applies the ten-count street divider. The estimate uses 786/256 counts per extra settled hero refresh and 787/256 for equipment outside the sampled sound. With 400 extra refreshes, the two screens add about 1240 and 1230 counts respectively on the cartridge.

The same test includes waits of 7, 10, 15, 20, 25, 30 and 40 extra refreshes. The current build differs on 0, 0, 47, 0, 2, 0 and 0 ticks respectively. All fourteen waits together differ on 57 of 1260 ticks. A guard's lob can take the first OBJ slot. The test looks for the three idle sprite tiles in sequence starting in either of the first two slots. This avoids counting a foreground projectile as a missing hero.

Use `py scripts/batman-robin/check_blink.py dist/batman-robin.gba --sweep` to vary the wait in life.txt from 100 through 200 refreshes. The sweep compares 26:60F4 and the actor at F800 with the timer and first guard at the reveal in mGBA. The previous image (cb176766) matched the timer exactly in zero of 101 trials and the guard in 89. The revised estimates matched the timer in 85 and the guard in 98. The actor differs at waits of 114, 115 and 166 refreshes.

The sweep also logs the three confirmations at 28:7ECC and the equipment exit at 20:4A00. Let C be 0112 at the exit and D be the divider B4 decremented by 20:5819. In all 101 cartridge traces the first 26:60F4 read equals (C - 1 - ((11 - D) mod 10)) mod 256. All ten divider values occurred. At waits of 114, 115 and 166 the exit pairs are (3,6), (7,2) and (164,5). They predict 253, 253 and 157. The corresponding port estimates are 7, 7 and 167. The menu timing cannot be recovered exactly by rounding a linear delay. At 152 and 153 refreshes the cartridge exit clock goes from 128 to 127 and the divider from 1 to 2, moving the spawn clock backwards from 127 to 117. These measurements cover the direct Batman route with default equipment.

#### Input sampling at the equipment menu

The hero selection loop calls 28:7E14 at 77DB. The equipment loop calls it at 7B07. Both read BIOS service 2F at 20:5073. The service table at 3DA4 points to 22C2, which selects BIOS bank 5 and calls 43CA. The handler reads the queue between B8 and BA, wrapping at 0150. The scan at 441A consumes BD bit 3. The interrupt at 20:57D7 sets that bit every four timer events through B5. This divider is independent of the ten-event B4 divider. At 28:7E33 the same key as the previous sample clears 0224. At 28:7CD9 the equipment list is drawn again. The row check at 7DB5 branches to 7DD4 on the selected row and checks for Start there. The number of redraws between two button presses can vary. For example, waiting 113 and 114 refreshes on Batman gives 151 and 149 equipment polls. The equipment confirmation timer moves from 131 to 127.

The guard test compiles Tigerbyte once per invocation and starts a fresh process for every input tape. Use `py scripts/batman-robin/check_blink.py dist/batman-robin.gba --menus` for the extended comparison. Times are additional refreshes relative to the 100, 35 and 25 waits in life.txt. The last row uses a fixed random seed of 7D8B hex. The guard decision uses the thresholds 80 and 160 at 26:60FD and 6102 with the rear slot empty. The table counts mismatches against the cartridge. The baseline is 922cf409.

| Extra wait | Runs | Previous timer | Revised timer | Previous guard | Revised guard |
| --- | ---: | ---: | ---: | ---: | ---: |
| Batman 0 to 100 | 101 | 16 | 16 | 3 | 3 |
| Batman 101 to 200 | 100 | 21 | 21 | 1 | 1 |
| First item 0 to 180 by 3 | 61 | 23 | 23 | 3 | 3 |
| Start 0 to 200 | 201 | 147 | 139 | 21 | 19 |
| Start 210 to 500 by 10 | 30 | 25 | 13 | 2 | 1 |
| Batman 100 and Start 0 to 195 by 5 | 40 | 16 | 19 | 3 | 4 |
| Batman 0 to 200 and Start 0 to 300 | 120 | 65 | 59 | 12 | 11 |
| Total | 653 | 313 | 290 | 45 | 42 |

The revised estimate subtracts one counter tick per 64 updates on Start outside the confirmation sound. It does not change button acceptance. The estimate still misses the original phase after some input histories. With 100 extra refreshes on Batman and 165 on Start the previous build selected the right guard and the revised build does not. A larger correction of 23 counts per 256 updates helped short waits but predicted eight wrong guards across the 30 long waits. That model was discarded.

The equipment exit formula above held for all 653 cold boots. The test now checks it on every route. With 13, 14 and 15 extra hero refreshes, the hero cue reads 215, 219 and 223. The equipment cue reads 131, 127 and 131, then 20:4A00 reads 7, 3 and 7. All three give the same guard timer of 253. Raising the settled hero rate from 786 to 790 units per refresh in a model of these observations increased misses from 16 to 23 in the first 101 trials, despite improving the next 100 from 21 to 13. The candidate retains the existing estimator.

The ROM grew from 3250032 to 3250744 bytes. From the first reveal (mGBA refresh 687) to the end of street-prop.txt both images produced the same 2332 consecutive game-area frames, 703 visible changes and 731 counter changes.

The Options tests compare both heroes on all four difficulties. The first guard matches in all eight runs. With a change to Easy, Hard or Nightmare the spawn sample also matches. When leaving Options on Normal without changing the setting the port reads 31 and 129 versus 41 and 139. On Nightmare Robin's seven crouch decisions agree with the cartridge, including the first damage to the guard at refresh 227 of that sequence.

#### Repeated character selection

Run `py scripts/batman-robin/check_blink.py dist/batman-robin.gba --switches`. Wait 100, 110, 120, 130, 140 or 170 refreshes before changing hero zero through five times. Each change uses five refreshes held and 190 released. Run both the default and alternate throw loadouts. On the first scroll the GBA estimates 791/256 counts per unsettled refresh. Subsequent scrolls use 786/256 like the settled selection. At wait 120 with three changes the default and alternate spawn readings now match 25 and 229 instead of 35 and 239. The alternate guard's first decision at 26:6B54 changes from 133 to 123, below the threshold of 128.

Across these 72 inputs the number of incorrect guard types fell from 8 to 7, and the number of inaccurate spawn readings from 47 to 45. Total absolute distance on the 8-bit clock increased from 680 to 690 counts. The sample is still an estimate. The improvement on the Robin throw route does not apply to all menu histories.

The direct-route divider formula has a limit. With 140 refreshes and three changes on default equipment, 20:4A00 reads 96 and B4 reads 1. Counting calls to 20:5819 gives 501 interrupts up to 26:60F4, which reads 85 instead of the formula's 95. The test checks the actual interrupt count, divider and clock at entry for every route. The separate direct-route assertion remains in place.

#### First street redraw after YES

Run `py scripts/batman-robin/measure_restart.py dist` for the Nightmare route with nine delays before the final A in again.txt. The script compares the first change in mGBA with the Tigerbyte refresh containing the first page 66 transfer. After 2A:60C9 reloads the room, 28:671F draws the skyline and 28:620B processes the decoration lists. The LCD can refresh partway through those transfers. In the baseline case the first transfer begins at cycle 54997. Frame 4983 ends after the decoration at ROM 046183. Compositing the remaining seven records at 046367, 0461A1, 0462DA, 0462E1, 0462E8, 0462F8 and 046387 in order over the captured frame reduces the difference to 1120, 1039, 822, 607, 168, 70 and finally zero pixels. These records account for the difference without changing the camera or hero.

| Extra refreshes before A | First cartridge redraw | First GBA redraw | DMA transfers in first refresh | First-frame pixel differences | Complete cartridge view | Matching GBA view |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 4983 | 4983 | 19 | 1432 | 4984 | 4984 |
| 1 | 4983 | 4984 | 19 | 1432 | 4984 | 4985 |
| 2 | 4984 | 4985 | 7 | 4240 | 4985 | 4986 |
| 3 | 4986 | 4986 | 54 | 2578 | 4987 | 4987 |
| 4 | 4987 | 4987 | 37 | 1375 | 4988 | 4988 |
| 7 | 4989 | 4990 | 21 | 1120 | 4990 | 4991 |
| 10 | 4993 | 4993 | 37 | 1375 | 4994 | 4994 |
| 20 | 5002 | 5003 | 4 | 14336 | 5004 | 5004 |
| 30 | 5013 | 5013 | 27 | 607 | 5014 | 5014 |

All nine complete views match within one refresh. A fixed list of hidden decorations would only match a subset of the partial views. The 20-refresh delay spans three display updates on the cartridge.

### Continue destinations

Bank 2A:60AA decrements the credit count, restores 20 health and 5, 3, 3 or 1 lives by difficulty and clears the score. Remaining throws survive the first street restart. The flags at 20:4959 are read by 20:494A **before** remapping C8 through 2A:60CC. Bit 5 selects the stage card at 2A:62BA. D2 bit 7 prevents the usual section increment.

| Section before loss | Section at restart | Route |
| --- | --- | --- |
| 0, 1, 2, 4, 6, 7 | Same | Resume the scene directly |
| 3 | 3 | Level 1 Stage 2 card and equipment |
| 5 | 5 | Level 2 Stage 1 card, hero and equipment |
| 8 | 8 | Level 2 Stage 2 card and boss room |
| 9, 10, 11 | 9 | Level 3 card and hero, with room state retained separately |
| 12, 13 | 12 | Level 4 Stage 1 card, hero and equipment |

Run `py scripts/batman-robin/check_continue.py build/batman-robin/candidate --matrix build/batman-robin/run-pose-matrix`. On Nightmare the first street loss and YES selection use again.txt. The diagnostic sets the section and three throws before the restart handler on both machines. It checks score, health, lives, section, ammunition and the complete 200 by 160 image at cartridge frame 5150. It also checks the first and last complete card frames. These are 5091 to 5239 for section 3, 5090 to 5237 for 5, 5090 to 5248 for 8, 5087 to 5235 for 9 through 11 and 5090 to 5236 for 12 and 13. This isolates routing. It does not simulate losing every fight.

Add `--room` for the separate Normal first-person test. It uses the shortened boss route and sets health and lives to one on entering the room. An enemy deals the last hit. The cartridge shows GAME OVER at 4429 and the prompt at 4609. YES restores 20 health and three lives at 4996. At 5305 hero confirmation advances D5 from 2 to 3 while C8 remains 9. Bank 2A:78BF selects the yard. E8 and E9 still hold 12 and 210. The earlier Tigerbyte replay retained EB = 4. The revised yard test applies the position reset described in the Level 3 scenery audit. The test checks the prompt, card, hero and 30 complete LCD changes including the HUD from 5400 through 5582 and 5608 through 5628. Losses in the two later yards still need their own full replays.

#### First-person attack timing

The original increments FF once per input pass at 2A:666E and again at timer expiry at 669F. Initialization at 704B clears it. The loop at 6DD2 stops at FE, so FF survives the card and the next room. In the stationary Normal trace FF reaches 132 after wrapping once by the first hit at tick 84. Three more polls leave 135 at GAME OVER. It stays there through the second hero selection. At 693A the left guard enters pose 11 when FF exceeds 224 and his X is at least the camera X. The other guard checks FF at 6A1A. At 6AAB the low bit selects Y 45 or 85, and at 6B12 it selects X 117 or 184 for the center enemy in the first yard.

On the cartridge at frame 5460 FF is 244, the left guard is at X 65 and 0310 changes to 11. At 5511 his pose reaches 13, calling 7CFB and reducing health from 20 to 19. At 5608 the center guard reaches pose 12 and reduces health to 18. The GBA uses a fixed-point estimate of poll frequency, including the long interval at tick 19 and slower polling during the damage flash. Both machines enter the first attack at tick 24. Damage follows at ticks 40 and 72, within three refreshes of the reference. Exact FF values during motion and throws remain unverified.

Bank 2A:7ACB and 7B82 use the entire E8 and E9 bytes as offsets from 6D7C and 6D93. The converter reads the additional 188 bytes reachable from these offsets. For E9 = D8 the data selects sprite 8, visible at the left edge from 5534. For E9 = DA it returns 50 hex, outside the 26 sprite definitions. Tigerbyte displays noise from 5583 through 5607. The GBA skips invalid descriptors. Those 25 frames remain a known difference and need confirmation on original hardware.

### Music during transitions

Bank 2A:6490 normally chooses track 2 for even sections and 3 for odd sections. Section 9 calls 20:4436 and 2A:6628 instead and keeps track 1 from hero selection. The campaign test checks the sequence of music IDs against the section and menu transitions derived from cartridge byte 02CB, including track 3 on the second street of Level 1 and in the final fight, and track 5 at the ending. Sound Test compares the opening of each track separately. The ID check does not verify complete loops or every effect.

## Street objects and rear attacks

Bank 21:76EF accumulates signed deltas to form the attack rectangle at 028A. Batman's first standing strike at (70,350) covers X 70 through 90 and Y 329 through 339. The fourth delta measures height from the top of the rectangle. Both actors and breakable objects now use these bounds. Diagnostic copies move ID 5 or 6 to X 74 at its original height. The punch connects at Y 335 and misses at Y 342. A crouching strike connects at Y 342. The three comparisons in check_pickup.py matched 27, 29 and 29 changes within two refreshes respectively.

The street-prop tape continues street-pickup on the unchanged cartridge. Hold Right for 150 refreshes, Down for nine, then Down and A for six. Release for 36 and hold Right for 39. On the way down, group 23:82AB disappears at camera Y 204. The two decorations extend to Y 212. Bank 28:6B28 tests the group first, so the GBA draws those decorations as separate objects. The rear guard also stops testing patrols once they leave the active window used by 26:6710 and 7105.

At X 567 strike four times with B, holding for six refreshes and releasing for 33 between attacks. The guard staggers at 4554 and 4593. The second blow raises the score from 550 to 1050 at 4606. Only the third strike changes object 5. RAM 022A goes from 11 0E 05 to 03 55 05 at 4632. There is no spark because flag 40h is clear. Bank 21:77AC follows the pair at ROM 046C8E when the shared animation timer rolls over. The record becomes 01 54 05 at 4665. ID 6 uses the pair at 046C94.

The rear guard begins its wind-up at X 467, exactly 100 pixels behind Batman. Bank 26:6A03 starts pose 6 at (487,298) in FA24. The 8888 dispatch table selects 6FB9, 6FC3 and 6FCD to move the object right. Its anchor reaches (507,278), (527,288), (547,318) and (567,348). The attack record at F95A has direction 03h. In rear-twice the two hits at 4752 and 4841 reduce HP from 16 to 14 and turn Batman left. In rear-evade hold Down for 45 refreshes starting at 4729. The object passes overhead and expires at 4764. HP stays at 16.

## Street limits and exit

Bank 24:6518 reads the boundaries 800, 2300 and FFFFh at ROM 045E80. Bank 24:653A reads two counters at ROM 04B0C8. Each starts at 20, 25, 30 or 35 according to difficulty. The defeat handler at 26:6C8E decrements EA first. EB only counts defeats at X 800 or farther once EA is zero. Each completed counter advances D3 and sets bit 1 of D2. Bank 28:6F69 tests bit 0 of D1 to blink the 33 by 14 GO sprite at (160,80). Bank 24:7232 clears the prompt when the hero reaches the boundary. More guards can still enter while GO is visible.

Bank 20:4E18 compares the previous camera position with the current boundary minus 200. One final stride can therefore carry the camera to 602. The hero keeps running in place there. In check_pickup.py two temporary cartridge and GBA copies isolate the first boundary at 202 and the first quota at one defeat. The camera test matched 49 LCD changes and the prompt test matched 199 within two refreshes. The latter also passed with grayscale and diagnostic colors.

Run `py scripts/batman-robin/check_exit.py` for the **cartridge-only** Normal route. It enters the original 30-life code (C, Left, Down, B, Right) in the menu and uses ordinary gameplay inputs. The equivalent GBA sequence starts on Exit as described under [Controls](#controls). At 22743 Batman is at X 732 with GO flashing. At 23253 he is at X 806 with the flag cleared. At 38043 both counters are empty and GO is active again.

At frame 40590, X 2290, bank 24:72DA disables 0248 and enables 024B. The cover moves from (2314,376) to (2278,357). At 40605 the second prompt clears. Batman runs off the floor at X 2332 without pressing Down. From 40681 the anchor descends through Y 348, 354, 360, 366, 376 and 396 at three-refresh intervals. Bank 21:7AA8 checks the record at ROM 045B69 for X 2313 through 2390 and Y at least 390. BE becomes 4 at 40696.

The bat-shaped wipe starts changing the LCD at 40756. At step seven, frame 40801, bank 2A:6280 advances C8 to 1 and selects the next scene through 2A:6385. At 40854 the LCD briefly clears and control returns at (70,109) with counters 9 and 0. The next street section is visible at 40855. The GBA Easy route reaches the shaft from a cold boot. The cover movement still needs a frame comparison against the same approach on the original.

### Tunnel preview

At 40684 the tape presses D on game.com (B on GBA). This switches from falling pose 54 to aerial strike 10. Bank 21:6D16 adds any excess below the bottom of the LCD to the descent. The next step uses the height of the new pose. On a separate run holding Right without attacking, Y instead follows 348, 354, 366, 390 and the transition begins at 40690. Both sequences were reproduced with the GBA exit moved near the start.

Bank 28:64AD draws the 800 by 160 tunnel using the end caps and 40-pixel spans on page 7F. The five lists at 23:8885 use descriptors at 23:8A95. The GBA keeps the deduplicated tiles in VRAM and updates BG2 map columns while scrolling. BG1 overlays the four mirrored quadrants from 28:7146, above the actors and below the HUD. BG3 carries the wipe. No LCD captures are used as artwork. Bank 24:6586 installs three patrols from ROM 04AAF6. Bank 26:62EB dispatches them through 67DC and 6CF3. Their two poses start at 26:887A. Their horizontal limits come from 26:8996.

Run `py scripts/batman-robin/check_exit.py --candidate build/batman-robin/candidate --matrix build/batman-robin/run-pose-matrix` after generating the palette matrix. The original runs through both street quotas. The diagnostic GBA copy moves the gap to X 89 and the trigger to X 76 through 110. It checks all six falling anchors and actions, selected palette membership for 132 refreshes and the cleared LCD at 40854. The 33 consecutive running frames through 40887 matched except for 117 pixels in the different lives, health, ammunition and score fields. This includes the first small patrol at (100,139) and its two-pixel steps. Original, grayscale and diagnostic runs gave the same result.

Add `--street` to the same command for a separate, unmodified mGBA run. It cold boots, selects Easy in Options, chooses Batman and default equipment and uses only GBA button inputs. The driver reads enemy positions to decide which way to turn and when to strike. After both 20-opponent counters run down it crosses the shaft, clears seven tunnel opponents, jumps through the ceiling gap and climbs the stairs. After the interior fight it confirms equipment and runs right. All three palettes reached X 132 in Stage 2 with 36500 points and three lives. This is a GBA reachability check. The original Normal replay uses different inputs.

The port deliberately omits stale street sprites during the tunnel reveal. At 2A:62B8 the section changes before the patrol records are initialized. At 24:6272 the renderer visits F810, F817 and F81E. In this replay their IDs are 7, 1 and 0. Bank 24:6488 selects the tunnel table at 25:887A. At 24:639C the renderer indexes it by the byte offset 7 * (ID - 1). ID 7 points into unrelated data at ROM 4A8A4, yielding a 111 by 215 rectangle on page 6F. Clipping leaves 111 by 70 pixels at (11,90). ID 1 leaves a mirrored 3 by 7 fragment at (197,126) on page 73. Both disappear at the patrol reset.

The test checks every frame from 40812 through 40853 against the unmodified cartridge. The seven steps differ by 0, 5, 147, 360, 1076, 1468 and 1884 pixels. The default route also repeats the cartridge run with a Tigerbyte hook at 24:63B6. It substitutes blank pages 3E and 3F for those two draws while retaining clipping and DMA timing. All 42 frames then match exactly. Clearing the actor IDs instead shortens the reveal by one refresh. The closing street view has different scenery in the shortened GBA test. Continue restarts in the tunnel. The later tunnel fights still need comparison.

### First tunnel contact

Run `py scripts/batman-robin/check_tunnel.py --candidate build/batman-robin/candidate --matrix build/batman-robin/run-pose-matrix`. From the Normal street route hold Right without attacking from 40855 through 41040. The GBA test relocates the street exit in memory and waits 25 extra refreshes at the menu so the two runs sample the same timer at the walk transition. This isolates combat from the accumulated timer drift on the longer route.

Bank 26:60F4 selects guard type 2 using 0112. After slow poses 1 through 4, 26:6B54 samples 0112 again. The value 137 selects fast pose 5. Using the separate game counter here sent the guard to pose 11 too soon. At X 170 the guard strikes Batman at X 138, Y 107. The guard enters pose 11 and Batman enters 36. Health falls from 17 to 16 on the cartridge at 40956 and from 20 to 19 in mGBA one refresh later. At 24:6272 the low patrol passes in front of the guard. Reversing their GBA sprite priority fixed the overlap at (160,136). Across the 186 refreshes all 57 distinct updates match in order outside the variable HUD fields on all three palettes. Fourteen updates arrive one refresh later. This does not establish synchronization of later random choices.

### Interior and stairs

On the unmodified cartridge the second counter reaches zero before entering the tunnel. Defeat nine more opponents on Normal. At 48294 the tunnel prompt is on. The exit record at 22:9B73 describes an upward crossing, X 700 through 738 and Y at most 13, checked by 21:7AF2. In check_exit.py Batman reaches the platform at (752,44) on frame 50331. Move left for 45 refreshes, release for 12, press A on GBA for six, release for 12 and press A again for six. At (720,7) on 50409 the transition begins. The cartridge can scroll above zero on this jump. The preview keeps the top of the tunnel in view.

For the fill service, run `py analysis/batman-robin/banks.py --bios` and import service.bin at 2000 using the same processor and script as the cartridge. The US external BIOS is checked by SHA-1 before pages 2 and 5 are extracted. Bank 28:648E and 6493 select the room and gallery lists. Both call 20:5000 with page 1E, source (136,130) and dimensions 100 by 100. BIOS 20F1 dispatches service 1C through 3D90 and the pointer at 3DDC. At 3456 it maps page 5 and calls 5D50. This loop uses registers 82 through 85 for the destination and extent. The source rectangle contains 5000 pixels each of shades 0 and 1 in a checkerboard with period two in both axes. The converter marks exposed fill with two separate palette indices. On each scroll the GBA copies the first two selected shades into those entries in screen order. The room map uses horizontal and vertical hardware flips to fit the 1024-tile limit. The gallery streams its own tiles. Run `py scripts/batman-robin/check_dither.py` for three diagnostic Tigerbyte boots. Shift both the world and camera X of the relocated running jump by zero, one and two pixels. On refresh 2480 the viewport registers 82 through 85 are (0,0,200,160) each time. Align the captures by world coordinate and compare complete 4 by 4 checkerboard windows below the HUD. A one-pixel shift reverses 3913 of 5462 windows. A two-pixel shift reverses none of 5450. This distinguishes the screen-relative fill from patterns attached to the scenery. The GBA gallery fixture in check_exit.py has a camera origin of (220,238) at 4270 through 4272 with the hero at (352,348). On the unmodified cartridge the LCD displays the same step on refreshes 61502 through 61504. The memory location holding the camera Y already contains 239 on 61502. The gallery test compares rows 30 through 79 across the full width for nine GBA refreshes starting at 4267, using the three consecutive views at 61499, 61502 and 61505. The strip stays above the combatants. In a separate comparison against the previous build only three of 10747 gallery frames changed. Each had 9439 changed pixels, of which 9418 now match the full cartridge route. The remaining differences include the HUD. The shortened route and the cartridge route enter this room with different combat histories.

At 50513, 2A:6428 initializes section 2. At 50566, 2A:646F returns control with ten defeats required on Normal. Bank 28:648E repeats a 100 by 100 pattern from page 1E. Bank 28:6937 reads ten-byte rectangles through 29:8000. Bank 28:620B then draws five scenery lists through 29:9A97. The GBA uses a shared tile dictionary for the 800 by 400 room on BG2. The first redraw shows only the base layer and the first decoration. Cabinets, Batman and the HUD appear next, followed by the nearest patrol. The diagnostic GBA copy moves the upper exit to X 60 through 130. The 144 refreshes from 50566 through 50709 match after excluding the lives, ammunition and score fields. This test begins with different section timers and counters on the two machines.

Run the same check_exit.py command again with `--stairs`. At 50622 throw with R for six refreshes, wait for 42 and hold Right. The first guard falls, the screen scrolls and Batman climbs from X 194 to 322. The diagonal is defined by the record at 22:9BC5 through 22:9F44. Bank 21:69DA computes the floor as 389 minus the distance from X 194. The floor ends at 261. Bank 26:62FF updates F810 before the three slots beginning at F8CD. When the two guards above the landing meet, 26:7105 turns the second one around. From 50619 through 51071 the route contains 148 distinct updates. The comparison masks the variable HUD digits and checks the rest of the LCD. All 148 updates matched in order for original, grayscale and diagnostic palettes. Of those, 67 arrived one refresh early or late.

At 51072 the next guard type can differ because 26:60F4 samples 0112 and the GBA diagnostic route skips most of the previous sections. The clipped stair pass has been checked through the first landing. Later sections describe the campaign and separate comparisons for these transitions.

### Level 1 Stage 2 entrance

Bank 21:7B3C reads the exit at 22:9B7D. The hero crosses X 690 between Y 141 and 259. On the original 30-life route the transition starts at 60049. Bank 2A:6280 advances C8 to 3 and 2A:6332 selects the two BIOS strings from 2A:6553 and 2A:656F. The complete card appears at 60154. At 60304 the game returns to the equipment screen with both slots clear. Up selects Start and A confirms. The selection flashes at 60445, 60460 and 60474. The six visible mask steps run from 60501 through 60540. After a clear at 60541 the hero icon and tens digit appear one refresh before the rest of the HUD. Lives, health and score carry over. Default ammunition returns to ten.

Bank 28:6493 selects the rectangle list at 29:8425. The 3200 by 400 map also uses the five decoration lists at 23:8D8E and their descriptors at 23:9513. Two groups follow the descriptor array. BG2 streams new rows and columns of a 26 by 21 visible tile area. Bank 26:762F varies enemy insertion with the floor. The remaining Stage 2 pickups, upper hazards and music transitions still need verification or implementation.

Add `--stage2` to the check_exit.py command above. The original plays through all three sections. The disposable GBA copy also moves the third exit to X 80 on the lower floor. Compare 362 refreshes from the title through the first HUD draw, omitting 27 extra idle refreshes on the original equipment screen. Compare the next 25 distinct updates through 60684 with the lives, health and score fields excluded. Original, grayscale and diagnostic palettes matched all 362 frames and all 25 updates. Eleven updates arrived one refresh early. The separate `--street` test reaches this scene from a cold boot on the unchanged GBA image. A full input-matched combat comparison remains open.

Use `--throws` instead of `--stage2` to hold Right from 60544 to 60588, throw for six refreshes, run for 42 and repeat. C2 keeps bit 6 set from the interior exit through the card and equipment screen. At 20:418A the original generates no new direction press until release, so Batman stays at X 70. After the first throw 0210 counts down through 4, 3, 2 and 1 while Batman stands. Running resumes at X 72. At 26:60F4 the cartridge samples 0112 to choose type 3 and then type 2. The diagnostic route waits in Equipment to obtain the same two choices. The GBA still approximates this free-running clock. All three palettes matched 46 distinct LCD updates through 60729 with five one-refresh offsets outside variable HUD fields.

The longer approach repeats the same throw sequence five times and then uses the street attack pattern. Positions diverge after the second throw. At 61083 the cartridge reaches X 260 with 21 opponents remaining. It enters the first staircase near X 352, reaches the second staircase at X 476 and arrives at X 578 on the upper floor at 61983. The first mobile opponent there has an anchor at Y 239. Full combat and background comparison on this path remains open.

### Lower gallery and control panel

Bank 24:65B3 installs ten type 1 patrols from 26:8B27 and seven type 3 patrols from 26:8B5A. Bank 26:6316 updates the heavy group first. The limits begin at 26:89D2. Bank 20:431D reads 23:8B3B to initialize 23 active object records. The restroom signs use a single transparent draw at 28:6C29. Applying the adjacent mask page erased the sign on the second door. Comparing the relocated doorway against frame 71443 in the stock Tigerbyte run caught the 4 by 12 pixel difference.

The stock Tigerbyte run stops scrolling left when the player reaches LCD X 50. At frame 69208 a trace of 21:643A shows FFFE + 0562 = 0560. The LT branch at 643D skips the store at 643F. Tigerbyte sets signed overflow even though the operands have opposite signs. The [MAME SM8500 OP_ADD16 implementation](https://github.com/mamedev/mame/blob/master/src/devices/cpu/sm8500/sm85ops.h#L224-L231) uses the same overflow expression. Neither implementation establishes the behavior of physical game.com hardware. The GBA port allows left scrolling across this boundary.

Run `check_exit.py` with `--gallery` plus the candidate and matrix paths for a separate diagnostic replay. It compiles a private Tigerbyte CPU copy that clears overflow only at 21:643A for section 3. The installed emulator and cartridge remain unchanged. Other replays use the stock CPU by default. From X 1510 descend to the lower floor and return left. At 72039 Batman is facing left at (702,348). The console bounds at 24:7ACA are X 676 through 692 and Y 324 through 336. Bank 24:7A1F checks the strike rectangles and increments 029B. At nine hits the door remains active. Hit ten clears 0260 and 0254, enables the four fire records at 024E, 0251, 025A and 025D and advances D3. EA falls from 11 to zero while EB stays at 25. The first quota can also enable 0254 at 26:6CC2, but 0254 is already active on entry.

Bank 24:6606 initially disables F841 and F848. On the lower return route, 26:6341 activates F848 at X 1408 (68720) and F841 at X 1360 (68821). The Y threshold is 320. Each starts in pose 30 for seven ticks. The write at 26:66D5 leaves the adjacent sign active. The diagnostic replay tests both poses, the door bits, and two unobstructed 24 by 97 and 28 by 97 crops. Other enemies overlap different parts of the scene on the two machines.

In a GBA copy with Stage 1 shortened, the Stage 2 geometry and encounters are unchanged. Walk and throw, climb both flights, jump across the upper floor and descend on the right. Return left and attack the panel. This route loses one life at three hits. Face left again and finish the ten hits. Walk through the opening and fight on the right. The diagnostic original reaches X 1616 at 74303 and X 1706 at 74973 with EB dropping from 25 to 24. The GBA route also passes X 1621 and reduces EB on all three palettes. Combat timing and health differ.

A separate GBA fixture moves the panel and nearby map columns left by 648 pixels. It uses repeated B presses for a faster combo and checks all counts, the gate flag and three consecutive flame patterns in a 68 by 26 pixel region. This checks the mechanism separately from combat, timing and full-route reachability. The full campaign tests below cover progress beyond this gate.

### Vault and Level 2

Run `py scripts/batman-robin/check_vault.py build/batman-robin/candidate --matrix build/batman-robin/city-matrix` after generating that palette matrix. The GBA test shortens Stage 1. Starting at the Level 1 Stage 2 card it uses the normal map, encounters and quotas. It reads actor coordinates from mGBA to steer with the D-pad and B in the vault. No RAM writes are used on GBA. This is separate from the unmodified Easy Stage 1 run.

On the cartridge, 21:7AA8 reads 22:9B87 and accepts X 3146 through 3190 with Y at least 395. The long Tigerbyte route lost the last life before reaching the shaft. To isolate the next room the vault test uses a private CPU build. At the first section 0 fall check it sets C8 to 3 and the anchor to (3152,396). All later actions use ordinary inputs. One run waits 36 frames before the jump. Another uses the cartridge's 30-life code first. Neither test establishes uninterrupted completion of Level 1 on game.com.

Bank 28:6447 builds the room from 29:8984. Bank 24:661D clears both pairs of enemy slots and 26:63A2 fills the vacant sides. The anchors start at (230,51) and (40,51) and descend six pixels per update to Y 120. The limit at 26:9138 is 16, 20, 25 or 30 arrivals depending on difficulty. After the last arrival either vacant side can enable GO. Bank 24:77FA then allows hits on the lock. The cartridge diagnostic records lock IDs 3, 4, 5, 6, 7, 8 and 2, the open door at 10902 and transition at 10910. The GBA test checks 20 arrivals and all six lock hits on Normal. Attack timing and remaining health differ.

With the direction released at 10910, the complete LEVEL 2 / STAGE 1 card is visible from 11016 through 11164. The hero selector starts at 11165. The new route compares all 375 consecutive LCD frames through 11390, plus 21 distinct vault views below the HUD in the first run. On the first Level 2 street screen at 11585 it excludes variable HUD fields only. These checks passed on all three palettes. The selector uses the original artwork and the card uses the external US BIOS font. Loading the two street layers under the wipe previously exposed bezel colors for three refreshes. The new test checks all interior pixels throughout that transition.

The second street reuses the skyline for the first 800 pixels. The foreground comes from 29:90CF. The rail at 29:914C covers the patrol above the entrance. Bank 24:6632 sets up eight heavy and six light patrols. Bank 26:646C activates the three hidden guards at X 850, 1040 and 1250. The street can be crossed with regular controls after a shortened Stage 1. Patrol timing still needs comparison.

#### Level 2 score pickups

At 20:431D the slot tables at ROM 046B8B and 046BC5 select active flag 21 hex for IDs 4 through 18 on the lower street and 1 through 11 on the upper street. The two nine by seven images have identical descriptors. Bank 24:77FA tests the crouching poses 23 through 27. The overlap test at 24:7888 includes touching edges. Entries 053A64 through 053A8E and 04FE41 through 04FE5F all select response 5 and a cleared slot. At 24:7943 the cartridge requests sample 7. At 24:79CE it adds 50 points and increments 02E2. The GBA tracks each collected slot until area initialization. The effect fires when the pickup is accepted, so an attack that supersedes a pending Down input cannot play a false pickup sound. The purpose of the cumulative 02E2 count is unconfirmed. Lower street ID 12 at (63,549) is below the 400-pixel map. Its use is unconfirmed. Upper IDs 12 through 14 have flag 20 hex and start inactive.

Use `check_vault.py` with `--token 5` or `--token 7`. After the shortened approach, both fixtures position the hero ten pixels left of the object. The GBA probe also matches the starting score. Walk right for six refreshes and hold Down for 26. The cartridge clears lower slot 8 at 11626 and upper slot 2 at 2820. The score changes from 9500 to 9550 and from 0 to 50. Both fixtures check command 7, the collection bit, a single award and the eight HUD digits. The comparison covers all 306 and 305 opaque glyph pixels, respectively. It omits the scenery behind the transparent portions because the diagnostic camera move does not rebuild the whole background.

#### Conditional items on the upper street

The three initially inactive entries at 0242, 0245 and 0248 have responses 1, 2 and 3 at ROM 04FE62, 04FE65 and 04FE68. Response 1 grants ten throws. No activation of upper slot 12 at (1683,245) has been confirmed. It stays inactive. At 26:6CBF and 26:6CD1 the last defeat of each quota increments D3. At 24:752D, D3 = 1 enables slot 13 at (3283,251). At 24:750D, D3 = 2 and an empty FA41 enable slot 14 at (2311,253). These flags persist after GO disappears. FA41 starts with pose 4 at 24:66B7 even before the camera reaches the plants. On the GBA build, both rewards are reachable from cold boot without any memory changes. The cartridge comparisons use the isolated scenes below.

Use `--reward 1` or `--reward 2` with the vault test. Both diagnostics place the hero on floor 271 with 8 health and three lives. They set the corresponding quota state and the second fixture also clears the second plant. No item flags are forced. With the first fixture, 24:79A2 calls 20:48EC to refill health to 20 at cartridge refresh 2822. With the second fixture, 24:7997 increments lives to four at 2820. The overlapping 50-point token in slot 8 disappears on the same refresh. Both original sample 7 requests occur within this refresh. On GBA the second request restarts the sample before the next audio block. Sub-frame sound timing is approximate.

The cartridge draws the icons before the railing. The converter composites the overlapping part of descriptor 40 into the affected object tiles. This preserves the bars on top of the items without allocating extra hardware sprites. For each reward the test compares 336 opaque icon pixels with the cartridge, including those covered by the rail. It also checks the health bar or the life digit after the pickup.

For controller-only GBA runs, use `py scripts/batman-robin/check_exit.py --candidate build/batman-robin/candidate --reward health` or replace `health` with `life`. Both start with Batman on Easy. For health, stop at X3268, double jump from a standstill, move right to X3284 and crouch. Health rises from 15 to 20 without a score change. For the extra life, clear both quotas and both plants. Before entering the door, turn back at X3890. Walk left to X2320, stop, double jump onto the middle floor and crouch. The life counter rises from two to three with two health remaining. The overlapping token adds 50 points. These are separate runs.

### Elevator and upper street

For horizontal scrolling, the foreground and skyline each stream the newly exposed column once. The converter keeps the same tile data. The ARM7 calculates the slot before copying the 21 tiles and wraps the row index by incrementing it. On an Easy Batman controller recording from the 3240936-byte build, replayed unchanged in mGBA, both that image and the 3240324-byte build advanced 234 logic steps over frames 35000 through 35700. There were 230 and 236 distinct successive video frames including the initial sample. Camera positions diverged, so these counts do not establish a speed increase. Bank 21:76AA selects 23:9E03 or 9E3A. A standing punch spans 20 pixels, and 26:74AF extends the target seven pixels either side. The campaign driver now starts a punch at a distance of 24 or 26 depending on the route. Previously a guard at X 758 could keep Batman at 734 while the driver tried to move forward.

The lift uses BG1 for the cabin and BG2 for the scrolling shaft. Bank 24:71A8 moves the shaft five pixels every five game ticks. At Y 964 and 484 the doors open. Bank 26:65AD waits for the cabin to clear and releases three guards in succession. The second jump is unavailable here. The upper street uses the shared skyline and a separate 500 by 50 tile map. Bank 26:7679 selects spawn windows on floors 161, 271 and 389. The scrolling limits come from 22:9E9E. Normal starts with two quotas of 30.

The pose dispatch tables at 26:83CF and 26:85B7 use twice the current pose as the byte offset. During pose 15 the guards skip the strike test and enter the timers at 68E3 or 6BCC. At expiry, 697C and 6C57 both call 73CD. Each step adds six pixels to Y and clamps it to 104 in the lift or 120 in the vault. On the preceding GBA build, a punch at Y 53 could interrupt the fall and leave a walking guard above the floor, preventing the door at Y 964 from opening. Zero in the low two resistance bits still allows one final hit.

The extra Tigerbyte case in `--lift` forces one guard of each type at 26:652B and 6586. At 67CE it presents a strike spanning X 0 through 190 and Y 46 through 82 when the anchor reaches 53. Frames 2614 through 2641 at three-refresh intervals show both guards descending from 53 through 101 in pose 15 and reaching 104 in pose 1. The GBA driver checks the airborne pose on both sides throughout each ride. Upper street comparisons use the first frame of section 7 as their time origin.

Run `py scripts/batman-robin/check_vault.py build/batman-robin/candidate --lift` with the US external BIOS build. In the private Tigerbyte diagnostic, 21:7B3C at X 76 redirects to section 5 at (1536,348). The GBA fixture moves the first street gate of Level 2 to X 70. After that gate the GBA test uses buttons through both stops, checking the six door arrivals and the next two quotas. Four entry views match below the HUD. A second reference advances the lift timer to its final tick to isolate the upper street. The test compares 21 samples below the HUD from 2812 to 2992, including the first guard attack. Repeated poses can span several samples. These are visual checks at corresponding poses, not a timing measurement.

Bank 26:667A enables both plants at X 3910. Bank 24:667E sets their positions from 8D2F and 8D35 and health from 912C (7, 9, 12, 14). The handler at 24:6AEE uses ten states. Bank 24:6340 draws separate head and stem images or a combined image according to state. Bank 26:615E uses two mutually exclusive snake slots. The body and head use 8FFE and 8FD4 respectively. These resources are reachable.

Bank 24:6696 loads eight seven-byte slots at FA49 from 26:8C42. Their X coordinates are 491, 877, 1453, 1841, 2225, 2607, 2799 and 3376. Each starts at Y53. Bank 24:6239 draws the 72 by 27 grille from 26:8873. Bank 26:6657 dispatches through 20:456C to 24:6967. On floor 161, with no active F96E box, an unsigned distance of 0 through 40 ahead arms the trap. The next update starts a two-pixel descent. The damage interval is open at X plus or minus 36. Bank 24:7745 clears the grille and its shared hit box on contact. Otherwise the trap expires at Y161.

Use `--grille 20` and `--grille 40` instead of `--lift` to place the hero beneath the first trap. These diagnostics move the camera and hero after the elevator. At distance 20 the cartridge changes to pose 36 and loses one HP at 2841, when the lower edge reaches Y92. The LCD shows the removal at 2842. The test compares the 891 changed pixels at each of 13 visible positions against the cleared backdrop. At distance 40 the cartridge reaches Y159, removes the grille at 2966 and takes no damage. The test compares 54 positions and the removal. Timing is relative to the first downward step and allows one refresh for the hit route and two for the miss. Background outside the grille and a continuous approach on foot remain unverified.

Use `--vines` instead of `--lift` to place both cameras at 3800 and both heroes at 3910 with cleared quotas. The disposable GBA copy preloads the last viewport into the tile cache. This isolates the fight from the street traversal. All 121 reference samples at three-refresh intervals from 2809 through 3169 match in order below the HUD, including contact and recovery. The comparison allows a 15-refresh search window. Both diagnostics passed on mGBA and Tigerbyte with original, grayscale and the four-color diagnostic palette. There has been no physical GBA test.

## Level 2 Stage 2

Run check_vault.py with --boss for a shortened route. Both plants start with one hit point. After repeated strikes 24:74D1 checks both empty slots, X 3905 through 3927 and Y at least 320. The door flag 021E clears at frame 3187. Bank 24:75CB advances to the card without another equipment screen. The Easy campaigns below cover both plants at full health in mGBA.

Both bosses request effect 19 when the hero enters pose 40. At 24:7C57 the first boss releases the hero on frame 3985 of the shortened test. The second route defeats that boss with normal attacks and walks into the next grab. The second boss uses 20:4C76 on frame 6088. The cartridge clears the request on the next refresh in both cases. Landing at 24:731F costs seven health without replaying the sound. On the second route health drops from 13 to 6 on frame 6129. The mGBA check for the first boss covers a drop from 7 to 0 without losing a life. The separate `check_exit.py --boss-edge` test uses a full Easy route and checks the start of the sample relative to the second boss's release pose. On all three palettes the four landings followed release by 24, 30, 30 and 40 refreshes. The check verifies the playback position on the first three landings and silence on the fourth. All four cost seven health. The second leaves Batman at zero without taking a life.

Bank 28:647B draws the room from page 57 with chains and pillars at 27:9DD0. The first boss at 26:7848 grabs the hero when 0112 reaches 150 at 26:79EE. The throw uses ROM 049C78. Bank 26:7914 starts the second actor at 26:7BAF. In all three palettes the 161 card frames from 3355 through 3515 matched. Below the HUD all 74 changes through the approach, throw and recovery matched with three single-refresh offsets. A separate combat route below covers the second opponent. The Easy campaigns below include a continuous Level 2 run. Physical GBA testing remains open.

## Level 3 opening

Run check_vault.py with --aim. The diagnostic sets each Level 2 boss to the first defeat pose and lets its own handler complete the sequence. From 3557 through 3877 all 49 changes below the HUD match within two refreshes. The LEVEL 3 card has an empty second line at ROM 0544F8. All 230 full frames from 3878 through 4107 matched, including the hero selection light and input at 4084. No equipment menu follows. These tests use the external US BIOS.

Bank 2A:78CA draws a static skyline and a 300-pixel scrolling room. BG2 holds the sky. BG1 selects two independent sets of animated tile columns and uploads only changed tiles. The hand, reticle, projectiles and enemies use OBJ. The previous GBA transition showed the silhouette over a flat color. It now shows the room inside the silhouette.

Bank 2A:6759 calls the room initializer at 6DD2 before the mask routine at 6225. The loop at 6DD4 starts with R2 at D6 and stops when R2 reaches FF. With Tigerbyte's word pointer interpretation, E8:E9 retains 0ECB from the preceding street. The invalid enemy descriptor reaches page FF and the image contains noise through refresh 4202. A separate byte increment experiment at 6DD4 cleared the poses and revealed the room, but also shortened the loop. The cartridge hash stays unchanged throughout these experiments.

Run `py scripts/batman-robin/check_yard_clear.py` to compare the two interpretations on the same ROM. The test shortens the preceding fights, uses the indexed throw diagnostic and ends the first two yards by clearing the enemy quotas. It changes the postincrement only at 2A:6DD4 in the second run. [MAME's SM8500 implementation](https://github.com/mamedev/mame/blob/master/src/devices/cpu/sm8500/sm85ops.h#L1286-L1300) uses a byte register for this form of 5B. The word-pointer interpretation in the local Ghidra export and Tigerbyte leaves stale street poses 0E CB at E8:E9 and retains EA:EB = 02 01 at tractor entry. The byte loop advances R2 from D6 to FF without changing R3. It clears E8 through EB in all three yards. This interpretation agrees with the loop termination and the observed tractor alignment. It remains unverified on physical game.com hardware.

The GBA now initializes both enemy poses and both prop indices to zero in every yard. The comparison at 4108 still verifies the stock 0E CB pair and the isolated 00 00 correction. Holding the loop duration constant isolates the effect of those two bytes. Below the HUD the 62 consecutive gate reveal frames match. All 60 subsequent playfield changes on the idle route from 4170 through 4469 match in order within four refreshes. The comparison excludes 26 HUD rows because earlier damage, lives and score differ. With E8:E9 reset, 2A:693A sees FF = 234 on the fourth update in the isolated diagnostic and 231 with the entire byte loop. Both exceed E0 hex, so the guard attacks. The earlier GBA estimate of 222 missed this attack.

At 2A:6EAF input polls continue between timer ticks. 2A:6830 changes hand pose every third tick. The two throw slots preserve the camera and target coordinates at input. At 2A:68A2 a timer store is indexed by RR14. In Tigerbyte a centered throw can stay on pose four with EF advancing past three. Moving the aim down before release can hit the center opponent and add 500 points. A separate directional and attack replay still shows timing differences, particularly while scrolling. The [scenery audit](#level-3-destructible-scenery-audit) and full campaigns below cover later throws, destructible cover, pickups and room exits. Enemy selection still depends on the estimated poll clock. No physical GBA test has been performed.

## Level 3 exits and Level 4 Stage 1

The GBA port goes straight from the second room to the third during the bat wipe. The cartridge opens equipment selection at 2A:630E, but the reticle rooms use fixed attacks. The port automatically accepts the default pair and refills both counters to 10. The unlimited equipment code still keeps all five items. Level 4 opens its usual hero and equipment screens.

On the shortened `check_vault.py --yard` route, leave all buttons released between rooms. Room 11 initializes at refresh 4594 instead of 4717. Its first enemy counter change comes at 4676 instead of 4803. The test aligns subsequent images by those 127 refreshes. Use `--yard-stock` to check the change from 3/7 to 10/10 and the inventory on the wall.

Use check_vault.py --yard with the three palette builds. The diagnostic clears the four opponent counts at 2A:66F5 on both machines. It tests transitions independently of completing the fights. The thresholds at 2A:6752 are 180, 170, 160 and 150. The last two rooms use separate foreground and background layers from 2A:79A1. The foreground covers moving enemies. The bat wipe uses BG3.

In the earlier yard fixture, the 36 changes from 4241 through 4595 match within two refreshes below the HUD. All 33 equipment frames from 4596 match. Two wipe frames at 4716 and 4718 still need investigation. The last room matches nine changes from 4768 through 4838 within two refreshes and seven more through 4941 within three. All 206 full frames from 4942 through 5147 match, including the LEVEL 4 STAGE 1 lettering and hero animation.

The 400 by 3800 wall uses scenery groups at 2B:8000, graphics at 2B:95BC and the grip table at 2B:971B. Bank 21:6559 tests the body against grips. The ceiling check at 21:67DF excludes the endpoints. Bank 24:6DC8 advances the cracks while stationary. Bank 26:6910 shares a projectile between 27 throwers from ROM 04ACA7. The 53 samples at 5340 to 5368 and 5371 to 5445 in steps of two match below the HUD within four refreshes, including Up until the first obstruction. The separate full wall test below covers projectile damage and the route to the door. The candidate remains under build. No physical hardware test has been performed.

## Level 4 landing and Stage 2

Run check_vault.py --ledge to start at camera Y 436 instead of 3421 on both machines. Bank 21:684E checks the upper body edge against 22:98E3 and sets action 81. Poses 82 and 83 carry the body over the sill. Cracks restart even on the platform. Record 22:9BBA has bit 3 set. Walking right past X 148 does nothing. Turning and crossing left invokes 21:7B86. Across three palettes the 52 changes sampled at 5345-5545 matched below the HUD within three refreshes, the seven at 5548-5643 within two. All 149 full stage card frames and 30 equipment frames matched at 5644-5822.

Bank 26:7DC9 dispatches the opponent through 25:8E3D. Bank 24:7106 reads timer 0112 and 26:7E54 fires from an offset of 30 pixels horizontally and 17 above the origin. Bank 26:6E80 updates FA00. With no input, 48 changes below the HUD match at 5964 to 6238 within six refreshes. The timer phase approximates this route. The diagonal shot differs at 6242 and 6314. See the separate combat route below. The diagnostic bypasses most of the wall and earlier fights.

## Ending code

The normal end of the game at 24:74BD and the menu code at 20:464F call 24:7E99. Both routes reach the same ending animation. 24:7F1F loads the backdrop, blends two runners using the width and position tables at 2B:9E04, then overlays five strips of lettering at 2B:9E57. Three GBA background layers preserve their order. The 19th cycle ends before the last pose reaches the LCD.

check_ending.py uses B D B D B D on the cartridge and R B R B R B in mGBA. It verifies every frame at 2149 to 3968, including 1677 frames of animation from 2259 and 143 menu frames before and after it. All three palettes matched with the original US BIOS. The fourth lift still has 213 changes in 687 samples and 54 one-refresh timing offsets. The minimum spectral similarity across 20-frame windows was 0.768 for effect 17 and 0.897 for the start of track 5. Gain and later music drift are unresolved. A short A tap can be missed during cartridge decoding. The GBA samples the skip every refresh. For the menu code, effect 17 and its ten-refresh lead-in precede track 5. The port schedules the song after 39336 samples independently of the effects channel. The normal boss exit starts track 5 immediately. The ending code does not test normal campaign completion.

## First room cover and projectile slots

At 2A:6895 the cartridge tests EF or F0 using R7. For 5B 87 EF 00 at 68A2, the installed SM8500 extension and Tigerbyte use RR14 for the reset. With two low throws to the far left, both slots stayed at pose 5 past frame 5700. [MAME opcode 5B](https://github.com/mamedev/mame/blob/master/src/devices/cpu/sm8500/sm85ops.h#L1282-L1307) uses the byte index and an additional memory read. The diagnostic tests a third interpretation, a direct indexed byte store, at 68A2, 68B6, 68BA and 6BC9. It only changes a private emulator build. This interpretation restores both slots and agrees with the indexed reads. Hardware semantics remain unverified. The port uses that interpretation.

Run check_vault.py --cover. After the same boss fixture as --aim, hold Left and Down for 15 frames, Left for 15 more, then use repeated throws at the left edge. The first three hits change 0300 from 6 to 3, then the debris timer counts down to 0. The fourth sets FC bit 6 to enable automatic fire. The port reaches those states within five refreshes of the diagnostic. Five 48 by 49 crops match within one pixel over a ten-refresh search window. The original shows corrupted sprites outside that crop. This does not validate the full room. The right pickup restores health at 2A:7402. The separate yard tests below cover both pickups in the next two rooms. Moving cover still needs a broader comparison. The fourth lift still produces 213 changes in 687 samples with 54 one-refresh offsets.

### Level 3 destructible scenery audit

The normal route visits C8 values 9, 10 and 11. The respective D5 values are 2, 3 and 4. The table at 2A:6E97 supplies the six counters at 0300..0305. The projectile path tests enemies first. At 7321, counters above three take hits inside rectangles from 7416 or 7450. The final three counts run down automatically. At 7513 and 7654 the artwork changes when a counter reaches five, then the debris sequence starts at three. The required hit counts below exclude automatic countdowns.

| Room | Slot | Cartridge target X,Y | Hits | Fixture |
|---|---:|---|---:|---|
| 9 | 0 | 10,149 | 3 | 09-left |
| 9 | 1 | 43,143 | 3 | 09-middle |
| 9 | 2 | 289,149 | 3 | 09-right |
| 9 | 3 | 10,79 | 5 | 09-high-left |
| 9 | 4 | 149,31 | 7 | 09-high-center |
| 9 | 5 | 251,149 | 3 | 09-low-right |
| 10 | 0 | 267,135 | 3 | 10-low-right |
| 10 | 1 | 289,115 | 3 | 10-health |
| 10 | 3 | 10,103 | 7 | 10-auto |
| 10 | 4 | 149,31 | 7 | 10-truck |

Use `check_vault.py <candidate> --matrix <matrix> --yard-item <fixture>`. The tapes start with the shortened boss route, move from the center and repeat five refreshes of throw and 25 released. They compare the sequence of counters. The same directional holds reach the same final camera and reticle coordinates on all twelve routes. Timing and visual checks have separate limits. The diagnostic uses a private Tigerbyte CPU build for the indexed throw stores. The cartridge file stays unchanged.

In room 9, the three moving rectangles start at 749C, 74B5 and 74CE. The first two objects share the animated background with the gate. The GBA selects tiles independently for intact, damaged and cleared positions. The third uses OBJ over the lower right barrels. The three stationary rectangles start at 7437.

In room 10, camera DA starts at 50 and reaches zero while holding Left. The room initializer loads R2 with D6, clears through FE at 6DD4 and compares R2 with FF. Stock Tigerbyte interprets 5B 42 00 as a word-pointer increment. That left EA at 2 in the first test, selecting the unrelated position at 7638 and putting the tractor 32 pixels to the right. Replaying the loop with a byte pointer gives EA and EB zero. The automated diagnostic isolates those two stores so other enemy timers retain their fixture values. This interpretation agrees with the supplied longplay frame. It has not been measured on a physical game.com.

The tractor at 7E65 starts at (0,10) from 7630. After five hits the damaged graphic at 7EE2 starts at (0,50). Two more hits expose automatic fire. The truck at 7EBA uses (32,20) behind the fence and changes to 7EB5 at (32,46). The truck rectangle at 74E7 extends from X 125 through 151 and Y 20 through 78. The GBA updates the rear tiles independently of the foreground pipes and the tractor. Both vehicles can be destroyed in either order.

Room 11 indexes past the counter table. At 6EAF the original reads 49 50 73 49 46 83 hex from instructions. The collision pointers also run past their tables. In the live US cartridge mapping the records at 2100, 2105, 210A and 3A00 start at X 20672, 57853, 63832 and 3841. ED3E through ED57 have zero width at X 0. The three records starting at 5553 have X 7199, 2588 and 7941. None intersects the reticle range 10..289. Both pickups can be collected directly. The third room reuses artwork from 776A. Treating the artwork alone as evidence of destructibility would add targets the cartridge cannot hit.

### Restored scenery in room 11 (intentional port change, task 66)

The original behavior above is preserved as the comparison case in
`check_vault.py --yard-item 11-auto`. The conversion now restores two
stationary objects. At 2A:6759 the normal sequence skips D5 values 0 and 1.
At 6E37 the room selects the enemy list at 6E87, then 6E54 selects six
counters at 6E97. The port retains the room 11 enemy list, movement, exit
conditions and background. Only the two counters and their rectangles
come from row 0. No valid fifth row has been found.

| Slot | Descriptor and anchor | Inclusive hit bounds | Counter | Result |
| --- | --- | --- | --- | --- |
| 0 | 7ED3 at (0,33) | 741E, X 0Р Р†Р вЂљРІР‚Сљ60, Y 33Р Р†Р вЂљРІР‚Сљ153 | 6 | Reveals automatic fire at (6,89) |
| 1 | 7FAA at (93,46) | 7423, X 97Р Р†Р вЂљРІР‚Сљ120, Y 49Р Р†Р вЂљРІР‚Сљ81 | 6 | Exposes the fence behind the crate |

At 7654 the two graphics lists selected via 76E2 and 76EA for D5=0
agree on these descriptors and positions in 76F2 and 776A. Room 11
draws those same records at 7A89 and 7A8E. The reconstruction combines
them with the industrial background at 79A1. This combination is a port
decision. A diagnostic switch at 6E37 in Tigerbyte showed that the rest
of row 0 belongs to a different street with cars, different pickup
positions and moving rectangles. Row 1 has the industrial background
but different target positions and graphics. Neither row supplies a
matching target for the rear wreck at (0,17), the barrel at (285,119)
or the two foreground details at (24,123) and (272,143).

Enemies retain first priority. Three impacts take each counter from
6 to 3, scoring 100 each. The color pass reverses on impact, leaving
the mask intact. The port uses one shared BG atlas and changes only
the affected columns. At 3 the object stops blocking shots. The debris
sequence uses 77C4 entries 7DAC, 7DB1 and 7EA6 for two ticks each.
At 0 the debris disappears. The automatic fire icon is behind the
left panel. The health pickup at (279,97) remains exposed. Clearing
either object is optional. Only the enemy slots control the exit.

`check_vault.py --scenery` saves the mGBA state at room tick two,
isolates each slot and injects a projectile at contact. It checks all
four edges and one pixel outside, the damaged tractor bounds, scoring,
debris, both pickups and the two restored regions of the LCD before,
during and after a hit. It repeats with each hero ID, then restores
the state to continue the route. The cold campaign tests exercise
hero selection and room transitions separately.

### Yard pickups and performance

The earlier `aim-hold` build is 3316180 bytes (SHA-256 `ad2bfc6260093acfeee479316ecbf802469bd6700fc2d43515915a61406f88cd`). The additional maps, collision records and timing changes cost 62076 bytes versus the 3254104-byte build. In silent mGBA, the same repeated-fire tape over refreshes 4456 to 4940 produced 109 visible updates in 485 refreshes, compared with 93 previously. The room counter changed 170 times versus 161 and the hand changed 57 times versus 54. The GBA still presents independently of the timer. These measurements do not establish hardware timing for the tile transfers.

The two projectile slots at E0 and E1 are checked at 2A:6FC3. The second projectile hit the crate at 4611 in the cartridge diagnostic. The old port still occupied both slots on the next press, so it missed one throw and restored health at 4723 instead of 4703. Buffering that press affected the tractor on the opposite side. The port retains the two-slot input rules and estimates the update rate from the hand counter EE. With the tractor offscreen, the reference advances through 75 timer updates in 207 refreshes versus 212 at the left stop. The timer estimate for the guards also accounts for throws and damage flashes. A different sequence of targets can change the timing.

The scenery tests restore the same 17 HP in mGBA as on the cartridge at room entry. The shortened boss route otherwise leaves seven. Each of the four pickups is checked for its effect and its disappearance.

| Fixture | Target | Tigerbyte refresh | GBA refresh |
| --- | --- | ---: | ---: |
| `10-health` | 289,115 | 4702 | 4699 |
| `10-auto` | 10,103 | 4918 | 4918 |
| `11-health` | 289,115 | 4953 | 4947 |
| `11-auto` | 10,103 | 4947 | 5100 (first impact 4947, panel clears 5073) |

#### Camera and reticle movement

At 2A:6F7B the horizontal coordinate DD can exceed 109. While the camera DA scrolls, 6F8E adds one to DD. At the right stop 6FA4 jumps directly to the clamp. Clearing the stale poses changes the number of input polls during a redraw. Across 316 refreshes on twelve approaches per palette, DA and DE agree throughout. The horizontal reticle DD differs by up to four pixels on 09-right, 09-high-left and 10-health. All final positions match. The gate's middle crate at 2A:743C spans X 34 through 63 and Y 119 through 148. The previous hold reaches Y 149 on both systems and misses. Twelve diagonal and five left refreshes put the reticle at (43,143) and both counters reach zero.

#### Center view and repeated throws

On the second yard tape, the camera stays at X 50. At 2A:6FC3 the cartridge accepts a throw only if a slot is free. Eight presses register on the same refreshes in both builds. Hand release and the two projectile slots match within two refreshes. The first projectile hits an opponent. The next seven damage the truck, including the last projectile still in flight when the player aims up. The truck takes hits at 4586, 4627, 4669, 4719, 4764, 4814 and 4858 on the cartridge and 4584, 4626, 4668, 4718, 4762, 4814 and 4856 in mGBA. Starting from age two in each slot, flight times differ by at most one refresh while stationary and two on the last throw during upward movement. The windshield area clears at 4876 and 4874 respectively. The automatic countdown ends at 4875 and 4874 respectively. This bound applies to the truck tape. Across refreshes 4456 through 4955 the previous GBA image produced 98 changed frames and 173 gameplay updates. The earlier yard-break image produced 102 changed frames and 174 updates in the same interval. Both runs use the same ten-refresh upward hold, throw sequence and 17 HP in muted mGBA. The shortened route clears the preceding quotas after two center pose advances in both builds. The last impact on the high center target in the first yard is six refreshes early.

In full campaigns, check_exit.py verifies damage in each room from the preceding poses and slot timers. The calls to 2A:7CFB at 692D, 6A0D, 6AE6 and 6B68 subtract one health point each, including simultaneous attacks. A close punch at 6854 can interrupt the last slot. The controller route collects the exposed health refill in the third yard on Nightmare. The expected health totals after each yard are 18/14/13 on Easy, 18/13/12 on Normal, 18/9/7 on Hard and 18/12/19 on Nightmare. These totals describe the GBA test route.

#### Destroying both vehicles in one visit

The two room 10 tests in check_vault.py use the same shortened approach as the individual pickups. At entry the diagnostic aligns GBA health and lives to the cartridge values of 17 and three. The shortened GBA route otherwise has seven HP and one life. Each volley repeats five refreshes of throw and 25 released.

* In 10-tractor-first, hold Down and Left for five refreshes and Left for 31. After 18 presses, hold Up and Right for 13 and Right for 17, then fire 17 times. At 2A:6F7B the horizontal coordinate advances four pixels per poll before camera movement starts. At 6F8A and 6F8E the camera advances four and the reticle one. The 30 polls starting at 5032 end at camera X 8 and world (132,51). The old GBA build ran 34 polls and reached (152,47), one pixel past the truck. The revised estimate uses one movement poll per refresh after either counter reaches zero. The camera and both reticle coordinates match on all 30 refreshes. The tractor and truck counters reach zero at 4891 and 5417 in Tigerbyte and 4892 and 5413 in mGBA. At 5032 both hands are in pose 6 with projectile ages 2 and 11. The first release on the return sweep is one refresh earlier in mGBA (5037 versus 5038). After that alignment the last ten truck counter changes differ by at most four refreshes, five on the original timeline. At 5272 both consoles have a free slot but D6 is busy. Pose 7 clears D6 at 5273 in mGBA and 5277 on the cartridge. Auto-repeat therefore queues the next throw on the held press at 5274 in the port and on the next press at 5302 on the cartridge. Both show ten releases after moving back. At 5561 both lose one HP. The GBA displays the damage flash immediately and the cartridge LCD follows at 5562.
* In 10-truck-first, hold Up for ten and fire 14 times. Hold Down and Left for 15 and Left for 21, then fire 15 times. The 36-refresh return starts at 4886 and ends at (10,91). The camera and vertical coordinate match throughout. The horizontal reticle differs by up to four pixels during the return. The truck clears at 4871 versus 4872. In build 4ddedca8 the last impact was two refreshes late, so the press at 4856 was lost. This left a free slot at 4922 and advanced the first tractor hit from 5036 to 5004.

At 2A:6830 the hand advances once per three timer steps. With the tractor still present and the reticle stationary, the hand advances five times from 4814 to 4855. The port now estimates 41 refreshes for those 15 steps, allowing extra time for directional redraws. At 4856 both systems accept the next throw. At 4922 both slots are busy with ages 11 and 6. The check at 2A:6FC3 rejects the press on both systems. The test checks all twelve accepted presses through 5012. The first tractor hit occurs at 5036 on the cartridge and 5035 on GBA. After the truck clears, the remaining tractor hits and debris from counter five to zero take 109 refreshes on the cartridge and 111 on GBA. All ten counter changes match within one refresh for the tractor and two for the truck. The tractor reaches zero at 5348 versus 5349.

Both tests check all counter changes down to zero and the remaining lives. They compare the cleared cab and windshield pixel by pixel for 15 consecutive refreshes on all three palettes, starting at 5555 and 5355 respectively. In silent mGBA the tractor-first route from 4456 to 5571 changed from 231 to 237 visible updates, 395 to 391 timer steps and 132 to 131 hand changes. Truck-first from 4456 to 5371 gave 206 visible updates and 324 steps on 4ddedca8 and 205 visible updates and 323 steps on this build. Both produced 108 hand changes.

### Continue and entry into Level 4

The Continue diagnostic now checks the entire LCD sequence from 5400 through 5711, including the previously obscured poses. The guard attacks at 5488. Damage at cartridge refreshes 5539, 5685 and 5708 costs one, one and two health points respectively. All three events match within three refreshes.

With the indexed throw diagnostic and cleared poses, check_vault.py --yard checks 36 playfield changes through 4595. It compares every equipment and stage card frame. At 4346 through 4355 the reference shows a light strip starting at X 144 while the scene is being transferred. The port keeps its complete mask. At 4807 the reference alone shows a one-refresh redraw of 63 pixels at the left edge. These two transient regions are checked separately and excluded from the complete image count. The wall replay retains the earlier CPU timing before wall entry. Its 53 ordered samples below the HUD each match a distinct GBA refresh within four refreshes. The tests do not establish cycle accuracy during free movement.

#### First Level 4 card and selector

Bank 2A:6756 returns through 20:4530 when the last yard closes. The selector checks the timer at 28:78E7 and rearms it with three ticks at 7E94. On the shortened yard route the previous build began the wipe at 4902 and showed the card from 4943 through 5091. It held the card two refreshes longer than the cartridge. The pose changes also drifted, reaching the fifth pose three refreshes early.

Run `py scripts/batman-robin/check_vault.py dist --yard` with the US BIOS build. The six mask changes are at 4903, 4914, 4921, 4927, 4934 and 4940. The card runs from 4946 through 5092 inclusive, or 147 refreshes. The hero selector opens at 5093. Poses one through five start at 5103, 5113, 5122, 5133 and 5144. The test compares the full 200 by 160 images at all 248 refreshes through 5150 with a single upper-street origin and no per-pose corrections.

For the longer idle comparison, extend the 486-refresh cartridge hold and the corresponding 490-refresh mGBA hold before confirmation by 54 refreshes each. The resting image returns at 5153. The original palette matched for all 299 refreshes through 5201. The ordinary Continue path already displayed the Level 4 card for 147 refreshes by starting its 149-refresh timer at two. Both entry paths now start at zero and use the same duration.

## Full ice wall diagnostic

Run `check_vault.py --cliff` with the candidate directory and palette matrix. Both systems use the earlier room shortcuts. The GBA test sets health to the cartridge's 16 points once at the foot of the wall. From there through the door the hero moves by button input alone. The reference tape is `cliff.txt`.

Hold Up to climb. A held horizontal direction commits the hero to three five-tick poses. A short tap followed by Up moves diagonally. On release the current pose can finish before the hero stops. The pose table starts at 22:9597. At 26:6042 the cartridge updates the 27 throwers before the shared ice slot. Bank 26:70C1 clips its center before updating the timer. The first ten ticks use a hit box at the thrower, even though the sprite is 40 pixels away. The next box follows the ice in steps of ten pixels across and twenty down. On the reference route the projectile at X 200 Y 2435 hits at about frame 7530. Releasing Up after the hit lets the hero resume climbing.

The cartridge diagnostic clears the emulator's signed overflow flag at 21:643A for the left camera pan on the top landing only. Without that change the reference stops at X 202 before the door. The GBA uses a 102-refresh hold instead of 83 after recovery and a four-refresh tap instead of 44 on the upper traverse where Tigerbyte limits leftward movement. These are input differences in the test. The port allows the camera to pan throughout.

All 46 checkpoints agree on health. Both routes finish at X 148 Y 471 with 13 health and no life lost on the wall. The test compares the Level 4 Stage 2 card and checks entry to the boss room. Position differences reach ten pixels horizontally and fourteen vertically during the climb, then 23 vertically during the pull-up. The full campaign tests below also reach the door from boot. Exact climb timing and a fatal hit on the upper landing remain unverified.

### Falling from the wall

Run `check_vault.py --wall-loss` with the same candidate and palette arguments. The earlier shortcuts leave different health, lives and score. The GBA fixture matches the cartridge's 16 health and three lives at entry, once. Leave the controls alone through Game Over. Compare every health change, the fall timer, world position, camera and lives, plus selected frames of the hero, wall, life digit and the full Game Over screen. The test also checks effect 19 at the start of each fall and music IDs 2, 2 and 6 at the three life changes on all three palettes.

Bank 24:6DC8 tracks the ice cracking beneath a stationary hero. Health reaching zero still leaves the hero on the wall. The next hit underflows health at 24:76F4. With C1 bit 5 set, 24:77AF calls 20:4972 to restore 20 health and start pose 84 with 30 ticks in 020F. Bank 20:4242 counts down before 21:6C23 moves the hero six pixels. The camera follows from the fifth movement at 21:6CF0. At expiry, 24:736C calls the section setup through 20:44D8 and 20:44E3 before subtracting a life at 02C1. With zero lives the game switches to music 6.

Tigerbyte enters pose 84 at frames 6249, 7464 and 8673. The hero starts at (110,3530), reaches Y 3704 with camera Y 3571 and returns to (110,3530) with camera Y 3421. Life changes follow after 88, 86 and 88 refreshes. The GBA matches all 90 settled positions within two refreshes relative to each fall. From the first fall the next two start nine and eleven refreshes early. The first part of the fall still has differences in the moving background. This route does not test fatal projectile hits during the climb.

## Final fight and countdown

Use `check_vault.py --finale` to play from the landing through the first thirteen changes of the ending. It uses the same earlier shortcuts as `--ledge` and applies the left camera diagnostic in section 13. The GBA fixture starts the fight with the cartridge's 16 health and three lives. From that point the test uses normal buttons. It does not write to the boss, timer, targets or ending state. On original, grayscale and the four-color diagnostic palette, mGBA passed the full sequence of 40 target decrements and matched 13 consecutive distinct ending images.

At 26:7DC9 the boss checks the active strike at 0289 against a strip extending seven pixels each side of the anchor. A successful strike moves the boss ten pixels and enters pose 22 for two ticks. At 26:7F17 a borrow on the tenth hit starts poses 23 and 24. The final state clears F9F8 and awards 20000 points. A horizontal shot costs seven health at 24:76A8. With two health left, the next hit consumes a life and starts poses 46 and 47. Both routes lose two lives. The cartridge accepts repeated strikes from X 132. On GBA the attacker takes short steps between combinations to stay within reach. The boss disappears near frame 7706 on the cartridge. These routes compare the combat result. Input timing and boss movement differ.

When F9F8 clears, bank 21:690D switches to the platform list at 22:9AA1. The four targets have ten hits each at 02D5 through 02D8. The cartridge initializes them at 2A:64A1 and checks attack rectangles at 24:7AF9 against 24:7AD2. The countdown uses 24:744E indexed by difficulty and the original digit shapes at 2B:9E7A. At Normal it starts at 179 and displays 89.

| Target | X | Y | Final hit on cartridge |
|---|---|---|---|
| Lower middle | 183 to 208 | 315 to 340 | 8042 |
| Lower right | 381 to 406 | 314 to 339 | 8846 |
| Upper left | 69 to 94 | 50 to 75 | 11366 |
| Upper middle | 185 to 210 | 36 to 61 | 13071 |

Strike the two lower targets from their left. Run back to the left edge, double jump onto each of the two ledges and move to the right edge of the upper one. Double jump and strike during the rise. Run and jump right to the next platform, then repeat with a slightly later kick. After the last hit, 24:7621 checks the four completion flags and 24:74BD starts the ending. The test stops pressing A once the fourth counter reaches zero.

Each upper target takes ten separate kicks. At 21:727A the game checks 21:76AA before player movement. 21:76EF sets D2 bit 0 and 24:7B5A clears it on a hit. On the diagnostic cartridge route the hero rises at X40 Y59 in pose 55 at frame 10273. At 10275 pose 10 has Y49, the strike covers X40..70 and Y55..75, and the left target drops from 9 to 8. The box and counter stay fixed through frame 10293 at Y-1. Anchoring the box and consuming the attack once prevents a single jump from removing three or four points.

In the Normal fixture, writes to 02C8 from 26:7AA3 and 24:7B5E trigger sound 1 ten times for the boss and forty times for the panels on both systems. The test checks repeated triggers of the same sample against pose changes and individual counter decrements. The call at 26:7F4B through 26:7D1A to 20:4EBB awards 20000 points. A spurious sound 2 there has been removed. The two routes have different inputs and damage timing. Both lose two lives and play effect 19 six times. The cartridge requests it at 24:769F. The GBA input tape shortens one wait during each knockdown by five refreshes to account for the faster zigzag attack.

This is a diagnostic route. Thrown items, running and camera limits, the transition delay and a continuous cartridge playthrough still need comparison. The remaining known issues in earlier sections also apply.

### Zigzag attack

Run `check_vault.py` with `--ray` or `--ray-right` and the candidate and palette matrix. Both tests select the low timer branch at 24:7174 and set health to 20. The GBA fixture places Batman at world X 114 at the wind-up. Hold Right through contact and release. In both tests the hit costs seven health and starts sound 19.

At 26:7ED3 pose 19 starts FAC7 at 1 or 8, anchored 18 pixels to the side and 18 above the boss. The first hit region is created immediately through 20:458D. Bank 24:683F waits ten updates, then adds a segment every three updates. Only horizontal segments receive hit regions at F944, F94F, F95A and F965. The port uses OBJ strips with the selected palette. The lengths come from ROM 04B036 and the contact offsets from 04B13C.

On the leftward route Tigerbyte shows the seven stages at 6110, 6137, 6146, 6154, 6162, 6170 and 6179. They disappear at 6188. Contact occurs at 6127 at X 134. The first standing pose after the five hit ticks lasts four ticks. The next idle poses last three. The previous build lagged by up to five refreshes and switched five poses early by one tick each. The new relative offsets are 0, 0, -1, -1, -1, 0, 0 and 0. Health, pose, world position, camera and the segment timer matched at all 28 actor updates on three palettes. The test checks the exposed strokes separately.

For the opposite direction the diagnostic moves the boss to X 84 just before 26:7DEF resolves facing. The ray starts at X 102. Bank 24:68A8 still sees the previous direction in F9FE for the first region. At 6110, 6138, 6148 and 6157 FAC7 is 8 through 11. The next registration spans X 142 to 162, Y 365 to 368. Batman reaches X 160 at 6166. For the last two horizontal regions 24:7734 follows the pointer at slot offset 9 and clears FAC7. The earlier two regions remain registered. On both systems the ray disappears 56 refreshes after it starts. Intermediate transitions differ by up to two refreshes. The test compares the vertical stroke before contact and the background after it disappears.

### Diagonal shots and falling ice

Run `check_vault.py` with `--shards` and the candidate and palette matrix paths. This diagnostic selects the middle timer branch at 24:7174 and supplies full health at attack selection in the cartridge harness. The GBA fixture aligns the first wind-up to boss X 150 and player X 130 and selects the same branch. The cartridge resets health again when selecting the next attack. The test checks the first loss before that reset.

Bank 26:7E90 launches the diagonal shot 48 pixels above the boss. The horizontal origin is 28 pixels to the left or 26 to the right. Bank 26:6E80 updates the pose every five ticks. After four diagonal steps of 12 pixels, two shorter poses retract the beam. At the end, 26:6F82 calls 20:47B4 and 24:6EB3 fills ten slots from FA81 through FAC0. If the origin leaves the viewport, 26:70C1 cancels the projectile before that call.

The falling ice uses a single 6 by 10 image at ROM 04AF10 shared by ten GBA objects. Initial horizontal positions are 20 through 200 at 20-pixel intervals relative to the camera. The initial vertical offsets are 0, 10, 20, 5, 40, 30, 40, 20, 25 and 15. Bank 24:678C advances each by four pixels until world Y 370. Each hit region spans 20 pixels either side of the anchor and extends five pixels below. The first contact clears all ten regions and objects at 24:7762. The boss holds his walking pose during the fall at 26:7E12 and otherwise advances it on alternate steps. At equal X the facing bit toggles at 26:7DEF.

The reference enters left shot 9 on frame 6126, spawns the group on 6228 and loses seven health on 6256. The GBA probe sees the same sequence on 33587, 33690 and 33717 on its longer route. Relative to launch, the fall starts one refresh later and the hit occurs on the same refresh. All ten sprite rectangles match the cartridge immediately before contact. The test checks positions and exposed beam pixels for poses 9 through 15 and 16 through 20. The second shot reaches world X 204 and disappears without spawning another group. This leaves the base of the left beam where Batman overlaps it, and an uninterrupted rightward fall, for further comparison.

The horizontal shot uses the previous contact region until 26:7032 registers the next one at countdown two. Bank 20:4B76 excludes the X endpoints and tests both limits against the current pose. In the idle approach the first shot at Y 326 reaches X 98 and the player at X 70 loses seven health. Both Easy campaign tests include successful jumps over these shots.

### Panel timer and Continue focus

Run `py scripts/batman-robin/check_vault.py build/batman-robin/candidate --timeout --matrix build/batman-robin/run-pose-matrix`. The fixture approaches the final boss on Normal as in `--finale`. Stop attacking during defeat pose 24 and leave all four panels untouched. The GBA player steps right until the camera reaches X 66, then crouches to stop the slide. Neither timer nor panel counters are injected. Both systems retain one life and enter GAME OVER when time runs out.

Bank 24:77AF enters death pose 46. When the character returns to pose 1, 24:75E1 loads 90 into 02CC and sets C0 bit 1. Bank 20:4255 clears protection when the counter reaches zero. The test follows both complete 90-step intervals in mGBA. At 28:6120 the render path hides the protected hero when bits 3 and 4 of 0112 are both clear. The phase of this free-running timer still needs a frame-by-frame comparison.

Bank 20:4225 decrements 0288 even during the fight. When it reaches zero the code reloads 12, raises D0 bit 4 and increments D1 modulo 12. Bank 24:745B enables C9 bit 7 and reads the initial value at 24:744E (199, 179, 159 and 139 in difficulty order). Only then does 20:4280 start decrementing 02E3. At 24:744A a zero countdown sets the failure flag C1 bit 2. The GBA starts the fight with the observed 0288 value 237 and keeps the partial interval when the boss falls.

Bank 28:6F69 draws the timer on odd phases. At 6F97 the visible number is the counter shifted right one bit. The two digits use the cartridge art at 2B:9E7A and offsets (176,80) and (188,80). The intact lower middle panel shows an arrow on even phases. The test samples all 178 complete intervals and the first partial interval. On the GBA route the first interval starts on phase 3. It shows 89 at 179 and 00 at 1. The cartridge route shows 89 at 178 and 01 at 2. At 1 it hides the digits. Each visible label is compared with the cartridge by number, using the tens digit from 09 and the units digit from 10 for 00. Arrows are compared by D1 phase. For the first interval the timer is sampled 12 refreshes after activation when scrolling stops. The arrow is sampled at 17 after the foreground clears its edge. Both use the same frame throughout the 178 full intervals. It compares all changed pixels in the digit area against each machine's own background and the 69 visible arrow pixels in world coordinates. The different camera positions put the edge of the GBA player's cape inside the transparent corners. The separate `--finale` test matches both phases of all four hints in world coordinates. It checks full 11 by 11 crops except for six pixels under the cape at the upper left of the lower right hint. The three animation frames of the broken lower middle and upper left panels also match at the corresponding D1 phases. The lower right animation is partially obscured by the character and the upper middle target triggers the ending. Full crops of those last two broken panels remain unverified.

Tigerbyte sets the internal counter to 179 at frame 7705, 178 at 7720 and zero at 14172. The 178 complete intervals take 6452 refreshes on the cartridge and 6451 on GBA. Including the first partial interval gives 6467 and 6472 respectively. The previous GBA timer took 6337. GAME OVER is visible for 178 refreshes starting at 14173. The first Continue frame and the next 180 frames match on all three acceptance palettes, including the default YES blink every 30 refreshes.

At 2A:6069 the cartridge clears the LCD. It draws the frame via 2A:658B, the question at 2A:607E and the credit digit at 2A:608C. The next call at 2A:6094 invokes BIOS service 81 through 20:5239. On the Normal timeout route LCD frame 14351 contains the frame, question, credit count and the E at (80,128). At 14352 the remaining four letters of ENTER and both choices appear. Exactly 193 pixels change in the BIOS build. The converter supplies a small tile overlay for the partial frame. It reuses the active font and leaves the credit digit alone. The following refresh restores the normal map without delaying input or the blink.

On ordinary loss the same service can finish before the first LCD update. The Normal reticle room test checks frames 4606 and 4607 and the Nightmare street test checks frames 4927 and 4928. Both go directly from GAME OVER to complete lettering. The font test separately exercises the partial frame on the Nightmare prompt by changing the section and expiry flags during GAME OVER. It compares the result with each font's own complete prompt, including the cartridge-only fallback. The Normal timeout test plays the full countdown without changing those flags.

Run `check_continue.py` with the same paths and `--blink` to change the selection to NO, wait and move back to YES. This uses the Nightmare loss from again.txt. BIOS service 81 through 20:5239 keeps the current blink phase during input. The test checks nine full-screen states in order and allows two refreshes of drift. The separate `game-over` and `again` routes still test confirmation.

## Scenery group visibility

Bank 28 dispatches five decoration lists at 620B. The group must intersect the viewport at 6B28. The individual record must also intersect that same viewport at 6CBF and 6CFD. When building the tile maps, the converter excludes records that cannot meet both tests at once. Art that extends outside its group remains intact.

On the opening street, group 04657E spans X 2280 through 2399. Its record 0465B7 places object 47 at (1600,332). The 69 by 70 graphic cannot enter a 200-pixel viewport that intersects the group. Drawing it unconditionally produced a striped triangle over the parked cars. On the original cartridge, use the unmodified street route from `check_exit.route(False)` and inspect Tigerbyte refresh 35175. The LCD still shows camera X 1586 while the register has reached 1588. On Easy Batman the GBA campaign passes the same car at refresh 8319 on slow6512. The test compares the 22 by 67 unobstructed strip starting at LCD (19,93) against (21,93) on the cartridge. The previous build differed at 288 pixels. All 1474 now match.

The Easy Batman route checks eight strips on first reaching camera X at Y 239, from before the wreck to beyond its right edge. Each strip covers rows 93 through 159. The other seven strips are 20 pixels wide. All three palettes matched after conversion to shade indices.

| Camera X | Tigerbyte refresh | mGBA refresh | GBA LCD X |
|---|---|---|---|
| 1398 | 33506 | 7907 | 87 |
| 1430 | 33960 | 8003 | 174 |
| 1506 | 34112 | 8159 | 25 |
| 1574 | 34600 | 8298 | 40 |
| 1588 | 35175 | 8319 | 19 |
| 1616 | 35222 | 8400 | 12 |
| 1634 | 35348 | 8446 | 10 |
| 1694 | 35850 | 8593 | 2 |

The other unreachable record is 0564CE. It puts a 21 by 16 handhold at (215,3000) in a wall group that begins at Y 3374. The climber must already reach the group at 21:65F2 before 21:658B can test the bottom of the hold. This record cannot contribute either graphics or collision. The `--cliff` route checks the underlying wall at camera (68,2917) against the original LCD at refresh 6451, in addition to the climb and health checkpoints.

## Bezel regression

The 3253936-byte build first changed both side strips at refresh 13238 in the Easy Batman cold boot. All 6400 pixels changed. The fill routine for the interior background wrote the two checkerboard shades to BG palette entries 5 and 6, which also color the case and lettering. At 13515 and 13518 the order reversed with the camera. The two background shades now use entries 7 and 8. The converter and runtime both reserve 5 and 6 for the common bezel.

The first fix exposed a second problem. On the transition after the last ice panel, the first two scanlines lost the case for one refresh. The last unnecessary ice redraw and the ending transfer shared one VBlank. The runtime skips that redraw, enables the new bezel before installing the first animated layer and holds the first complete image for 19 refreshes to match cartridge frames 13113 through 13131.

`check_batman_bezel` checks the left and right strips separately against the RGB565 pixel hashes of the shared `Bezel.Draw` artwork. The only exception is a completely blank display during the first two boot refreshes. Both the short palette routes and the full campaigns check every refresh, including scene transitions. Comparing one preset to another alone would miss corruption common to all presets.

## Level 2 Stage 2 combat route

Use `check_vault.py --duo` for the two consecutive boss fights. The fixture shortens the route to the plants and lowers their health, as in `--boss`. It leaves both bosses at their cartridge health and uses the existing player health, lives and equipment. No writes force either defeat or the room exit. This is separate from the `--aim` shortcut.

On Normal, each opponent starts with counter 9 and falls on the tenth hit. Bank 26:67C8 loads the current vertical sprite anchor. The intersection at 26:74AF extends seven pixels to either side of the opponent's X. The old fixed heights of 16 and 10 pixels prevented standing punches from connecting. At 24:76B0 a normal attack takes five health for the first opponent or four for the second. Both throws cost seven when the hero lands at 24:731F. The attachments use separate three-pose sequences at 24:7BAE and 20:4BE2. The second opponent reverses recoil at 26:7CD3 and can immediately grab within 35 pixels. The two-phase ranged attack at 26:7C37 uses slot FAE1 and the sprite at ROM 04B08C. Its initial collision is anchored on the attacker before moving to the wave at 26:705B.

The dispatcher at 21:6E22 checks the timer at 20:4BC3 before reading the attack edge. A press between events can still set the continuation at 0211 with one tick left. Returning from a combo loads four standing ticks at 0210. Horizontal movement waits for that interval while another attack can interrupt it. The five ticks of melee recoil take 20 to 21 refreshes on the first contact.

In the shortened Normal fight, align the first punch to cartridge refresh 3729. The original and port both start at X 70. The first six poses and the next short combo change within one refresh of the reference. On relative refresh 161 the first opponent moves from X 94 to X 114 and enters pose 21. The earlier GBA build made contact at 143. The first opponent leaves at 5346 on the cartridge and 5385 in the aligned GBA comparison. The input scripts diverge during the collapse. The cartridge uses 25 approach cycles. The port uses 24 and then runs to the right for 85 refreshes. The second opponent disappears by 5881 on the cartridge and at 5933 in this GBA run. The cartridge Level 3 card appears at 5982 and lasts 150 frames. The test compares both counter sequences, unchanged player health and lives on each system, a score increase of 15000 on GBA, ten expended throws and 150 consecutive matching Level 3 cards. It also confirms that A enters the first-person room.

The separate cartridge melee-only route uses the same opening, then turns left for 12 refreshes and repeatedly strikes. A running jump and kick finish the second opponent with two health and one life left. The health loss and timing of this route still need a full comparison on GBA.

### Continuous GBA route through Level 3 and the ice wall

After the two fights, the same `--duo` run follows the reticle and four enemy slots with read-only probes. It breaks the right crate for health, uses R on the distant targets and B at close range. All three rooms start with their normal counters. On the original, grayscale and diagnostic palettes, health rises from 6 to 20 after the pickup. Room exit health is 18, 12 and 11. The full wall costs three more points. The player reaches the final fight with 8 health and the same last life. No shortcut changes the state after the plant fixture. The cartridge comparison for this continuous route stops at the Level 3 card. The previous 3239140-byte build had 17, 14 and 11 health on the same controller strategy. The later rooms remain sensitive to small timing shifts, so these numbers describe the GBA test run only. The separate `--yard` and `--cliff` comparisons still use their documented fixtures.

The first room has 107 moving tiles on the left clock and 133 on the right. Reconstructing the ten full maps gave the same 7600 tile IDs and the same atlas as the previous build. The Normal driver previously lost six refreshes in this room. It now checks every interval between the 1039 updates, three refreshes each except six after update 18.

A separate stress test used the same first-room entry followed by 1650 refreshes, rotating through right-down, left-up, right-up and left-down every 24 refreshes with R on alternate refreshes. From frame 33891 to 35400 mGBA displayed 1393 changes before and 1382 after. The game reached step 500 before and 503 after. Both runs ended at step 531. Nine four-refresh intervals disappeared, and the final step arrived nine refreshes earlier. This measures timing in mGBA only. Hardware timing and the original damage sequence remain open.

The same run continues into the final encounter. Jump forward just after starting the run, then use a standing jump when the opponent raises his arm for the horizontal attack. Move closer on landing and strike once. In mGBA the ten hits leave the player at 8 health. Face left for the lower middle target, then run to the right for the lower right target. The last two targets use the same platform route as `--finale`. The test checks the four empty counters and the end of the transition timer. The isolated `--finale` test separately compares the opening poses of the ending against the cartridge.

### Easy campaign from cold boot

Run `py scripts/batman-robin/check_exit.py --candidate build/batman-robin/candidate --campaign --matrix build/batman-robin/run-pose-matrix` on this build. The mGBA driver reads positions, enemy slots and counters to choose controller input. It never writes to the image or emulated memory. It selects Easy through Options, plays both first street quotas, the tunnel, interior and stairs, descends into the gallery, turns left and strikes the console ten times at X 702. It then crosses the flames and clears the vault.

Level 2 begins with 5 health and 3 lives. Choose the first and fourth equipment rows. Spend the first ten throws on the street and keep the second supply for the bosses. After both elevator stops at 964 and 484, Batman has 18 health with two lives left. The upper street has two quotas of 25. Return to the spawning area if the gate is still closed. Run and press A at X 1760 to clear the obstacle at 1830. Both plants begin at 7 health. Strike the right one near 3946, the left near 3890, then walk to the door at 3910. Advance in short bursts between punches against the first boss. Turn left, use L to switch items and throw with R. One throw remains after both fights. Batman has three health and two lives left.

Level 3 room exit health is 18, 16 and 15. The full wall costs three more points. Jump over the first horizontal attack, strike once, jump on each wind-up, then step forward and repeat. All four panel counters reach zero with two lives and 12 health. This is a complete Easy playthrough as Batman in mGBA.

Add `--robin` to the same campaign command to choose Robin at each hero screen. The test checks the hero ID at music transitions. Both characters finish Level 1 with 5 health and three lives. After the second elevator stop Robin has 16 health and two lives. After both bosses he has ten health and two lives. The right crate restores his health in the first reticle room. He leaves the reticle rooms with 18, 16 and 15 health, then reaches the final fight with 11. Start the run one refresh earlier than Batman on this route. Jump forward and then use the same standing jumps and strikes as Batman. Robin clears all four panels and finishes with 11 health. Wait one extra refresh after the two lower panels before running left. Approach the lower middle panel from the right and the lower right panel from the left. The two upper panels use the same platform route as Batman.

Both campaigns passed in silent mGBA on original, grayscale and the four-color diagnostic palette using only controller input from boot. The test checks all four empty panel counters and compares 1987 consecutive frames of the ending, title reveal and signal with the cartridge reference. The reference uses the shortened route to the finale. These results do not establish matching input timelines through every fight, other difficulties or physical GBA behavior.

### Campaign ending versus menu code

Bank 24:7E99 draws the eight poses on both routes. The isolated Tigerbyte fixture plays the final fight and objectives with the earlier shortcuts described above. After victory, frame 13113 starts the animation. All 151 pose holds occupy 1677 LCD frames. The first is 19 frames. Several later boundaries differ by one refresh from the menu shortcut. The final pose is visible under a left-to-right title reveal starting at 14790. The seven boundaries are 11, 40, 66, 92, 119, 145 and 171. The full title appears at 14797 and the signal starts at 14976. BG3 holds the title behind WIN0 while the three ending layers remain active. The campaign test compares all 1987 consecutive game-area frames at 13113 through 15099 against the cartridge, including the first part of the signal. The separate menu code test still returns directly to the menu.

### Boss room throw limits

Run `check_exit.py --boss-edge` with the same candidate and matrix paths. The Easy route keeps default equipment on Level 2 and approaches the second opponent in melee range. On the 3234108-byte build Batman reached world X -4 after a throw. Ghidra shows 21:63B9 and 21:6411 checking the directional terrain tables before the camera update. For section 8 the entries indexed through 22:9703 and 22:971F give X 225 and 30. The fixed build reaches 30 and stays inside the room over 1600 refreshes. The two routes differ in the earlier fight timing. Exact throw motion and the corresponding cartridge contact frames still need comparison.

### Difficulty selection

Run `py scripts/batman-robin/check_difficulty.py build/batman-robin/candidate --matrix build/batman-robin/run-pose-matrix`. From a cold start, open Options, select the difficulty and start with each hero. Bank 24:7E03 packs credits and difficulty into BF. Bank 24:6540 reads two quotas through 25:90AC. Bank 26:7F70 reads guard resistance at 25:90A4. The test compares the low two bits of F807 because bit 4 changes with the walking phase.

| Difficulty | Initial lives | Cartridge credits | Street quotas | Guard resistance |
| --- | ---: | ---: | ---: | ---: |
| Easy | 5 | 5 | 20 + 20 | 0 |
| Normal | 3 | 3 | 25 + 25 | 1 |
| Hard | 3 | 1 | 30 + 30 | 2 |
| Nightmare | 1 | 1 | 35 + 35 | 3 |

All 24 GBA runs matched the complete 200 by 160 street sample, initial health, lives, quotas and guard resistance in Tigerbyte. The credit column is from BF on the cartridge. This test does not spend the credits or cover later fights.

The Hard and Nightmare tests then hold Right for 315 refreshes and take three hits. For each hit the test compares the guard type, both poses, both world X coordinates and the health change. Timings are relative to the end of the opening tape. Positive offsets mean the state changed later on GBA.

| Difficulty | Hero | Cartridge damage frames | GBA offsets |
| --- | --- | --- | --- |
| Hard | Batman | 100, 193, 285 | +5, +5, +6 |
| Hard | Robin | 80, 168, 266 | 0, +1, +2 |
| Nightmare | Batman | 80, 170, 270 | +2, +1, 0 |
| Nightmare | Robin | 102, 186, 269 | -2, -1, 0 |

The seven LCD frames immediately following each damage event have matching views within six refreshes. The first implementation missed 25 of the 60 samples taken from four refreshes before each state change through the change itself. Preserving the queued pose reduces that to five. All five are in the first approach with Robin on Hard. During continuous Right in Tigerbyte, C2 reads zero at refreshes 28 and 29. The hero changes from pose 19 to standing at X 90 and starts again from pose 15. The GBA continues the stride. At 20:4187 the cartridge checks bit 3 of the input sample and 20:4194 clears both Right bits when it is absent. The reason for the missing input in the replay is unconfirmed. The port keeps responding to a held direction.

#### Recovery into a run

At 24:770C a hit clears the low two bits of C9. At 24:7711 it sets 0210 to five without clearing 0211. When the timer expires, 21:6F8D checks 0211 before consulting the ordinary transition table. At 21:6FD1 it loads the queued pose and 21:6FEC consumes it. With Right held through the standing timer, 21:6354 promotes the held input to a new press. The trace shows 0211 set to 16 during the following run. All four held-direction routes have 0211 equal to zero, 16 and zero at the three hits. They resume in poses 1, 16 and 1. The port keeps the shorter hit interval during the resumed run. The test checks the first pose after each hit and measures its delay relative to damage within one refresh. The next five LCD images match in order within six refreshes for all 18 recoveries on each of the three palettes.

On Hard with Robin, release Right after 155 or 170 refreshes. The second hit occurs at 168. Releasing before the hit gives pose 1 at 182. Releasing after the hit gives pose 16 at 181 then pose 1 at 184. A third route holds Right for 92 refreshes, releases for 11 and presses again for 99. The second hit occurs at 170 on the cartridge and 169 on GBA at X 138 with the guard at X 160 and 18 health remaining. Both resume in pose 1. The five approach samples at 166 through 170 also differ on this route. The campaign controller briefly releases the horizontal direction during the penultimate standing tick and presses again on recovery to keep its original timing.

#### Low attacks and guard evasion in development

The development ROM in `build/batman-robin/guard-phase` is 3248284 bytes, 516 fewer than the queued stride candidate. Its SHA-256 is `30c9fb76f3022372b731eac59c86fda0d89f3e7f4bee5f14dd36418e8f05188c`. Run `py scripts/batman-robin/check_difficulty.py build/batman-robin/guard-phase --matrix build/batman-robin/guard-phase-matrix` for the additional low attacks. This version has passed the difficulty, guard, kick sweep, opening, audio and palette checks. The previous controller routes relied on repeated low attacks. The current routes use standing attacks and running kicks to handle evasion.

### Running jump onto the gallery stairs

The 3248908-byte development image in `build/batman-robin/landing` has SHA-256 `b577f10bf3e0135304e01f2533fc9baa0996e52710aa86e1f7411938bee937e1`. The collision change adds 624 bytes. In silent mGBA, choose Easy and Batman, then use the controller sequence in `check_exit.py --campaign`. Enter the gallery on refresh 16988 and jump right at the foot of the stairs. In the previous build Batman passed through the first slope and remained in pose 94 below the screen. This is separate from changing poses after a jump kick on the first street.

The first slope in the section 3 list at 21:9F44 runs from (352,389) to (412,329). The vertical check at 21:6947 reads 02B0 before the next horizontal stride. A separate Tigerbyte run relocates the first running jump to the same world coordinates at 21:6BDF and enables the stair test in C1. The cartridge handles all subsequent movement. The GBA test uses a cold boot without any changes to ROM or RAM.

| mGBA refresh | Tigerbyte refresh | World X | Anchor Y | Pose |
| --- | --- | --- | --- | --- |
| 17382 | 2488 | 358 | 299 | 94 |
| 17385 | 2491 | 364 | 307 | 94 |
| 17388 | 2494 | 370 | 315 | 94 |
| 17391 | 2497 | 376 | 323 | 94 |
| 17394 | 2500 | 376 | 324 | 1 |
| 17397 | 2503 | 378 | 322 | 15 |

At X 376 the feet move from 363 to the surface at 365. The previous port moved six pixels right first, then tested the already higher surface at 359. The port now cancels the last stride on contact. It also checks for a slope crossing during lateral travel to avoid falling through between two sampled positions.

Both Easy campaigns passed on original, grayscale and the diagnostic palette. Each run checked both elevator stops, all thirteen transitions and the music sequence. All 1987 consecutive game area frames at the end matched the shortened cartridge replay. The [verified build](#verified-build) includes the three harder settings. The historical campaign results below describe the queued stride build. No physical GBA test has been performed.


Hold Right for 75 refreshes and repeat three refreshes of Down and punch followed by three of Down 27 times. The queued stride candidate began a standing combination and defeated the guard in both tests. Bank 21 checks Down at 7088 before punch at 70AC. The running handler at 71B7 starts the crouch. The GBA samples the simultaneous press on the same actor tick and enters the crouch before pose 48. A punch from a crouch uses the attack record with flags 13 hex at 23:9E2B or 23:9E62.

At 26:740D and 7421 guard types 1 and 3 check a low strike at 747D. When flag 10 hex is set, 748B reads a threshold from 25:9134. The thresholds from Easy through Nightmare are 70, 50, 30 and 10. Timer 0112 below the threshold takes the normal damage path. Otherwise 749C and 74A1 select pose 34 or 8. The guard rises 15 pixels without consuming resistance. The timer starts at seven and decrements immediately. After six ticks 696C or 6C5B restores the anchor. Type 2 uses 7417 and skips this branch. Projectiles also bypass it.

The Hard Batman route and Nightmare Robin route both put the hero at X 122 and the guard at X 148. At the first dodge the guard rises from Y 358 to 343. Both dodges last 18 refreshes. The 17 complete views between the two RAM changes match in order within three refreshes in the crop from (90,36) through (179,149) on all three palettes in silent mGBA. The test also compares the pose, both X coordinates, guard resistance, player health and timer branch for all seven contacts on each route.

At 20:580F the interrupt increments 0112. At 5819 it counts down ten events. A private Tigerbyte CPU observer logs the values immediately before 26:60F4 and 26:748F. The first spawn samples are 121 and 33. At the GBA reveal the free-running estimate gives 122 and 42. The port compensates for this initial phase difference by hero and advances by ten per logic tick during combat, including the four slower low-hit ticks. The phase at other menu timings is approximate. At the third Hard contact the port is one logic tick early. The other 13 timer readings match exactly.

| Hero and difficulty | Cartridge decisions | GBA decisions | Resistance loss on cartridge / GBA |
| --- | --- | --- | --- |
| Batman Hard | 88, 112, 132, 154, 179, 203, 227 | 89, 113, 130, 154, 178, 203, 227 | 124 / 126 |
| Robin Nightmare | 90, 114, 139, 166, 190, 214, 235 | 89, 114, 138, 166, 190, 215, 235 | 227 / 227 |

In both cases the guard dodges six times and loses one resistance point through refresh 237. On Hard the second decision takes the hit at timer 23. On Nightmare the sixth takes it at nine. During the shortened gallery route the controller now presses B for four refreshes and then Down for eleven so it can punch before crouching. This reaches the vault with eight health and two lives. The lift test reaches the upper street at 30740 with eight health on the last life.

### Level 2 guard resistance

At 26:7F62, the cartridge chooses the table at 25:90A4 through section 4 and 25:90A8 thereafter. The fixed patrol initializer at 24:675F makes the same choice. A guard survives the indicated number of ordinary hits and falls on the next one (26:6B8C). A projectile can clear the low bits before that test. The second table contains 1, 2, 3, 3. Bank 26:6A89 looks up the corresponding bar class through 25:803C. For sections 5 through 7 the four classes are 2, 3, 4, 4. The widths come from 28:703B.

The previous build gave incoming guards the first table throughout Level 2. On Nightmare, indexing one byte beyond the first table for the lift read zero, and adding one for the fixed patrols produced four. Both values should be three. The new build reads the second table already included with the upper street objects. The difficulty test also takes a shortcut to the lift and advances to the upper street after two scrolls in separate Tigerbyte and mGBA runs. It checks a falling guard, the first incoming guard and a fixed patrol against F810 or F8CD and F801. All three groups matched on all four difficulties and three palettes. These diagnostic runs are separate from the controller-only campaigns. In another lift run, press punch for four refreshes and release for nine. Compare all six rows of the 74-pixel bar drawn by 28:6FD5. The filled widths are 36 and 0 on Easy, 48, 24 and 0 on Normal, and 54, 36, 18 and 0 on both Hard and Nightmare.

### Normal campaign with Batman

Run `py scripts/batman-robin/check_exit.py --candidate build/batman-robin/candidate --normal --matrix build/batman-robin/run-pose-matrix`. Keep Normal at boot. Clear two quotas of 25, turn back for the last pursuer before the indoor exit jump and reach the gallery with 45000 points, 20 health and one life. Start the jumping sequence three input segments earlier than on the previous build to reach the lower gallery. Tap B every three refreshes while facing the switch. After the switch and flames the last life expires at the vault. Wait for Continue, select YES with A and resume with three lives. The music changes from 2 to 6 at the loss (2A:6035) and back to 2 on resuming.

Level 2 begins with 18 health. The quota tables at 26:90E8 and 90F0 give 20 per side below the lift and 30 above it. Batman loses the last life at Y 534 after the lower stop. Select YES a second time and clear both stops. Batman leaves with 16 health and two lives. Each plant has nine health. Approach X 3942 and 3894 to strike them. Both bosses fall with the last throw spent and 20 health on the last life. These are controller-run results in mGBA, not cartridge health targets. After the right crate the three reticle rooms end with 18, 12 and 11 health. The climb leaves eight. Finish the fight without taking damage and clear all four panels. The ending comparison uses the same cartridge reference as Easy. The complete playthrough uses controller input in mGBA. The cartridge references for later sections are separate diagnostics.

### Normal campaign with Robin

Add `--robin` to the Normal command above. This controller-only mGBA route starts from a cold boot, selects Robin on every hero screen and clears both quotas of 25. Robin reaches the gallery with 45750 points, eight health and all three lives. Jump earlier than Batman to descend to the switch, turn left and strike ten times. Robin enters Level 2 with nine health and two lives.

The last life expires in the lift at Y 1184 before the first stop. Select YES. Bank 2A:60AA reads the low nibble of BF, giving three lives on Normal at 60EA. The routine clears the score, restores 20 health through 20:48EC and spends one credit. The table at 20:4959 keeps section 6. The test checks the change from song 2 to 6 and back to 2, the repeated transition sound, the unchanged hero and both stops at 964 and 484 after the restart.

A separate Tigerbyte run selects Robin on Normal, holds Right for 4900 refreshes after the opening route, waits 550 and presses A for six. The diagnostic at 2A:60AA changes the loss location to section 6 and sets the first ammunition count to zero, matching the spent supply on the longer GBA route. The four complete LCD frames at 8251 through 8254 match mGBA frames 45117 through 45120, including the HUD and Robin at (70,1539). The earlier wipe and subsequent enemy movement differ between these routes. The comparison covers the first stationary view.

After both stops Robin has zero health and three lives. At 24:76F6 a hit must borrow to take a life. The plants and bosses leave ten health and two lives. After the crate, the three reticle rooms end with 18, 12 and 11 health. The climb leaves seven. Robin defeats the final boss and destroys all four panels without further damage. The ending, title and signal use the same 1987-frame comparison as Batman. Both Normal campaigns passed in silent mGBA on original, grayscale and the diagnostic palette. The lift and ending references use separate Tigerbyte runs. Physical GBA verification is outstanding.

### Hard through Level 1

Run `py scripts/batman-robin/check_exit.py --candidate build/batman-robin/candidate --matrix build/batman-robin/run-pose-matrix --hard` and repeat with `--robin`. The test uses only buttons from cold boot. In Options move one step right from Normal. Check three lives and both counters from 30 to zero. Start punches within 27 pixels for Batman or 26 for Robin. Above the stairs turn back to fight pursuers on the same floor before jumping to the exit. Both heroes enter the gallery with two lives and 51000 points. Batman has 16 health and Robin has 18.

On the lower floor face left at X 700 to 702. Tap B every three refreshes until the tenth hit opens the door. Cross the flames using crouching attacks. Break the vault lock and select the same hero again. Check both new quotas of 24. Batman has 19 health on his last life and Robin has four. Neither uses Continue. These health and score values describe the mGBA route. The cartridge switch comparison above uses a separate diagnostic.

The three palettes produced identical transition times for each hero in silent mGBA. Batman triggered effect 14 at refreshes 12460, 15240, 20141, 36506 and 40620. Robin triggered it at 13352, 15506, 19004, 36235 and 40214. The song sequence was 2, 3, 2, 1, 3, 2, 1, 3 for both heroes.

### Hard through the elevator

The same command continues past both elevator stops. After equipment selection Batman starts moving immediately and Robin waits six refreshes. Approach within 27 pixels. Both heroes clear the two groups of 24 and enter the lift on the last life. Batman has four health and Robin has two. Both spend their only credit before the first stop. Batman loses at Y 1124 and Robin at 1289. Select YES and check section 6 at Y 1434 with the same hero, three lives, the stop counter reset and song 2 following song 6. The route checks all four steps of both stops at 964 and 484. On entering the upper street both quotas are 35. Batman has six health and three lives. Robin has 20 health and two lives.

### Hard upper street and plant recovery

Continue the Hard test with a running jump over the obstacle at X 1830. Both heroes clear two groups of 35 and reach X 3910. Bank 26:667A enables both plants there. Both start with 12 health as specified in the difficulty table at 24:912C. Batman has five health and three lives. Robin has 17 health and two lives. These are mGBA results from cold boot with original, grayscale and diagnostic colors. The same run then fights both plants and both bosses.

Run `py scripts/batman-robin/check_vault.py build/batman-robin/candidate --matrix build/batman-robin/run-pose-matrix --vine-return`. This separate test places the two heads at X 3998 and 3815, outside the patrol boundaries after a hit. Bank 24:6B07 subtracts 15 from the left head and 24:6B19 can push the right head 25 pixels to the right. At 24:6BFF through 6C77 each movement checks only the boundary ahead. The earlier GBA test returned the same pair throughout. Both heads now move inward by three pixels per step. The first 15 distinct pairs through (3956,3857) match Tigerbyte on all three palettes. The diagnostic sets the positions at different ticks and compares the order of changes. Normal movement and contact still use the separate 121-sample test.

The Hard street tests and the plant diagnostic run independently. Physical GBA verification is outstanding.

### Hard through the ending

Use the same `--hard` command with and without `--robin`. Approach the heads to X 3946 and 3890. Both heroes enter the boss room with 20 health on the last life. The first boss falls to melee attacks. Turn left, switch items with L and spend the ten remaining throws. The second boss counter is now three. At 26:7CE1 the cartridge reads F9F7, decrements it and branches on a negative result. Zero still requires another hit. The test checks that the opponent has disappeared before advancing.

Run left for 34 refreshes with Batman or 30 with Robin. Hold Left and A for four, then Left for 30 or 24 respectively. Kick with Left and B. Close to within 26 pixels for the remaining punches. Both leave with nine health. Both break the right crate in the first reticle room and exit the three rooms with 17, seven and six health. The ice wall leaves Batman with three health and Robin with two.

Both heroes defeat the final boss and clear all four panels. The test checks the song changes and the repeated lift transition after Continue. The 1987 consecutive ending, title and signal frames match the separate Tigerbyte finale replay. These are controller-only cold starts in silent mGBA on original, grayscale and the diagnostic palette. The full route has not been replayed on the cartridge or physical GBA.

On Nightmare, repeating the Hard inputs after selecting Nightmare in Options costs Batman his only life on the opening street at X 2234 with five opponents left. Robin reaches the interior at X 644 with 11 left before losing his life. These exploratory mGBA runs on the original palette stop before Continue.

### Plant mouth and punch boundaries

Run `py scripts/batman-robin/check_vault.py build/batman-robin/candidate --matrix build/batman-robin/run-pose-matrix --vine-mouth`. The two diagnostic replays place the first plant at eight offsets from Batman at X 3910. Use the horizontal extent of pose 6 from 23:9E03, X 3910 through 3930. On the cartridge the hook at 24:6AEE supplies this rectangle in 0289 and sets the direction bit in F7. The mGBA probe holds the active pose through one logic update. Both place the punch across the vertical center of the mouth.

At 24:6D7B a clear direction bit jumps to 6D89 and yields bounds of X minus 26 through X plus two. A set bit adds 26 on the right and subtracts two on the left, then falls through to the same instructions at 6D89. The resulting bounds are X minus 28 through X plus 28. With a right-facing head the old build missed both exact-edge contacts.

| Head direction | X offsets from Batman | Result in order |
| --- | --- | --- |
| Left | -3, -2, 46, 47 | Miss, hit, hit, miss |
| Right | -29, -28, 48, 49 | Miss, hit, hit, miss |

Each hit enters pose 8, pushes the head 25 pixels to the right and reduces health from nine to eight. Each miss retains pose 4, X and nine health. The results match Tigerbyte in silent mGBA on all three palettes. These are isolated bounds checks. The unmodified campaign runs exercise both plants in motion.

### Nightmare from cold boot

Run `py scripts/batman-robin/check_exit.py --candidate build/batman-robin/candidate --matrix build/batman-robin/run-pose-matrix --nightmare` and repeat with `--robin`. Select Nightmare with two presses of Right in Options. Keep the default equipment. Check the starting life and both counters from 35 down to zero.

Reverse direction near X 630 and 1020 before reaching a closed gate. The type 2 guard can begin attacking from 35 pixels away, beyond normal punch range. During a run jump at a distance of 48 to 75 pixels and press B on approach. After the stairs turn back at X 530 until the opponents are gone. Batman enters the gallery with 15 HP and 95250 points. Robin has 12 HP and 72250 points. Both still have their only life. The three transition sounds begin at refreshes 26646, 31393 and 35886 for Batman, and 18485, 21958 and 26893 for Robin. These are controller-only GBA runs. The cartridge comparison for Nightmare covers selected encounters.

### Nightmare gallery and vault

The same test continues with the default equipment. Both descend at X 1554 with 12 HP. Return to X 700 and press B every third refresh facing the switch. The tenth hit opens the door. Both have 11 HP. Cross the flames using jumps and kicks, turning at X 2700 until the second counter is empty. Batman reaches the vault with six HP and Robin with five.

Let the guards take the last life at the vault. Accept Continue. Check song 2, the change to 6 on loss and the return to 2 on resuming. Both heroes restart in section 4 with the same hero, one life, 20 health and zero score. Bank 26:6396 masks the low nibble of BF to read 9138. The handlers at 26:63BA and 640C check FA38 independently for each vacant side. Verify the count of 30 arrivals and all six lock hits. Select the same hero and equipment rows 1 and 4 for Level 2. Both quotas are 28. Both heroes have 12 HP. Neither has a remaining credit.

The complete Level 1 route passed on all three palettes in silent mGBA, without codes or state edits. Transition sound 14 starts at 50413, 51596 and 56661 after the first three transitions for Batman. Robin triggers the same cues at 42072, 43233 and 47856. The cartridge references for the later scenes are separate diagnostics. No physical GBA run has been verified.

### Nightmare lower street

The same controller test clears both Level 2 quotas of 28. Before reaching the closed gates, turn at X 620 or 1340 and return to X 390 or 1000. Try a running jump every ten refreshes for Batman and every 18 for Robin, then kick in the air. Both keep all ten throws of each kind. Batman reaches the elevator with six HP and Robin with eight.

### Nightmare lift

The controller route alternates standing strikes, low strikes and jump kicks. Emulator snapshots helped find input sequences during development. Acceptance replays the chosen inputs from cold boot without restores. Check both stops at Y 964 and 484, including the three rear-door arrivals at each stop. The transition at refresh 75853 for Batman and 66271 for Robin leads to section 7 with 40 opponents per group and song 3. Batman has zero HP and Robin has three. Both retain their last life. At 24:76F6 the next damaging hit at zero health takes the life.

### Nightmare upper street and refill

The test continues on the last life. Batman must take no damage before collecting the refill. Hold the second fight inside the lower patrol interval by turning back near X 3000. Both counters have fallen from 40 to zero by the time the heroes reach X 3268. Both heroes have zero HP.

Double jump, move right and crouch at X 3284. The health pickup at slot 13 remains active after the second GO sign. Both heroes recover to 20 with no score change. Hold Down and press A to drop back to floor 389. At X 3910 both plants have 14 health. All six cold starts through this point passed in silent mGBA on the original, grayscale and diagnostic palettes.

### Nightmare through the ending

Approach the right plant at X 3932 with Batman or X 3942 with Robin. Press B every fourth refresh and track the left head as it retreats. Both heroes clear the plants with 20 HP.

Return to X 2550. Wait 12 refreshes, hold A for four, wait 22 and hold A for four again. Jump past the snake and crouch at X 2318 on floor 271. The test checks both slot 14 and the overlapping token in slot 8. Both heroes now have two lives. Batman enters the boss room with 19 HP and Robin with 20.

Use four punches followed by 13 refreshes of Right per cycle against the first boss. Switch items and spend the remaining ten throws on the second boss. The counter reads five. The branch at 26:7CE5 requires underflow, so six more hits are needed. Both heroes spend the extra life. Batman leaves with 13 HP and Robin with 20. The last transition into section 13 starts at refresh 133030 for Batman and 119615 for Robin.

### Historical campaign results for the queued stride build

The cold boot tests passed in silent mGBA for both heroes on Easy, Normal, Hard and Nightmare with original, grayscale and FF0000,00FF00,0000FF,FFFF00. All 24 runs used only controller input, without codes, memory edits or save state restores. They check progress, selected health and life counts, transition cues and song changes. After the last fight each run matched all 1987 consecutive game area images from cartridge frames 13113 through 15099, including the ending, title reveal and signal. The reference comes from a separate shortened Tigerbyte replay. Earlier combat and audio still require individual comparisons. Physical GBA validation is pending.

### Audio changes after 0.5.0 (issues #4 through #7)

The audio figures above describe earlier builds. The US BIOS candidate
`5a7ac7f0aac1897843acbea1a155273070b12744622f0de3ad98945aefd217b7`
passed `check_audio.py` in silent Tigerbyte and mGBA. To keep the music
audible, effects 19 (damage) and 8 (throw) now use half gain. Their
normalized source RMS fell from .329 and .325 to .164 and .162.
This balance is a listening adjustment without physical speaker calibration.

We deliberately depart from the DAC trace for 18 (opening) and 14
(hero and equipment confirmation). At 20:58B5 the vector leaves 55h
in R1. At 577E the first lookup goes outside the ADPCM step table.
Starting at range zero removes the startup overload and DC bias.
The header lengths include three bytes of header. The next assets
start at 06A2A8 and 0619B7 respectively. Six silent samples replace
those unrelated nibbles to preserve playback and game timing.
The opening edges remain at 377, 892, 902 and 1414. All five
confirmations on the again route remain within 0.05 refresh of
cartridge duration. Physical GBA and game.com audio remain unverified.

### First street rooftop after 0.5.0 (#8)

On the US roof-get tape the double jump at 3577 takes the original
camera to FFFB at 3606. The unsigned check at 26:6748 removes the
guard at (264,43) from the active list. Older builds corrected only the
background. The first street now stops the camera at row zero and
applies the remaining ascent to the hero, preserving world height.
Other stages retain their previous rules.

In check_guards.py the unmodified cartridge still verifies the old
pickup route. A separate Tigerbyte diagnostic bounds the camera at
21:649C and adjusts CE by the overshoot. In mGBA and that diagnostic
the guard advances to (238,43), and health drops from 17 to 16 by
3695. At 3654 the positions differ by two pixels. GBA image hashes
cover five samples through 3740. To reach the pickup now, replace
the final ten idle frames before walking right with three six-frame
B presses separated by 25 frames, then wait 58 frames. At 3850
Batman has 17 HP and 20 rounds. The earlier unopposed pickup and
fall timings above apply only to the old build.

Tested US BIOS ROM SHA-256
`2d4337e88711ee1a2daaab7c1b2413537285c3f078a70bb9d15bd97167849f17`
in silent emulators. No physical GBA test.

### Level 2 Stage 1 rooftop patrols

Run `py scripts/batman-robin/check_exit.py --candidate dist --matrix dist --roof21`.
The silent mGBA route starts cold on Normal as Robin, clears the vault,
keeps the default hook at the next equipment screen and starts climbing
at X 588. From floor 153 the hook moved the camera from 1 to -9.
The old build (`2d4337e88711ee1a2daaab7c1b2413537285c3f078a70bb9d15bd97167849f17`)
fails at route step 470. It hid both rooftop guards while continuing
to run their attacks. At step 648 Robin had lost health to an invisible
attacker on floor 73.

A separate US Tigerbyte diagnostic redirected Continue to section 5.
At 26:615E it positioned Robin at (643,119) on floor 153 with camera
(511,11). With the hook selected, holding B for 30 refreshes moved
C6:C7 from 0001 to FFF7 between frames 9035 and 9047. The unsigned
test at 26:6748 excludes the patrols there. F8E2 stopped advancing
and the scenery wrapped. This was a targeted cartridge test, not a
full replay of the GBA campaign.

The port bounds the pan at row zero on this street. Near the end of
the hook the visible guards can now block lateral movement. Robin
lands between them at X 645 instead of passing through to X 711.
Seven LCD checks cover the ascent, landing and attacks from both
sides. Health goes from 19 to 18 to 17. The route and all 48 general
frame checks passed with original, grayscale and diagnostic palettes.
US BIOS build, 3,337,208 bytes, SHA-256
`6f2d6d2b6b2d354727a14b6f20522cf6f1ba39fe2cf8c1fa4cb4990ac84c9058`.
Physical GBA untested.

### Upper platforms on Levels 1 and 2

Run `py scripts/batman-robin/check_exit.py --candidate dist --matrix dist --upper`.
The Nightmare Batman route redirects Continue to the room above the
stairs (section 2) or the walkway after the lift (section 7). From
there it uses the hook and directional input. On the US cartridge
in Tigerbyte, the camera reached -5 above the stairs and -5 and -7
on the walkway. The previous GBA build also reached -5 at step 738
above the stairs. An invisible guard hit Batman at step 893.

Every jump and hook now stops the upward pan at row zero. The hero
continues the remaining ascent within the viewport. Six LCD checks
cover both climbs and the hit that takes Batman from 16 to 15 HP.
Separate mGBA diagnostics placed Batman at nine museum positions
and beside all six upper walkway patrols. The camera stayed at or
below the top edge in every case. The US external BIOS build shrank
from 3,337,208 to 3,337,204 bytes. SHA-256
`3790b4e662e5f0a78fd0681c4d1710e8366ca4fca4036cfaad976c9986d9685b`.
Physical GBA untested.
