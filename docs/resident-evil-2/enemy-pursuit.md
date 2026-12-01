# Enemy pursuit and street collision verification

The build identities below are historical. See the [subsequent combat and
game-clock audit](enemy-combat.md) for the current ROM and additional checks.

The native engine now retains enemies from two previous camera views and admits pursuers through the cartridge's links. Zombie movement checks street obstacles, and a grab that interrupts a depth step keeps Leon on his occupied plane.

## Ghidra evidence

The supported US cartridge has SHA-256 `80d449b89d02ba07ec386c54724e02033eb5373cb6621d5762f7184029ff2cac`. `analysis/resident-evil-2/ghidra/RE2PursuitAudit.java` reads the existing `RE2Startup` project without modifying it and exports the handler bytes and pursuit directories. The partial SM8500 language cannot decode every SM8521 instruction; boundaries were also checked with Tigerbyte's decoder. Differential tests execute the original cartridge instructions, rather than a partial decompilation.

| Location | Behavior carried into the native engine |
|---|---|
| `22:6103`, `22:629C`, `22:62B3` | Exchange three four-byte enemy records with either previous room, retaining kind, position and HP. Restart the return pose. |
| RAM `023B–0252`, `025B–025F` | Two previous-room caches, camera identities and remaining encounter counts. |
| `36:86F8`, `20:4E1C` | Pursuit links for all seven regions. The converter previously exported only region 6. |
| `20:4D2F`, `20:4E51` | Delayed entry requires random result 100 from 120, a free actor slot and an eligible cached species. Only the most recent room supplies a pursuer. |
| `20:4D79` | The crocodile additionally requires Leon at X <= 100. |
| `20:4EEC`, `20:4DBD` | Preserve the swapped-register and obstruction-cursor quirks. Obstruction X is derived from the previous camera, rather than the intended spawn X. |
| `21:67E2`, `24:6000–6275` | Zombies use boundaries and lane obstacles. Only Leon's slot can change the camera directly. Preserve the vertical obstacle-list cursor quirk. |
| `23:731A–73A4` | Side grabs use 6E/6F; front/back grabs use 70/71. Leon's own plane selects his graphics. |

This replaces the crocodile-only cache without changing the SRAM format.

## Reported defects

The barrels before the stairs are in area `00`, camera `0D`. The middle-plane obstacle covers X in `[0,60)`. Previously the native zombie checked only the screen edge. A controlled mGBA approach from X=80 now stops at X=60 and remains there through later animation updates. Collision uses the actor's foot coordinate; an arm can overlap scenery at the boundary.

The size jump was reproduced when a grab interrupted frames 1/2 of a depth step: the destination lane was selected while Leon's feet were still on the source plane. The old native grab immediately used the destination's side pose and its larger graphics when stepping toward the camera. The port now cancels that interrupted step to the occupied source plane, applies the appropriate original grab pose and keeps the damage pose on that plane. This rollback is an intentional native presentation correction requested by the player; it does not claim that the cartridge placement handler itself rolls back a step. Stationary grabs retain their scale.

## Verification

Windows tests use the installed Tigerbyte SM8521 core and mGBA libretro core:

- 416 production encounter/pursuit lists match the cartridge, excluding four invalid area-6 placement aliases.
- 9,000 cache/return/pursuit states and random-call counts match the original handlers.
- 8,352 linked-entry cases cover eligible species, full rooms and failed random rolls.
- 78,804 horizontal movement/recoil states and 26,268 depth-step collision states match bank 24 across all 33 street cameras.
- 18 grab placements match bank 23 on all plane pairs and both attack sides.
- Three stationary grabs and eight interrupted-step probes retain the occupied plane. The former `dist/` ROM (`a8123330...`) fails the interrupted-step test.
- Existing control, inventory, pose, shooting, save/load, converter and presentation checks pass. The converter rejects unsupported inputs and preserves an existing output on rejection.

The ordinary-input pursuit route starts at a clean BIOS boot/New Game, backs away to the far plane, turns west, runs from camera 0 into camera 1 and waits. Tigerbyte entered at display period 4236 and introduced the pursuer at 4372. It cached a type-1 zombie with 25 HP, then introduced it from the right on the middle plane; the first observed pose had moved from X=199 to X=197. mGBA entered at 2465 and introduced the same species with 25 HP, middle plane and X=199 at 3591. Neither route changes emulated RAM. Boot timing and the random delay are not asserted to have identical period counts.

The updated complete mGBA campaign uses ordinary input from New Game to the police typewriter, then cold Load Game through all seven regions. The first save is at period 18577. After loading, the crocodile is defeated at 64652 and the 125-HP final boss is entered at 87263 with Leon at 80 HP. The final cinematic begins at 93072, displays TIME 00:23:16, matches the cartridge's complete THE END image and returns to the title at 93426. The SRAM clear-time record is also checked. The committed GBA tape has been updated for this candidate.

Private retained evidence is under `build/resident-evil-2/`: `pursuit-ghidra.log` contains the read-only cartridge audit, and `pursuit-evidence/barrels-2292.png` / `barrels-2600.png` show the approach and blocked zombie. The earlier intermittent weapon-graphics investigation is not closed by these tests.

Run from the repository root, setting `<candidate>` to `dist/resident-evil-2.gba`:

```powershell
py -3 scripts/resident-evil-2/reference/test_encounters.py --rom <candidate>
py -3 scripts/resident-evil-2/reference/test_encounter_route.py --rom <candidate>
py -3 scripts/resident-evil-2/reference/test_enemy_walls.py --rom <candidate>
py -3 scripts/resident-evil-2/reference/test_grab_scale.py --rom <candidate>
py -3 scripts/resident-evil-2/reference/test_controls.py --rom <candidate>
py -3 scripts/resident-evil-2/reference/test_gameplay.py --rom <candidate> --bios-font --campaign-tape build/resident-evil-2/pursuit-candidate/campaign-gba.txt
```

Tests remove temporary working files. `test_enemy_walls.py --evidence <directory>` explicitly retains the before/blocked pictures.

## Current build and limits

The pursuit fix was promoted on 2026-11-29 as SHA-256 `3b3acaed214cd0816a15f2bf57c3f338926faa5c4a941b4867fe61a32fdc21ad`, 7,177,176 bytes. On 2026-11-30 the [final-boss positioning fix](final-boss-position.md) superseded it. The canonical `dist/resident-evil-2.gba` is now SHA-256 `a83fa6072d2ef56294fa56f2cc535ea4146f84f6639bc9c9f4ff00dbbdee5b46`, 7,177,328 bytes, copied unchanged from the tested candidate.

`dist/gamecom2gba.exe` now contains the tested RE2 runtime. Its other embedded game runtimes were retained from the current shared converter. Supply the cartridge and external BIOS to reproduce the canonical ROM. The full campaign route now includes actual shotgun combat and an automatic reload; the earlier pursuit-only campaign figures above are historical.

In a matched four-actor scene (Leon turning with three spiders), 301 mGBA display periods contained 52 visible picture changes before and 51 after: 10.35 and 10.15 changes/s. Both had 17 heading changes, with a median interval of 17 periods. These are presentation changes and action cadence, not 60 unique animation frames/s. Repeat with `py -3 scripts/resident-evil-2/reference/measure_encounters.py <baseline.gba> <candidate.gba>`.

Physical GBA performance and these fixes have not been verified on hardware. On 2026-11-29 the user explicitly deferred the intermittent post-grab weapon-graphics report until stable reproduction. It remains open and is not considered fixed, but no longer blocks promotion of otherwise verified RE2 builds. See [the recorder investigation](reference.md#intermittent-post-grab-weapon-recorder).
