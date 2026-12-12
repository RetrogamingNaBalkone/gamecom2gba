# Mortal Kombat Trilogy on game.com

USA, 2,097,152 bytes, SHA-256 `8b7a4382d1a4042b5d693a0b6694d949c3f818ca762d713c4b7b7659a8ba3044`. File offsets include the initial padding. Bank and CPU addresses are hexadecimal. Sample and fighter IDs are decimal. Evidence comes from the original cartridge, the project's Ghidra listings and silent Tigerbyte runs.

## Two additional combat bonuses

At startup `0x04006D` calls `21:9D56`. On the existing-record path the loader adds `0x38` to the BIOS record pointer, checks for `5A 5A` and reads four bytes into RAM `02DF–02E2`. The identifying string at `0x043D9C` is `Mort.Kombat`. The call at `0x0400C9` applies the four comparisons at `21:9DE7`.

| Record offset | Byte | Result in single player |
|---|---|---|
| +3A | 8A | Sets bit 5 of 02D4, Noob Saibot |
| +3B | 4A | Sets bit 6 of 02D4, Ermac |
| +3C | 2A | Sets bit 0 of 02E7, doubles outgoing damage |
| +3D | 1A | Sets bit 1 of 02E7, halves incoming damage above 2, rounding down |

The last two modifiers operate on the damage value after the Low Damage option. See `22:6B84–6BD0`. Link mode also reads `02E8` and was outside this test.

**Controlled test.** Boot with a fresh BIOS save, select Noob with the usual code, confirm Novice and repeat Down, Down+Forward, Forward, C, neutral, A for four frames each, holding C during actions 28 and 29. Restore the same emulated save RAM before the record lookup in two new sessions. The record was at `FC63` in this run. Leave the first copy unchanged and set only the six bytes at `FC9B` in the second to `5A 5A 8A 4A 2A 1A`. These absolute addresses depend on the BIOS allocation. No cartridge bytes changed.

The control had marker `00 00`, flags `02E7=00` and damage 18 → 18 at frame 3373. The second run had `02E7=03`. At PCs `6B84` and `6BC8`, register r3 went from 18 to 36 at frame 3367, 18 to 9 at 3481, 5 to 2 at 3576 and 1 to 1 at 3628. These are working save-dependent bonuses. How a player could obtain the marker and values through normal play remains unconfirmed. The ordinary high-score update around `21:9DAB` works on a different field.

## Audio

The 26 three-byte pointers at `0x041963` describe one continuous ADPCM block from `0x080000` through `0x099988`. Each three-byte length includes its header. The next nonzero byte is at `0x09C000`. The dispatcher at `20:5936` can defer a request through `02BD`. Playback writes the ID to `02A9` at `20:594A`. The 21 direct CALL sites for `5936` were checked for immediate and conditional IDs.

| IDs | Evidence |
|---|---|
| 0–9 | Options → Sound Test shows **1–10**. Play the first entry and repeat Right, A eleven times. Observed 0 through 9, then 9 twice. See `27:9129–914E` and the labels at `27:920C`. |
| 0, 1, 2, 3, 6, 9, 11, 13, 14, 15, 18, 21, 23, 24, 25 | 325 dispatches across 15 IDs in the full Noob Novice replay. IDs 24 and 25 play during the opening. The same call at `20:468F` dispatched 11, 18 and 21, including 18 against Mileena at frame 13926. |
| 16, 17 | Explicit calls at `23:6517` and `23:651D` after bit tests on `02B6`. Runtime use unconfirmed. |
| 10, 12, 19, 20, 22 | No matching request found in the inspected callers or replays. Use unconfirmed. Their headers are at `08292F`, `083FA7`, `08B35C`, `08C8FA` and `08F6BA`, respectively. |

No separate music sequence or hidden track selector was identified. During the Novice replay after frame 1608, all writes to sound control register `40` were `88` (41,925) or `00` (335). This is consistent with DAC playback and silence. The longest sample, ID 25, lasts about six seconds at 4,915,200 / 832 Hz. A waveform can contain music even when the tone channels are off.

## Arenas and graphics

The low nibble of `BF` advances modulo ten at `20:40D3–40E6`. The renderer at `27:800D` indexes `0x04E199`. Widths at `0x04E171` also occur at `0x0463DA`. Novice visited IDs 1–6. The descriptions below identify the artwork by sight.

| ID | CPU pointer in bank 27 | Scene |
|---|---|---|
| 0 | 81AD | Balcony with distant towers |
| 1 | 81EF | Street with lamps |
| 2 | 8231 | Stone arches and bones |
| 3 | 8279 | Chains and circular grilles |
| 4 | 82D3 | Desert |
| 5 | 831B | Arches and yin-yang floor |
| 6 | 83A5 | Bell and statues |
| 7 | 83DB | Moon and portal |
| 8 | 842F | Dragon emblem and stone arches |
| 9 | 8465 | Courtyard with circular gate |

The 20 lists contain 111 placements. The last ends immediately before the image descriptors at `27:8483`. A bank-wide scan found only these ten pairs of list pointers using counts 1–64, flags 0–3, x below 512, y below 160 and in-bank image pointers with pages below 128. No eleventh arena was identified in this format.

Only 64 of the 92 five-byte descriptors before `27:864F` appear in the lists. The other 28 are at `84EC–850F`, `8550–855A`, `8564–8578`, `8582–85A5` and `85B4–85C3` (step five, inclusive). They include three similar curved shapes, winged silhouettes and a robed figure. These are individual pieces. Use in effects, menus or separate animation routines remains unconfirmed.

## Fighters and menus

The action directory at `0x041A39`, names at `0x041AE2`, portrait pointers at `0x04796A` and handler table at `0x045C2E` agree on 13 IDs. IDs 0–8 are Kitana, Rain, Rayden, Reptile, Mileena, Jade, Cyrax, Sektor and Night Wolf. The ladder inserts Motaro and Shao Khan (9 and 10) at `23:73FE–7406`. No ordinary player selection was found for either boss. The selection check at `23:7DF3` tests only 11 and 12 for unlock bits. No distinct Scorpion, fourteenth fighter or separate hidden ladder was identified. A palette or move variant sharing an existing ID cannot be excluded by counting tables.

In Options, **Up, C, D, B** enables **?**. The renderer at `27:92D0–935E` displays One Button Fatality, Instant Aggressor, Low Damage and Exit. The toggle table at `27:92C1` contains five masks, but the menu stops at row 3, which exits. **NORMAL**, **BOSS**, **HEALTH** and **RECOVERY** survive at `0x04F3A9`, `0x04F3B0`, `0x04F3C0` and `0x04F3C7`. The renderer skips these strings. They do not establish a playable boss mode or health regeneration. Bit 4 of `02D4` is also used by combat code at `22:72EF`.
