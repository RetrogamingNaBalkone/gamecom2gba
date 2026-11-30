# Sonic 2 campaign route

Current accepted emulator candidate (2026-11-30): `dc8a354a0ff3ee24093e71a5f40230fcd8a51bd7ea3553238bae4c6b992b6ebd`. The final section supersedes the earlier candidate measurements. Physical GBA acceptance is pending.

## First act: level 04 to level 05

The ordinary cartridge route starts from a cold boot and clean state, chooses Sonic 2 and Sonic, finishes level 04, and enters level 05 with three lives. It takes 11,100 display periods. The fixed controller tape is [reference/sonic2-stage-clear.txt](../../scripts/sonic-jam/reference/sonic2-stage-clear.txt). A host simulation supplied an input lead; the acceptance replay uses the unmodified cartridge and the fixed tape, with no RAM changes or adaptive guide.

| Cartridge checkpoint | Update | Display period |

|---|---:|---:|

| First level 04 update | 0 | 2444 |

| Boss arena active (`029E` bit 5) | 1222 | 10271 |

| Scripted boss exit (`029E` bit 7) | 1277 | 10531 |

| Act tally ends and level ID becomes 05 | 1329 | 10887 |

| Level 05 starts | 1570 | 11002 |

The cartridge's boss exits with HP `02AD` still 2. This route follows `26:65C8`: a script frame above 13h calls `26:6578`, sets the finished flag and returns the script to frame 13h. The route verifies this scripted exit. It does not establish that all of this boss's damage branches work.

The matching [GBA controller tape](../../scripts/sonic-jam/sonic2-stage-clear.txt) is recorded by `milestone.py`, which reads RAM to guide ordinary button presses. Its subsequent replay has no guide and changes no RAM. On the checked ROM it enters level 05 at display period 8326, with three lives. Its published next-level update count is 1569 versus cartridge update 1570; the guide aligns subsequent input at the completed level-load marker.

```powershell

py scripts/sonic-jam/milestone.py build/sonic-jam/integrated/sonic-jam.gba --tape scripts/sonic-jam/sonic2.txt --capture build/sonic-jam/reference-sonic2-stage-clear --record scripts/sonic-jam/sonic2-stage-clear.txt

py scripts/sonic-jam/performance.py build/sonic-jam/integrated/sonic-jam.gba scripts/sonic-jam/sonic2-stage-clear.txt --check

```

The compressed final tape is for direct replay. For `milestone.py --tape`, use the early/menu tape `sonic2.txt`, which retains the menu-boundary labels.

## Complete four-act campaign

The fixed cartridge [campaign tape](../../scripts/sonic-jam/reference/sonic2-campaign.txt) covers levels 04–07, waits on the final score, presses A and returns to Game Select. Independent replay uses the unmodified cartridge with ordinary input and no RAM writes. All four acts finish with three lives. A host search supplied a lead for level 07's moving-platform gap; the final acceptance tape crosses it on the cartridge.

| Cartridge checkpoint | Update | Display period |

|---|---:|---:|

| Level 05 boss arena | 1986 | 13929 |

| Level 05 boss exit | 2363 | 16058 |

| Level 06 starts | 2632 | 16417 |

| Level 06 boss arena | 3596 | 22634 |

| Level 06 boss exit | 3809 | 23868 |

| Level 07 starts | 4086 | 24266 |

| Level 07 boss arena | 4457 | 26664 |

| Level 07 boss exit | 4821 | 28734 |

| Final score | 4859 | 29021 |

| Final confirmation prompt | 5100 | 29061 |

| A returns to Game Select | — | 29181 |

Both the original and the native ordinary-controller replay finish at displayed score 026900. Scores at the starts of levels 06 and 07 also match: 012300 and 019300. The game clock differs slightly with display pacing, but these routes remain within the same time-bonus minute brackets. The result screen and returned Game Select each match all 32,000 LCD shade pixels. The cartridge menu return starts music 08 and effect 06; the native return also finishes with effect 06. The GBA [campaign tape](../../scripts/sonic-jam/sonic2-campaign.txt) waits 120 display periods on the final prompt, presses A for eight periods, releases it and remains in Game Select.

The full diagnostic comparison through reference update 5100 checks player state and enemy/boss RAM 027C–02E2: 4,227 gameplay updates compared, zero differing or missing gameplay updates. Input and clock are fed for this diagnostic only; the fixed controller replays are separate acceptance evidence.

## Differences found and corrected

- At update 590 the cartridge sets terminal falling step `00E4` to 64h (`29:69E0`). The port retained 62h. The explicit terminal cap is now implemented.

- The sub-object directory at `2E:8000` has four-byte entries: a descriptor word and upper/lower distance bytes (`26:7785`). The port incorrectly advanced five bytes. This prevented the later directory entries from starting their projectiles. The Sonic 2 enemy at descriptor 8569 now starts its sub-object at update 684, and its channel state matches the cartridge.

- At level 06 update 3066, a projectile started too early. `26:778B` overwrites r3 with the descriptor low byte; the actual upper trigger uses that byte, while the lower trigger remains the directory byte in r7. The port now preserves this register dependency instead of using the nominal upper-distance field. See [cartridge.md](cartridge.md).

With the original input and clock fed per update, player fields and enemy/boss RAM 027C-02E2 match on updates 1-1588. This diagnostic complements the independent controller replay; it is not an ordinary-controller test itself. The comparison is retained in `build/sonic-jam/sonic2-fixed-trace.txt`.

## First-act baseline candidate

SHA-256: `cf4d2fda067ee003bac88e50be5f88da1a00b40f487fe2976765e55805907a10`. Size: 8,349,280 bytes. Environment: mGBA libretro on Windows; no physical-GBA result is claimed here.

The final ordinary route passed the performance checks: maximum active-frame work 246,941 cycles of 280,896, maximum VBlank commit 35,809 cycles, no OBJ allocation failures, no dropped OAM pieces, no missing terrain tiles, peak 726 OBJ tiles and 46 OAM pieces, and 1,736 bytes of measured stack margin. The report is `build/sonic-jam/sonic2-final-performance.json`.

## Complete-campaign candidate

SHA-256 `7d46c35a201223fd7952e840b2354fa428b6ff81c5dc9196394dc229dc4e57e5`, size 8,365,300 bytes (`build/sonic-jam/death-split/sonic-jam.gba`). The static ordinary tape completes all four acts, displays score 026900 and returns to Game Select. Performance passed: active work 238,032 / 280,896 cycles, VBlank 37,431 / 83,776 cycles, zero OBJ allocation failures, OAM drops or terrain failures, peak 574 OBJ tiles / 47 OAM pieces, 1,736 bytes of stack margin. Report: `build/sonic-jam/sonic2-final-bg-performance.json`.

The earlier result-screen allocator defect (141 failures and a missing digit) is fixed by the renderer's prepared BG scene. Its final result and returned menu now have zero differing shade pixels against the original. Native evidence: `build/sonic-jam/native-sonic2-final-bg`; original: `build/sonic-jam/reference-sonic2-campaign-release`. The generic checker is `scripts/sonic-jam/check-lcd.py`.

```powershell

py scripts/sonic-jam/milestone.py build/sonic-jam/death-split/sonic-jam.gba --tape scripts/sonic-jam/sonic2.txt --capture build/sonic-jam/reference-sonic2-campaign-release --until-final --check-byte de:08 --record build/sonic-jam/sonic2-bg-final-guide.txt

py scripts/sonic-jam/performance.py build/sonic-jam/death-split/sonic-jam.gba scripts/sonic-jam/sonic2-campaign.txt --check --expect-level 08

```

The canonical campaign tape appends a 120-period wait, A for eight periods and a 120-period released menu observation to the guide's final-prompt result. Emulator acceptance is complete for this route; physical GBA acceptance remains separate.

## Final integrated acceptance, 2026-11-29

ROM `build/sonic-jam/final/sonic-jam.gba`, SHA-256 `4c0ebe41e106574c8ab86ad9a58cb5311aa0d2a0554ca30a56570832f7442689`, 8,197,500 bytes. This supersedes the earlier candidates above. The canonical ordinary controller tape is regenerated against this ROM and independently replayed without a guide or RAM writes. It reaches the final prompt at display period 24416/update 5099; the score is 026900 with three lives, as on the cartridge.

Complete frame work peaks at 225,776/280,896 cycles and VBlank at 35,944/83,776. There are zero OBJ allocation failures, OAM drops or terrain failures, with peak 574 OBJ tiles/47 pieces and 2,308 bytes of measured stack margin. The separate original-input/clock diagnostic compares 4,227 observed player and 027C-02E2 enemy/boss states through update 5100 with zero differences or missing gameplay updates. All four initialized time-bonus amounts match the cartridge (35,40,35,40), and the score-clock report accounts for each act.

The final score picture matches all 32,000 LCD pixels. The canonical final A leaves the animated title visible, matching the original title-0 picture exactly. The earlier cartridge Sonic 2 replay crossed directly to Game Select because its pending BIOS scanner event survived the raw poll. Both branches are real outcomes of the independent scanner/raw-poll timing; the implementation contains no game-specific return rule. The presentation suite separately verifies both branches and a fresh confirmation. No opening is replayed on return.

Reports: `build/sonic-jam/final/sonic2-performance.json`, `sonic2-state-check.txt`, `sonic2-score-clock.json`, `sonic2-pixels.json` and selected `sonic2-images/`. These are Windows mGBA/Tigerbyte results; physical GBA acceptance remains pending.

## Accepted rerun, 2026-11-30

The immutable `build/sonic-jam/accepted/sonic-jam.gba` is 8,197,848 bytes, SHA-256 `dc8a354a0ff3ee24093e71a5f40230fcd8a51bd7ea3553238bae4c6b992b6ebd`. The same canonical fixed controller tape completes all four acts and returns to the animated title in 24,724 display periods. No adaptive input or RAM writes are used by this replay.

Complete work peaks at 219,600/280,896 cycles and VBlank at 33,510/83,776, with zero allocation failures, OAM drops or missing terrain tiles; peak 574 OBJ tiles/47 pieces and 2,276 bytes of measured stack margin. The separate fed-input/clock diagnostic compares 4,227 observed states through update 5100 with zero differences or missing gameplay updates. All four original/native tally intervals have frozen clocks, including their entry boundary. Their bonus amounts remain 35/40/35/40.

The final score 026900 and title-0 return picture each match every LCD shade pixel. Reports and selected frames: `accepted/sonic2-performance.json`, `sonic2-state-check.txt`, `sonic2-score-clock.json`, `sonic2-pixels.json`, `sonic2-images/`. The shared presentation test exercises both scanner-phase return destinations; no route-specific exception was added.
