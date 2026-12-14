"""Compare an original-palette, US BIOS build with Tigerbyte LCD shade hashes."""
import argparse
import hashlib
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_palette_frames import mgba, pixel, presets, batman_tape

# Preserve the original sparse digest after adding eight license columns.
# The last sample includes the second pass of EXIT on the following refresh.
PHASES = [n+8 for n in (29, 219, 375, 401, 427, 452, 478, 503, 529, 554, 580, 606, 632, 657, 683, 708, 734, 759, 785, 811, 836, 862, 889, 924, 950, 975, 1001, 1026, 1052, 1078, 1103, 1129, 1155, 1180, 1206, 1231, 1257, 1283, 1308, 1334, 1360, 1385, 1449)]
MENU = [1460, 1485, 1510, 1535, 1560]
EXPECTED = "639538fef76d44be0407fdbfe4bdb9d61e97b6de576c89f60e6c4976f538128c"

def options_edges(rom,lut):
    # One-frame Right probes on the two options.txt entries. The reference
    # images are the settled Tigerbyte screens at refreshes 100 and 411.
    keys = [line.split()[2:] for line in batman_tape("options")
            for _ in range(int(line.split()[0]))]
    for first,end,before,after in (
            (39,100,"a58c9383caee6a0702249ffc7b6c1dc0cc74583c97a8e626358627f71a3c9833",
                    "342b178de8ab89f8800def7c583383c4cd6c14d7295bd8f9f5dc6cf7e2fd3e35"),
            (394,411,"2d04b082870648ef6dd60b474c5eb5df490245ad3e4c619521bc72becb655a7a",
                     "8f348ffd3c2be3f50cb87c9be078e55c9e645272c3c7092448fe09457937dfc9")):
        for tap in (first-1,first,first+1):
            tape = ["220 input","5 input A","75 input"]
            for n in range(1,end+1):
                buttons = keys[n-1] if n <= first-9 else []
                tape.append("1 input "+("RIGHT" if n==tap else " ".join(buttons)))
            frames = {}
            def capture(n,video):
                i = n-300
                if i in (first-2,first-1,first,end):
                    lcd = np.frombuffer(video[2],"<u2").reshape(160,240)[:,20:220]
                    frames[i] = hashlib.sha256(lut[lcd].tobytes()).hexdigest()
            mgba.run(rom,tape,video_probe=capture)
            assert frames[first-2] == frames[first-1] != frames[first], tap
            assert frames[end] == (before if tap<first else after), tap
        print("Options visible and accepting Right at",first)


def check(exe, image):
    lut = np.full(65536, 255, dtype=np.uint8)
    lut[list(map(pixel, presets(exe)["original"].split(",")))] = [4, 2, 1, 0]
    options_edges(image.read_bytes(),lut)
    digest = hashlib.sha256()
    observed = []

    def probe(n, video):
        if n in PHASES or n in MENU:
            lcd = np.frombuffer(video[2], "<u2").reshape(160, 240)[:, 20:220]
            digest.update(lut[lcd].tobytes())
            observed.append(n)

    tape = ["1460 start"]
    for direction in ("RIGHT", "RIGHT", "RIGHT", "LEFT"):
        tape += ["5 input " + direction, "20 menu"]
    mgba.run(image.read_bytes(), tape, video_probe=probe)
    assert observed == PHASES + MENU
    assert digest.hexdigest() == EXPECTED, digest.hexdigest()
    print(len(observed), "reference frames passed")
    routes = {
        "run-jump": "1e5dc057edc19e4a15254f9391c7aa7308ab9b71ec9afff3c8abec91b6b6d2f9",
        "combo": "08b1c14a9256f4e1dcec2a0a933baf01b1eceda2972b32e413cb6182c78a4103",
        "jump-strike": "c73732e1d6053f435b900eda8cae014fe020fff1dcc276d39cfb2d329a1e8f1c",
        "low-strike": "4335b29f5bcff83b2ae6775716d010720ebe186f70f276fa5326d80d79a14805",
        "fight": "208157b04f9ce684026fb5ac4dd3b0b7381f50a53fbe5830fde8f72c17b2a0f3",
        "stagger": "4a158380604691300f4961f7b9a162d651e007ba697273e5275e5de41805971d",
        "cycle": "6f8194c2f29d2381a0d6279d611427e5e29d34b33a3592e31ca37132a93f482f",
        "jump": "834a1e9c72a4e3c1be15e5a847cfc84fbc97a59b3dfc192aef30475847980522",
        "punch": "5fc3a47b5866006f0c4060b09524f5d1f6f098ccaaf44093385824a85e1981f5",
        "duck": "ca93129c30b9ff29b86cd190d172906f7cac011ab869265cbf1e0805bbda0497",
        "throw": "fd463fbbb974ee86cec892d2790a5f7d8e0d888f2eae90269d0cc48d8eb485f3",
        "pause": "479197f3ebb38b92d2138f339d10058687eaa886a1b9838504c7934ad00fc283",
        "lettering": "d27d14564fc1a929e13dae87ef33de30928d30760959e6f43797392dbd60e1ad",
        "street": "3d56cdb4f7ea9fa93241fd56b9482de1b8bb542ac5d454655d521d3e9fa06b72",
        "contact": "6c42cc206ac39b2439cf0ccddfcfe063d27fa5a4f6fa70e4f6e1907fdf0e3b5d",
        "avoid": "f9c45840a694739d6e7bb80d733ee23cc11b00adeecda558afd5adb1c16d7c22",
        "options": "48370c708ffc9e68ff9a379393e51a8611f7add5a4001b652d8bf94ae935d80d",
        "heroes": "d92072b6b2726ce7d1f13d1acf27455982d6afc7a5e0285b93126578d959ef03",
        "equipment": "c952aae8375e3dcd8d4b57a683baef0e00faa6ee9973e5d45353d3f274c671ad",
        "robin-street": "ea31581a238255d557793c5d610812d13c4f0d0f9ebbb5256d3f97f63db3722b",
        "robin": "d9f0b76d1692b7e8884b853efe6ee28f55d3646d7408dfdd494877a6ecb47351",
    }
    # Hold right across the transition, extending the last input to 45
    # frames. Compare the sequence and the onset of every distinct LCD.
    changes = []
    digest = hashlib.sha256()
    previous = None

    def robin_run(n, video):
        nonlocal previous
        if n < 1281:
            return
        lcd = np.frombuffer(video[2], "<u2").reshape(160, 240)[:, 20:220]
        current = lut[lcd].tobytes()
        if current != previous:
            changes.append(n)
            digest.update(current)
            previous = current

    tape = batman_tape("robin-street")[:-1] + ["45 move RIGHT"]
    mgba.run(image.read_bytes(), ["220 input", "5 input A", "75 input"] + tape, video_probe=robin_run)
    timings = [1281,1287,1292,1295,1298,1300,1303,1307,1309,1312,1315,1319,1321,1325]
    assert digest.hexdigest() == "af224870fd70e0f5f8c0a0665f0689c2df97dbfbc8a2f3d183a433ce9ef2208c"
    assert len(changes) == len(timings)
    offsets = [a-b for a,b in zip(changes,timings)]
    print("Robin run timing differences", offsets)
    assert sum(map(abs,offsets)) <= 3 and max(map(abs,offsets)) <= 1

    for name, expected in routes.items():
        steps = batman_tape(name)
        frames = []
        frame = 300
        for line in steps:
            if not line.strip():
                continue
            ticks, label, *_ = line.split()
            frame += int(ticks)
            if label != "input":
                frames.append(frame)
        digest = hashlib.sha256()
        def screen(n, video):
            if n in frames:
                raw = np.frombuffer(video[2], "<u2").reshape(160, 240)
                digest.update(lut[raw[:, 20:220]].tobytes())
        mgba.run(image.read_bytes(), ["220 input", "5 input A", "75 input"] + steps, video_probe=screen)
        assert digest.hexdigest() == expected, (name, digest.hexdigest())
        print(name, len(frames), "reference frames passed")
        if name == "pause":
            digest = hashlib.sha256()
            # Select alone is inert. Adding it to Start still only pauses.
            mgba.run(image.read_bytes(), ["220 input", "5 input A", "75 input"] +
                     [s + " SELECT" if "START" in s or "idle" in s else s for s in steps],
                     video_probe=screen)
            assert digest.hexdigest() == expected, "Select changed the pause route"

    # Returning from the failure screen repurposes the street tile caches.
    # Compare the entire display including the bezel through equipment.
    def replay_title(prefix):
        start = sum(int(step.split()[0]) for step in prefix)
        frames = []
        def capture(n, video):
            if n >= start:
                frames.append(hashlib.sha256(video[2]).digest())
        mgba.run(image.read_bytes(), prefix + ["5 input A", "75 menu", "5 input A",
                 "100 batman", "5 input A", "35 equip"], video_probe=capture)
        return frames

    title = replay_title(["220 input"])
    after_loss = replay_title(["220 input", "5 input A", "75 input"] + batman_tape("game-over"))
    assert len(title) == 226 and title == after_loss, "Title or menu corrupted after Game Over"
    print("226 title and menu frames matched cold boot after Game Over")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    check(args.exe, args.image)
