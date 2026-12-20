# Four-bit wave playback across the ports

The Batman & Robin menu recording supports signed four-bit playback.
The same 16 bytes occur in three other sources. Interpreting each nibble
as an unsigned level and subtracting eight gives a third harmonic 1.0848
times the fundamental in this table. Sign extension gives 0.0453.
See the [Batman measurements](batman-robin/port.md#audio-variants).

| Port | Source and playback path | Finding |
| --- | --- | --- |
| Batman & Robin | Cartridge 0x41F70, six scores | Original uses calibrated music. Arranged preserves the earlier timbre. All effects, including signed records 2, 8 and 19, are shared. |
| Sonic Jam | Cartridge 0x41ED1, `gba/sonic-jam/audio.c` | The sole build expands the signed wave at 16 volume levels. The separate ADPCM and eight-bit PCM samples bypass this code. |
| Indy 500 | External BIOS 0x5AA9, `gba/indy-500/sound_fifo.h` | The only build uses the signed wave for the engine and tonal component of impacts. The noise generator is independent. |
| Duke Nukem 3D | Cartridge 0x41038, pointers at 0x40FA5 and 0x40FF1 | The cartridge loads the wave into registers 60h-6Fh and 70h-7Fh. Both campaigns synthesize the two voices in software using the final calibrated mix. |
| Resident Evil 2 and Mortal Kombat Trilogy | Sample playback, including music | No matching four-bit oscillator conversion found. |

ADPCM codes describe changes to a predictor. They do not represent wave
levels. Batman's initial index 55h is specific to its driver. The other
ports use 00h for Duke and Mortal Kombat, 3Fh for Resident Evil, 19h for
Sonic and 7Eh with a BIOS lookup for Indy.

## Silent mGBA comparison

Run `py scripts/check_wave_tables.py <candidate-exe> <previous-exe>`
with the local verified ZIPs. The script runs the first palette test
tape with the unsigned wave reconstructed in memory, a temporary RAM substitution and the
converted calibrated image. The substitution takes place when the table
first becomes visible to the probe, at refresh 7 for Sonic and 2 for Indy. It compares the video hashes and counts the
mono samples that differ. The addresses below apply to these builds.

| Game | GBA addresses | Changed samples | Video |
| --- | --- | --- | --- |
| Sonic Jam | 03000000 | 734745 / 1696512 | Identical |
| Indy 500 | 030008E4, 03000964 | 456553 / 2786080 | Identical |

The wave-only comparison changes just the 16 wave bytes (XOR 88h) before
the mixer subtracts eight. All Indy samples agree with the RAM experiment.
Sonic queues its first block before the probe can patch RAM. There are
172 differing samples during startup, followed by identical output.
The final Sonic calibrated build scales the expanded wave by 1.5 with
integer truncation and clamps the mixed signal to signed eight-bit range.
The final ROM matches the selected calibrated build byte for byte. The mixer passed all eight scores
with 23 effects in `scripts/sonic-jam/check-mixer.py`. In silent mGBA,
subtracting a zero-wave replay from each mix gave +3.54, +3.53 and +3.54 dB
RMS over the previous calibrated version on Sonic 2, Sonic 3 and Knuckles.
The new IRQ changes timing slightly. Over 1547, 1469 and 1524 refreshes
respectively, 1, 4 and 1 images differed. The first and last differences
involved blanking. Sonic 3 differed by at most 14 pixels on one scanline.
Action, level, update count and coordinates matched on all 663, 663 and
562 refreshes with live gameplay diagnostics.

Sonic passed all three routes with original, grayscale and diagnostic palettes. The sole Indy build uses the formerly calibrated image and passed all four Indy
routes including qualifying, car D and E selection and a full ranked race.
The Indy audit reconstructs the earlier unsigned wave only in memory. All ten Indy palettes match the earlier calibrated images.
The outputs for Resident Evil 2 with and without BIOS and Mortal Kombat
Trilogy also match their previous versions.

## Duke music

The five pairs of scores keep their note lengths and 25 ms units. The
calibrated mixer plays 32 signed steps per cycle. Both voices select the
envelope at 20:4BBD through 20:4C75 and 20:4D07. The driver at 20:4A41
reserves every fifth 5 ms tick for the score. The four intervening ticks
advance the envelope by three bytes each. A silent Tigerbyte trace of the
title confirmed this pattern at 0171 and 0172. The port uses the volume
in each score record. The final register levels in Tigerbyte vary from
this model. Exact hardware gain, attack phase and speaker response remain
unverified for these three games.

Timer 3 feeds the two voices and monster effects to FIFO B in blocks of
16 samples. FIFO A retains the player and speech path. The 27 original
PCM samples are byte-identical. Both campaigns use the same audio path. The mixer passed the overlap, speech,
note decay, repeat and episode tests in `scripts/duke3d/test_preview.py`.
The combined ROM completed both routes with 12 and 15 stage exits
in combat and returned to Hollywood Holocaust in mGBA. Physical GBA
playback of the new builds remains untested.

The calibrated music multiplier increased from 5/16 to 1/2 before adding
monster PCM. The maximum possible music magnitude is 120 before mixing.
FIFO B saturates at the signed eight-bit limits. FIFO A retains its gain.
There is no automatic attenuation of music during speech. In the combat
test with the trigger held on frames 120 through 220, subtracting a replay
with the episode score muted put the music about 14.45 dB below the
effects previously and 10.35 dB below them now. These are estimates from
the mixed output, including any saturation.

The level regression plays each score through the title slot for 516
refreshes and checks the measured RMS against the selected build within 5%.
The historical differences below are in dB relative to the retired GBA
square-wave mix. They do not measure the game.com speaker.

| Score | Previous calibrated | Current calibrated |
| --- | ---: | ---: |
| Title | +1.14 | +5.23 |
| Episode 1 | +1.21 | +5.32 |
| Episode 2 | +0.81 | +4.91 |
| Episode 3 | +1.46 | +5.56 |
| Death | +3.12 | +7.22 |

The software mixer adds 588 bytes per ROM over the retired mix. Both map sets passed the
movement and fire route (1588 refreshes) and the damage route (2368)
with original, grayscale and diagnostic palettes. The damage flash
appeared and cleared on schedule.

In the held-fire test starting at refresh 120, mGBA reported the first
six ammunition decreases at 120, 136, 152, 170, 186 and 202 on both the
selected build and its renamed copy. The retired square-wave build had
168, 185 and 201 for the last three. All three reached the seventh shot
at 279 and the eleventh at 345. Timer 2 carries overdue ticks forward.
The regression checks the observed 18-refresh interval in that specific
sequence and also bounds the total time through the magazine and reload.

## Earlier calibrated images with the original palette

| Image | Bytes | SHA-256 |
| --- | ---: | --- |
| `batman-robin.gba` | 3343584 | `8c66b3b5ffa0462e47f896ca08d59d47eec3605c49f8fcb51baa15ddf01b93a9` |
| `duke3d-12-maps.gba` | 4573356 | `579123e33cef7911cb8da5b1dc1a5d8d486f803a88c634937d695efecf388f9d` |
| `duke3d-15-maps.gba` | 4573356 | `98e8ee69268912f82765c423c7c61a1564af9d2e79944f8a7156247d7832c157` |
| `indy-500.gba` | 939548 | `c9d0b550031adb9180a4fea2ed7aae56907eeb4957edc64a532b6c4bebe573f0` |
| `sonic-jam.gba` | 8199724 | `2bb6daeb30ce1e596a2bcbb7cd4f37dcba87d2c236c0b95ee711c5616dbef95c` |
