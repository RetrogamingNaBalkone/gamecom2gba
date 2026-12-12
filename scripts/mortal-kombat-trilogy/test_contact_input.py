"""Silent keypad regressions for projectile contact, Up input and Motaro's walk."""
import ctypes
from pathlib import Path
import sys

from test_combat import native, records


def projectile(rom, fighter, guard=False):
    cpu = fighter == 8
    motion = ([(165, "C" if guard else "")] if cpu else
              [(5, key) for key in ("DOWN", "DOWN LEFT", "LEFT", "C")] + [(90, "")])
    objects = []

    def observe(actor, memory):
        start = 62 if cpu else 50
        oam = ctypes.string_at(memory[0x07000000]+8*start, 12*8)
        objects.append(tuple(int.from_bytes(oam[i+2:i+4], "little") & 511
                             for i in range(0, 96, 8) if not oam[i+1] & 2))

    trace = native(rom, fighter, motion, observe, instant=cpu)
    hp = [s.hp if cpu else s.victim_hp for s in trace]
    hit = next(i for i, value in enumerate(hp) if value < 75)
    assert hp[hit] == (72 if guard else 61 if cpu else 67)
    if guard:
        assert trace[hit-1].move == 13 and trace[hit].move == 34
    # Unguarded Night Wolf is in range on the first frame of the cast.
    if not cpu or guard:
        assert len(set(filter(bool, objects[:hit]))) > 1, (fighter, guard, hit)
    impact = list(filter(bool, objects[hit+1:hit+5]))
    assert impact and len(set(impact)) == 1, (fighter, guard, impact)
    assert not any(objects[hit+5:hit+20]), (fighter, guard, objects[hit:hit+20])
    assert len(set(hp[hit:hit+20])) == 1
    print(fighter, "guard" if guard else "hit", hit, impact)


def jumps(rom):
    def play(motion):
        return [s.move for s in native(rom, 3, motion)]

    assert play([(1, "A"), (12, ""), (45, "UP")])[43] == 5
    assert play([(65, "UP")])[44] == 5
    assert play([(3, "UP"), (34, ""), (4, "UP"), (20, "")])[44] == 5
    for gap, key, expected in ((33, "UP", 0), (34, "UP", 5),
                               (36, "UP RIGHT", 10), (36, "UP LEFT", 4)):
        moves = play([(1, "A"), (gap, ""), (1, key), (20, "")])
        assert moves[42:44] == [0, expected], (gap, key, moves)
    assert 5 not in play([(1, "A"), (37, ""), (1, "UP"), (10, "C")])
    print("Held Up, landing, eight-tick buffer, diagonal and guard passed")


def motaro(rom):
    poses = [b"".join(tile for _, _, tile in pose) for pose in records(rom, 9, 11)]
    seen = set()

    def observe(actor, memory):
        if actor[20] == 11:
            step = actor[21]
            if ctypes.string_at(memory[0x06000000]+0x10000, len(poses[step])) == poses[step]:
                seen.add(step)

    native(rom, 9, [(45, "RIGHT"), (40, "LEFT")], observe)
    # Only steps 0 through 3 use the damaged graphics page.
    assert {0, 1, 2, 3} <= seen, seen
    print("Motaro walking poses", sorted(seen))


if __name__ == "__main__":
    image = Path(sys.argv[1]).read_bytes()
    for fighter, guard in ((11, False), (8, False), (8, True)):
        projectile(image, fighter, guard)
    jumps(image)
    motaro(image)
