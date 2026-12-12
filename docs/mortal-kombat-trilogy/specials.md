# Special move damage

The GBA version keeps 75 HP and replaces the cartridge's flat 18 HP with a value for each damaging move. A clean Noob shot now takes 8 HP, the same as a grounded uppercut. Four ordinary shots leave 43 HP. Motaro's slow close strike still takes 18. Cyrax has one damaging special and one relocation. Humans and the CPU use the same table.

**Damage alone did not stop repeat wins.** The two special inputs won 4,374 of 5,408 rounds before and 4,382 after (80.9% to 81.0%). Perfect wins fell from 1,986 to 1,735. Mean duration rose from 1,315 to 1,766 ticks. A separate host trial lowering all 8 HP specials to 7 produced the same total wins and longer chains. The minimum stays at 8.

## Move list and rationale

Order follows cartridge ID and action number. The command handler address is in bank 22. F and Bk are relative forward and back, D is down, DF and DB are diagonals, and - releases the buttons. Adjacent letters joined by + are simultaneous GBA buttons. The replay holds each step for five ticks and holds Mileena's opening A for 22. The two damage columns show clean hits without and with Aggressor.

| ID | Fighter | Handler | Action | Move | GBA input | HP | Full | Reason |
|---|---|---|---|---|---|---:|---:|---|
| 0 | Kitana | 750B | 28 | Flying punch | D DB Bk A | 13 | 19 | Passes close targets. A long commitment earns more than the fan, but the wall covers every gap. |
| 0 | Kitana | 750B | 29 | Thrown fan | F - F A+L | 9 | 15 | Late release and 96 ticks in place justify one above the fastest shots. |
| 1 | Rain | 75FF | 28 | Orb | D F A | 8 | 14 | Full coverage, short cast and 208 wins. No premium for a simple input. |
| 1 | Rain | 75FF | 29 | Target lightning | Bk F - F A | 8 | 14 | Appears at the opponent. Every tested repeat round was perfect. |
| 2 | Rayden | 7490 | 28 | Horizontal dive | Bk - Bk F | 11 | 17 | Fast and long. Ducking avoids it and the entire 84-tick flight commits the attacker. |
| 2 | Rayden | 7490 | 29 | Electric bolt | D DF L - | 9 | 15 | Early shot but the caster stays out of control for 113 ticks. |
| 3 | Reptile | 778F | 28 | Crescent and orb | F - F A+L | 10 | 16 | Longest stationary cast. Some crouches avoid it despite full standing coverage. |
| 3 | Reptile | 778F | 29 | Running punch | Bk F R | 15 | 21 | Usually passes the target. A narrow late window makes mid-screen misses costly. |
| 4 | Mileena | 7889 | 28 | Drop kick | F - F R | 10 | 16 | Relocates and threatens early across the screen. Low guard can evade. |
| 4 | Mileena | 7889 | 29 | Paired sai | hold A - A | 9 | 15 | Quick release and one hit for both blades. The hold and release add execution time. |
| 5 | Jade | 79FD | 28 | Spinning blade | Bk F A | 8 | 14 | Control returns at tick 42 while the blade can still travel. |
| 5 | Jade | 79FD | 29 | Outlined high kick | D DF R - | 12 | 18 | Short lunge needs proximity. Fast recovery and strong repeat results limit its reward. |
| 6 | Cyrax | 780B | 28 | Delayed bomb | F - F B+R | 15 | 21 | A long fuse and a restricted blast zone make placement difficult even with early recovery. |
| 6 | Cyrax | 780B | 29 | Disassemble and relocate | Bk - Bk B+R | 0 | 0 | Movement only. No marker or effect. Any damage in the command loop comes from other attacks. |
| 7 | Sektor | 7710 | 28 | Missile | F - D Bk A | 8 | 14 | Fast activation and short cast with reliable ranged coverage. |
| 7 | Sektor | 7710 | 29 | Rising teleport punch | F - F R | 11 | 17 | Tracks the opponent, then stays committed for 57 active ticks. |
| 8 | Night Wolf | 79A7 | 28 | Bow and arrow | D DF A | 8 | 14 | Can hit on tick zero and repeatedly catch recovery. |
| 8 | Night Wolf | 79A7 | 29 | Axe arc | D DB L | 10 | 16 | Short reach and 42 ticks after the last marker, but repeated casts can deny a CPU approach. |
| 9 | Motaro | 7A63 | 28 | Rearing strike | F - F A | 18 | 24 | The slowest close boss strike needs point-blank range. Retains the cartridge value. |
| 9 | Motaro | 7A63 | 29 | Tail thrust | Bk D R | 16 | 22 | Mid-range threat with a large dead zone next to Motaro. A timed jump clears it. |
| 10 | Shao Khan | 7AD2 | 28 | Rushing knee | D DF F A | 13 | 19 | Eight-tick startup and forward travel. Too fast for the hammer reward. |
| 10 | Shao Khan | 7AD2 | 29 | Hammer swing | D DF F L | 16 | 22 | Slow, stationary and limited to close range. Keeps a heavy boss hit. |
| 11 | Ermac | 7922 | 28 | Raised hand | Bk D Bk B | 16 | 22 | The GBA body check reaches only very close targets and misses crouches. |
| 11 | Ermac | 7922 | 29 | Energy burst | D DB Bk L | 8 | 14 | Full reach and early contact. Strong repeat performance against both bosses. |
| 12 | Noob Saibot | 768F | 28 | Shadow projectile | D DF F L | 8 | 14 | Long-lived and effective at every tested distance, including after recovery. |
| 12 | Noob Saibot | 768F | 29 | Descending punch | F - F A | 13 | 19 | Repositions but has a long vulnerable approach and two separated windows. Ducking avoids both. |

## Contact and recovery

These are GBA logic ticks from action entry (tick 0), excluding command input and the round announcement. The host runs the port's own animation, collision and effect code. B means body, E means a separate effect. Each damaging move connects at most once. A clean hit knocks down through action 41 on the ground or 38 in the air. Guard uses recoil 34. Noob's second contact window cannot hit twice.

The active column gives first and last marked ticks inclusive and the total marked duration in parentheses. Travel is peak horizontal displacement with a stationary opponent 161 pixels away, including relocations and screen clamps. Range is the span of successful starting gaps against idle Reptile in a fixed viewport, attacker at x=16, testing every integer from 16 to 160. It is not a universal hitbox.

The sample gives gap and contact tick at 48 pixels or the first successful gap if 48 missed. Recovery gives ticks from contact to neutral and from the last marked tick to neutral excluding that last tick. Zero means the caster can already move. End is the first neutral tick. Repeat gives the first tick with both the action and effect slot clear after the sample hit and after an uninterrupted miss. It excludes any extra command time. An opponent can interrupt these sequences.

| Move | Type | Active | Travel | Range | Sample | Recovery hit / miss | End | Repeat hit / miss |
|---|---|---|---:|---|---|---|---:|---|
| Kitana 28 | B | 33-99 (67) | 160 | 115-160 | 115 / 97 | 3 / 0 | 100 | 100 / 100 |
| Kitana 29 | E | 54-137 (84) | 0 | 16-160 | 48 / 56 | 40 / 0 | 96 | 116 / 138 |
| Rain 28 | E | 33-149 (117) | 0 | 16-160 | 48 / 36 | 39 / 0 | 75 | 96 / 150 |
| Rain 29 | E | 42-92 (51) | 0 | 16-160 | 48 / 59 | 0 / 0 | 59 | 93 / 93 |
| Rayden 28 | B | 17-83 (67) | 176 | 16-160 | 48 / 21 | 63 / 0 | 84 | 84 / 84 |
| Rayden 29 | E | 21-137 (117) | 0 | 16-160 | 48 / 28 | 85 / 0 | 113 | 113 / 138 |
| Reptile 28 | E | 33-188 (156) | 0 | 16-160 | 48 / 38 | 121 / 0 | 159 | 159 / 189 |
| Reptile 29 | B | 65-77 (13) | 176 | 157-160 | 157 / 65 | 30 / 17 | 95 | 95 / 95 |
| Mileena 28 | B | 16-54 (39) | 138 | 16-160 | 48 / 21 | 34 / 0 | 55 | 55 / 55 |
| Mileena 29 | E | 26-97 (72) | 0 | 16-160 | 48 / 26 | 25 / 0 | 51 | 86 / 98 |
| Jade 28 | E | 21-124 (104) | 0 | 16-160 | 48 / 29 | 13 / 0 | 42 | 89 / 125 |
| Jade 29 | B | 39-55 (17) | 25 | 16-64 | 48 / 45 | 11 / 0 | 56 | 56 / 56 |
| Cyrax 28 | E | 137-168 (32) | 0 | 75-134 | 75 / 141 | 0 / 0 | 75 | 169 / 169 |
| Cyrax 29 | Move | - | 80 | - | - | - | 103 | - / 103 |
| Sektor 28 | E | 25-89 (65) | 0 | 16-160 | 48 / 31 | 19 / 0 | 50 | 90 / 90 |
| Sektor 29 | B | 32-88 (57) | 151 | 16-160 | 48 / 32 | 57 / 0 | 89 | 89 / 89 |
| Night Wolf 28 | E | 0-99 (100) | 0 | 16-160 | 48 / 0 | 102 / 2 | 102 | 102 / 102 |
| Night Wolf 29 | E | 21-62 (42) | 0 | 16-59 | 48 / 42 | 63 / 42 | 105 | 105 / 105 |
| Motaro 28 | B | 58-74 (17) | 0 | 16-36 | 16 / 58 | 17 / 0 | 75 | 75 / 75 |
| Motaro 29 | B | 28-40 (13) | 0 | 59-116 | 59 / 28 | 26 / 13 | 54 | 54 / 54 |
| Shao Khan 28 | B | 8-37 (30) | 70 | 16-70 | 48 / 16 | 43 / 21 | 59 | 59 / 59 |
| Shao Khan 29 | B | 42-62 (21) | 0 | 16-66 | 48 / 42 | 21 / 0 | 63 | 63 / 63 |
| Ermac 28 | B | 42-58 (17) | 0 | 16-20 | 16 / 42 | 17 / 0 | 59 | 59 / 59 |
| Ermac 29 | E | 33-137 (105) | 0 | 16-160 | 48 / 33 | 42 / 0 | 75 | 93 / 138 |
| Noob Saibot 28 | E | 33-218 (186) | 0 | 16-160 | 48 / 35 | 40 / 0 | 75 | 95 / 219 |
| Noob Saibot 29 | B | 71-91, 113-125 (34) | 138 | 16-160 | 48 / 71 | 55 / 0 | 126 | 126 / 126 |

## Defense and wall tests

Counts cover 145 gaps per column. Stand and wall count hits on an idle target, with the wall target at x=192. Guard columns count blocked contacts. Duck counts contacts while holding Down. Low counts any contact after starting Down and adding L on tick 6. Jump counts hits when jumping up 25 ticks before the idle impact or immediately if earlier, testing only gaps that hit idle. Counter counts gaps where Reptile's repeating A hit first before the move and effect ended. It measures exposure to one response, including interruptions during startup. A zero does not establish invulnerability.

| Move | Stand | Guard | Duck | Low | Jump | Wall | Wall guard | Counter |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Kitana 28 | 46 | 35 | 0 | 0 | 44 | 145 | 145 | 19 |
| Kitana 29 | 145 | 145 | 145 | 145 | 137 | 145 | 145 | 20 |
| Rain 28 | 145 | 145 | 145 | 145 | 145 | 145 | 145 | 19 |
| Rain 29 | 145 | 145 | 145 | 145 | 145 | 145 | 145 | 20 |
| Rayden 28 | 145 | 145 | 0 | 0 | 145 | 145 | 145 | 19 |
| Rayden 29 | 145 | 145 | 145 | 145 | 145 | 145 | 145 | 19 |
| Reptile 28 | 145 | 145 | 86 | 145 | 145 | 145 | 145 | 8 |
| Reptile 29 | 4 | 0 | 3 | 0 | 0 | 145 | 145 | 144 |
| Mileena 28 | 145 | 145 | 145 | 0 | 145 | 145 | 145 | 8 |
| Mileena 29 | 145 | 145 | 145 | 145 | 145 | 145 | 145 | 19 |
| Jade 28 | 145 | 145 | 145 | 145 | 145 | 145 | 145 | 19 |
| Jade 29 | 49 | 49 | 49 | 49 | 49 | 49 | 49 | 20 |
| Cyrax 28 | 60 | 62 | 64 | 57 | 49 | 119 | 117 | 20 |
| Cyrax 29 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 90 |
| Sektor 28 | 145 | 145 | 145 | 145 | 142 | 145 | 145 | 19 |
| Sektor 29 | 145 | 145 | 145 | 145 | 145 | 145 | 145 | 19 |
| Night Wolf 28 | 145 | 145 | 145 | 145 | 145 | 145 | 145 | 0 |
| Night Wolf 29 | 44 | 37 | 40 | 36 | 41 | 42 | 35 | 19 |
| Motaro 28 | 21 | 21 | 21 | 21 | 21 | 21 | 21 | 32 |
| Motaro 29 | 58 | 62 | 59 | 0 | 0 | 58 | 62 | 32 |
| Shao Khan 28 | 55 | 55 | 28 | 34 | 55 | 55 | 55 | 75 |
| Shao Khan 29 | 51 | 51 | 51 | 51 | 51 | 51 | 51 | 20 |
| Ermac 28 | 5 | 5 | 0 | 0 | 5 | 5 | 5 | 20 |
| Ermac 29 | 145 | 145 | 145 | 145 | 145 | 145 | 145 | 19 |
| Noob Saibot 28 | 145 | 145 | 145 | 145 | 145 | 145 | 145 | 19 |
| Noob Saibot 29 | 145 | 145 | 0 | 0 | 145 | 145 | 145 | 145 |

## Repeated commands against the CPU

Each row covers 208 rounds. Boss columns show wins out of 16 each. All pairs read old / new. A perfect win means no HP lost, including time decisions. The policy repeats the input even when a command is unavailable. Fallback punches, kicks, blocks and movement count towards the result. In particular, Cyrax 29 cannot inflict damage by itself.

| Move | Wins | Perfect | Motaro | Shao Khan | Mean ticks |
|---|---:|---:|---:|---:|---:|
| Kitana 28 | 196 / 196 | 46 / 36 | 4 / 4 | 16 / 16 | 2522 / 3293 |
| Kitana 29 | 208 / 208 | 64 / 53 | 16 / 16 | 16 / 16 | 1531 / 2554 |
| Rain 28 | 208 / 208 | 95 / 89 | 16 / 16 | 16 / 16 | 792 / 1669 |
| Rain 29 | 208 / 208 | 208 / 208 | 16 / 16 | 16 / 16 | 478 / 972 |
| Rayden 28 | 190 / 180 | 59 / 50 | 16 / 16 | 16 / 16 | 936 / 1352 |
| Rayden 29 | 208 / 208 | 62 / 49 | 16 / 16 | 16 / 16 | 933 / 1812 |
| Reptile 28 | 208 / 206 | 52 / 27 | 16 / 16 | 16 / 16 | 1504 / 2571 |
| Reptile 29 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 2674 / 2772 |
| Mileena 28 | 208 / 208 | 50 / 50 | 16 / 16 | 16 / 16 | 498 / 719 |
| Mileena 29 | 208 / 208 | 165 / 156 | 16 / 16 | 16 / 16 | 662 / 1231 |
| Jade 28 | 208 / 208 | 78 / 52 | 16 / 16 | 16 / 16 | 724 / 1615 |
| Jade 29 | 208 / 208 | 159 / 128 | 16 / 16 | 16 / 16 | 531 / 772 |
| Cyrax 28 | 16 / 16 | 0 / 0 | 16 / 16 | 0 / 0 | 1845 / 1904 |
| Cyrax 29 | 150 / 153 | 0 / 0 | 11 / 11 | 10 / 9 | 2476 / 2602 |
| Sektor 28 | 208 / 208 | 123 / 116 | 16 / 16 | 16 / 16 | 629 / 1364 |
| Sektor 29 | 208 / 208 | 137 / 135 | 16 / 16 | 16 / 16 | 550 / 754 |
| Night Wolf 28 | 208 / 208 | 178 / 195 | 16 / 16 | 16 / 16 | 630 / 1227 |
| Night Wolf 29 | 208 / 208 | 206 / 206 | 16 / 16 | 16 / 16 | 5940 / 5940 |
| Motaro 28 | 173 / 180 | 0 / 0 | 14 / 14 | 7 / 10 | 1411 / 1466 |
| Motaro 29 | 83 / 88 | 0 / 0 | 0 / 0 | 5 / 7 | 1046 / 1090 |
| Shao Khan 28 | 205 / 208 | 72 / 56 | 16 / 16 | 16 / 16 | 448 / 549 |
| Shao Khan 29 | 205 / 208 | 19 / 19 | 16 / 16 | 16 / 16 | 1094 / 1140 |
| Ermac 28 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 1237 / 1316 |
| Ermac 29 | 208 / 208 | 96 / 56 | 16 / 16 | 16 / 16 | 803 / 1859 |
| Noob Saibot 28 | 208 / 208 | 117 / 54 | 16 / 16 | 16 / 16 | 748 / 1721 |
| Noob Saibot 29 | 36 / 35 | 0 / 0 | 13 / 9 | 3 / 2 | 1535 / 1639 |

## All seven policies

Each row combines 2,704 rounds per rule. Win rates are percentages for each difficulty. Damage, clean hits, remaining HP and ticks are means. Perfect is a count. Chain is the maximum consecutive clean hits with no intervening controllable CPU tick. These are observed sequences under these policies. They do not prove an inescapable human combo.

| Input | Medium % | Hard % | Dealt | Taken | Hits | HP left | Ticks | Perfect | Chain |
|---|---|---|---|---|---|---|---|---|---|
| 29 | 81.9 / 82.1 | 76.3 / 76.8 | 57.8 / 57.1 | 28.0 / 27.5 | 4.2 / 6.1 | 47.0 / 47.5 | 1558.0 / 1933.8 | 1116 / 1010 | 5 / 10 |
| 28 | 83.1 / 82.8 | 82.2 / 82.4 | 63.8 / 63.8 | 26.0 / 25.7 | 4.5 / 7.2 | 49.0 / 49.3 | 1071.2 / 1597.4 | 870 / 725 | 5 / 10 |
| Punch | 55.7 / 55.8 | 54.0 / 53.6 | 57.4 / 57.6 | 57.3 / 55.6 | 10.6 / 10.7 | 17.7 / 19.4 | 1416.9 / 1470.2 | 28 / 28 | 2 / 2 |
| High kick | 27.6 / 28.0 | 28.7 / 29.1 | 30.2 / 30.6 | 65.6 / 64.8 | 4.6 / 4.6 | 9.4 / 10.2 | 1408.6 / 1471.3 | 34 / 34 | 2 / 2 |
| Jump kick | 72.0 / 72.5 | 67.8 / 67.2 | 58.8 / 59.1 | 30.9 / 30.2 | 8.0 / 8.0 | 44.1 / 44.8 | 1586.9 / 1636.6 | 1122 / 1122 | 10 / 10 |
| Sweep | 71.4 / 71.6 | 68.6 / 69.7 | 63.4 / 63.5 | 35.6 / 34.8 | 15.3 / 15.6 | 39.4 / 40.2 | 1655.7 / 1700.5 | 730 / 728 | 21 / 21 |
| Uppercut | 19.6 / 19.9 | 18.5 / 18.8 | 23.4 / 23.6 | 67.3 / 66.8 | 3.6 / 3.7 | 7.7 / 8.2 | 1326.1 / 1380.5 | 40 / 40 | 10 / 10 |

## Replay and interpretation

[Per-fighter CSV](balance.csv) groups 104 rounds per fighter, policy, difficulty and damage rule. Difficulty 2 is Medium and 3 is Hard. Rule 18 is the previous GBA balance. Each matrix covers all 169 ordered matchups, including mirrors, with eight initial random states and seven policies (18,928 rounds per build). Seed n starts at n times 2654435761 modulo 2^32. Regular opponents use floor 0, Motaro 10 and Shao Khan 11. The timer, camera and Aggressor are enabled. Ties at timeout count as player wins under the existing rules.

The host compiles the current match code with Zig, reads the supplied GBA image's assets, stubs audio and hardware registers and observes block classification. It does not execute ARM instructions. The legacy switch restores only the 18 HP assignment. The raw legacy matrix matched the pre-edit run byte for byte. The original and candidate binaries were also tested separately in silent mGBA.

Special loops follow the command list above, adjusting direction on every tick. The other ground policies approach to 32 pixels and pulse the relevant buttons four ticks out of eight. Jump kick holds Up and forward for five ticks every 68 ticks and presses B at offset 26. The port can choose a close variant or reject an unavailable boss input. The policies measure repeated inputs, not optimal play. Damage and HP use actual health changes, including chip and the KO cap. Unanswered is the mean longest run of clean hits before taking damage. Locked counts follow-ups before the CPU had a controllable tick. Perfect and timeout count rounds. Raw policy 0 is action 29, 1 is 28, then 2 through 6 follow the table.

### Remaining problems

* Noob on Champion Hard still reached Victory with only Down, Down+forward, forward, L, five refreshes each. The deciding rounds ended at **74, 39, 57, 75, 75, 15, 75, 75, 57, 75, 75, 75** before and **41, 57, 75, 61, 66, 26, 60, 47, 59, 53, 75, 75** after. Both bosses still lost without dealing damage in the final rounds. The Hard replay remains a useful exploit check.
* Rain 29 won all 208 rounds without losing HP. Against Kitana on Medium, seed 1, the first hit led to nine further hits before the CPU could act. The effect starts at the target, and landing is vulnerable before the CPU can choose a guard. Lower damage prolongs the sequence. Night Wolf 29 produced 208 time decisions. Repeated casting can suppress body contacts while the CPU reacts to the cast. Sweeps also produced chains of 21. These cases warrant a separate review of recovery, cast contact gates and CPU response. This build changes none of them.
* Reptile 29 and Ermac 28 won no matrix rounds. Distance and pose geometry limit their usefulness. In the Tigerbyte opening, Ermac 28 hit an airborne Rain at refresh 58 with origins about 58 pixels apart. The GBA opening against a different opponent missed. The USA effect entry at 0x41A8C is zero. The port uses a body check despite a target-position branch in update_effect. Whether another original path extends reach needs a matched investigation. The damage change leaves this difference open.

### Cartridge evidence

Bank 22 dispatches through 7C2E + 2 times cartridge ID. The handlers share the command timer at 7472 and success path at 74FF. The contact gates at 66C4, 6777 and 6897 separate effects from body hits. At 69FC the original loads 0x12, then selects ground reaction 0x29 or air reaction 0x26. The converter reads the fighter directories at 0x41A39 and effect pairs at 0x41A60. The audit used exported Ghidra listings, the USA action records, pose graphics and live command replays. Move labels describe those poses. No other platform's move list was used.

Cyrax 29 at 0x4A797 has seven unmarked poses and no effect at 0x41A7A. Its zero table entry describes an unreachable damage path. Cyrax 28 at 0x4A7CB emits the delayed effect at 0x4A479. Stock Tigerbyte recognized 24 commands. Both Cyrax commands required the temporary B+D scan diagnostic described in [the port notes](port.md). The cartridge itself was unchanged.

The port takes the owner's cartridge ID and the attacking object's action. Actions 28 and 42 share column zero, 29 and 43 share column one. Rain lightning and Cyrax's bomb both connected after the owner returned to idle in the isolated mGBA test. Clean enhancement adds six before Low Damage subtracts five for these specials. Normal guard costs one, enhanced guard costs two for normals and three for specials. Low Damage guard always costs one. The meter still gains seven on hit, two on block and zero on miss, and lasts 206 ticks at 70.

## Reproduction and acceptance

Run from the repository root with the USA cartridge and BIOS files installed for Tigerbyte. The first command prints the spacing probes. Remove --compare to get raw rounds and add --legacy for the earlier damage rule. For an archived pre-change ROM, pass --legacy to test_special_damage.py as well.

```powershell
$s = "scripts/mortal-kombat-trilogy"
$rom = "dist/mortal-kombat-trilogy.gba"
python3.14 $s/test_balance.py $rom
python3.14 $s/test_balance.py $rom --seeds 8 --compare
python3.14 $s/test_special_damage.py $rom
python3.14 $s/test_specials.py --diagnose-bd
python3.14 $s/test_combat.py $rom
python3.14 $s/test_ai.py $rom --sweep
python3.14 $s/test_tournament.py $rom --ladder 3 --hard
wsl.exe --exec env MGBA_BUILD=/home/dspev/wonderfield-mgba/lib python3 $s/test-link.py $rom --roster
```

The special damage test uses keypad commands after cold boot. In throwaway mGBA RAM at tick 150 it stages spacing, delays CPU decisions for 500 ticks and sets the two modifier flags. Each binary passed 104 cases covering all 26 moves under normal, Low Damage, Instant Aggressor and combined rules. The independent combat replay covers a moving airborne victim, the Cyrax crouch kick, guards, meter timing and knockout poses. The AI test checks all 144 threshold cases. Tournament and live finish tests use normal input. Noob now waits 24 refreshes on ladder selection and wins with 12 HP in the DANGER check.

Silent mGBA reached Victory in 6, 8, 10 and 12 bouts. All 44 finish commands passed. The port, art, animation and voice tests passed. Original, grayscale and FF0000,00FF00,0000FF,FFFF00 passed the palette frame comparisons. Two linked mGBA cores showed all 26 commands on both sides, 120/120 consecutive ticks and the same 75/67 and 67/75 HP for separate Ermac and Noob shots. Physical GBA and cable tests remain pending.

The original-palette image grew by 8 bytes from 2,980,996 to 2,981,004. On the Cyrax versus Ermac punch replay (28 on ladder selection, 65 moving right), both builds changed 459 times over 680 display intervals from refresh 370 through 1050. Hits one and six remained at 478 and 815. The converter retained the previous Duke, Resident Evil 2, Indy 500 and Sonic Jam runtime hashes. The local Sonic Jam rebuild differed, so the accepted converter embeds the existing Sonic Jam runtime.

| Artifact | SHA-256 |
|---|---|
| Previous ROM | 705875ddc7b9d3b599b6cf200f7c4df38aab83a7043ea60f0ffd3931a373b1d3 |
| Balanced ROM | 6e3335690395177ad3e0654e2fb88ae81a913b9e3de2f38aba4a6ffddb19360b |
| gamecom2gba.exe | b657e098c714fddc0204ff9cef8853e2290c57a8671b9a91e1fa8434eac98372 |
