"""Exercise late first-street kicks from the same cold-boot mGBA state."""
from batman_boot import skip_intro
import argparse
import ctypes
import os
from pathlib import Path
from struct import pack, unpack_from

from check_guards import batman_tape, mgba


def sweep(rom, robin, approach=0):
    path = os.environ.get("MGBA_LIBRETRO") or next(
        (Path(os.environ["LOCALAPPDATA"]) / "Programs/mGBA").glob("libretro-*/mgba_libretro.dll"))
    core = ctypes.CDLL(str(path))
    core.retro_serialize_size.restype = ctypes.c_size_t
    core.retro_serialize.restype = core.retro_unserialize.restype = ctypes.c_bool
    marker = pack("<5i",70,116 if robin else 109,0,0,53)
    address = 0
    case = None
    actions = set()
    totals = [0,0,0]

    def observe(frame,memory):
        nonlocal address
        if case is None:
            base = memory[0x03000000]
            address = base + ctypes.string_at(base,0x7e00).find(marker)
            return
        state = unpack_from("<183i",ctypes.string_at(address,732))
        assert state[178] == robin and state[8] == 389, (case,state[:9])
        assert 0 < state[1] < 160 and state[1]+state[7] < 389, (case,frame,state[:9])
        actions.add(state[4])

    def inputs():
        nonlocal case
        yield from skip_intro()
        yield from (batman_tape("robin-street")[:-1]+["28 wait"] if robin else batman_tape("jump")[:17])
        yield f"{approach} input"
        assert address >= 0x03000000
        size = core.retro_serialize_size()
        assert size
        start = ctypes.create_string_buffer(size)
        jump = ctypes.create_string_buffer(size)
        assert core.retro_serialize(start,size)
        for wait in range(0,115,3):
            assert core.retro_unserialize(start,size)
            case = (wait,None)
            yield f"{wait} input"
            yield "5 input A"
            assert core.retro_serialize(jump,size)
            for delay in range(6,70,3):
                case = (wait,delay)
                actions.clear()
                assert core.retro_unserialize(jump,size)
                yield f"{delay-5} input"
                yield "6 input B"
                yield "65 input"
                totals[0] += 1
                totals[1] += 10 in actions
                totals[2] += 10 in actions and 36 in actions

    mgba.run(rom,inputs(),core_path=path,probe=observe)
    print("Robin" if robin else "Batman",approach,"cases, kicks, kicks with hit reaction",totals)
    assert totals[0] == 858 and totals[1]
    if not robin or approach:
        assert totals[2]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom",type=Path)
    args = parser.parse_args()
    for hero in (False,True):
        sweep(args.rom.read_bytes(),hero)
    # Robin meets a slower guard, whose first hit lands at +303.
    sweep(args.rom.read_bytes(),True,180)
