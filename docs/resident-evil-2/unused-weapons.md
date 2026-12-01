# Unused cartridge weapons

Verified on 2026-11-30 against the US game.com cartridge, SHA-256
`80d449b89d02ba07ec386c54724e02033eb5373cb6621d5762f7184029ff2cac`.
The investigation used the original SM8500 code in the existing Ghidra project,
the native port sources, and the original cartridge running in Tigerbyte.

The ROM retains three additional weapon inventory entries. Their icons,
inspection pictures and descriptions work, but they are not functioning secret
weapons: normal equipment confirmation ignores them, and the gameplay aim
handler rejects their IDs even if equipment RAM is changed directly.

| Item ID (hex) | Cartridge entry | Surviving implementation |
|---|---|---|
| `04` | Desert Eagle .50 A.E. | Icon and inspection art; description identifies a high-caliber magnum pistol. Equipment confirmation leaves the handgun equipped. |
| `05` | H&K VP70 Burst | Icon and inspection art of the handgun with a stock; description promises three-round automatic bursts. No working burst mode was found in the inspected equipment/aim path. |
| `0A` | S. Machine Gun | Icon and inspection art; description identifies a MAC 11 using .380 rounds. Equipment confirmation leaves the handgun equipped. |
| `08` | M79 Bullet | Inventory entry with a short name. No M79 launcher entry exists among the 29 inventory entries. |
| `0F` | M79 Bullet | Separate inventory entry; description explicitly names the M79 grenade launcher. It cannot be equipped. |

The `07` 9 mm ammunition description also explicitly mentions compatibility
with both the ordinary H&K VP70 and the VP70 Burst. This is another resource
reference to the abandoned burst variant, not evidence that it works.

## Code and table evidence

CPU bank addresses below use the cartridge's 8 KiB page numbering; file offsets
are offsets into the unpacked ROM.

* The icon directory is at `34:8CB6`, four bytes per entry. Description records
  are at `34:912C`, six bytes per entry; both use `(ID - 1)` indexing.
* The icon descriptor / description descriptor pairs in bank `34` are
  `8D3C / 8E2C` for `04`, `8D42 / 8E32` for `05`,
  `8D60 / 8E5C` for `0A`, `8D54 / 8E4A` for `08`, and
  `8D7E / 8E7A` for `0F`.
* `23:7ACA–7AD6` checks the four-entry equipment table at `34:8B8D`
  (file offset `068B8D`). Its bytes are `01 02 03 0D`: handgun,
  shotgun, knife and lighter. The other weapons fail this test and return
  without reaching the equipment write at `23:7B1D`.
* `23:6266–6273` reads equipped item RAM `0268`, rejects zero and rejects
  every ID above `03`. IDs `01`, `02`, `03` select the handgun, shotgun
  and knife draw paths. Thus adding the missing IDs to the equipment table
  alone would not restore working weapons.
* Reload code at `23:711C–7180` handles handgun and shotgun reserves at
  RAM `0296` and `0297`, with magazine capacities 18 and 5. The inspected
  firing-sound selector at `23:7181` uses the ordinary handgun/shotgun/knife
  classes. These paths do not provide an additional magnum, burst or SMG mode.
* Scanning the ground-item directory `29:9236` across all 420 camera slots
  yields IDs `02 06 07 0B 0E 10 11 13 16 1A 1B`. None of the five entries
  above is placed there, including the disconnected camera slots.

This establishes disconnected inventory resources and explicit gameplay
rejection. It does not establish that every unreferenced graphics or sound byte
in the ROM has been classified. In particular, a complete unused animation or
unique sound set for these weapons has not been demonstrated. No normal menu,
pickup or unlock route was identified for them.

## Reproduction

```powershell
py -3 analysis/resident-evil-2/audit-unused-weapons.py
# Explicitly retain the referenced screenshots and machine-readable results:
py -3 analysis/resident-evil-2/audit-unused-weapons.py --evidence build/resident-evil-2/hidden-weapons/runtime
```

Each case starts from a cold BIOS boot, enters the cartridge through the system
menu, starts normal play, and changes only the second carried item at RAM
`0263`. Subsequent D-button and touch input opens the inventory, selects that
slot twice, chooses Equip and confirms Yes. Shotgun `02` and knife `03` are
positive controls and equip successfully. IDs `04`, `05`, `0A`, `08` and `0F`
leave equipment `01`, class `00`, 18 loaded rounds and 45 handgun reserve rounds.
Their CHECK panels are also rendered by the cartridge itself.

An additional diagnostic closes the inventory, forces each unused ID into
equipped-item RAM `0268`, then presses C, waits, presses A and waits again.
The aim flag at RAM `028B` bit 2 remains clear and ammunition remains unchanged,
consistent with the explicit ID rejection in Ghidra.

Private evidence is under `build/resident-evil-2/hidden-weapons/`:
`runtime/results.json`, `04/05/0a-description.png` and the corresponding
command, confirmation and result LCDs in `runtime/`. The Ghidra read-only
listings are `build/resident-evil-2/hidden-weapons-ghidra.log` and
`build/resident-evil-2/hidden-weapons-aim-ghidra.log`. Extracted art and LCDs
remain outside Git. Temporary compiled probes and unpacked ROM/BIOS files are
removed on success or failure.

This was an original-cartridge emulator investigation. No GBA ROM was changed
or promoted, and no physical game.com/GBA test was performed.

The earlier [2014 firsthand memory-editing report](https://thecodelair.com/assemblergames/threads/49928/)
identified the SMG, Desert Eagle and M79 ammunition and reported failed
equipment attempts. The cartridge/code tests above independently confirm that
behavior and also identify the VP70 Burst entry.
