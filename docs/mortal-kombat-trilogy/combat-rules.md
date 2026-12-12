# Mortal Kombat Trilogy combat rules audit

This audit records the earlier uniform-damage build. See [special move damage](specials.md) for the current values, updated Hard replay and acceptance results.

The GBA port now expires a full Aggressor bar and respects the cartridge's limit of one active special effect per fighter. Repeating a special command while the previous shot is active cannot replace it. A projectile launch pose no longer scores an extra body hit. On Medium and Hard the computer can guard or kick during the cast.

## Aggressor

Bank `22:6B37-6B4D` adds six damage at full charge, writes 67 and then adds seven. The missing part was `24:9EFB-9FC5`, which clears each bar independently after three accumulator carries and a 40-pass final phase.

From a cold start on Novice, alternate five refreshes of Right+A with five of Right as Cyrax. In Tigerbyte the full bar lasted 209 refreshes, including a further hit. Hold Down+C as Reptile and the CPU bar lasts 203. The GBA uses their midpoint of 206 unpaused combat ticks. The next Cyrax punch at tick 1072 costs five HP instead of eleven.

### Guard balance on GBA

The cartridge adds the full six-point bonus even after a block reduces damage to one. The port limits damage through either guard to two HP for an enhanced normal attack and three for an enhanced special, including projectiles. Without enhancement or with Low Damage enabled, a blocked hit costs one HP. Clean hits retain their original damage and the six-point bonus.

A clean hit builds seven points, a blocked hit builds two and a miss builds none. The hit that fills the 70-point bar uses the previous charge. Further hits do not extend the timer. The HUD tracks individual pixels of the 20-pixel bar.

In silent mGBA, holding Down+L as Reptile on Novice filled the CPU bar on block 35 at tick 4622. The next two attacks took two HP each. The bar cleared at 4828 and the next attack took one. With Instant Aggressor enabled, Night Wolf's first incoming special took 24 HP unguarded or three through L, followed by two for a blocked kick. See `test_combat.py`.

The guard balance ROM is 2,980,996 bytes (+68), SHA-256 `705875ddc7b9d3b599b6cf200f7c4df38aab83a7043ea60f0ffd3931a373b1d3`. The first 1,950 guard intervals changed 769 times versus 765 previously. The first blocked hit still occurred at tick 82. Physical testing is pending.

## Projectiles

Bank `22:62A3` checks the effect slot. The contact gates are at `22:66C4-66D2`, `6777` and `6897`. A connected shot clears on completion of the victim reaction via `20:4E80/4EEC` and `516A/5583`. Bank `22:6E62-6E9A` checks the cast flag and offers C or B+D. The latter resolves to B at `63EC`. CPU decision timing remains approximate.

Repeat the projectile command with each step held for five refreshes. The first cast starts at tick 15. Both versions reject another cast at 95, which the previous port accepted. The next cast starts at 115 for both fighters on the cartridge, 135 for Noob and 155 for Ermac on GBA. Opponents and recovery timings differ.

## Hard difficulty on later floors

The GBA port deliberately caps the CPU decision threshold at 255. The cartridge's byte additions at `22:6EAD-6ECE` wrap to 8 in bout five when the player is tied or ahead, and to 0 in bout nine when the player is behind. The cap keeps the CPU willing to approach at equal health and prevents an overflow from triggering retreats when the CPU leads. The other three difficulty settings never reach the cap.

`test_ai.py ROM` checks the native function for 12 floors, four difficulties and three health comparisons before replaying the opening fights. In silent mGBA, `test_tournament.py ROM --ladder 3 --hard` still won all 12 bouts with Noob's repeated projectile. The first four deciding rounds had unchanged HP. The new ROM is 2,980,928 bytes, SHA-256 `8be434aac465db056c141fa342c384da680f7fc380e6a8c35b31b5a0708ba1fe`. Physical GBA verification is pending.

## Cyrax crouching kick

The cartridge animation at `0x04A6C1` (action 19, Down+B) has five upper-pose marker bytes `7E 7E 64 7E 7E`. None sets the attack bit checked at `22:6793`. The converter marks only the third pose, where Cyrax extends his leg. Both sides use the same record. The original archive and sprite data stay unchanged.

Cold boot, Cyrax, Novice. From the first fight in `test_combat.py`, walk right for 45 refreshes, hold Down for six, then Down+B for five. Tigerbyte and the previous mGBA build play action 19 without damage. On GBA the corrected kick connects 12 ticks after B. Opponent HP before, at and after contact is 75, 72, 72. A 35-refresh approach catches the airborne opponent for five damage. Without the approach the kick misses. Down+R retains its three-damage grounded hit.

The corrected ROM has SHA-256 `47d6ae1e35da47c5adb0eff802ae386a44078f84c8a4a095517aa09d3f41309a`. Compared with the Hard fix, only byte `0x6A6FF` changed from zero to one. Physical GBA verification is pending.

## Preserved behavior

* Both guards can stop low kicks. Simultaneous Down+C from idle gives standing guard. Special damage starts at 18.
* The cartridge checks P1's melee attack first at `22:6770` and gives P1 a tied timeout at `20:444F-4465` and `4F46-4F76`.

## Verification before the Hard threshold fix

Run `test_combat.py ROM` for the cartridge comparisons and `test_tournament.py ROM --ladder 3 --hard` for the GBA exploit replay. The repeated Noob shot still wins all 12 bouts. Five deciding rounds ended at full health, down from ten. The full Hard ladder was only tested on GBA.

The tested ROM is 2,980,928 bytes (+376), SHA-256 `932abcca85f4fa2bf1603a209556c5d2ea4ce2fd04aae708afaf21d8ae2b1dd5`. On the Noob Novice route in `gba-first-fight.txt` through 160 idle refreshes, repeat Down, Down+Right, Right, L for five refreshes per step. Both builds changed all 38 opening frame pairs. Over 400 intervals the count changed from 392 to 282 as the CPU holds poses during casts and repeated shots are rejected. This count includes stationary poses and cannot measure hardware FPS.

Silent mGBA checks covered all four ladders, both unlocked fighters, 44 finish commands, the three required palettes and two linked instances (120 consecutive ticks and 26 specials on both sides). Physical GBA and cable testing remain pending.
