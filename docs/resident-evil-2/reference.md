# Resident Evil 2 cartridge reference

The current [enemy pursuit and street collision verification](enemy-pursuit.md) documents the Ghidra handlers, the two-room cache, barrel collision and interrupted-grab scale regression, with the promoted ROM's hash and emulator checks.

The reference cartridge is the US 2 MiB `.tgc` image with SHA-256 `80d449b89d02ba07ec386c54724e02033eb5373cb6621d5762f7184029ff2cac`. The headless capture uses the installed Tigerbyte sources and the internal and external game.com BIOS archives in `originals/`. It verifies all three inputs before exposing them to the emulator.

```powershell
python scripts/resident-evil-2/reference/capture.py scripts/resident-evil-2/reference/start.txt build/resident-evil-2/start-reference --dma --state
```

Use an unused output directory. Each line of a tape specifies a duration in display periods, a checkpoint label, and optional held inputs. `8 press A` holds game.com A for eight periods. `8 cartridge @2,2` touches BIOS grid column 2, row 2. A line without inputs releases all controls. The capture starts from a clean BIOS boot.

The default capture advances every recorded input and writes a PNG, a raw shade-array SHA-256 and a CPU/MMU and sound trace row at named checkpoints and the final tape row. Use `--full-trace` for per-frame trace rows and snapshots at every tape row, and `--audio` for the full stereo WAV. The optional `--dma` trace records transfer starts, cycles, CPU banks and registers $30–$3F, with separate CPU write events for LCDC and LCH. `--state` adds the original RAM ranges $C0–$DF and $0208–$029B. These local captures stay under `build/`. Frame numbers below are one-based Tigerbyte display periods at 59.732155 Hz.

## Boot and first encounter

| Frame | Original observation on the start tape |
|---:|---|
| 1201–1208 | The BIOS accepts the cartridge icon at touch column 2, row 2. |
| 1516 | The cartridge enters scene 1. The title and copyright are visible at frame 1568. |
| 1838 | Scene cursor $CD reaches slot 2. The copyright has cleared by frame 1928. |
| 2408, 3608 | The uninterrupted opening reaches two distinct narrated images. |
| 3609–3616 | A skips the opening. The New Game / Load Game menu is visible by 3616. |
| 3737–3744 | A selects New Game. The opening street shows Leon and the first zombie at 3984. |

Independent runs from the same street state distinguish aiming, firing and inventory. Two short C+A attempts while aiming consumed one round by the observation point (17 loaded, 45 in reserve). The same C+B tape left 18 loaded and 45 in reserve. Original RAM $0295 and $0296 store these quantities as binary integers.

In Tigerbyte with the US cartridge and in mGBA with the port, Leon started in his initial position on the first street screen, with 18 rounds loaded and 45 in reserve. C on game.com and R on GBA raised the handgun. After one shot and release of C or R, Leon stayed in the aiming pose with 17 rounds loaded. Pressing A by itself fired again, leaving 16. A second press of C or R lowered the handgun. Pressing A again left the ammunition count at 16.

## Walking toward and away from the camera

In the first street camera, Leon starts at X=100, Y=155, facing the screen. Holding Down takes him backwards through Y=123 to Y=97. Releasing Down and holding Up brings him back across both planes. A second route turns Leon away from the screen, releases Up during the first step, then uses Down to return. In Tigerbyte the step finishes after release. The cartridge selects actions 6A/6B for forward steps and 6C/6D for backward steps.

The cartridge renderer at `21:6715` interprets frame markers 81 and 82 as perspective movement. The first two poses shift by 10 and 20 pixels vertically between the near and middle planes, or by 8 and 16 pixels between the middle and far planes. The third pose lands at the new position. The previous GBA build drew both intermediate poses at the starting coordinates and used forward-facing movement sequences when backing up. On the rebuilt ROM, the 27-by-119-pixel crop around Leon matches the Tigerbyte LCD at all 18 sampled poses in mGBA. The regression runs in `scripts/resident-evil-2/reference/test_gameplay.py`.

## Backsteps, wounds, knife stance and zombie landings

Controlled probes start in the first street camera. Tigerbyte and mGBA use X=100, Y=155 for Leon. The zombie probes put the first zombie at X=60 so the horizontal part of perspective movement is visible. Coordinates below are in game.com screen pixels.

| Starting state and input | US cartridge | Previous GBA behaviour |
| --- | --- | --- |
| Facing right, full health, hold Down and B | Backs left while facing right (action 62). The first three steps reach X=92, 82 and 72. Facing left, Down selects 63 and moves right. | Used a forward walk or run facing the direction of travel. |
| Facing right, 60 HP, idle then Up and B | Idle 0A alternates two poses. Injured walk 64 reaches X=108, 111 and 118. | Healthy standing pose followed by a run. |
| Facing left, 30 HP, idle then Down | Idle 16 alternates two poses. Backstep 67 reaches X=108, 111 and 118. | Healthy standing pose followed by a forward walk. |
| Facing right, knife equipped, raise weapon | Draw 3A ends in knife stance 22. | Draw ended in injured idle pose 0A. |
| Zombie shifting one plane at X=60 | Frame 3 of action 0E lands at (64,123) from the near plane. Frame 3 of 0F lands at (56,155) from the middle plane. | X stayed at 60 and Y changed after the last landing pose. |

Bank 23 selects backsteps at `63A4` and applies the 60 and 30 HP thresholds at `6A86`. The knife stance is in the 20-27 range. The zombie sequences use the same 81/82 perspective markers as Leon. The mGBA regression checks the action, frame and position in seven scenarios. It also compares LCD crops for backsteps, injured walking and idle poses, the drawn knife and both zombie landings against Tigerbyte. Zombie pursuit decisions after landing may differ.

## Enemy sprite and ending audit

The cartridge spawn lists in bank 36 use enemy types `01`, `03`, `07`, `08`, `09`, `0A`, `0C` and `0D`. A controlled renderer probe compared all 2,767 ordinary poses from their exported lane sequences at X=5, 100, 195 and 220. It also checked 56 perspective poses with valid source and destination planes at X=55, 100 and 145. The comparisons ran the original drawing routine at `21:6698` in Tigerbyte and composited the native 32×32 hardware objects on the test host. The signed wrap in the cartridge's part coordinates and its edge checks at `21:6095` account for the missing piece in the mirrored zombie pose `3B`, frame 1, and the different clipping of broad alligator poses. The mGBA tests also check the Licker's windup and landing in both directions. The original selects those windups at `22:7462` and `22:7482`.

For the finale, a controlled trigger and equal clear times let Tigerbyte and mGBA compare the full 200×160 picture at each of the 47 displayed slots in scene `28`, including TIME and THE END. The cartridge returns to the first opening sequence with 65 black display periods before the next visible picture. The previous GBA build inserted a title image during that interval. The converter test now checks both the black screen and the first visible picture after the ending.

## Zombie recovery, camera edge and interrupted shots

Controlled Tigerbyte and mGBA probes start in the first street camera after a cold boot. The probes set up the same actor positions and poses, then use the game controls to aim and shoot.

| Probe | Cartridge result | GBA result |
| --- | --- | --- |
| The only zombie has 0 HP and remains in the room | The ambient roll at `20:4961` requested and played sample `0A`. Removing the actor from the same setup produced no such request. | The ambient roll stays enabled while the zombie record is present, including after death. |
| Leon faces left at X=100. A 7 HP zombie is being pushed left from X=5 on the near plane. Leon fires when it reaches the edge. | X went 5 → 1 → 0. The shot killed the zombie at X=0. The fall and prone poses `45` and `46` stayed on the left. | Horizontal motion now rejects a step across the screen edge. The same X sequence and death poses passed, with the rightmost 30 LCD pixels unchanged. A signed offscreen X is also clipped to its own side. |
| A 7 HP zombie at X=60 recovers from prone pose `19` | Rise pose `3B` displayed frames 0 through 4 once, then handed control back to the zombie AI. | The old build displayed frame 0 again. The regression now checks one complete rise and the immediate action change. |
| Leon fires left from X=100. A near-plane zombie starts its attack at X=75 during frame 1 of pose `4E`. | The zombie entered pose `24` while Leon stayed in `4E`, then `23:60FB` switched Leon to grab pose `6F` on his next update. The shot never reached frame 2 and ammunition stayed at 18. | The grab now waits for Leon's next pose update. A control shot with the zombie at X=45 displayed frames 1, 2 and 3 and used one round on both platforms. |

## Inventory and pause

### Lowered weapon and the 2026-11-29 reports

The supplied mGBA state `sslot1.ss0` is in street camera `00:07`.
Leon is at X=85, Y=155, facing right, in action `02`, frame 0, with
100 HP. The equipped item is `02` (shotgun), the magazine contains three
shells, and the native weapon selector is 2. This is the lowered-weapon
pose, which includes a handgun in Leon's lowered hand. Loading the state
in mGBA and pressing R selects shotgun draw `42`, then ready `2A`.
Pressing A selects `5A` and consumes one shell, leaving two.

The US cartridge behaves the same in a controlled first-street probe:
with equipped item `02` and weapon class `01` at RAM `0239`, it keeps
actor type `02` and idle action `02` until C is pressed. C selects
`42` followed by `2A`. The original drawing routine `21:6698` selects
the pose from the actor type, action and depth; the lowered pose does not
vary with the equipped inventory item. The port retains this cartridge
presentation. This supplied state is separate from the reported handgun
aim/fire sprites after a zombie push; that report remains unresolved.

### Intermittent post-grab weapon recorder

The refined report starts with Leon facing away from a zombie with the
shotgun already raised. After a push, the weapon is lowered, and the next
R can reportedly display handgun ready/fire graphics while the shotgun
remains equipped. The source's R dispatch changes the aim flag and starts
the common push animation; weapon selection in `weapon()` derives the
ready, draw and fire bases from the equipped native weapon class. Class 2
selects `28`, `40` and `58`, plus the facing. Push completion returns to
the ordinary lowered pose, also used by cartridge handler `23:699A`.

A controlled sweep on the reported `a8123330...` ROM used the supplied
camera-7 state as a starting point. It exercised 288 rear grabs across all
three planes, both horizontal facings, zombie types 1 and 3, both enemy
slots, four push delays and three rearm delays. All 288 actually grabbed
Leon and subsequently rearmed and fired the shotgun. No handgun action
was selected. Resident sprite-cache chunks also matched their ROM data
in native VRAM; destinations awaiting an upload were excluded. The private
scenario and results are `build/resident-evil-2/grab-sweep.py` and
`grab-sweep.log`. This sweep does not establish that the intermittent
reported visual fault is fixed.

Build an optional recorder with `scripts/build.ps1 -Re2WeaponTrace`.
Its default destination is `build/resident-evil-2/weapon-trace/`.
It retains the last 128 events in work RAM, including R before/after
dispatch, grab start, push completion, weapon updates, changed draw poses
and failed sprite-cache allocations. Records include the equipped item,
native weapon class, armed/grab flags, animation action/frame, calculated
weapon selectors and source sequence/pose/graphic pointers. The recorder
does not alter the save format or add an on-screen overlay. It is absent
from ordinary builds.

The cartridge-only diagnostic ROM is
`build/resident-evil-2/weapon-trace/resident-evil-2.gba`, 7,174,616 bytes,
SHA-256 `fc4b66c35d0a91d6bc1896eeb34c03b82e24ef75c508b5e4275bab564f1ed235`.
It passed the mGBA control probes, an end-to-end recorder test covering a
rear grab and subsequent shotgun shot, the existing gameplay/presentation
checks, the first typewriter save and cold Load Game. This diagnostic
build has not been tested on physical GBA.

Start it with a cold boot and New Game or an ordinary in-game Load Game.
Emulator states from another binary contain incompatible runtime pointers.
If the fault appears, immediately save an mGBA state with Shift+F1. The
PNG state retains both the current emulated machine and the preceding
recorder events. Decode it with:

```powershell
python scripts/resident-evil-2/reference/read_weapon_trace.py "path/to/state.ss0"
```

Pass `--out build/resident-evil-2/weapon-report.json` only when retaining
the full decoded report is wanted. The initial non-diagnostic `sslot1.ss0`
has no recorder. The diagnostic build was not promoted. The post-grab
report remains open; on 2026-11-29 the user explicitly made it non-blocking
until stable reproduction. This deferral does not mark the defect fixed.

### Backward camera entry candidate

The cartridge marks a backstep at `23:63AA`. Boundary handling at
`24:6021` reverses travel, and entry at `24:63B7` reverses the destination
facing. The port previously passed the travel direction without the
backstep flag, so the destination pose faced along the direction of travel.
The native step now supplies the facing and backstep flag together.

Controlled Tigerbyte and mGBA probes cross the left edge of the first
street camera at X=20 on each of the three planes. Forward travel faces
left; backward travel faces right. Both enter camera 1 at X=180, 171 or
162 and Y=155, 123 or 97 respectively, preserving that facing. Run
`python scripts/resident-evil-2/reference/test_controls.py --rom <candidate>`
for the mGBA regression. Its additional controlled push tests check draw,
ready and fire action IDs and ammunition for all three weapons and planes;
they do not establish that the player's reported visual defect is fixed.

The cartridge-only candidate is
`build/resident-evil-2/control-candidate/resident-evil-2.gba`, 7,173,972 bytes,
SHA-256 `e021f84a48a24c8f1b6ddddc50fb4202e3484163ce3fa5d31e27878afee5053c`.
The reported input ROM (formerly in `dist/`) has SHA-256
`a8123330ca56dd27d6167c7f59eaac55785f46574debca564cb4ea4239a7d36b`.
The candidate passed the existing mGBA gameplay checks through the first
save and cold load. A regenerated ordinary-input campaign tape then
defeated the crocodile at period 64891, entered the final encounter at
87556, reached the final cinematic at 93037 with TIME 00:23:19, matched
THE END, recorded the clear time and returned to the title at 93390.
The committed GBA tape reflects the corrected entry facing. The previous
tape depended on the incorrect backstep entry and is superseded.
Physical GBA verification has not been performed for this candidate.
This candidate was initially withheld while the post-grab visual report
remained open. It is superseded by the [pursuit build now in `dist/`](enemy-pursuit.md),
following the user's decision to defer that report until stable reproduction.

The GBA item grid uses the same directional moves during normal browsing and Combine. Up from handgun ammunition selects the handgun, and Up from the slot on the right selects the knife. Combine keeps focus inside the six bag slots. The mGBA test follows both columns and confirms reloading the handgun from 12/45 to 18/39 through Combine.

The green-herb recipe was reproduced in Tigerbyte and mGBA using the same controlled inventory with two herbs (item `06`) in separate slots, a knife between them, and 10 HP. The original touch menu needs a second tap on the target herb, while the GBA menu confirms the highlighted target with A. Both runs replaced the pair with one mixed herb (`1D`). Using it consumed the mixture and raised health from 10 to 90. The cartridge handles combining at `23:7B86` and herb healing at `23:7AA0`. The GBA test also passed with the source and target swapped.

| Original action | Observed result |
|---|---|
| Pause on the street | The current scene freezes behind “Press PAUSE to continue.” Another Pause resumes the scene. |
| D on the street | Opens the equipment screen. D returns to the street from the item screen or file reader. |
| Touch MAP at (7,0) | Displays the STREET floor plan and a position marker. |
| Touch FILE at (5,0) | Opens the list of twelve files. Down selects the next file and A reads it. A in the document returns to the list. All twelve first pages were opened from a new game. |
| Touch the knife at (11,3) twice | Selects the knife and opens EQUIP / CHECK / COMBINE. CHECK shows its description. |
| Touch EQUIP at (7,3), then YES at (6,9) | Equips the knife, sets $0268 from 1 to 3, empties the magazine and transfers its contents to the reserve (18/45 becomes 0/63). |
| Touch QUIT at (11,0) | Returns to the title and restarts the opening. |
| Menu on the street | Opens the system exit confirmation. Right followed by A can return to gameplay. |

The map's count and five-byte drawing records start at ROM offset `0x6803B`. The file pages have big-endian addresses, `FF` line breaks, and `FE` page terminators. The first two document directories are at `0x6BB54` and `0x6E000`. The inventory uses its own graphics. The reader and the simple pause message use the system font on game.com. Supplying the supported external BIOS reproduces the original 8×8 reader glyphs from DMA page 6. A cartridge-only conversion uses a replacement font. The first page begins at (0,8) and each FF advances eight pixels. The cartridge arrow occupies (185,152) through (199,159).

From a new game on the first street, Pause on the cartridge freezes the current scene and brings up the original message. D opens the separate inventory, and touching FILE opens the numbered list. On GBA, Start opens the inventory and freezes the room and clock. Selecting FILE with the D-pad and A opens a framed list with the cartridge document titles. The inventory also accepts the ammunition code while L is held, as described in the [controls guide](resident-evil-2.md#unlimited-ammunition).

In Tigerbyte, the clock fields at `$D7–$DA` stayed fixed throughout Pause. B five times, then D and B set bit 2 at `$D6`. After resuming and firing, ammunition changed from 18 loaded and 45 in reserve to 1 loaded and 45 in reserve. The mGBA test observes the same counts after two completed shots with the inventory code active.

The comparison environments were Tigerbyte for the original cartridge and mGBA for the port. Original cartridge hardware and physical GBA timings remain unverified.

The US cartridge marks the selected answer in the pickup and equipment confirmations with a triangle. The GBA port underlines the selected answer to keep the YES and NO glyphs clear. In mGBA, both focus positions retained the original glyphs in both dialogs. On the street, choosing NO left 45 reserve rounds and choosing YES raised the reserve to 85.

## Police station and records

The tape `inventory-street.txt` shoots the first zombie, equips the knife, switches back to the handgun and crosses two camera boundaries. Tigerbyte reached camera 1 at frame 4978 and camera 2 at 5095. Both platforms counted 12 loaded and 45 in reserve after the encounter, 0/57 with the knife, and 18/39 with the handgun re-equipped.

The longer original `police-save.txt` tape reached the typewriter in area 1, camera 04 at frame 28958. Saving consumed one of four ink ribbons. With the resulting NVRAM, `load.txt` selected KEEP at BIOS boot and Load Game in the cartridge. It restored 7 loaded rounds, 13 in reserve, three ribbons and the saved time of 00:05:50. The player had 40 health when saving and 100 after loading.

`python scripts/resident-evil-2/reference/test_gameplay.py --bios-font` exercises the GBA build with the external BIOS font. The test compares the first page of all twelve documents, the floor plan, handgun description, knife and ammunition against Tigerbyte. It checks the GBA Files layout, selection, return from reading a document, return to inventory, Start pause and the ammunition code. It reaches the first police typewriter from New Game with ordinary controls, checks the TIME graphic against the original, then cold-boots the saved game. Omit `--bios-font` for cartridge-only builds. Route timing and ammunition depend on the inputs and encounters.

A subsequent mGBA route from this checkpoint obtained item 17 in 01:01, exchanged the knife for a first-aid spray in 01:0F, pushed both pairs of movable objects in 05:13/14 and 05:03/04 for 18 and 1C, and equipped the lighter in 01:20 for 14. The two sockets in 05:35/36 yielded 15. This unlocked the room containing 16 in 01:08, followed by the locked door in 01:3E and entry into area 02. Area and camera identifiers in this paragraph are hexadecimal.
In area 02 the route pushed the object in camera 0A to unlock the path through 19. In area 03 it exchanged items at the box, pushed the object in 26, obtained key 1A in 27 and spent it at 0C. In area 06 the route activated the trap in camera 19, returned from 18 and defeated the crocodile with a handgun shot before proceeding through 17 and 24 to the laboratory. Laboratory item 1B from 04:1F changed the route at 04:1B, and item 11 from 04:5F opened the final corridor beyond 04:4B.

On the original, the trap switch in 06:19 at x=30 on the front plane plays scene 1A and sets $D6 to 30h. The crocodile starts in camera 18. After returning to 19, staying on the front plane near x=73 allows a random encounter check to move it into the room. Leon changes to the middle plane and shoots right once the crocodile has the canister. The native replay verifies the resulting $C2 bit 6 before proceeding.

## Complete cartridge campaign

`python scripts/resident-evil-2/reference/capture.py scripts/resident-evil-2/reference/campaign-gamecom.txt build/resident-evil-2/original-campaign --verify-campaign` replays a fresh Tigerbyte BIOS boot through the return to the title. Every transition comes from the recorded controls, including touch coordinates. The test reads the crocodile and final enemy flags, initial boss health and the complete THE END image.

The cartridge route uses the first police typewriter at display period 28958, defeats the crocodile by period 174583, and enters the laboratory at 181678. Leon reaches 04:6B at period 228988 with 70 HP, a handgun with four loaded rounds and 120 in reserve. The enemy starts with 125 HP and its defeat flag is set at period 235426. Leon survives with 50 HP. Scene 40 displays a clear time of 00:51:00, and the original THE END checkpoint is period 236285. The original and GBA routes use different movement, combat and menu inputs, so the clear times describe the two recorded runs.

## Complete GBA campaign

To record this route with native-speed video and audio, run `py -3 scripts/resident-evil-2/record_playthrough.py`. It uses the installed mGBA libretro core and FFmpeg (on PATH or from the user-installed `imageio-ffmpeg` package). The output is `dist/resident-evil-2/playthrough.mp4`, enlarged to 960×640 with nearest-neighbor scaling, plus a JSON manifest with the ROM hash, timing and route validation. Chapters mark New Game and the cold restart with Load Game. The route starts with clean SRAM; it does not read or replace the player's save file. Temporary media stays in `build/resident-evil-2/` and is removed on success or failure. Existing output is never overwritten.

`python scripts/resident-evil-2/reference/test_gameplay.py --bios-font --campaign` begins with New Game, picks up the shotgun and damages street enemies, reaches the first typewriter, cold-boots with its SRAM, selects Load Game, and plays through the return to the title. After loading it collects shells and fires seven shotgun rounds, including an automatic reload, before storing the shotgun and continuing the puzzles. The campaign replay uses the recorded buttons in `campaign-gba.txt`; it verifies shotgun consumption/reload, rooms, acquired keys, the ending and the clear-time record. Input lines hold the listed buttons for the stated number of display periods. An empty button list releases the controls.

The verified BIOS-font build has SHA-256 `aeba1835aa73bb0ab0aa190cf5ba7bd39d65657a020c0e1dcfa275db1601b1ad`. In Windows mGBA the typewriter was reached at period 22975 from a clean boot, showing 00:04:53. After the cold boot and load, Leon defeated the crocodile at 71183 and reached the full 125-HP final encounter with 70 HP. The route waits for a natural 20-HP boss strike before continuing the fight. The final cinematic started at 101749, showed 00:26:02 and restarted the opening at 102103. THE END matched the original SHA-256 `84ac973156d3f3169e420eaae99511607d3a879292acecf68d8adda3600b1b3c` across all 32,000 LCD pixels. The replay also checked the clear-time SRAM record. Period counts start at each boot. See [the enemy combat comparison](enemy-combat.md) for contact, damage and PCM-driven timing regressions, and [the final-boss report](final-boss-position.md) for the earlier positioning evidence. Use `--output dist/resident-evil-2/playthrough-enemy-audit.mp4` with the recorder when retaining the old reported videos.

To regenerate the tape after an engine change, run `python scripts/resident-evil-2/reference/generate_campaign.py`. Its default output is `build/resident-evil-2/campaign-gba.txt`. The pilot reads room, pose, carried items and puzzle flags, then sends ordinary D-pad and button presses. The waypoint file covers the specific audited route. At the final encounter the generator explores button sequences using mGBA snapshots. It writes a tape only after a separate run replays those buttons from the ordinary SRAM save, matches THE END to Tigerbyte and returns to the title.
