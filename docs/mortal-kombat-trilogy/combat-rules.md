# Mortal Kombat Trilogy combat rules audit

The GBA port now expires a full Aggressor bar and respects the cartridge's limit of one active special effect per fighter. Repeating a special command while the previous shot is active cannot replace it. A projectile launch pose no longer scores an extra body hit. On Medium and Hard the computer can guard or kick during the cast.

## Aggressor

Bank `22:6B37-6B4D` adds six damage at full charge, writes 67 and then adds seven. The missing part was `24:9EFB-9FC5`, which clears each bar independently after three accumulator carries and a 40-pass final phase.

From a cold start on Novice, alternate five refreshes of Right+A with five of Right as Cyrax. In Tigerbyte the full bar lasted 209 refreshes, including a further hit. Hold Down+C as Reptile and the CPU bar lasts 203. The GBA uses their midpoint of 206 unpaused combat ticks. The next Cyrax punch at tick 1072 now costs five HP instead of eleven. The next blocked CPU attack costs one. An enhanced blocked hit still costs seven.

## Projectiles

Bank `22:62A3` checks the effect slot. The contact gates are at `22:66C4-66D2`, `6777` and `6897`. A connected shot clears on completion of the victim reaction via `20:4E80/4EEC` and `516A/5583`. Bank `22:6E62-6E9A` checks the cast flag and offers C or B+D. The latter resolves to B at `63EC`. CPU decision timing remains approximate.

Repeat the projectile command with each step held for five refreshes. The first cast starts at tick 15. Both versions reject another cast at 95, which the previous port accepted. The next cast starts at 115 for both fighters on the cartridge, 135 for Noob and 155 for Ermac on GBA. Opponents and recovery timings differ.

## Preserved behavior

* The Hard threshold wraps in the cartridge's byte additions at `22:6EAD-6ECE`.
* Both guards can stop low kicks. Simultaneous Down+C from idle gives standing guard. Special damage starts at 18.
* The cartridge checks P1's melee attack first at `22:6770` and gives P1 a tied timeout at `20:444F-4465` and `4F46-4F76`.
* Cyrax's crouching B animation at ROM `0x04A6C1` has five upper-pose marker bytes `7E 7E 64 7E 7E`. None sets the attack bit checked at `22:6793`.

## Verification

Run `test_combat.py ROM` for the cartridge comparisons and `test_tournament.py ROM --ladder 3 --hard` for the GBA exploit replay. The repeated Noob shot still wins all 12 bouts. Five deciding rounds ended at full health, down from ten. The full Hard ladder was only tested on GBA.

The tested ROM is 2,980,928 bytes (+376), SHA-256 `932abcca85f4fa2bf1603a209556c5d2ea4ce2fd04aae708afaf21d8ae2b1dd5`. On the Noob Novice route in `gba-first-fight.txt` through 160 idle refreshes, repeat Down, Down+Right, Right, L for five refreshes per step. Both builds changed all 38 opening frame pairs. Over 400 intervals the count changed from 392 to 282 as the CPU holds poses during casts and repeated shots are rejected. This count includes stationary poses and cannot measure hardware FPS.

Silent mGBA checks covered all four ladders, both unlocked fighters, 44 finish commands, the three required palettes and two linked instances (120 consecutive ticks and 26 specials on both sides). Physical GBA and cable testing remain pending.
