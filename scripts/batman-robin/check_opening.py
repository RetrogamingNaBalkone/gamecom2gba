"""Check Tigerbyte title frames, the GBA Options layout and smoothed street replays."""
from batman_boot import skip_intro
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
    # One-frame Right probes on the two options.txt entries. Keep the Tigerbyte
    # input boundaries. Options hashes cover the four-row GBA layout.
    keys = [line.split()[2:] for line in batman_tape("options")
            for _ in range(int(line.split()[0]))]
    for first,end,before,after in (
            (39,100,"d1a77f0fd9dfc0a37483c73c21c76f9404cceba0f136248e4fb063956acfd4e9",
                    "d6ad56d7a4e002cf57ada35a2cef8148aab20e3c555fe1656ebec6da3f68db79"),
            (394,411,"0cb789c0644033ab5c9a671ec94f62ed5d95273d7207b4f432a10762b1b9e502",
                     "63687c90a4a5b219576fd8819e689fabec4b5ec2cd82e6227562c90dfdbe216b")):
        for tap in (first-1,first,first+1):
            tape = skip_intro()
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
    # Street snapshots include the intermediate poses of GBA build dd255068.
    routes = {
        "run-jump": "77023f2cdba727a8fbf938e083b357fcc68c978c04954f56554938fa7b938df0",
        "combo": "fe67bf09637fb5645904ede50124252880f859c00d142b11dadbf13999640bc6",
        "jump-strike": "c9ee914541b4429a1e8bbceba3646a03bf2d2aec2c61b8a9ac6d60d4c5bf49ed",
        "low-strike": "3b1498ecda05eba1c56a351b0d2e75847e0ac5eb2ab734907f7fbb4db469e57e",
        "fight": "f347ef86829445c4e17e7eab81524191d5768247db24981c2bac9265c03b7cbd",
        "stagger": "cdc3ad99dc95ddf59e5f9c564564ba17b9ab443d7224a625bb126bf940c847a2",
        "cycle": "6a4cbf42123a8a4b1d094adf38ee4d4e3e0ea2d14c1ee61ff38f010da0425830",
        "jump": "3569b60ceae7f9dcd4f2bfeaff1e760427ee159deaca2d1b546727044e6f5580",
        "punch": "78171361ca45fbb19428e28f798b7a00e82398122a367e656e5040057d12524a",
        "duck": "0c9749f62dcefaad07f46cffb1f454f1cacd84817fb334c64fb158baeb7592e0",
        "throw": "c0dd1ca59cc44f7bb6f927aa183854c20b07c693f838a3e15bee96432bcfea10",
        "pause": "afee3fa63a01cae55e5c1a69b9261a473fc70db1c4ffe88d29958cb5e1f66d63",
        "lettering": "d27d14564fc1a929e13dae87ef33de30928d30760959e6f43797392dbd60e1ad",
        "street": "76736b7cda864a4cff66ffd19452dfcae7ec93ca8a64e9c8a99005bf4b38588e",
        "contact": "85dfaef684bc5df39246049e9ed9293921ba2503bcc5e84b379a771d738fbbaa",
        "avoid": "99284d195be78e8a5d96352f245dcab1c6d8d4b258c92cca5d85e5795d23992d",
        "options": "d9c48a1b3443d0cd8229b7d84eeab805b9a1f35b43c7c8b6890272c76c83370b",
        "heroes": "d92072b6b2726ce7d1f13d1acf27455982d6afc7a5e0285b93126578d959ef03",
        "equipment": "c952aae8375e3dcd8d4b57a683baef0e00faa6ee9973e5d45353d3f274c671ad",
        "robin-street": "c9dda901ecb2c4e1160bff5325fde5d00f55caf0930c7d3436f0d8715c5cf0ac",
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
    mgba.run(image.read_bytes(), skip_intro() + tape, video_probe=robin_run)
    timings = [1281,1287,1292,1295,1298,1299,1300,1301,1303,1304,1306,1307,1309,1310,1312,1313,1315,1316,1318,1321,1322,1324,1325]
    assert digest.hexdigest() == "6126b2c03cc911181cdcfa4635dd40b15e24a9052dc8e37bf23608fe7ded13b2"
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
        mgba.run(image.read_bytes(), skip_intro() + steps, video_probe=screen)
        assert digest.hexdigest() == expected, (name, digest.hexdigest())
        print(name, len(frames), "reference frames passed")
        if name == "pause":
            digest = hashlib.sha256()
            # Select alone is inert. Adding it to Start still only pauses.
            mgba.run(image.read_bytes(), skip_intro() +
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
        mgba.run(image.read_bytes(), prefix + skip_intro()[1:] + ["5 input A",
                 "100 batman", "5 input A", "35 equip"], video_probe=capture)
        return frames

    title = replay_title(["220 input"])
    after_loss = replay_title(skip_intro() + batman_tape("game-over"))
    assert len(title) == 228 and title == after_loss, "Title or menu corrupted after Game Over"
    print("228 title and menu frames matched cold boot after Game Over")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    check(args.exe, args.image)
