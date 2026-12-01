# Music identity and tempo

## Scope and method

The supported game.com ROM contains eight pairs of three-byte note streams,
selected through `20:5F5D` / `20:5F6D`. This is a transcription, not a sampled
recording with a sample-rate tag or an embedded BPM. The duration byte and
the driver's clock together determine the speed. The Ghidra export of
`20:584B` decrements duration every five system ticks. At the normal 200 Hz
clock, one duration unit lasts 25 ms.

The comparison used the cartridge's note pitches, intervals and phrases,
and the SMPS music and Z80 driver in
[Sonic Retro's S3&K disassembly](https://github.com/sonicretro/skdisasm/tree/5ce792968973cdf6a5b4858a01d28af9d9f151b7/Sound).
The source revision is `5ce792968973cdf6a5b4858a01d28af9d9f151b7`.
Private source copies and experimental note comparisons stay under
`build/sonic-jam/music-research/`; none are converter inputs or Git assets.

## Identifications and comparison

The table uses a common quarter-note grid: 24 SMPS ticks in the Mega Drive
scores and 32 duration units in the game.com arrangements. Thus the latter
have a **75 BPM base grid** at the normal clock. This is a comparison unit,
not an assertion that every rhythm in the transcription is correct.
The 6/8 Game Over jingle can also be counted with a different beat unit.

| ID | Theme | game.com use | Mega Drive nominal BPM / port target | Speed relative to the old 75 BPM grid |
|---|---|---|---:|---:|
| 01 | Angel Island | Levels 00, 06, 09; cold boot | 131.836 | 1.758x |
| 02 | Mushroom Hill | Levels 01, 04, 0B | 116.602 | 1.555x |
| 03 | Flying Battery | Levels 02, 07, 08 | 150 | 2x |
| 04 | Special Stage / Blue Sphere | Levels 03, 05, 0A | 128.320 | 1.711x |
| 05 | Sonic & Knuckles title theme | Opening presentation | 150 | 2x |
| 06 | Sonic 3 / S&K Game Over | Directory entry; ordinary use unconfirmed | 147.070 | 1.961x |
| 07 | Sonic 3 title theme | Directory entry; ordinary use unconfirmed | 148.828 | 1.984x |
| 08 | Sonic 3 Data Select / File Select | Title and selection menus | 112.5 | 1.5x |

These are the game's **music IDs**, not zone numbers. The game.com level
table at `24:63CE` cycles through 01,02,03,04,02,04,01,03,03,01,04,02.
It does not assign Emerald Hill music to all Sonic 2 levels or Mushroom
Hill music to all Sonic & Knuckles levels.

Evidence anchors include the eight-note Angel Island motif from
`Snd_AIZ1_Call04`, the Mushroom Hill melody at `Snd_MHZ1_Loop09`, the
Flying Battery melody and answering notes at `Snd_FBZ1_Loop06`, the long
Special Stage melodic run in `Snd_SpecialS_Call01`, the title melody at
`Snd_Title_Jump00`, the chromatic Game Over descent at `Snd_GameOver_FM3`,
the Sonic 3 title melody at `Snd_S3_Title_FM1`, and the File Select bass
and lead at `Snd_Menu_Jump04` / `Snd_Menu_Jump03`.

Angel Island and Mushroom Hill share themes between their two original
acts. The port uses their **Act 1 base tempos**. This is an explicit choice
for these simplified arrangements, not proof that every note was copied
from Act 1: the corresponding Act 2 scores use 137.695 and 121.875 BPM.
Flying Battery uses the Act 1 theme; its Act 2 arrangement is different.

## Why one clock or one multiplier is insufficient

The original SMPS `TempoWait` accumulates the header's tempo modifier;
an overflow delays all note timers by one frame. With the headers' tempo
divider of one, at nominal 60 Hz the average rate is
`60 * (256 - modifier) / 256` ticks/s. At 24 ticks/quarter:

`BPM = 150 * (256 - modifier) / 256`.

The modifiers for IDs 01-08 are `1F,39,00,25,00,05,02,40` in
`AIZ1.asm`, `MHZ1.asm`, `FBZ1 (Sonic & Knuckles).asm`, `Special Stage.asm`,
`Title (Sonic & Knuckles).asm`, `Game Over.asm`, `Title (Sonic 3).asm`
and `Menu (Sonic 3).asm`, respectively. These header bytes are not BPM.
On an approximately 59.92 Hz NTSC console the rates are about 0.13% below
the nominal values. The port targets the nominal score tempos, without
inheriting console stalls or regional PAL slowdown.

There are also rhythm changes inside the game.com transcription. For
example, a Special Stage phrase uses game.com durations 32,16,16 where
the corresponding SMPS phrase uses 18,18,12. Both describe the same
overall phrase subdivision after the 4:3 grid conversion, but their
individual note boundaries differ. File Select's bass has repeated
32-unit events, while the source uses unequal 18,18,12 events. Game
Over also rearranges the first sustained notes. Consequently, restoring
the base tempo does **not** restore the original swing, articulation,
missing voices, every note length or every pitch. Rewriting the score
is a separate arrangement change; this fix preserves the cartridge's
note data and instruments.

The cartridge further changes the sequencer clock while effects play:
raw PCM uses a 23,970-crystal-cycle tick (about 205.06 Hz), and the observed
differential player gives a 33,280-cycle tick (about 147.69 Hz). The old
port reproduced both clock changes and muted the music behind PCM. At
the same 32-unit beat grid these correspond to about 76.90 and 55.38 BPM,
versus 75 without effects. DMA/CPU stalls can add further timing error;
there is no single exact live BPM for a route full of effects.

## Native playback and regression

Each track now has its own constant score tick period. PCM resampling and
wavetable pitch retain their existing clocks. Both music voices continue
under effects and across a music-loop boundary; effects are mixed at half
their former amplitude for headroom. Pause still stops music, cancels the
current effect and restarts the selected song on resume.

`check-mixer.py` runs the actual `audio.c` IRQ in a host harness for all
eight songs with all 23 effects. It compares every FIFO sample with the
sum of music-only output and independently resampled PCM, checks the
sequencer state after each IRQ, checks the target tempo and exercises
music loops during PCM. `check-music.py` compares complete cartridge note
streams after normalizing the intentional tempo change. That normalization
checks transcription and clock stability; it is not evidence that the
cartridge and restored port have the same real-time tempo.

The ROM hash, ordinary controller acceptance, frame cost and physical
hardware limitations are recorded in [the port status](sonic-jam.md).
