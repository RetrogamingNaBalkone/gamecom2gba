# Sonic Jam audio and system text

Music now mixes with effects instead of being replaced by them. Each song
uses the nominal tempo of its identified Mega Drive source; effects no
longer change the score clock or delay a song loop. See the
[track identities, tempo calculations and arrangement limits](music-tempo.md).
The transcribed note data and wavetable instruments are retained.

The port plays the cartridge's effects and both wavetable music channels
through GBA Direct Sound at 8,192 samples/s. A timer interrupt keeps the
FIFO running during level updates, menu uploads and drawing. No BIOS is
needed by the converter. The font in `gba/sonic-jam/text.c` was drawn for
the port; it retains the original text positions and contents, with
different glyph shapes as requested.

## Cartridge formats

The previous research confused the two branches of `20:488A`.

| Selectors | Table | Pointer and format |
|---|---|---|
| `00`–`09` | `20:527C` | A **linear cartridge address**, high byte followed by a big-endian word. `10:63FB` means ROM offset `1063FB`, not bank `10` in the CPU window and not a BIOS sample. BIOS service `33` prepares adaptive differential PCM; `20:562A` plays it. |
| `80`–`8C` | `20:529A` | A cartridge bank followed by a CPU-window word. For example, `85:6000` means ROM offset `10A000`. The header is a three-byte big-endian total length, including the header; the remaining bytes are **unsigned PCM**, not differential PCM. `20:5C59` installs the byte player `20:5D68`. |

There are 13 high-selector entries, not 28. `8C` aliases `80`. The bytes
following those entries belong to other data and must not be interpreted
as more sample headers. The converter extracts all 23 valid entries,
130,581 decoded PCM bytes in total. It checks the cartridge whitelist
before extracting any of them.

For the low branch, the adaptive delta and next-range rules are the same
format already implemented by `GameComAudio`. On all three ordinary menu
confirmations in the Sonic 3 reference, BIOS service `33` leaves register
`r1 = 19h` when Sonic installs its interrupt handler. Starting the decoder
with that state reproduces the captured selector `06` DAC bytes exactly:
`80 6D 78 55 5A AE 67 7E 95 6E 85 8C`. Other low-table selectors have not
been triggered on an ordinary game route; their use remains unconfirmed.

Raw PCM writes have a median spacing of 510 crystal cycles
(`4,915,200 / 510 = 9,637.65` samples/s). The BIOS differential player is
nominally three 208-cycle interrupts per sample. Its instruction load in
the recorded menu gives a median spacing of 832 cycles (5,907.69
samples/s), which the port uses for selector `06` and the other low-table
samples. The reference also contains occasional longer gaps around DMA;
the native player does not reproduce individual CPU-load stalls.

## Music commands and clock

`20:5F5D` and `20:5F6D` give the two bank `21` sequence pointers for music
IDs `01`–`08`. Each event has three bytes:

| Byte | Meaning |
|---|---|
| 0 | Note `10h`–`55h`, rest `80h`, or sequence end `00h`. |
| 1 | Gain, `00h`–`1Fh`. |
| 2 | Duration in steps of five system ticks. |

All eight primary sequences terminate and both channels use only those
commands. The second channel can end in a long rest without its own zero
event: the primary channel ending causes `20:5EE1` to restart both. Note pitch
indexes the period words at `20:5BCD`. A wave step lasts `(period - 1)`
crystal cycles; a complete wave has 32 steps. The packed waveform comes
from `20:5ED1`, low nibble first. The envelope follows `20:59E4`, advances
three entries per envelope tick, stops on a zero or neutral entry, and
uses the gain scaling of `20:59A1`/`20:59BE`.

The cartridge's normal timer tick is 200 Hz. During raw PCM the original timer supplies
one tick per 94 interrupts of 255 cycles. During differential PCM it runs
one tick per 40 DAC samples. PCM owns the cartridge speaker while a sample plays;
the cartridge music sequencer continues. The native port mixes music and
PCM together with independent score and sample clocks. Pause cancels the active effect and stops
the music; resuming restarts the selected track, following
`20:52F4` → `20:5F47` and `20:5EE1`.

The native output clock has 2,048 GBA CPU cycles per sample. The same time
is **600 game.com crystal cycles**. The mixer uses the latter unit for
pitch, sample positions and timer ticks, so the two clock frequencies
must not be substituted for one another.

## Earlier cartridge-tempo verification and cost

The measurements below precede the music tempo and mixing correction.
Current validation is in [the port status](sonic-jam.md).

`scripts/sonic-jam/check-audio.py` compares every extracted sample against
the supported cartridge, using the user's verified BIOS delta table as
an independent test oracle. The BIOS is not included in the output. It
also checks both channels through each primary song duration, the live
200 Hz sequencer and audible
output in mGBA. With the compact original note log
`build/sonic-jam/audio-original-notes.csv`, both channels of cold-boot
music `01` match the original pitches and note times within one display
period over the first 300 periods. This is a comparison of note events,
not a claim of an exact analog waveform match. `check-music.py` additionally overrides the original title music
selector and runs the actual native `audio.c` sequencer in a host harness.
A complete cycle of both channels matches every note for IDs `01`, `02`,
`03`, `04`, `05` and `08`. Maximum note-time errors are respectively
0.914, 0.650, 0.110, 0.364, 0.110 and 0.396 display periods. The source
compares 840 note/end events in total. This diagnostic establishes the
sequencer, not ordinary in-game reachability of each music ID. Its compact
report is `build/sonic-jam/music-diagnostic.json`; temporary original and
native harnesses and raw traces are removed.

On a 12,644-period ordinary controller tape that stopped short of the
boss, the first ROM
IRQ implementation reached 12,130 cycles per interrupt and a period
exceeded its budget. Moving the mixer and sequencer to ARM code in IWRAM,
caching pitch increments and wave/gain combinations, and retaining mixer
cursors in registers reduced the interrupt peak to 2,350 cycles and its
mean to 1,363 (about 4.2% of the GBA CPU, excluding the BIOS IRQ wrapper).
The conservative heaviest display period of that limited route was
266,914 of 280,896 cycles; this number does not establish the boss
explosion budget. The full boss route is measured separately in the
integrated acceptance status.
The measured intermediate image was 8,134,088 bytes; the final integrated
image and acceptance result are recorded in the main port status.

The audio implementation was verified in the mGBA libretro core, not on a
physical GBA. Its fixed-rate reconstruction and 8,192 Hz output omit the
original's individual DMA/CPU stalls and analog output filtering. Music
IDs `06`/`07` and low selectors other than `06` still require an ordinary
in-game trigger to establish their use.
