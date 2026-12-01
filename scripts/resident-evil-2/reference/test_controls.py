"""Regress backstep camera entry and weapon poses after a zombie push in mGBA."""
import argparse
import ctypes
import os
from pathlib import Path
from test_gameplay import (ROOT, Progress, patch_record, render, A, R, UP, DOWN)


def camera_entries(core, rom):
    for depth in range(3):
        for backwards in (False, True):
            progress=Progress(bytes.fromhex("01 03 07 00 00 00 01"))
            facing=2 if backwards else 6
            arrived=[]
            def probe(frame,memory):
                if frame<2244:return
                ram=progress.read(memory)
                if frame==2244:
                    patch_record(memory,(2,4,0,4,0,100,155,100),
                                 (2,facing,depth,facing,0,20,(155,123,97)[depth],100))
                    patch_record(memory,(1,0,0,16),(0,))
                elif ram[0x209]==1 and not arrived:
                    arrived.append(tuple(ram[i] for i in (0x233,0x234,0x235,0x236)))
            render(core,rom,walk=[(2092,2100,A),(2197,2200,A),
                   (2250,2400,DOWN if backwards else UP)],final_frame=2400,video_probe=probe)
            expected=(facing*16+depth,(180,171,162)[depth],(155,123,97)[depth],facing)
            assert arrived==[expected],(depth,backwards,arrived)
    print("Forward and backward camera entries preserved the cartridge facing on all three planes")


def pushed_weapons(core,rom):
    for depth in range(3):
        for weapon,ready,draw,fire in ((0,0x1e,0x36,0x4e),(1,0x26,0x3e,0x56),(2,0x2e,0x46,0x5e)):
            progress=Progress(bytes.fromhex("01 03 07 00 00 00 01"))
            actions=set()
            final=[]
            enemy_address=None
            escape_start=None
            pushed=None
            def probe(frame,memory):
                nonlocal enemy_address
                if frame<2244:return
                ram=progress.read(memory)
                if frame==2244:
                    patch_record(memory,(18,45,0),(5,45,weapon))
                    ctypes.c_uint8.from_address(progress.address+0x268).value=(1,3,2)[weapon]
                    patch_record(memory,(2,4,0,4,0,100,155,100),
                                 (2,6,depth,6,0,100,(155,123,97)[depth],100))
                    enemy_address=patch_record(memory,(1,0,0,16),(1,2,depth,0x15,0,75,(155,123,97)[depth],100,0,0))
                if pushed is not None:actions.add(ram[0x236])
                if pushed is not None and frame==pushed+100:
                    # Isolate the post-push aim/fire from a second grab.
                    ctypes.c_uint32.from_address(enemy_address).value=0
            def control(frame,memory):
                nonlocal escape_start,pushed
                if 2092<=frame<2100 or 2197<=frame<2200:return (A,)
                if frame<2245:return ()
                ram=progress.read(memory)
                if 0x72<=ram[0x236]<=0x75 and pushed is None:
                    if escape_start is None:escape_start=frame
                    return (R,) if (frame-escape_start)%30<20 else ()
                if ram[0x236]==0x77 and pushed is None:pushed=frame
                if pushed is not None:
                    elapsed=frame-pushed
                    if 120<=elapsed<128:return (R,)
                    if 240<=elapsed<250:return (A,)
                    if elapsed>=500:
                        final.append(tuple(ram[i] for i in (0x268,0x295)))
                        return None
                return ()
            render(core,rom,controller=control,final_frame=4000,video_probe=probe)
            assert {0x77,ready,draw,fire}<=actions,(depth,weapon,sorted(actions))
            forbidden={0x1e,0x26,0x2e,0x36,0x3e,0x46,0x4e,0x56,0x5e}-{ready,draw,fire}
            assert not actions&forbidden,(depth,weapon,actions&forbidden)
            # Knife attacks do not write the magazine observation field.
            assert final[0]==((1,3,2)[weapon],18 if weapon==1 else 4),final
    print("Handgun, knife and shotgun retained their draw, ready and fire actions after a push on all three planes")


def weapon_recorder(core,rom):
    from campaign_fight import save_state
    from read_weapon_trace import records
    progress=Progress(bytes.fromhex("01 03 07 00 00 00 01"))
    enemy_address=None
    report=None
    escape_start=None
    pushed=None
    def probe(frame,memory):
        nonlocal enemy_address,report
        if frame<2244:return
        progress.read(memory)
        if frame==2244:
            patch_record(memory,(18,45,0),(5,45,2))
            ctypes.c_uint8.from_address(progress.address+0x268).value=2
            patch_record(memory,(2,4,0,4,0,100,155,100),(2,2,0,2,0,100,155,100))
            enemy_address=patch_record(memory,(1,0,0,16),(0,))
        if frame==2330:
            import struct
            ctypes.memmove(enemy_address,struct.pack("<10I",1,2,0,0x15,0,75,155,100,0,0),40)
        if pushed is not None and frame==pushed+100:
            ctypes.c_uint32.from_address(enemy_address).value=0
    def control(frame,memory):
        nonlocal escape_start,pushed,report
        if 2092<=frame<2100 or 2197<=frame<2200:return (A,)
        if 2250<=frame<2258:return (R,)
        if frame<2331:return ()
        ram=progress.read(memory)
        if 0x72<=ram[0x236]<=0x75 and pushed is None:
            if escape_start is None:escape_start=frame
            return (R,) if (frame-escape_start)%30<20 else ()
        if ram[0x236]==0x77 and pushed is None:pushed=frame
        if pushed is not None:
            elapsed=frame-pushed
            if 120<=elapsed<128:return (R,)
            if 240<=elapsed<250:return (A,)
            if elapsed>=500:
                report=records(save_state(ctypes.CDLL(str(core))))
                return None
        return ()
    render(core,rom,controller=control,final_frame=4000,video_probe=probe)
    rows=report["records"]
    assert {"R before","R after","grab started","push finished","draw pose","weapon update"}<={r["event"] for r in rows}
    pushes=[r for r in rows if r["event"]=="R before" and r["grabbed"]]
    assert len(pushes)>=2, pushes
    after=next(r for r in rows if r["event"]=="push finished")
    assert (after["equipped"],after["weapon"],after["armed"],after["grabbed"])==(2,2,0,0),after
    assert any(r["event"]=="draw pose" and r["action"]==0x5e and r["pose"]!="0x0" for r in rows)
    for row in rows:
        if row["weapon"]==2:
            assert (row["ready"],row["draw"],row["fire"])==(
                0x28+row["facing"],0x40+row["facing"],0x58+row["facing"]),row
    print("Recorder retained R input, the rear grab, push completion and the shotgun draw/fire selectors")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rom",type=Path,default=ROOT/"dist/resident-evil-2.gba")
    p.add_argument("--trace",action="store_true",help="also verify the optional weapon recorder")
    args=p.parse_args()
    core=next((Path(os.environ["LOCALAPPDATA"])/"Programs/mGBA").glob("libretro-*/mgba_libretro.dll"))
    rom=args.rom.read_bytes()
    camera_entries(core,rom)
    pushed_weapons(core,rom)
    if args.trace:weapon_recorder(core,rom)


if __name__=="__main__":main()
