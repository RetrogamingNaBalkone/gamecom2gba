"""Cold boots with ordinary controller input, read-only mGBA probes."""
import argparse
from pathlib import Path

import trace

CHARACTERS = {"Sonic": (0, ""), "Knuckles": (1, "8 input RIGHT\n8 input\n"),
              "Tails": (2, "8 input LEFT\n8 input\n")}


def capture(rom, character, movement):
    menu = (Path(__file__).with_name("sonic2.txt").read_text().split("8 input A\n286 stage-entry")[0])
    character_id, keys = CHARACTERS[character]
    lines = (menu + keys + "8 input A\n286 stage-entry\n" + movement).splitlines()
    states = {}

    class Tape:
        def read_text(self):
            return "\n".join(lines)

    trace.port(rom, Tape(), snapshot=states)
    assert states[80][0xe0] == character_id
    return states


def play(rom, character, movement):
    states = capture(rom, character, movement)
    return {n: (int.from_bytes(r[252:254], "big"), int.from_bytes(r[254:256], "big"))
            for n, r in states.items()}


def check_tails_flight(rom):
    route = ("150 edge LEFT\n60 turn RIGHT\n18 jump RIGHT A\n12 input RIGHT\n"
             + "8 flap A\n52 input\n" * 12
             + "180 fall\n60 run RIGHT\n60 turn LEFT")
    states = capture(rom, "Tails", route)
    actions = [r[0xdf] for r in states.values()]
    # Leave the boundary, jump, fly until tired, land and reverse again.
    cursor = 0
    for action in (7, 8, 0x21, 0x23, 0x21, 0x22, 0x20, 0, 1, 0x1a):
        cursor = actions.index(action, cursor) + 1
    x = [int.from_bytes(r[252:254], "big") for r in states.values()]
    assert x[-1] < x[-5] < max(x[cursor:])
    print("Tails flight, landing and reversal passed")


def check_braking(rom, character):
    for hold in (125, 150, 300):
        edge = play(rom, character, f"{hold} run LEFT\n60 turn RIGHT")
        first = next(n for n in edge if n > 60 and edge[n][0] > 20 and edge[n-1][0] == 20)
        assert first == {125: 73, 150: 77, 300: 104}[hold]
    for hold, start, x, distance in ((90, 65, 251, 21), (260, 96, 1088, 81)):
        coast = play(rom, character, f"{hold} run RIGHT\n90 release")
        turn = play(rom, character, f"{hold} run RIGHT\n90 turn LEFT")
        assert coast[start][0] == turn[start][0] == x
        assert coast[start+8][0] == coast[start+12][0] == x + distance
        assert [turn[start+i][0] - x for i in range(1, 4)] == [3, 5, 4]
    tap = play(rom, character, "260 run RIGHT\n6 tap LEFT\n90 release")
    assert tap[99][0] == tap[110][0] == 1093


def check(rom, character):
    check_braking(rom, character)
    stop = "140 run RIGHT\n240 stop\n"
    climb = stop + "55 climb RIGHT\n"
    fast = play(rom, character, "250 run RIGHT")
    # The first descent now changes the run-up to the next hill.
    assert fast[85] == (731, 410)
    assert [fast[i][0] - fast[i-1][0] for i in range(87, 92)] == [31, 32, 33, 34, 34]
    assert [fast[i][1] for i in range(87, 92)] == [422, 438, 455, 472, 474]
    reverse = play(rom, character, "205 run RIGHT\n200 back LEFT")
    assert [reverse[i-1][0] - reverse[i][0] for i in range(98, 102)] == [11, 12, 13, 13]
    assert [reverse[i][1] for i in range(97, 102)] == [414, 420, 427, 434, 442]
    descent = stop + "155 climb RIGHT\n"
    coast = play(rom, character, descent + "260 release")
    brake = play(rom, character, descent + "150 brake LEFT")
    assert coast[146] == brake[146] and coast[148][0] < 857
    assert coast[180] == coast[186] and brake[150][0] < brake[147][0]
    right = play(rom, character, stop + "180 climb RIGHT")
    assert right[118] == (597, 474) and right[122] == (609, 474)
    crest = next(n for n in range(123, 145) if right[n][1] == 410)
    assert all(right[n][0] > right[n-1][0] for n in range(123, crest+1))
    left = play(rom, character, stop + "180 climb LEFT")
    assert left[144][0] < 432 and left[144][1] == 410
    for key in ("", "LEFT"):
        back = play(rom, character, climb + "160 back " + key)
        assert back[124][0] < back[128][0] and back[137][0] < back[128][0]
    resume = play(rom, character, climb + "45 stop\n180 climb RIGHT")
    assert resume[137][0] < resume[134][0] and resume[155][1] == 410
    jump = play(rom, character, climb + "160 jump RIGHT A")
    assert jump[133][1] < 410 and jump[138][1] > 410 and jump[152][1] == 410
    print(character, "crest", crest, right[crest])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    args = parser.parse_args()
    for name in CHARACTERS:
        check(args.rom, name)
    check_tails_flight(args.rom)
