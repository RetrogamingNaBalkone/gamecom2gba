# Sonic Jam cartridge research

The supported US dump is 2,097,152 bytes. Its SHA-256 is
`72ec035f7225ad962639dbc07a9ad712d1e94a07c30ea7714fc5d772b3f06abe`.
The SHA-1 `393a98138c8825ed61990e1b15e1967f87068ac6` and CRC32
`8b4a63f9` match MAME's `sonicjam` entry for cartridge 71-734.
[MAME software list](https://github.com/mamedev/mame/blob/master/hash/gamecom.xml)

## Reproduce the analysis

The local Ghidra 12.1.2 project is
`build/sonic-jam/ghidra/SonicJam.gpr`. The companion `SonicJam/` directory
contains `listing.txt` and `pseudocode.c`. The importer uses the repository's
`SM8500:BE:16:cart` language and reads [the symbol map](../../analysis/sonic-jam/symbols.txt).
See [the Indy 500 notes](../indy-500/cartridge.md#tools) for the shared language installation.
The reference runner uses the shared Tigerbyte source and Zig installation,
the supported cartridge dump, and both US BIOS ZIPs under `originals/`.

To inspect the converter's rendered level layers, set `GAMECOM2GBA_DUMP` to a
directory under `build/sonic-jam` and `GAMECOM2GBA_DUMP_LEVEL` to a hexadecimal
level ID from `00` through `0B`. The conversion writes three gzip-compressed
PGMs for that level. Use `all` when the analysis needs every level.

```powershell
$routes = 'sonic3', 'sonic2', 'sonic-knuckles', 'characters', 'sonic-knuckles-defeat', 'special-mode'
foreach ($route in $routes) {
    $capture = "build/sonic-jam/replay-$route"
    py scripts/sonic-jam/reference/capture.py "scripts/sonic-jam/reference/$route.txt" $capture --coverage --dma
    if ($LASTEXITCODE) { throw "Capture failed for $route" }
}
$captures = $routes | ForEach-Object { "build/sonic-jam/replay-$_" }
py analysis/sonic-jam/import-cartridge.py @captures --project SonicJamReplay
py analysis/sonic-jam/inspect-assets.py @captures
# Same import, also following untraced branches and jump tables from the traced code:
py analysis/sonic-jam/import-cartridge.py @captures --project SonicJamFlow --follow-flow
```

By default the runner keeps only labelled PNG checkpoints, `functions.csv` and `events.csv`.
Use `--updates` for gameplay comparisons, `--sound` for sound register writes
and `--coverage` for both cartridge maps. Combine flags as needed.
For a short DMA investigation set `CAPTURE_DMA_FROM` and `CAPTURE_DMA_TO` to the first and last frame.

`coverage.bin` records executed instruction starts in four planes, one per CPU window.
`updates.csv` holds the internal RAM at each entry into the level update `23:6053`.
With `CAPTURE_TRACE=path` and `CAPTURE_TRACE_UPDATE=n` the capture also lists
the cartridge instruction addresses executed in level update `n`.
`functions.csv` records the first observed call into each function entry.
`reads.bin` covers CPU reads, including instruction fetches. With `--dma`, `dma.csv` records
blits at execution, with the ROM page, rectangle, palette and destination.
`events.csv` records BIOS requests, level initialization and sound indices.
`--full-state` adds `state.csv` with the frame-end state and cumulative entries into the level
update at `23:6053`. The screenshots and raw traces stay under `build/`.
The Ghidra listing disassembles the captured instruction starts. Use it and
the recorded bank values to check pseudo-C around indirect jumps, BIOS calls
and branches outside the captured routes. The saved project decoded all
8204 traced instruction starts and identified 340 function entries.
Ghidra produced pseudo-C for 322 functions and recorded diagnostics for
the other 18.

## Startup and bank map

Addresses use hexadecimal `bank:CPU address`. The file offset for a CPU
reference is `(bank << 13) | (address & 0x1fff)`. CPU banks below `20` select
external BIOS. `MMU1–4` at `25–28` select four consecutive 8 KiB windows
starting at CPU address `2000`. The hardware palette and 200×160 LCD match
the Tigerbyte captures. [MAME MMU and DMA](https://github.com/mamedev/mame/blob/master/src/mame/tiger/gamecom_m.cpp) · [MAME display and palette](https://github.com/mamedev/mame/blob/master/src/mame/tiger/gamecom.cpp)

| Window | Observed use |
|---|---|
| `2000–3FFF` | External BIOS bank `02` during the game. Cartridge BIOS wrappers dispatch via `02:20F1`. |
| `4000–5FFF` | Bank `20`. Header at file offset `040000`, entry at `20:4020`, common rendering, collision helpers, pause and audio. |
| `6000–7FFF` | Code overlays `23`, `24`, `25`, `26` and `29`. Bank `23` contains the level loop, `24` terrain and HUD, and `29` game/character menus and level initialization. This window also maps PCM data while the cartridge audio interrupt runs. |
| `8000–9FFF` | Scene table in `21`, level directory and related tables in `27`, terrain in `28`, `2A`, `2D`. Other observed banks provide additional data. |

On the test tapes the console first probes the cartridge with request 3
at display period 62. Request 0 begins the game at period 1519.
At `20:402D` the cartridge reads a three-byte scene record in bank `21`
and caches its bank in `00C6` and CPU address in `0208–0209`. Request 1
maps the cached bank into `6000–7FFF` and jumps through the cached address.
The table starts at file offset `042000`.

| Record | Target | Role |
|---|---|---|
| `21:8000` | `24:697F` | Boot/title initialization |
| `21:8003` | `24:69B1` | Cold opening sequence |
| `21:8006` | `29:6000` | Game Select initialization |
| `21:8009` | `29:6052` | Animated title and Game Select |
| `21:800C` | `29:60AB` | Character Select |
| `21:800F` | `29:6709` | New game |
| `21:8012` | `23:6053` | Level update |

## Level data and rendering

The directory at `27:8630` (file offset `04E630`) contains 12 records,
13 bytes each. Code at `29:69FE` indexes it with `00DE × 13`. A one-byte
MMU bank and a big-endian address lead to the terrain header. Six further
big-endian pointers in bank `27` lead to related data. The routine at
`29:6A85` follows the pointer at record offset `+5` and walks a counted
list of six-byte records. The precise roles of all six pointers remain open.
The progression at `23:60B1` increments the level index and wraps it at 12.

| Level IDs | Mode | Terrain bank | First header | First dimensions in pixels | Terrain DMA pair |
|---|---|---|---|---:|---|
| `00–03` | Sonic 3 | `28` | `28:803A` | 8352 × 1264 | `48/49` |
| `04–07` | Sonic 2 | `2D` | `2D:8044` | 8576 × 1680 | `4A/4B` |
| `08–0B` | Sonic & Knuckles | `2A` | `2A:8050` | 10064 × 3104 | `4C/4D`, with `4E/4F` on the second terrain path |

The terrain header starts with two big-endian dimension words and a section
count. At `24:603A` the renderer loops over six-byte records containing a
section pointer and X/Y origins. A section starts with dimensions and a
placement count. The placement loop reads a metatile ID and two big-endian
offsets. `24:608E` follows the metatile pointer in the terrain bank's
table at `8000`. Two bytes give the metatile width and height in cells.
Each subsequent byte selects a 16×16 tile. At `24:60DB` its low nibble
gives source X / 16, its high nibble source Y / 16. The level tilemap
pointer list and bank/page pairs are at `24:6000` and `24:6018`.
The extra Sonic & Knuckles terrain path selects `4E` at `24:61E7`.

The DMA source formula in the controller's coordinates is
`(DMBR << 14) + 64 * sy + (sx >> 2)`. Pixels use 2 bpp, most-significant
pair first. The hardware remaps colors through DMPL and skips source zero
when overwrite is disabled. At `20:4C13` the first blit goes through kernel
service `1D`. The second increments DMBR, sets DMPL to zero and clears the
overwrite bit, so the odd page acts as a mask. Other layers use different
descriptors. `20:41C2` uses adjacent pages to draw sprite pairs.
[MAME DMA implementation](https://github.com/mamedev/mame/blob/master/src/mame/tiger/gamecom_m.cpp#L441-L548)

## Timing, input and gameplay state

`23:6000` builds held and newly pressed input masks at `00EA` and `00EB`.
`23:6053` dispatches the level update. The player position is in
`00FC–00FF` (big-endian X then Y), camera X/Y at `00F8–00FB`,
ring count at `025A–025B`, and lives at `0210`. `24:68B0` increments
and displays seconds/minutes at `020E–020F`. The update and LCD rates are
distinct. Between the stage-entry and landing/ring checkpoints, 178 display
periods contained 26 level updates in Sonic 3 and Sonic 2, and 28 in Sonic &
Knuckles. This is about 8.7–9.4 updates/s at Tigerbyte's 59.73 Hz LCD rate.
The same intervals contained 5301, 4682 and 5574 ROM-to-VRAM DMA transfers
respectively. These windows describe early gameplay with scrolling and a jump.

On the original, Left/Right cycle through Game Select and Character Select.
A confirms both and jumps in play. The tape's touch is on the BIOS cartridge
icon. No touch was needed after the BIOS handoff on the recorded routes.
PAUSE opens and dismisses the gameplay pause box. B, C and D were tested
as code keys in the paused game. Their complete in-play behavior and other
character abilities remain open.

## Audio

The initial analysis below is historical. The implemented formats and corrected table boundaries are described in [audio.md](audio.md): selectors `80–8C` are raw unsigned PCM; `00–09` use the BIOS ADPCM service with linear cartridge addresses. The converter needs no BIOS. See also the updated [presentation and hidden-content audit](presentation-and-content.md) and [scenery formats](scenery.md).

`20:488A` uses selector bit 7 to choose between three-byte pointer
tables at `20:527C` and `20:529A`. They contain 10 low selectors and
13 high selectors (`80–8C`), respectively. The low path uses BIOS service
`33` to decode ADPCM from a 24-bit linear cartridge address. The high path
reads a banked cartridge header and `20:5C59` plays raw unsigned PCM.
The delta-table interrupt `20:562A` belongs to the low path, not the high
samples. Ring collection called selector
`80` (`85:6000`), a jump called `89` (`89:60BC`), and the third
pause code called `8A` (`89:6E40`). Selectors `80` and `8C`
point to the same sample.

The music selector at `00C7` indexes two channel sequence tables at
`20:5F5D` and `20:5F6D`. Both point into bank `21`. The opening/menu
replay requests music IDs `01`, `05` and `08`. The initial level
requests IDs `01`, `02` and `03` in Sonic 3, Sonic 2 and Sonic &
Knuckles respectively. `24:63CE` maps all 12 level IDs to music IDs
`01–04`. The captures show wavetable and DAC writes. They do not yet
identify every command in the channel sequences or every sound's trigger.

## Engine data used by the port

The [GBA port](sonic-jam.md) reads these structures. Addresses are relative to their bank.

| Structure | Format |
|---|---|
| Action tables `27:8000` (Sonic), `27:8A0C` (Knuckles, `00E0` bit 0), `27:86F0` (Tails, bit 1) | Word per action ID. A record holds the last frame index, flags (`00ED`), then words for frames, velocities and transitions (`23:65AC`). |
| Frames | Five bytes: bank 22 descriptor, hot-spot X/Y (bit 7 flips), duration in updates (`23:6028`, `25:6069`). |
| Velocities | One X/Y byte pair per frame: sign-magnitude, bit 6 for "first tick only", bit 5 forces the value. `FE` takes the jump pair from `29:68B2` by the ground segment class, and `FF` keeps the current velocity (`29:676A`). |
| Transitions | Count, then mask/action pairs. Bit 6 tests new presses, bit 5 inverts, mask `00` means no input, bit 4 of the pressed byte is the end of the animation (`23:60D7`). Input bits: 0 up, 1 down, 2 left, 3 right, 7 A (`23:6000`). |
| Metatile collision | Descriptor `+0B` points to a bank 2E word per metatile. Each list has a count and seven-byte segments: class, X, Y, width and signed rise. Class bits 0–2 give the ground class (`00EE`), bit 3 marks a wall, bit 4 a ceiling (`23:6C38`, `23:71EE`, `23:7390`). |
| Ground movement | `23:6BA3` copies the horizontal step to `00F7` once and scans the metatile lists near the player with `23:6C38` (in the air: walls and slope sides) or `23:6D4A` (on the ground). On a sloped segment the step is moved along the slope. X advances by the step times width / (width + rise), Y follows the slope, and `00F3` records how the step met the segment: 1/3 entering from the left/right, 2/4 crossing it, 5/6 leaving it, 7 staying on it. The routine either ends the step (`00F7` = 0) or sets `00EE` bit 7 at the segment's end. `23:6C2F` then clears the bit and scans again from `23:6BA5`, keeping the rest of `00F7`. Divisions truncate to bytes as the code does. |
| Surface tracks | Descriptor `+07` points to a bank 2E list: count, then per entry a type byte, origin X/Y words and start/end position words. With type bit 7 there are two start/end pairs, selected by the entry's bit in `0241` (entry number counted from the end of the list, `23:6660`). With bit 6, 16 bytes follow: two eight-byte lists, also selected by that bit. A list with first byte 1 is a one-shape collision list (wall or floor, `23:6AEB`, `23:6687`). Otherwise the list holds X, Y, start and end words of a type 2/4 path. Types (`23:6387`): 0 a loop of four quarters of 4Bh positions from the quarter table `2E:93A5` (`2E:93F3` from level 08); 1 a corkscrew (X swings over A0h pixels, Y = −position × 17/40); 2 up and 4 down, one pixel per position; 3 a hill (up at half a pixel per position to A0h, flat to B6h, then down). The point's ground class goes to `00EE`. |
| Track state | `00EC` bit 0 is set while on a track. `0239` is the position, `023B` the entry number, `023C` the type. The horizontal step moves the position (`23:6845`). At an end the player leaves with the rest of the step. At the middle of a loop (class 4) the entry's `0241` bit flips and the other half continues (`23:68E1`). The player gets on at a start (end when going left) within the step (`23:68FE`), from the air at a loop point within a pixel of the feet (`23:69EC`, `23:6283`, ranges by direction and side at `23:62FF`), or by the vertical step (`23:6687`, `23:630F`). On type 1, holding left or right slows the player down. On other tracks the ground velocity rules apply (`29:6737`). |
| Moving platforms | Descriptor `+03` points to a bank 27 list: count, then eight bytes per platform. They are a width index into `27:92CB` (40h, 30h, 80h), flags, X/Y words and a motion byte pair r14/r15 (`23:78BA`). Flag bit 3: does not move. Bit 4: follows `02B2` (0 to 960h by 60h, `23:6602`). Bit 5: follows `02B4` (swings between 0 and 960h by 3Ch, direction `02B6` bit 1, `23:661C`). The offset is the phase divided by bits 0–6 of r14 (X) and r15 (Y), and bit 7 negates it (`23:79B0`). A falling player lands within the step. A platform moving down catches the feet up to one step of its motion below its top. Standing on it, the player moves by the difference to the next phase (`23:7A19`, `23:7A4C`). Width index 0 is drawn with `24:66C0` (`22:8299` in Sonic 3, `22:8E92` otherwise) 8 pixels above its top (`24:6657`). Index 1 is the lift of levels `00`/`02`, drawn from the scenery list of `20:4DF5` lower by `02B2`/1Eh (`20:4E35`). Levels 08–0B have none. |
| Start positions | `29:6B0E` per level: count, then X/Y words. The camera starts 120/50 pixels before them (`29:6AC5`). |
| Rings | `24:647C` per level, bank 2C: count, then X/Y words. Bits from `025E` mark collected rings. A hit lies within 16h pixels of one of three points on the last step (`24:6245`). |
| HUD | Labels `22:9054`, `905E`, `9059` and the colon `8F7D`. Digits from `20:4982`, icons from `24:68AA`. The score is BCD in `020B–020D`, most significant byte at `020D` (`20:4941`). |
| Scenery | `20:4466` lists in bank 24: groups with byte or word coordinates and bank 21 records. A record either points to a bank 22 descriptor or fills a rectangle. Bit 15 of a group word makes it depend on a RAM flag. |
| Descriptors | `22:801E–9301`: 967 five-byte rectangles (width, height, source X/Y, page). Sprites and menus use the page pair, with the odd page as a white mask. |

| Enemy lists | `2B:94AA` per level: count, then type, Y and X words. `2B:94C2` maps the type (00–0B) to a script. Bitmaps of one bit per entry: `00CC` pending in this pass, `02A5` gone, `02AD` alive (`26:69E6`). |
| Enemy scripts | A word per script frame (`027C+channel`), each leading to nine-byte steps closed by `FF`: timer, `029C` flags, `00D2`, `00D3`, sprite index into `2B:8F4C`, hot-spot X/Y, X/Y speed (`26:6B03`). The channel is the entry number mod 3. Dead enemies take the second script of the pair list at `2B:9E0C`. |
| Enemy parts | Attached sprites by `00D2`/`00D3` in `2E:861D` and `2E:8238`, further parts in `2E:84C3` and `2E:801D`. Second sprites (projectiles) use the directory at `2E:8000`: a count, then four-byte records (descriptor word, nominal upper distance byte, lower distance byte), with programs at `2E:87DB` (`26:7774`, `26:7823`). The seven descriptors are 83AC, 8CEE, 8569, 8492, 8E60, 868B and 81B3. `26:778B` loads the current descriptor into rr2, overwriting the upper distance previously read into r3 at `26:7787`. `26:779E` therefore subtracts the descriptor's low byte as the actual upper trigger distance. The lower distance survives in r7. The port preserves that register dependency; it does not substitute the directory's unused upper byte. |
| Damage | `20:5055` marks enemy contact (`00DD` bit 1) unless `00ED` bit 5 (attack) is set. `20:4FE6` checks it with the level's hazard list (record +9, via `20:4E72`) or the fixed box of level 00. `20:506C` scatters up to 24 rings (`0277–0279`, paths at `24:63DA`). |
| Objects | Record +5 groups: box pointer and origin, then type/X/Y per object. One state byte per object at `02C8`, initial values at `29:6BB6`. Contact sizes at `27:9538`, handlers at `29:71F5`, animation limits at `29:72EC`. Sprites: a word per type in the four tables `25:6F5B`, `25:6FBB`, `25:6FEB` and `25:6F8B`, each leading to a count and seven-byte records (flags, X, Y, descriptor); `25:6FEB` selects the frame by the state. |
| Blocks | Record +9: count, then flags and X/Y words. `((flags - 1) × 8) & FF` selects an eight-byte shape at `27:9243` (`27:92BB` when bit 4 of flags−1 is set): descriptor, drawing offset, collision offset, width, height. Bit 7 of the width or height marks a breakable block, flag bit 7 a spike (`20:4FE6`), bit 5 a rock with debris (`24:6764`), bit 6 a monitor whose low bits choose the reward (`29:79AB`). `02B8–02BF` keep one bit per block present, counted from the end of the list. |
| Checkpoints | `29:6B0E` after the start position: X/Y words. `02C4` keeps one bit per checkpoint passed (`29:6F94`). |
| Boss arenas | `2B:808C` per level: fourteen-byte records, one per boss channel (`0282`): camera range that starts the fight as two offsets from the arena X (`26:6792`, level `00`: FE98h and FED8h), the offset of the left camera limit (`0233`), the offset of the X from which the fight runs (`00D6`), the script table (rr12, `2B:822A` for level `00`), arena Y (`00F6`) and X (`00F4`, 1DF4h). Levels `02` and `09` place the arena at the camera (`26:6830`). The entry copies `2B:8000` over `027C-02B1` and `02C8-02E2`, sets `029E` bit 5, `029F` bit 7 and the hit count `02AD` from `2B:8168` (`26:67AA`). |
| Boss state | In a fight the channel X offsets are words (`02C8/02CA/02CC`, sub-objects `02D0/02D2/02D4`) instead of the bytes `028F`/`0295` (`26:6D30`, `26:7D5C`). Camera limits per script frame from `2B:819C`, `81DE`, `81F6`, `820E` through `2B:81B4` (`26:6757`). `02D6`: bit 0 moves the camera by `02CE`, bit 1 the player column by `02CF` (`23:7D7D`), bit 2 keeps the view low (`23:7DDA`), bits 3/4 select the pieces `2B:8F2C`/`8F3C` (`26:6199`), bits 5-7 the hit blink with DMA palettes 90h/40h (`26:72EE`, counter `02D7`, `26:733E`). A step flag bit 2 in `00F1` hits the boss (`26:71CA`); `02AD` reaching 0 ends phase 1, `029F` bit 6 starts phase 2 with the count from `2B:8182` (`26:6974`); step flag bit 3 in `029C` sets `029E` bits 4 and 7 (`26:68BC`). The end of a script frame is level code at `26:651D` (level `00`, `26:6535`: frame 0A locks the controls, 0B/10 switch the pieces, 11 ends the fight). Explosion clouds: `2E:8D2F` per level, X word and Y byte per cloud from `00D8/00DA`, the descriptor advancing through 8B2C, 8A1E, 8DB1, 83C5 (`26:79EC`, `26:7FCB`). The table at `26:7B04` (end of a sub-object frame) holds 0 for levels `04`, `08`, `09` and `0B`. |
| Stage clear | `29:7A1B` (from `20:4D1D` after the drawing pass) sets action 0E when `029E` bits 5 and 7 are set; `27:86CC` holds per level a flag and an X for an end at a position, flag 0 on all twelve levels. Action 24 runs the tally `23:7E1F`: once `0239` bit 7 is set, `023A` = (9 - `020F`) x 5; from `02B7` = 0A each update moves one ring, then one time step, as 100 points (`20:49AF`); `0214` bit 4 (new A press) moves the rest at once. At the end `23:7F72` flashes, `20:42BF` keeps the high score, `00DE` is incremented, `02C4`/`02C7` cleared and `02C6` bit 5 set. `23:6062` then counts `02C7` per pass and draws `25:6DB5`: picture `22:8ED3`, the character name (`25:6E4D`, after the fourth level `25:6E41`) after 1Eh, GOT THROUGH ACT (`22:90C7`) and the act number (`25:6E59`) after 32h. Above F0h it starts the next level (`20:4D33`, `23:7F39`) when `00DE & 3` is not 0, otherwise it waits for A (`0213`/`0214` bit 4) and sets C4 to `8003`, then `20:4029` adds 3 and dispatches scene `8006`. The retained confirmation immediately opens Game Select. |
| External RAM | `E000-FFFF`. In the level captures only `FC00-FCF4` is not zero. `24:63EE`, the word after the lost ring paths, reads `F6CE` for time 20, so no ring is drawn or collected then. |

`23:613B` compares the action with `@rr4` eight times without advancing `rr4`. Of the list at `23:6218` (`13 0B 02 13 0A 15 24 1F`), only action 13 skips the facing update after a transition. In `23:7064`, `r13` is the low byte of the target's offset into the segment, computed just before, not the start position saved at `23:6F68`.

`BTST r,#m` tests a mask: `23:7095` and `23:7327` test the ground class (`00EE & 7`), not bit 7.

The level update is CPU and DMA bound. It takes five or six display periods on flat ground and up to 11 in some jumps. BIOS menu timers count ticks of three display periods. The level clock adds a second every 16 ticks (`20:4C4B`).

## Hidden content and reachability

| Category | Search and result |
|---|---|
| Menus | The dispatcher at `20:402D` references seven scene entries. The pause handler at `20:5321` matches the table at `20:5471` and calls through the three pointers at `20:546B`. The literal `PASSWORD` at file offset `052576` was unread in the six replays. No call or menu path to it was established. Use unconfirmed. |
| Levels | `27:8630` and `24:6000` provide matching sets of 12 indexed entries. IDs `00`, `04`, `08` ran through the normal menu. The other nine have code-backed references and distinct terrain pointers. Their normal progression and any additional level data remain to be checked by a full playthrough. |
| Graphics | Compared the terrain table references, mask-page code and recorded ROM-to-VRAM source pages. The six replays used 56 pages after game launch. In particular, `4E/4F` at `138000/13C000` appeared later in Sonic & Knuckles after being absent from the short replay. Individual images on unobserved pages have unconfirmed use. The DMA inventory counts source pages and does not establish reachability of every tile on those pages. |
| Enemies and objects | The enemy scripts `2B:94C2` cover types 00–0B; every type appears in a level list (00–04 in Sonic 3, 09–0B in Sonic 2, 05–08 in Sonic & Knuckles). Object handlers exist for types 00–17h. Types 0Dh, 0Eh and 10h–14h have no contact handler (`29:791A` returns) and act as scenery. Their reachability on the recorded routes was not checked. Use unconfirmed for types not met in a replay. |
| Sounds | Effect `81` (`85:7364`) is referenced by the normal roll transition `29:67F4`. Music `04` is assigned to levels `03`, `05` and `0A`. Music `06`/`07` and low effects without a recovered trigger have unconfirmed use; see the updated audit. |

The [updated audit](presentation-and-content.md) supersedes the reachability conclusions above: music `04` and effect `81` have ordinary gameplay references, object lists contain the questioned types, and scene `8003` is the opening. Unconfirmed use remains explicitly distinguished from unused data.

The lift renderer publishes scratch scroll words even if its draw list is
empty: `20:4E35–4E48` writes camera X to `00D0` and camera Y minus
`02B2 / 1Eh` to `00D2`. These bytes also serve as enemy part selectors.
When a terminal boss step returns from `26:60DC` before loading new `00D2`,
`26:74A7` still sees the renderer's value. Omitting that publication left
the native level `02` attached-part counter `0283` at 01 instead of 00
after update 6413, although player fields matched. Six ordinary original
boss entry/return pairs reproduce the dependency; the native boss routine
matches all six when given their actual input RAM. Restoring the shared
scroll writes in `objects_lift()` closes the full route's 37 counter
differences. Regression comparisons now cover 6,145 observed states through
level `03` entry, 4,227 through the Sonic 2 finale and 11,417 through the
Sonic & Knuckles finale, with no player or `027C–02E2` differences.

The [earlier pause-code audit](../gamecom-unlock-codes.md#other-cartridges)
records the extra-life and alternate-damage handlers. This analysis replayed
the third sequence on Sonic 3. `20:5395` set bit 0 of `020A`, wrote
`01/C8` to `02C0/02C1` and selected effect `8A`. `29:6EC7` also
seeds the counter when this flag is set, and `23:6111` uses the flag
to allow Sonic flight action `21` on an otherwise gated path. The authored
GBA controller replay verifies this third code, its `8A` confirmation, pause
freeze and resumed movement. Normal Tails flight is also exercised throughout
the four-act campaign routes.

## Verified routes

All six replays started in Tigerbyte with clean state and the unmodified
US cartridge. No physical game.com or GBA hardware was used.

| Replay | Checkpoint |
|---|---|
| [Sonic 3](../../scripts/sonic-jam/reference/sonic3.txt) | Right and A moved X from 100 to 200 and raised the player 48 pixels above the ground. Rings reached 2 at period 2837. Paused state held at period 2900, then resumed. |
| [Sonic 2](../../scripts/sonic-jam/reference/sonic2.txt) | Menu selected level `04`. Rings reached 2 at period 2915. After pause, X advanced from 320 to 598. |
| [Sonic & Knuckles](../../scripts/sonic-jam/reference/sonic-knuckles.txt) | Menu selected level `08`. Ran, jumped, landed, paused and resumed on different terrain. |
| [Character Select](../../scripts/sonic-jam/reference/characters.txt) | Saw Sonic, Knuckles and Tails in the normal carousel. Selected Tails and verified movement and jump in level `00`. |
| [Defeat](../../scripts/sonic-jam/reference/sonic-knuckles-defeat.txt) | Holding Right led to retries in level `08` and then GAME OVER with zero lives at period 7597. |
| [Third pause code](../../scripts/sonic-jam/reference/special-mode.txt) | Observed handler `20:5395` and confirmed the RAM changes and sound selector above. |

The Sonic 3 ring-and-pause route gives a short reference with checks on
menu input, player motion, collision, audio, HUD and a frozen clock during
pause. The stage clear route ([stage-clear.txt](../../scripts/sonic-jam/reference/stage-clear.txt)) plays level `00` with its boss to the start of level `01`: arena at update 1856, boss beaten at 2083, tally to 2125, level `01` at 2366. The later four-act campaign replays now reach all twelve acts and their
final result screens with ordinary controller input. See the dedicated
[Sonic 3 route](sonic3-route.md), [Sonic 2 route](sonic2-route.md) and
[Sonic & Knuckles route](sonic-knuckles-route.md) for their exact evidence,
scripted boss exits, clock/score differences and return-input outcomes.
