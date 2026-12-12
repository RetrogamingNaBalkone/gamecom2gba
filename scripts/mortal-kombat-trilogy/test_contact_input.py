"""Silent mGBA regressions for projectile contact, Up input and Motaro's walk."""
import ctypes
import struct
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


def cross_over(rom, direction, separation):
    """Keypad Flying Punch against a staged CPU cast in disposable mGBA RAM."""
    base = rom.index(struct.pack("<I", 4*(13*55+4)), 320000)-4
    # Reptile is slot zero. Read the actual cast sequence from the image.
    offset = base + struct.unpack_from("<I", rom, base+4+28*4)[0]
    assert rom[offset:offset+2] == bytes([4, 8])
    start = None
    observed = []

    def stage(actor, memory):
        nonlocal start
        m = (ctypes.c_int32*177).from_address(ctypes.addressof(actor))
        if m[136] == 150:
            assert m[9] == 0 and m[16] == 3 and m[23] == m[50] == 75
            m[173] = 500  # Hold CPU decisions while the two moves play out.
            m[17] = (100-direction*62)*16
            # Positions round down to whole pixels, including leftward travel.
            gap = (136 if direction == 1 else 137) - separation
            m[44] = m[17]+gap*16*direction
            m[19], m[46] = direction, -direction
            m[36], m[43] = 3, 0  # Reptile cartridge ID and selector slot
        if start is None:
            if m[20] != 28:
                return
            start = m[136]
        tick = m[136]-start+1
        if tick == 55:
            # Start action 28. The game emits, moves and tests the orb itself.
            seq = 0x08000000+offset
            m[27:30] = [seq+1, seq, 0]
            m[35] = int.from_bytes(bytes([141, 141, 8, 0]), "little")
            m[37] = 0  # emitted
            m[47:50] = [28, 0, 30]
        if tick == 85:
            assert (m[20], m[21], m[18]//16, m[23]) == (28, 2, 97, 75)
            assert (m[17]//16-m[44]//16)*direction == separation
            assert (m[46], m[47], m[48], m[82]) == (-direction, 28, 1, 0)
        if tick == 86:
            assert (m[100], m[101]) == (-direction, 42)
            observed.append((m[23], bool(m[105])))

    back = "LEFT" if direction == 1 else "RIGHT"
    trace = native(rom, 0, [(1, ""), (5, "DOWN"), (5, "DOWN "+back),
                            (5, back), (5, "A"), (95, "")], stage, intro=149)
    # 24:9C69 includes touching X endpoints. The trailing leg extends 25 px,
    # the orb starts 20 px ahead of Reptile and extends 11 px back toward him.
    hit = separation <= 25+11-20
    hp = 65 if hit else 75
    assert observed == [(hp, hit)] and trace[-1].hp == hp, (direction, separation, observed)
    print("Kitana crossover", direction, separation, hp)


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
    for direction in (1, -1):
        for separation in (15, 16, 17):
            cross_over(image, direction, separation)
    jumps(image)
    motaro(image)
