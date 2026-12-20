"""Run Batman & Robin from a cold US BIOS boot in silent Tigerbyte."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "indy-500/reference"))
from capture import build, decode_tape, unpack, png, SNAPSHOT

SHA256 = "30b889c30ede7f5994d96cf6a4cccbb5bc2b78864758f0a3ed5147555c768c47"
BOOT = ["1200 input", "8 input @2,2", "670 input", "5 input A", "85 input"]


def roof_camera_diagnostic(code):
    # Limit only the camera store on the first street, after 21:6499.
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor) == 1
    return code.replace(anchor,anchor+
        " if (at==0x649c && rb(c,0x27)==0x21 && !rb(c,0xc8) && rw(c,4)>0x7fff) { wb(c,0xce,rb(c,0xce)+rw(c,4)); ww(c,4,0); }")


def left_camera_diagnostic(code, section="rb(c,0xc8)==3"):
    """Test 21:643A with signed ADDW overflow cleared for the negative camera delta."""
    anchor = "alu16(c, op & 7, a2, rw(c, a1));"
    if code.count(anchor) != 1:
        raise RuntimeError("Unsupported Tigerbyte word arithmetic")
    # At this PC the operands are a small negative displacement and a
    # nonnegative camera position. Their signed sum cannot overflow.
    return code.replace(anchor,anchor+
        " if (at==0x643a && op==0x61 && a2==0 && a1==0xc4 && "
        f"rb(c,0x27)==0x21 && {section}) c->ps1 &= ~FV;")


def yard_positions(code):
    """Isolate the two prop indices cleared by the byte loop at 2A:6DD4."""
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor) == 1
    # Tigerbyte increments RR2 instead of R2. Replay only the two
    # scenery stores, leaving enemy clocks and the fixture timing alone.
    return code.replace(anchor,anchor+"""
    if (at == 0x6ddc && rb(c,0x27)==0x2a && rb(c,0xd5)==3) {
        wb(c,0xea,0); wb(c,0xeb,0);
    }""")


def continue_diagnostic(code, section, ammo=3):
    """Select the loss location before 20:494A reads its scene flags."""
    if section not in range(14) or ammo not in range(11):
        raise ValueError((section,ammo))
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor) == 1
    return code.replace(anchor,anchor+f"""
    if (at == 0x60aa && rb(c,0x27) == 0x2a) {{
        wb(c,0xc8,{section});
        wb(c,0x208,{0x80 | ammo});
    }}""")


def wave_diagnostic(code, effect):
    """Dispatch a different paired-wave sample on the first street throw."""
    assert effect in (2,19)
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor) == 1
    return code.replace(anchor,anchor+"""
    if (at == 0x4ade && rb(c,0x26) == 0x20 && rb(c,0x2c8) == 8)
        wb(c,0x2c8,%d);
    """ % effect)


def double_hit_diagnostic(code, layout=True):
    """Align the street guard and a fixed patrol with Robin's first shot."""
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor) == 1
    # Match the Nightmare encounter relative to Robin. Leave the projectile,
    # hit tests, recoil timers and scoring under cartridge control.
    front, fixed, quota = (96,68,31) if layout=="split" else (72,92,16)
    variant, pose, timer = 2,13,7
    if layout=="third":
        front, fixed, quota = 92,82,31
        variant, pose, timer = 3,9,3
    return code.replace(anchor,anchor+"""
    static int aligned = 0;
    if (!aligned && at == 0x6004 && rb(c,0x27) == 0x26 &&
        rb(c,0xc8) == 0 && (rb(c,0x20c) & 128)) {
        aligned = 1;
        wb(c,0xea,%d);
        wb(c,0xf800,%d); wb(c,0xf801,%d);
        ww(c,0xf802,%d); ww(c,0xf804,358);
        wb(c,0xf806,%d); wb(c,0xf807,%d);
        wb(c,0xf810,1);
        ww(c,0xf811,%d); ww(c,0xf813,358);
        wb(c,0xf815,4); wb(c,0xf816,2);
    }""" % (quota,variant,pose,front,timer,variant,fixed))


def guard_clock_diagnostic(code):
    """Observe guard and protection timer reads without changing CPU state."""
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor) == 1
    return "#include <stdio.h>\n"+code.replace(anchor,anchor+r"""
    static int equipment_irqs = -1;
    static unsigned polls, dac, ticks;
    if (at == 0x7e14 && rb(c,0x27) == 0x28) ++polls;
    if (at == 0x57a1) ++dac;
    if (at == 0x5819) ++ticks;
    if (at == 0x4a00) equipment_irqs = 0;
    if (at == 0x5819 && equipment_irqs >= 0) ++equipment_irqs;
    if (at == 0x60f4 && rb(c,0x27) == 0x26 && equipment_irqs >= 0) {
        fprintf(stderr, "entry %d %u\n", equipment_irqs, rb(c,0xb4));
        equipment_irqs = -1;
    }
    if ((at == 0x7ecc && rb(c,0x27) == 0x28) || at == 0x4a00) {
        fprintf(stderr, "cue %04x %u %u\n", at, rb(c,0x112), rb(c,0xb4));
        fprintf(stderr, "phase %u %u %u\n", polls, dac, ticks);
        polls = dac = ticks = 0;
    }
    if ((at == 0x60f4 || at == 0x748f) && rb(c,0x27) == 0x26)
        fprintf(stderr, "guard %04x %u\n", at, rb(c,0x112));
    if (at == 0x6b54 && rb(c,0x27) == 0x26)
        fprintf(stderr, "walk %u\n", rb(c,0x112));
    if (at == 0x6b63 && rb(c,0x27) == 0x26)
        fprintf(stderr, "walk_pose %u\n", rb(c,0xf1));
    if (at == 0x6d86 && rb(c,0x27) == 0x21)
        fprintf(stderr, "cycle %u %u %u\n", rb(c,0xcc), rb(c,0x216), rb(c,0xcf));
    if (at == 0x6123 && rb(c,0x27) == 0x28)
        fprintf(stderr, "blink %u %u\n", rb(c,0x2cc), rb(c,0x112));
    if ((at == 0x612f || at == 0x6130) && rb(c,0x27) == 0x28 && (rb(c,0xc0)&2))
        fprintf(stderr, "visible %u\n", at == 0x6130);
    if (at == 0x727a && rb(c,0x27) == 0x21 && rb(c,0xcc) == 10)
        fprintf(stderr, "arm %u %u %u\n", rb(c,0x112), (rb(c,0xc0)>>4)&1, rb(c,0xf801));
    if ((at == 0x645d || at == 0x64cd) && rb(c,0x27) == 0x21 &&
        rb(c,0xcc) == 10 && rb(c,0x210) == 5)
        fprintf(stderr, "kick %u\n", rb(c,0x2b2)*256+rb(c,0x2b3));
    """)


def stair_diagnostic(code, offset=0):
    """Relocate the first running jump to the gallery before 21:6BDF."""
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor) == 1
    # Keep the cartridge trajectory and current screen X. At the first
    # vertical step select section 3 and enable the C1 stair test.
    assert offset in (0,1,2)
    return code.replace(anchor,anchor+f"""
    if (at==0x6bdf && rb(c,0x27)==0x21 && rb(c,0xcc)==52 && !rb(c,0xc8)) {{
        ww(c,0xc4,{232+offset});
        ww(c,0x2b0,{324+offset});
        wb(c,0xc8,3);
        wb(c,0xc1,rb(c,0xc1)|1);
    }}""")


def vault_diagnostic(code):
    """Route the first airborne exit check to the original vault entrance."""
    anchor = "uint16_t at = c->pc;"
    if code.count(anchor) != 1:
        raise RuntimeError("Unsupported Tigerbyte CPU step")
    # Change the section and anchor only, before 21:7AA8 reads the gate.
    return code.replace(anchor,anchor+"""
    if (at == 0x7aa8 && rb(c,0x27) == 0x21 && !rb(c,0xc8)) {
        wb(c,0xc8,3);
        ww(c,0x2b0,3152);
        ww(c,0x2b2,396);
    }""")


def tunnel_art_diagnostic(code):
    """Keep DMA timing, substituting a blank page pair for stale street sprites."""
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor) == 1
    return code.replace(anchor,anchor+"""
    if (at == 0x63b6 && rb(c,0x27) == 0x24 && rb(c,0xc8) == 1 &&
        ((rb(c,0xf1) == 7 && rb(c,0xfc) == 0x6f) ||
         (rb(c,0xf1) == 1 && rb(c,0xfc) == 0x73 && rw(c,0xf2) == 210))) {
        wb(c,0xfc,0x3e);
    }""")


def lift_diagnostic(code):
    """Enter the elevator at the first street gate, without changing its timers."""
    anchor = "uint16_t at = c->pc;"
    if code.count(anchor) != 1:
        raise RuntimeError("Unsupported Tigerbyte CPU step")
    return code.replace(anchor,anchor+"""
    if (at == 0x7b3c && rb(c,0x27) == 0x21 && !rb(c,0xc8) && rw(c,0x2b0) == 76) {
        wb(c,0xc8,5);
        ww(c,0x2b0,1536);
        ww(c,0x2b2,348);
    }""")


def falling_guard_diagnostic(code):
    """Exercise both pose-15 dispatchers with an overlapping melee strike."""
    anchor = "uint16_t at = c->pc;"
    return lift_diagnostic(code).replace(anchor,anchor+"""
    if (rb(c,0x27)==0x26 && rb(c,0xc8)==6) {
        if (at==0x652b) wb(c,0,0);
        if (at==0x6586) wb(c,0,255);
        if (at==0x67ce && rb(c,0xf1)==15 && rw(c,0xf4)==53) {
            wb(c,0xd2,rb(c,0xd2)|1);
            wb(c,0x289,1);
            ww(c,0x28a,0);
            ww(c,0x28c,190);
            ww(c,0x28e,rw(c,0xf90c)+46);
            ww(c,0x290,rw(c,0xf90c)+82);
        }
    }""")


def upper_diagnostic(code):
    """Advance the private reference to the final lift tick after two scrolls."""
    anchor = "uint16_t at = c->pc;"
    return lift_diagnostic(code).replace(anchor,anchor+"""
    if (at == 0x71a8 && rb(c,0x27) == 0x24 && rb(c,0xc8) == 6 &&
        rw(c,0xc6) == 1429 && rb(c,0x2bc) == 3) {
        ww(c,0xc6,4);
        wb(c,0x2bc,1);
    }""")


def reward_diagnostic(code, quota):
    """Match the two conditional item states at 24:750D and 24:752D."""
    x = 3273 if quota == 1 else 2301
    anchor = "uint16_t at = c->pc;"
    return upper_diagnostic(code).replace(anchor,anchor+f"""
    if (at == 0x615e && rb(c,0x27) == 0x26 && rb(c,0xc8) == 7 && !rw(c,0xc4)) {{
        ww(c,0xc4,{x-70}); ww(c,0xc6,121);
        ww(c,0x2b0,{x}); ww(c,0x2b2,230);
        ww(c,0x2b4,{x-14}); ww(c,0x2b6,{x+4}); ww(c,0x2b8,202); ww(c,0x2ba,271);
        wb(c,0x2c0,8); wb(c,0xd3,{quota}); wb(c,0xea,0);
        if ({quota}==2) {{wb(c,0xeb,0); wb(c,0xfa41,0);}}
    }}""")


def token_diagnostic(code, section):
    """Place the hero ten pixels to the left of the first street-level token."""
    anchor = "uint16_t at = c->pc;"
    x = 190 if section == 7 else 271
    start = upper_diagnostic if section == 7 else vault_diagnostic
    return start(code).replace(anchor,anchor+f"""
    if (at == 0x615e && rb(c,0x27) == 0x26 && rb(c,0xc8) == {section} && !rw(c,0xc4)) {{
        ww(c,0xc4,{x-70}); ww(c,0x2b0,{x});
        ww(c,0x2b4,{x-14}); ww(c,0x2b6,{x+4});
    }}""")


def grille_diagnostic(code, distance):
    """Stand on the top floor beside the first grille."""
    x = 491-distance
    anchor = "uint16_t at = c->pc;"
    return upper_diagnostic(code).replace(anchor,anchor+f"""
    if (at == 0x615e && rb(c,0x27) == 0x26 && rb(c,0xc8) == 7 && !rw(c,0xc4)) {{
        ww(c,0xc4,{x-110}); ww(c,0xc6,11);
        wb(c,0xcd,110); ww(c,0x2b0,{x}); ww(c,0x2b2,120);
        ww(c,0x2b4,{x-14}); ww(c,0x2b6,{x+4});
        ww(c,0x2b8,92); ww(c,0x2ba,161); ww(c,0xea,0);
    }}""")


def vines_diagnostic(code, last_hits=False, recoil=False, mouth=False):
    """Move the camera, hero and body rectangle together to the plant trigger."""
    anchor = "uint16_t at = c->pc;"
    hook = upper_diagnostic(code).replace(anchor,anchor+"""
    if (at == 0x615e && rb(c,0x27) == 0x26 && rb(c,0xc8) == 7 && !rw(c,0xc4)) {
        ww(c,0xc4,3800);
        wb(c,0xcd,110);
        ww(c,0x2b0,3910);
        ww(c,0x2b4,3896);
        ww(c,0x2b6,3914);
        ww(c,0xea,0);
    }""")
    if mouth:
        # Replay the same horizontal limits with 0289 and then 0292 alone.
        hook = hook.replace(anchor,anchor+"""
    if (at == 0x6aee && rb(c,0x27)==0x24 && rb(c,0xc8)==7 && rw(c,0xee)==0xfa39) {
        static unsigned trial;
        static const int offsets[] = {-3,-2,46,47,-29,-28,48,49};
        unsigned shot = trial & 8, i = trial++ % 8;
        wb(c,0xf1,4); ww(c,0xf2,3910+offsets[i]); ww(c,0xf4,350);
        wb(c,0xf6,2); wb(c,0xf7,i>=4 ? 0x40 : 0); wb(c,0xfa40,9);
        unsigned base = shot ? 0x292 : 0x289;
        wb(c,0x289,0); wb(c,0x292,0);
        wb(c,base,shot ? 5 : 1); ww(c,base+1,3910); ww(c,base+3,3930);
        ww(c,base+5,(shot ? 340 : 345)+rw(c,0xf90c));
        ww(c,base+7,(shot ? 350 : 355)+rw(c,0xf90c));
    }""")
    if recoil:
        hook = hook.replace("ww(c,0xea,0);","ww(c,0xea,0); ww(c,0xfa3a,3998); ww(c,0xfa42,3815);")
    if last_hits:
        hook = hook.replace("ww(c,0xea,0);","ww(c,0xea,0); wb(c,0xfa40,1); wb(c,0xfa48,1);")
    return hook


def aim_loss_diagnostic(code):
    anchor = "uint16_t at = c->pc;"
    return yard_positions(cleared_poses(aim_diagnostic(code))).replace(anchor,anchor+"""
    static int lost=0;
    if (!lost && at==0x7d07 && rb(c,0x27)==0x2a && rb(c,0xc8)==9) {
        lost=1;wb(c,0x2c0,1);wb(c,0x2c1,1);
    }""")


def aim_diagnostic(code):
    """Start each boss's defeat sequence from its regular first pose."""
    anchor = "uint16_t at = c->pc;"
    return vines_diagnostic(code,True).replace(anchor,anchor+"""
    if (at == 0x66aa && rb(c,0x27) == 0x26 && rb(c,0xc8) == 8) {
        if (rb(c,0xec) == 1 && rb(c,0xf9e8) == 1) {
            wb(c,0xf9e8,21); wb(c,0xf9ef,0); wb(c,0xf9ed,1);
        }
        if (rb(c,0xec) == 2 && rb(c,0xf9f0) == 1) {
            wb(c,0xf9f0,28); wb(c,0xf9f7,0); wb(c,0xf9f5,1);
        }
    }""")


def cleared_poses(code):
    """Isolate E8:E9 in the 2A:6DD4 loop without changing its duration."""
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor) == 1
    return code.replace(anchor,anchor+"""
    if (at == 0x6ddc && rb(c,0x27)==0x2a) {
        wb(c,0xe8,0); wb(c,0xe9,0);
    }""")


def slot_diagnostic(code):
    """Test the byte-indexed write hypothesis only at the four slot resets."""
    anchor = "if (op == 0x5A) sub8"
    if code.count(anchor) != 1:
        raise RuntimeError("Unknown Tigerbyte immediate opcode handler")
    return aim_diagnostic(code).replace(anchor, """
    if (op == 0x5B && rb(c,0x27)==0x2a && (c->pc==0x68a6 || c->pc==0x68ba ||
                                         c->pc==0x68be || c->pc==0x6bcd)) {
        addr=(uint8_t)(rb(c,7)+(c->pc==0x68ba ? 0xe0 : c->pc==0x6bcd ? 0xf1 : 0xef));
    }
    """+anchor)


def yard_diagnostic(code, stop=12, *, positions=True, spent=False):
    """Clear enemy counters only in the rooms before the one under test."""
    anchor = "uint16_t at = c->pc;"
    setup = slot_diagnostic if positions else aim_diagnostic
    # The wall diagnostics retain the original instruction timing.
    # After 2, 4 and 2 updates, the unreset center pose wraps at 19.
    poses = (2,4,2) if positions else (16,11,13)
    hook = """
    if (at == 0x66f5 && rb(c,0x27)==0x2a) {
        static const int target[] = {POSES};
        int section = rb(c,0xc8);
        if (section >= 9 && section < STOP && rb(c,0xe8)==target[section-9]) {
            wb(c,0x30e,0); wb(c,0x312,0); wb(c,0xfa,0); wb(c,0xfb,0);
        }
    }""".replace("POSES",",".join(map(str,poses)))
    code = setup(code)
    if positions:
        code = yard_positions(cleared_poses(code))
        if spent:
            code = code.replace(anchor,anchor+"""
            if (at==0x6000 && rb(c,0x27)==0x21 && rb(c,0xc8)==8) {
                wb(c,0x208,131); wb(c,0x209,0); wb(c,0x20a,135); wb(c,0x216,1);
            }""")
    if stop == 11:
        # D5=4 reads one row beyond the position tables. Verify all
        # phases of those pointers against the live cartridge mapping.
        code = "#include <stdlib.h>\n#include <stdio.h>\n"+code.replace(anchor,anchor+"""
        if (at==0x736d && rb(c,0x27)==0x2a && rb(c,0xd5)==4) {
            static int verified;
            if (!verified++) {
                for (int i=0; i<6; i++) {
                    int a=i<3 ? rw(c,0x741e)+5*i : rw(c,0x746a+2*(i-3));
                    for (int k=0; k<(i==4 ? 6 : i==5 ? 3 : 1); k++,a+=5) {
                        int x=rw(c,a+1);
                        if (x<=289 && x+rb(c,a+3)>=10) {
                            fprintf(stderr,"Reachable room 11 cover slot %d phase %d",i,k);
                            exit(1);
                        }
                    }
                }
            }
        }""")
    return code.replace(anchor,anchor+hook.replace("STOP",str(stop)))


def skipped_yard(code, row, skip_null):
    """Select an unused graphics row in a private Tigerbyte build."""
    assert row in (0,1,4)
    code = yard_diagnostic(code,11)
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor)==1
    return code.replace(anchor,anchor+f"""
    if (at==0x6e37 && rb(c,0x27)==0x2a && rb(c,0xc8)==11) {{
        wb(c,0xd5,{row}); wb(c,0xea,0); wb(c,0xeb,0);
    }}
    if ({int(skip_null)} && at==0x76ba && rb(c,0x27)==0x2a &&
        rb(c,0xc8)==11 && !rw(c,4)) c->pc=0x76d4;
    """)


def finale_diagnostic(code):
    return left_camera_diagnostic(ledge_diagnostic(code),"rb(c,0xc8)==13")


def ray_diagnostic(code, timer=0, right=False):
    # Select a timer branch at attack selection and start at full HP.
    anchor = "uint16_t at = c->pc;"
    code = finale_diagnostic(code)
    if right:
        # Relocate the second wind-up before 26:7DEF resolves facing.
        code = code.replace(anchor,anchor+"""
    if (at == 0x7def && rb(c,0x27) == 0x26 && rb(c,0xc8) == 13 &&
        rb(c,0xf1) == 19 && rw(c,0x2b0) > 114) ww(c,0xf2,84);""")
    return code.replace(anchor,anchor+"""
    if (at == 0x7174 && rb(c,0x27) == 0x24 && rb(c,0xc8) == 13) {
        wb(c,0x112,%d); wb(c,0x02c0,20);
    }""" % timer)


def cliff_diagnostic(code):
    """Keep normal wall scrolling until the pull-up, then allow the left pan."""
    return left_camera_diagnostic(yard_diagnostic(code,positions=False),"rb(c,0xc8)==12 && rw(c,0xc6)<=420")


def ledge_diagnostic(code):
    """Place the climber one step below the sill before the input handler."""
    anchor = "uint16_t at = c->pc;"
    return yard_diagnostic(code,positions=False).replace(anchor,anchor+"""
    if (at == 0x6000 && rb(c,0x27) == 0x21 && rb(c,0xc8) == 12 && rw(c,0xc6) == 3421) {
        ww(c,0xc6,436); ww(c,0x283,596);
        ww(c,0x2b2,545); ww(c,0x2b8,516); ww(c,0x2ba,574);
    }""")


def prepare_capture(stage, dma, hook):
    tiger = Path(os.environ.get("TIGERBYTE_HOME") or Path(os.environ["LOCALAPPDATA"]) / "Programs/Tigerbyte")
    exe = build(stage, tiger, os.environ.get("ZIG_EXE") or "zig", dma,
                cpu_diagnostic=hook)
    bios = []
    for role, digest in (("Internal", "03368237e8fed4a8724f3b4a1596cf4b17c96d33"),
                         ("External", "97f782e72d738f4d7b861363266bf46b438d9b50")):
        raw = stage / (role + ".bin")
        unpack(ROOT / f"originals/[BIOS] Tiger Game.com (USA) ({role}).zip", "sha1", digest, raw)
        bios.append(raw)
    cart = stage / "cart.tgc"
    unpack(ROOT / "originals/batman-robin/Batman & Robin (USA).zip", "sha256", SHA256, cart, 2097152)
    return exe, bios, cart


def pickup_stock_diagnostic(code,stock):
    """Keep the original HUD cadence. Inject at the handler's first read."""
    assert 0<=stock<=31
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor)==1
    return code.replace(anchor,anchor+f"""
    if (at==0x79a6 && rb(c,0x27)==0x24 && rb(c,0x208)==0x8a)
        wb(c,0x208,{128+stock});
    """)


def replay(lines, output, dma=None, audio=False, *, ram=True, watch_frames=None, stair_jump=False, stair_offset=0, tunnel_art=False, pickup_xy=None, effects=False, scores=False, dac=False, wave_effect=None, opening=False, license_card=False, target_xy=None, pickup_stock=None,
           fixture_id=None, fixture_xy=None, first_quota=None, first_limit=None, roof_camera=False, left_camera=False, vault=False, lift=False, falling_guard=False, upper=False, reward=None, token=None, grille=None, vines=False, boss=False, aim=False, yard=False, ledge=False, cover=False, cliff=False, finale=False, ray=False, shards=False, loss_section=None, loss_ammo=3, aim_loss=False, vine_return=False, vine_mouth=False, guard_clock=False, double_hit=False):
    if dma and not 1 <= dma[0] <= dma[1]:
        raise ValueError("Choose an ordered DMA frame range")
    prefix = BOOT[:3] if opening else BOOT
    if license_card:
        # Keep the BIOS selection, then stop before the first column transfer.
        prefix = BOOT[:2] + ["307 input"]
    tape, frames = decode_tape(prefix + lines)
    if output.exists():
        raise FileExistsError(output)
    stage = ROOT / "build/batman-robin" / uuid4().hex
    stage.mkdir(parents=True)
    try:
        hooks = [fn for enabled,fn in ((loss_section is not None,lambda code: continue_diagnostic(code,loss_section,loss_ammo)),
                 (pickup_stock is not None,lambda code: pickup_stock_diagnostic(code,pickup_stock)),
                 (shards,lambda code: ray_diagnostic(code,120)),(ray,lambda code: ray_diagnostic(code,right=ray=="right")),(finale,finale_diagnostic),(cliff,cliff_diagnostic),(cover,lambda code: cleared_poses(slot_diagnostic(code))),(ledge,ledge_diagnostic),
                 (yard,lambda code: skipped_yard(code,*yard) if isinstance(yard,tuple) else
                                   yard_positions(yard_diagnostic(code,positions=False)) if yard=="wall" else
                                   yard_diagnostic(code, yard if yard in (10,11) else 12, spent=yard=="spent")),
                 (aim_loss,aim_loss_diagnostic),(aim,lambda code: cleared_poses(aim_diagnostic(code)) if aim == "cleared" else aim_diagnostic(code)),
                 (boss,lambda code: vines_diagnostic(code,True)),
                 (guard_clock,guard_clock_diagnostic),(double_hit,lambda code: double_hit_diagnostic(code,double_hit)),
                 (wave_effect is not None,lambda code: wave_diagnostic(code,wave_effect)),
                 (stair_jump,lambda code: stair_diagnostic(code,stair_offset)),
                 (vine_mouth,lambda code: vines_diagnostic(code,mouth=True)),
                 (vine_return,lambda code: vines_diagnostic(code,recoil=True)),(vines,vines_diagnostic),(upper,upper_diagnostic),
                 (grille is not None,lambda code: grille_diagnostic(code,grille)),
                 (token is not None,lambda code: token_diagnostic(code,token)),
                 (reward is not None,lambda code: reward_diagnostic(code,reward)),
                 (falling_guard,falling_guard_diagnostic),(lift,lift_diagnostic),(tunnel_art,tunnel_art_diagnostic),
                 (roof_camera,roof_camera_diagnostic),(vault,vault_diagnostic),(left_camera,left_camera_diagnostic)) if enabled]
        if len(hooks) > 1:
            raise ValueError("Select one cartridge diagnostic")
        exe, bios, cart = prepare_capture(stage, bool(dma), hooks[0] if hooks else None)
        # Diagnostic fixtures only. Relocate objects in the disposable,
        # hash-checked copy after extraction. Never edit the user's ZIP.
        with cart.open("r+b") as f:
            for offset, old, value, size in ((0x4b0ca,25,first_quota,1),(0x45e80,800,first_limit,2)):
                if value is not None:
                    f.seek(offset)
                    assert int.from_bytes(f.read(size),"big") == old
                    f.seek(offset)
                    f.write(value.to_bytes(size,"big"))
        for index, xy, original in ((8, pickup_xy, (63,66)), (0, target_xy, (223,42)),
                                    (7, target_xy, (232,52)),
                                    (5, fixture_xy if fixture_id == 5 else None, (586,335)),
                                    (6, fixture_xy if fixture_id == 6 else None, (1740,342))):
            if xy is None:
                continue
            with cart.open("r+b") as f:
                f.seek(0x46CFB + index*7 + 3)
                assert f.read(4) == b"".join(v.to_bytes(2, "big") for v in original)
                f.seek(-4, 1)
                for value, offset in zip(xy, (9,10) if index == 7 else (0,0)):
                    f.write((value+offset).to_bytes(2, "big"))
        env = {k:v for k,v in os.environ.items() if not k.startswith("INDY_")}
        if sum((scores,effects,bool(dac))) > 1:
            raise ValueError("The capture core has a single write watch")
        if dac:
            first_register = "0042" if dac == "wave" else "0046" if dac == "music" else "004e"
            env["INDY_WATCH"] = first_register + "-007f:" + str(stage / "dac.csv")
        if watch_frames is not None:
            first, last = watch_frames
            if not (scores or effects or dac) or dma or not 1 <= first <= last:
                raise ValueError("Choose one write watch and an ordered frame range")
            env.update(INDY_WATCH_FROM=str(first), INDY_TRACE_THROUGH=str(last))
        if scores:
            env["INDY_WATCH"] = "016a-0172:" + str(stage / "scores.csv")
        if effects:
            env["INDY_WATCH"] = "02c8-02c8:" + str(stage / "effects.csv")
        if dma:
            env.update(INDY_DMA_FROM=str(dma[0]), INDY_TRACE_THROUGH=str(dma[1]))
        command = [exe, *bios, cart, "-", stage / "dma.csv" if dma else "-",
                   stage / "audio.pcm" if audio else "-"]
        if guard_clock:
            with (stage / "guard.log").open("wb") as trace:
                data = subprocess.check_output(command,input=tape,env=env,stderr=trace)
        else:
            data = subprocess.check_output(command,input=tape,env=env)
        if len(data) != len(frames) * SNAPSHOT:
            raise RuntimeError("Incomplete Tigerbyte replay")
        output.mkdir(parents=True)
        try:
            for i, (n, label) in enumerate(frames):
                block = data[i * SNAPSHOT:(i+1) * SNAPSHOT]
                png(block[:32000], output / f"{n:06}-{label}.png")
                if ram:
                    (output / f"{n:06}-{label}.ram").write_bytes(block[32000:])
            for name in ("guard.log", "dma.csv", "audio.pcm", "effects.csv", "scores.csv", "dac.csv"):
                if (stage / name).exists():
                    shutil.move(stage / name, output / name)
        except BaseException:
            shutil.rmtree(output)
            raise
    finally:
        # Windows can briefly retain the compiler input after process exit.
        for attempt in range(6):
            try:
                shutil.rmtree(stage)
                break
            except PermissionError as exc:
                if getattr(exc,"winerror",None) != 32 or attempt == 5:
                    raise
                time.sleep(0.1 * (attempt+1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tape", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dma", type=int, nargs=2, metavar=("FIRST", "LAST"))
    parser.add_argument("--ram", action="store_true", help="save RAM alongside each checkpoint image")
    parser.add_argument("--audio", action="store_true")
    parser.add_argument("--left-camera",action="store_true",
                        help="Diagnostic only. Clear overflow at 21:643A in Level 1 Stage 2")
    args = parser.parse_args()
    replay(args.tape.read_text().splitlines(), args.output, args.dma, args.audio, ram=args.ram, left_camera=args.left_camera)
