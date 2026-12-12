"""Cold boot each fighter in silent mGBA and verify the first round loss."""
import ctypes
from itertools import groupby
from pathlib import Path
import sys

from test_combat import ORDER, native, records


def check(rom, fighter):
    poses = [b"".join(tile for _, _, tile in pose) for pose in records(rom, fighter, 26)]
    assert len(poses) == {9: 2, 10: 1}.get(fighter, 3), fighter
    displayed = []
    contact = []

    def observe(actor, memory):
        if actor[23] == 0 and len(contact) < 8:
            oam = ctypes.string_at(memory[0x07000000]+22*8, 22*8)
            count = sum(not oam[i*8+1] & 2 for i in range(22))
            tiles = ctypes.string_at(memory[0x06000000]+0x11800, 512*count)
            contact.append((actor[47], actor[48], tiles))
        if actor[20] != 26:
            return
        step = actor[21]
        oam = ctypes.string_at(memory[0x07000000], 22*8)
        count = sum(not oam[i*8+1] & 2 for i in range(22))
        tiles = ctypes.string_at(memory[0x06000000]+0x10000, 512*count)
        # State can change a refresh before the OBJ upload.
        if tiles == poses[step]:
            displayed.append((step, actor[18], actor[23], actor[47]))

    # Shao Khan survives much longer than the rest of the roster.
    trace = native(rom, fighter, [(4200 if fighter == 10 else 2400, "")], observe)
    ko = next(i for i, state in enumerate(trace) if state.hp == 0)
    impact = trace[ko:ko+16]
    assert all(s.hp == 0 and s.move != 26 and s.victim_move != 27 for s in impact), impact
    assert len(set(contact[2:])) == 1 and contact[-1][2], fighter
    assert trace[ko+16].move == 26 and trace[ko+16].victim_move == 27, fighter
    groups = [(state, len(list(frames))) for state, frames in groupby(displayed)]
    assert [state for state, _ in groups] == [
        (step, 155*16, 0, 27) for step in range(len(poses))
    ], (fighter, groups)
    assert groups[-1][1] >= 60, (fighter, groups)
    assert all(1 <= n <= 16 for _, n in groups[:-1]), (fighter, groups)
    print(fighter, "KO", ko, "visible refreshes per pose", [n for _, n in groups])


if __name__ == "__main__":
    image = Path(sys.argv[1]).read_bytes()
    for fighter_id in ORDER:
        check(image, fighter_id)
