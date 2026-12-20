# Sonic Jam

**Port status: Complete.** The user confirmed testing on real GBA hardware.

The converter writes one ROM, `sonic-jam.gba`. It matches the final calibrated build byte for byte, including the 3.5 dB music boost and unchanged effect levels. This mix passed [mGBA checks](../audio-audit.md). Physical GBA verification of the new audio is pending.

Native GBA port of the supported US game.com cartridge. All twelve acts were completed by ordinary controller input in Tigerbyte and mGBA. The checked images and emulator results are identified below.

The converter needs your own 2 MiB cartridge dump or ZIP. It checks the [supported SHA-256](cartridge.md) before extracting resources. No BIOS is required. Original graphics, sound, tables and generated ROMs stay outside Git.

The [ground movement trial](acceleration.md) covers all three characters.
Hardware confirmation above applies to the earlier release.

## Background scrolling, 2026-12-11

The clouds now follow their own horizontal and vertical scroll rates between game updates. The previous build repositioned them at full terrain speed between updates, making them jump backwards during a run. The two rows still advance the cartridge's drift counter during the drawing pass. The GBA renderer positions the repeating sprites against the camera shown on each display frame.

The regression starts Sonic 3 with Sonic on a cold boot, holds Right for 60 periods, then presses A while continuing right. It tracks a HUD-free cloud patch on GBA frames 1131–1170 and the equivalent 40 LCD frames on game.com (2690–2729). Across the 39 frame transitions, the old GBA build moved the clouds to the right eight times, by up to seven pixels. The corrected build and the cartridge showed zero reversals. The corrected GBA motion ranged from three pixels left to stationary. Tigerbyte showed up to four pixels left on a game update. Run `scripts/sonic-jam/check-parallax.py dist/sonic-jam.gba` to repeat the native pixel check.

Tested ROM SHA-256 `a490653ff798f9a033dcf6721676d1464aa27fe2569c88dfcba72835a097237a`, 8,197,936 bytes (+112). Windows mGBA completed the three ordinary campaign tapes. Peak work was 262,909 cycles for Sonic 3, 201,641 for Sonic 2 and 263,365 for Sonic & Knuckles, within the 280,896-cycle display period. Long and short OBJ allocations start at opposite ends of tile memory. Compaction retains textures already in place, avoiding unnecessary uploads when scrolling changes the clipped cloud sprites.

On the Sonic 3 heavy scene (updates 1590–1740), both builds took 829 display periods for 150 game updates, with the same endpoint positions and actions. Removing the spurious motion reduced whole-LCD changes from 46.759 to 40.995 per second. The issue-specific comparison used Tigerbyte and mGBA. Physical GBA verification of this build is pending.

The waterfall test now waits for the displayed GBA camera to reach the original camera within each game update. This matters where transparent waterfall pixels reveal a cloud moving at a different speed. All 36 phase and edge crops matched at those positions. The original, previous GBA and corrected GBA frame sequences and performance reports are under `build/sonic-jam/issue1d/`.

## Music correction, 2026-11-30

The November image was 8,197,824 bytes. SHA-256:

`1168d836c13a797150b2435c6047e3231b82bba8b38af46edc7d1b373a8c2b0a`

The matching converter, ELF and compact validation reports are in
`build/sonic-jam/audio-final/`. Music and effects now mix simultaneously;
effects do not change music tempo or hold up a song loop. Each track has
its own source-score tempo. See [the track and tempo study](music-tempo.md)
for the eight identities, the Act 1 tempo choices, and remaining differences
inside the cartridge arrangements. Wavetable pitch and PCM sample rates
are unchanged; effects use half amplitude for mixing headroom.

Windows mGBA ordinary controller replays completed all three campaign tapes,
including boss/tally transitions and menu return. Maximum complete frame
work is 277,480 / 215,734 / 266,861 cycles for Sonic 3 / Sonic 2 / S&K,
within 280,896; maximum VBlank work is 62,745 / 32,977 / 39,995 cycles.
All have zero allocation/OAM/terrain failures and at least 2,260 bytes of
measured stack margin. Six cold-menu phases also pass, worst 278,838 cycles.
The 36 presentation checkpoints, title guard, pause/code effect dispatch,
Tails and Knuckles input comparisons pass. All 23 extracted effect samples
remain byte-exact. The host mixer regression checks all eight songs with
every effect and loops during PCM. Six complete two-channel note streams
match the cartridge after normalizing the intentional tempo change.

On the same heavy scene (updates 1590-1740), before and after both take
829 display periods for 150 logic updates: 10.807 logic updates/s and
46.759 whole-LCD changes/s, with identical endpoint positions/actions.
ROM size changes from 8,197,848 to 8,197,824 bytes. The Sonic 3 route's
worst frame falls from 278,657 to 277,480 cycles; peak audio IRQ work falls
from 2,215 to 2,186 cycles. These are emulator cycle measurements.

Reports: `audio-final/validation.json`, `*-performance.json`, `music.json`,
`start-phases.json`, `effects.json`, `presentation.txt` and `abilities.txt`.
The following complete gameplay-state audit belongs to the preceding ROM;
it is retained with its original hash rather than relabeled.

## Previous gameplay audit, 2026-11-30

Previous image: `build/sonic-jam/accepted/sonic-jam.gba` (8,197,848 bytes). SHA-256:

`dc8a354a0ff3ee24093e71a5f40230fcd8a51bd7ea3553238bae4c6b992b6ebd`

The immutable candidate and its converter, ELF and reports are under `build/sonic-jam/accepted/`. The earlier `integrated` candidate `cf4d2fda...` is documented in the [verification history](verification-history.md).

Windows mGBA libretro replays start cold, use fixed controller tapes and do not write emulator RAM. The cartridge references use Tigerbyte and the supported US BIOS. A separate diagnostic feeds the original input and clock per update; its results are listed separately from ordinary progression.

| Campaign | Ordinary route | Compared states, no differences/missing | Maximum complete work / 280,896 cycles | VBlank / 83,776 | Peak OBJ tiles / pieces | Stack margin |
|---|---|---:|---:|---:|---:|---:|
| Sonic 3 / Tails | 00-03, final score and title | 8,809 | 278,657 | 63,417 | 864 / 127 | 2,216 bytes |
| Sonic 2 / Sonic | 04-07, final score and title | 4,227 | 219,600 | 33,510 | 574 / 47 | 2,276 bytes |
| Sonic & Knuckles / Tails | 08-0B, final score and title | 11,417 | 268,052 | 41,120 | 752 / 53 | 2,268 bytes |

All three complete ordinary routes have zero OBJ allocation failures, dropped OAM pieces or missing terrain tiles. The separate six-way cold-menu-delay check preserves the same measured action/positions and passes every phase, with a maximum 280,023 cycles. This additional check caught an audio-IRQ phase that the single fixed route had missed.

The 36 selected original intro/menu checkpoints (one masks changed score digits), 180-frame title guard, pause/codes, Tails/Knuckles abilities, cartridge audio bytes and required effect dispatches also pass. Six scenery/contact crops and 36 waterfall phase/edge comparisons have zero differences; the resource audit distinguishes table references from ordinary sightings. The final score is exact for Sonic 2. Sonic 3 and S&K artwork differs only in the explained score digits. All twelve ordinary tally intervals freeze the clock, including entry into action 24; the earlier candidate incorrectly advanced it there.

Frame work includes camera preparation, logic/drawing, sprites, audio IRQs and VBlank commits. It is not host wall-clock FPS. The retained before/after heavy-scene measurement uses identical updates 1590-1740 and endpoints: Tails at world (7516,25), action 21h, to (7684,594), action 00h. ROM size falls from 8,349,280 to 8,197,848 bytes; worst prefix work falls from 323,199 to 277,681 cycles. The 150 logic updates take 830 display periods before and 829 after (10.794/10.807 updates/s), preserving the five/six-period logic cadence. Whole-LCD hash changes are 47.134/46.759 per second; that count includes the changed synchronization of HUD clock updates and is not an isolated movement-FPS metric.

Reports are `accepted/*-performance.json`, the three gameplay-state reports, `*-score-clock.json`/`sk-clock.json`, `presentation.json`, `common-gates.json`, `start-phases.json` and selected screenshots. Earlier allocation/metadata equivalence and waterfall reports retain their actual candidate hashes; they are not relabeled as tests of another ROM. The ordinary routes, state comparisons and common gates of that audit identify its SHA-256 above.

## Build

The shared build rebuilds all ports. To rebuild Sonic separately while preserving the other native resources from the existing local converter:

```powershell
.\scripts\sonic-jam\build.ps1 -OutputDirectory build/sonic-jam/candidate
.\build\sonic-jam\candidate\gamecom2gba.exe ".\originals\sonic-jam\Sonic Jam (USA).zip"
```

This writes the candidate beside that executable. The isolated builder verifies the preserved native resources by SHA-256 and removes its staging files on success or failure. The accepted ready-to-play image is delivered separately in `dist/sonic-jam.gba` after the acceptance route passes. The shared converter in `dist` is not replaced by this isolated workflow.

## Controls

| GBA | Action |
|---|---|
| Left / Right | Walk or run; move through Game Select and Character Select. |
| Up / Down | Look up or crouch. In Game Select, Up selects next and Down previous, with wraparound. |
| A or B | Jump; confirm menus and results. |
| Start | Pause or resume; confirm menus. |
| A / B / L / R while paused | Original A / B / C / D for the three pause codes. |

With Tails, release and press A or B again in the air to enter flight, then keep pressing for more height. Flight exhausts; land before taking off again. Knuckles does not gain flight without the original special-mode code. Every checked menu is usable with buttons; there is no required touch action.

## Implemented behavior

- Complete cold opening, animated title, Game Select and Character Select. The three game choices start acts `00`, `04` and `08`; the cartridge has no normal twelve-entry level selector. Returning from play initializes the title and may cross into Game Select according to the independent BIOS key-event timing. A fresh confirmation continues from either screen. The opening runs only on a cold launch.
- All twelve native tiled levels, streamed terrain and foreground, parallax clouds, waterfalls, falling columns and original palette fades. The 200 ? 160 LCD remains centered inside the GBA bezel.
- Cartridge action tables, movement, collisions, loops, slopes, lifts, springs, placed objects, enemies, ring loss and checkpoints. All three ordinary campaign routes complete their four acts, including the cartridge-scripted boss exits, tallies and final score.
- Native cartridge PCM/ADPCM effects and two-channel wavetable music. All 23 tabulated effects are extracted; all six used music selectors have timing diagnostics.
- Pause, lives and tally text use the font drawn for this port and stored as source. Glyphs deliberately differ from the BIOS font; text layout is retained. Pause codes, their nine-life cap, pause freeze and resume are implemented.

See [presentation and hidden-content research](presentation-and-content.md), [scenery](scenery.md), [audio](audio.md) and [cartridge formats](cartridge.md). The campaign records are [Sonic 3](sonic3-route.md), [Sonic 2](sonic2-route.md) and [Sonic & Knuckles](sonic-knuckles-route.md). The [backlog](plan.md) separates implementation from acceptance.

## Timing and known differences

Rendering is independent of game logic. The native logic alternates five and six display periods per update and interpolates visible movement between them. The game clock keeps its display-period timing and freezes during pause, death and the tally. Timer expiry is latched before player logic and committed only after the original tally/death gates. The cartridge can take longer under DMA load; its real-time clock and resulting time bonus therefore need not match the port during an ordinary controller replay. Feeding the original input and clock per update is a separate diagnostic, not an ordinary-play acceptance route.

The complete Sonic 3 and S&K routes each show a 500-point time-bonus difference; Sonic 2 finishes with the same 026900 score. These are explained by the measured act clocks, rather than an altered scoring rule. BIOS-scanner phase can also determine whether one final confirmation leaves the animated title visible or already opens Game Select; the original itself has both outcomes. No special return rule is keyed to the selected game.

Use of the PASSWORD string, music selectors 06/07 and some graphic descriptors remains unconfirmed. The audit records their addresses and the evidence for that status. The natural type-14 column contact is verified on act01 entry0; every other placement has not been individually exercised. These limits do not imply that unseen assets are unused.


[Earlier verification and optimization measurements](verification-history.md) retain the historical candidate evidence; their missing-feature statements do not describe the current port.
