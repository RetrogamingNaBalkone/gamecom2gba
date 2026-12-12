"""Check the independent driving and hardware-rendering path in mGBA."""
import argparse
from array import array
import ctypes
from pathlib import Path
import struct
import zlib

from mgba import run
from reference.verify_traffic_clock import mix
from symbols import ELF, ROOT, symbols

TITLE_FRAME = 2
SKIP_STARTUP = [f"{TITLE_FRAME + 5} input", "2 input A", "2 title"]
RACE_SETUP = ["2 input A", "5 cars", "2 input A", "5 transmission"]
SETUP = SKIP_STARTUP + RACE_SETUP
AT_ENTRY = ["2 input A", "118 narrated", "282 engine-cue", "162 roll-entry", "195 first-line", "141 ready"]
MT_ENTRY = ["2 input A", "561 narrated", "199 first-line", "141 ready"]
AT_LAUNCH = SETUP + AT_ENTRY
READY_FRAME = sum(int(line.split()[0]) for line in AT_LAUNCH)
OPEN_OPTIONS = SKIP_STARTUP + ["2 input DOWN", "4 input", "2 input A", "5 options"]
BACK_TO_START = ["2 input B", "4 input", "2 input UP", "4 input"]
RAIN_SETUP = OPEN_OPTIONS + ["2 input DOWN", "4 input", "2 input DOWN", "4 input", "2 input RIGHT",
                            "4 rain-option", "2 input DOWN", "4 input", "2 input A",
                            "4 input", "2 input UP", "4 input"]


def read_symbol(memory, elf, name, layout):
    address = elf[name]
    base = address & 0xff000000
    return struct.unpack(layout, ctypes.string_at(
        memory[base] + address - base, struct.calcsize(layout)))


RANKED_LAUNCH = AT_LAUNCH + ["5700 input A", "76 input", "76 input A", "312 input"]
RANKED_READY = READY_FRAME + 6164
RECORD = struct.Struct("<IbB2x")
RECORD_WITH_LANE_BYTE = struct.Struct("<IbBBx")
EMPTY_RECORD = (0, -128, 0)


def write_symbol(memory, elf, name, data, offset=0):
    address = elf[name] + offset
    base = address & 0xff000000
    ctypes.memmove(memory[base] + address - base, data, len(data))


def grid_records(memory, elf):
    address = elf["native_grid"]
    base = address & 0xff000000
    return tuple(RECORD.iter_unpack(ctypes.string_at(memory[base] + address - base, 3 * RECORD.size)))


def active_records(memory, elf):
    return tuple(record for record in grid_records(memory, elf) if record[1] != -128)


def assert_ranked_objects(memory, elf, image):
    oam = memory[0x07000000]
    bounds = read_symbol(memory, elf, "native_grid", "<72x12s")[0]
    shown = 0
    for index, (slot, (x, y, width, height)) in enumerate(zip((20, 34, 35), struct.iter_unpack("4B", bounds))):
        attr0, attr1, tile = struct.unpack("<HHH", ctypes.string_at(oam + slot * 8, 6))
        if (x or y) and x < 200 and y < 160 and 0 < width <= 128 and 0 < height <= 128:
            assert attr0 & 0x300 == 0x300, (slot, attr0, x, y, width, height)
            if "rival_art" in elf:
                art, = read_symbol(memory, elf, "rival_art", "<I")
                loaded = read_symbol(memory, elf, "rival_in_vram", "<3I")[index]
                start = art - 0x08000000 + 140 + 1028 * loaded
                source_width, source_height = image[start:start + 2]
                if x == 0 and width < source_width:
                    x = width - source_width
                width, height = source_width, source_height
                vram = memory[0x06000000] + 0x10000 + 32 * tile
                assert ctypes.string_at(vram, 1024) == image[start + 4:start + 1028]
            assert attr0 & 255 == (y + height // 2 - 32) & 255
            assert attr1 & 511 == (20 + x + width // 2 - 64) & 511
            shown += 1
        else:
            assert attr0 == 0x200, (slot, attr0, x, y, width, height)
    return shown


def set_traffic_timer(memory, elf, tick, *, rearm=0, draw=1500, rear=0, ticks=1, pcm=False, ready=0):
    write_symbol(memory, elf, "native_grid", struct.pack("<IIIHHBB2x", tick, rearm, draw, rear, ready, ticks, pcm), 52)


def setup_traffic(memory, elf, player, records=(), *, speed=0, lateral=0, place=2,
                  random=0, timer=False, review=2, ea=0, rear=0, hazards=2, attempt=0,
                  deferred=0, lane_adjustments=0, damage=0, manual=0, hazard_latched=0):
    assert len(records) <= 3
    records = tuple(records) + (EMPTY_RECORD,) * (3 - len(records))
    pcm, = read_symbol(memory, elf, "native_audio_effect", "<B")
    phase = (1450 if pcm else 3240) if timer else 0
    write_symbol(memory, elf, "native_race", struct.pack("<IHh", player, speed * 256, lateral * 16))
    write_symbol(memory, elf, "native_race", bytes(5), 19)
    write_symbol(memory, elf, "native_manual", bytes([manual]))
    write_symbol(memory, elf, "native_gear", b"\x03")
    write_symbol(memory, elf, "native_damage", bytes([damage]))
    encoded = []
    for position, lane, speed_byte in records:
        if lane == EMPTY_RECORD[1]:
            lane_byte = 0x80
        else:
            magnitude = min(127, (abs(lane) * 16 + 2) // 3)
            lane_byte = (-magnitude if lane < 0 else magnitude) & 255
        encoded.append(RECORD_WITH_LANE_BYTE.pack(position, lane, speed_byte, lane_byte))
    write_symbol(memory, elf, "native_grid", b"".join(encoded))
    write_symbol(memory, elf, "native_grid",
                 struct.pack("<HH9B", random, phase, place, hazards, 1 if timer else review,
                             attempt, ea, rear, deferred, lane_adjustments, hazard_latched), 36)
    if "advance_traffic_mixes" in elf:
        write_symbol(memory, elf, "native_race", bytes(2), 28)
        write_symbol(memory, elf, "native_grid", bytes(1), 49)
        # A latched rear event samples the injected seed before the first
        # mixer update. Ordinary gate fixtures perform one late update.
        tick = 249600 if pcm else 245760
        stop, low, moving = (62600, 66800, 67500) if pcm else (22800, 23700, 24400)
        after_rearm = stop if not speed else low if speed <= 60 else moving
        set_traffic_timer(memory, elf, tick, rearm=82000 - after_rearm, rear=50 if timer else 0,
                          ticks=0, pcm=bool(pcm))
    elif "indy_grid_roll_clock" in elf:
        tick = 1550 if timer else (249600 if pcm else 245760)
        set_traffic_timer(memory, elf, tick, ticks=1 if timer else 2, pcm=bool(pcm))


def test_startup(image, elf, output):
    states = {}
    pictures = set()
    cue_samples = 0
    peak = 0

    def probe(frame, memory):
        states[frame] = tuple(read_symbol(memory, elf, name, "<B")[0]
                              for name in ("native_screen", "native_audio_effect"))

    def video(frame, snapshot):
        if 3 <= frame < 1045:
            pictures.add(zlib.crc32(snapshot[2]))

    def sound(chunk):
        nonlocal cue_samples, peak
        level = max(map(abs, array("h", chunk)), default=0)
        cue_samples += level > 96
        peak = max(peak, level)

    run(image, ["20 credits", "345 split-logo", "135 stadium", "375 reveal", "180 auto-title"],
        output, probe=probe, video_probe=video, audio_probe=sound)
    started = next(frame for frame, state in states.items() if state[0] == 10)
    title = next(frame for frame, state in states.items() if frame > started and state[0] == 0)
    assert started == TITLE_FRAME, started
    assert states[20] == (10, 0) and states[366] == (10, 5)
    assert states[450] == (10, 0x1e) and states[title] == (0, 0)
    assert title - started == 1042, (started, title)
    assert len(pictures) == 43, len(pictures)
    assert cue_samples >= 100 and peak > 96, (cue_samples, peak)

    states.clear()
    run(image, ["12 input", "60 input A", "20 input", "2 input A"],
        probe=probe)
    assert states[12] == (10, 0) and states[13] == (0, 0), (states[12], states[13])
    assert all(states[frame] == (0, 0) for frame in range(13, 93))
    assert states[93][0] == 1, states[93]
    states.clear()
    run(image, ["463 input", "60 input A", "3 input"], probe=probe)
    assert states[463] == (10, 0x1e) and states[464] == (0, 0)
    print(f"Startup: 43 pictures, audible PCM in {cue_samples} batches, natural and held-A exits")


def test_setup_animation(image):
    selection = SKIP_STARTUP + ["2 input A", "10 input", "1 input RIGHT", "60 input"]
    confirmed = sum(int(line.split()[0]) for line in selection)
    car_poses, transmission_poses = set(), set()

    def video(frame, snapshot):
        _, height, raw = snapshot
        stride = len(raw) // height
        if confirmed - 59 <= frame <= confirmed:
            car_poses.add(zlib.crc32(raw[37 * stride:99 * stride]))
        if frame > confirmed + 2:
            transmission_poses.add(zlib.crc32(raw[73 * stride:150 * stride]))

    run(image, selection + ["2 input A", "260 input"], video_probe=video)
    assert len(car_poses) == 5, len(car_poses)
    assert len(transmission_poses) >= 18, len(transmission_poses)
    print("Race setup: car slide and full transmission rotation reached the display")


def test_selections(image, elf, output):
    for car in (3, 4):
        samples = {}
        tape = SKIP_STARTUP + ["2 input A", "4 input"]
        tape += ["2 input LEFT", "4 input"] * (5 - car)
        tape += ["0 car-" + "ABCDE"[car], "2 input A", "4 input"]
        if car == 3:
            tape += ["2 input RIGHT", "4 input"]
        tape += MT_ENTRY if car == 3 else AT_ENTRY
        tape += ["0 driving", "30 input L", "4 shifted",
                 "2 input START", "0 pause-entry", "10 paused", "2 input START", "10 resumed"]
        if car == 3:
            tape += ["2 input R", "4 downshifted"]
            tape += ["2 input L", "4 input"] * 3
        tape += ["320 top-speed A"]
        expected = {}
        at = 0
        for line in tape:
            count, label, *_ = line.split()
            at += int(count)
            if label != "input":
                expected[at] = label

        def probe(frame, memory):
            if frame in expected:
                menu = tuple(read_symbol(memory, elf, name, "<B")[0]
                             for name in ("native_screen", "native_car", "native_manual", "native_gear"))
                samples[expected[frame]] = (*menu, *read_symbol(memory, elf, "native_race", "<IHhBBHIB"))

        captures = None
        if output is not None:
            captures = output / f"car-{car}"
            captures.mkdir(exist_ok=True)
        run(image, tape, captures, probe=probe)
        assert samples["car-" + "ABCDE"[car]][:2] == (1, car), samples
        assert samples["driving"][:4] == (3, car, int(car == 3), 3 if car == 3 else 1), samples
        assert samples["shifted"][3] == (4 if car == 3 else 1), samples
        assert samples["paused"][0] == 4 and samples["resumed"][0] == 3, samples
        assert samples["pause-entry"][4:] == samples["paused"][4:], samples
        if car == 3:
            assert samples["downshifted"][3] == 3, samples
        limit = 240 if car == 3 else 255
        assert samples["top-speed"][:4] == (3, car, int(car == 3), 6), samples
        assert samples["top-speed"][5] == limit * 256, samples
        print(f"Car {'ABCDE'[car]} selected on a clean boot and reached {limit} mph")


def test_brake(image, elf):
    speed = 0
    sound_id = 0
    peak = 0

    def probe(_frame, memory):
        nonlocal speed, sound_id
        speed = read_symbol(memory, elf, "native_race", "<IHh")[1] >> 8
        sound_id, = read_symbol(memory, elf, "native_audio_effect", "<B")

    def sound(chunk):
        nonlocal peak
        if sound_id == 0x1a:
            peak = max(peak, max(map(abs, array("h", chunk)), default=0))

    def tape():
        yield from AT_LAUNCH
        yield "120 input A"
        for _ in range(8):
            if speed >= 202:
                break
            yield "1 input A"
        assert speed == 202, speed
        for frames, expected in ((10, 182), (20, 142), (20, 102)):
            yield f"{frames} input B"
            assert speed == expected, speed
        yield "20 input B"
        assert speed == 62, speed
        yield "20 input A"
        assert 62 < speed <= 72, speed
        yield "60 input A"
        assert 62 < speed <= 72, speed
        yield "1 input A"
        assert speed == 0, speed
        yield "15 input A"
        assert speed > 0, speed

    run(image, tape(), probe=probe, audio_probe=sound)
    assert peak > 96, peak
    print("AT brake replay: matched high-speed checkpoints and audible low-speed stop after releasing B")


def test_manual_limiter(image, elf):
    gear = speed = 0

    def probe(_frame, memory):
        nonlocal gear, speed
        gear = read_symbol(memory, elf, "native_gear", "<B")[0]
        speed = read_symbol(memory, elf, "native_race", "<IH")[1] >> 8

    def tape():
        yield from SETUP
        yield "2 input RIGHT"
        yield "4 input"
        yield "2 input A"
        yield "561 input"
        yield "235 input A"
        assert gear == 3 and 150 <= speed < 160, (gear, speed)
        yield "1 input A R"
        assert gear == 2 and 118 <= speed < 128, (gear, speed)
        yield "7 input A R"
        yield "40 input A"
        assert gear == 2 and 118 <= speed < 128, (gear, speed)
        yield "1 input A R"
        assert gear == 1 and 54 <= speed < 64, (gear, speed)
        yield "47 input A"
        previous_speed = speed
        yield "1 input A L"
        assert gear == 2 and previous_speed < speed <= previous_speed + 2, (gear, speed)
        yield "47 input A"
        assert 118 <= speed < 128, speed
        yield "1 input A R"
        assert gear == 1 and 54 <= speed < 64, (gear, speed)
        yield "47 input A"
        yield "1 input B R"
        assert gear == 1 and 54 <= speed < 64, (gear, speed)

    run(image, tape(), probe=probe)
    print("MT replay: 3-2-1-2-1, immediate speed drop and no repeated shift while held")


def traffic_state(memory, elf):
    distance, speed, camera, _, _, contacts, rival, wall = read_symbol(
        memory, elf, "native_race", "<IHhBBHIB")
    gap = (rival - distance + 32768) % 65536 - 32768
    return distance, speed >> 8, camera, contacts, gap, wall


def test_traffic(image, elf, output):
    shapes = set()
    first_line = next_rival = None
    peak = 0

    def probe(frame, memory):
        nonlocal first_line, next_rival, peak
        roll, = read_symbol(memory, elf, "native_roll", "<B")
        attr = struct.unpack("<H", ctypes.string_at(memory[0x07000000] + 20 * 8, 2))[0]
        _, speed, _, contacts, _, wall = traffic_state(memory, elf)
        peak, = read_symbol(memory, elf, "native_render_peak", "<I")
        assert not contacts, (frame, speed, contacts)
        if roll or wall:
            assert attr == 0x200, (frame, roll, wall, attr)
        if speed == 155 and not roll and first_line is None:
            first_line = frame
        if first_line is not None and next_rival is None and attr != 0x200:
            next_rival = frame
        if frame >= READY_FRAME and attr != 0x200 and "rival_art" in elf:
            art, = read_symbol(memory, elf, "rival_in_vram", "<I")
            shapes.add(art)

    run(image, AT_LAUNCH + ["120 input A", "14 steer A RIGHT", "66 exit A"], output, probe=probe)
    assert first_line <= next_rival < first_line + 6, (first_line, next_rival)
    assert "rival_art" not in elf or len(shapes) >= 4, shapes
    assert peak < 24000, peak
    print(f"Qualifying rival: appears after the line, four speed bands, no ranked impacts, peak {peak} GBA cycles")


def test_wall(image, elf, output, cockpit):
    race_shades = struct.unpack_from("<4H", image, elf["assets"] - 0x08000000 + 2)
    ages = (1, 7, 13, 21, 30, 38, 46, 54, 62, 70, 78, 87, 95, 103, 111, 119, 127, 135)
    state = None
    starting_distance = 0
    impact_distance = 0
    stopped_audio = {}
    poses = {}
    peak = 0
    recovery_cycles = 0
    regular_tiles = None
    upload_time = None

    def probe(_frame, memory):
        nonlocal state, peak, recovery_cycles, regular_tiles, upload_time
        state = traffic_state(memory, elf)
        cycles, = read_symbol(memory, elf, "native_render_peak", "<I")
        peak = max(peak, cycles)
        age = 141 - state[5]
        if cockpit and age == 53:
            assert read_symbol(memory, elf, "upload_frame", "<I") == (7,)
            assert read_symbol(memory, elf, "upload_words", "<I") == (1440,)
            # Model the renderer reaching the next pose with half of it staged.
            write_symbol(memory, elf, "upload_words", struct.pack("<I", 720))
            write_symbol(memory, elf, "native_render_peak", bytes(4))
            if "native_trial_complete_peak" in elf:
                write_symbol(memory, elf, "native_trial_complete_peak", bytes(4))
        elif cockpit and age == 54:
            start, = read_symbol(memory, elf, "wall_cache_start", "<28xI")
            vram = ctypes.string_at(memory[0x06000000] + 0x10000 + 836 * 32, 180 * 32)
            cache = elf["wall_cache"] - 0x02000000 + start * 4
            assert vram == ctypes.string_at(memory[0x02000000] + cache, len(vram))
            assert 0 < cycles < 20000, cycles
            if "native_trial_complete_peak" in elf:
                complete, = read_symbol(memory, elf, "native_trial_complete_peak", "<I")
                assert cycles < complete < 83776, (cycles, complete)
                upload_time = cycles, complete
        if age in (0, *ages, 140, 141):
            if age < 141:
                assert read_symbol(memory, elf, "cached_frames", "<I") == (18,)
            if age == 0:
                regular_tiles = ctypes.string_at(memory[0x06000000] + 0x10000, 192 * 32)
            if 1 <= age <= 140:
                # The road and crash sprites share the four LCD shades, light to dark.
                for bank in (0, 0x220):
                    shades = struct.unpack("<4H", ctypes.string_at(memory[0x05000000] + bank + 2, 8))
                    assert shades == race_shades, (age, bank, shades)
                assert ctypes.string_at(memory[0x06000000] + 0x10000, 192 * 32) == regular_tiles
            objects = memory[0x07000000]
            attrs = tuple(struct.unpack("<HHH", ctypes.string_at(objects + i * 8, 6))
                          for i in range(50, 114))
            poses[age] = (read_symbol(memory, elf, "wall_frame", "<I")[0],
                          read_symbol(memory, elf, "wall_blocks", "<I")[0],
                          struct.unpack("<H", ctypes.string_at(objects, 2))[0], attrs)
        if age == 140:
            write_symbol(memory, elf, "native_render_peak", struct.pack("<I", 0))
        elif age == 141 and 140 in poses:
            recovery_cycles = cycles

    def sound(chunk):
        if state and state[5]:
            elapsed = 141 - state[5]
            level = max(map(abs, array("h", chunk)), default=0)
            stopped_audio[elapsed] = max(stopped_audio.get(elapsed, 0), level)

    def tape():
        nonlocal starting_distance, impact_distance
        yield from AT_LAUNCH
        yield "120 input A"
        for _ in range(8):
            if state[1] >= 202:
                break
            yield "1 input A"
        assert state[1] == 202, state
        starting_distance = state[0]
        yield "25 input A RIGHT UP" if cockpit else "25 input A RIGHT"
        assert state[1] > 0 and state[5] == 0, state
        yield "1 wall-impact A RIGHT"
        stopped = state[0]
        impact_distance = stopped
        assert state[1] == 0 and state[5] == 141, state
        yield "42 wall-hold A RIGHT"
        assert state[0] == stopped and state[1] == 0 and state[5] == 99, state
        yield "98 input A"
        assert state[0] == stopped and state[1] == 0 and state[5] == 1, state
        yield "1 wall-recovery A"
        assert state[0] > stopped and state[1:3] == (34, 111 * 16) and state[5] == 0, state

    captures = None
    if output is not None:
        captures = output / ("wall-cockpit" if cockpit else "wall-chase")
        captures.mkdir(exist_ok=True)
    run(image, tape(), captures, probe=probe, audio_probe=sound)
    if upload_time:
        print(f"Qualifying wall upload: {upload_time[0]} cycles through video, {upload_time[1]} including the mixer")
    default_poses = (108,) if cockpit else (83, 84, 85)
    for age in (0, 141):
        _, blocks, car, attrs = poses[age]
        assert blocks == 0 and car in default_poses, (age, blocks, car)
        assert all(attr[0] == 0x200 for attr in attrs)
    expected_blocks = (38, 41, 58, 52, 47, 55, 59, 60, 52, 48, 57, 53, 56, 48, 53, 47, 51, 42)
    expected_tiles = (110, 137, 145, 151, 146, 157, 164, 180, 172, 156, 171, 149, 155, 141, 152, 131, 138, 111)
    for index, (age, count) in enumerate(zip(ages, expected_blocks)):
        frame, blocks, car, attrs = poses[age]
        assert (frame, blocks, car) == (index, count, 0x200), (age, frame, blocks, car)
        next_tile = 0
        for y, x, tile in attrs[:blocks]:
            assert y in range(0, 160, 8) and x & 0xc000 in (0, 0x4000)
            assert tile == 0x1000 + 836 + next_tile
            next_tile += 4 if x & 0x4000 else 1
        assert next_tile == expected_tiles[index]
        assert all(attr[0] == 0x200 for attr in attrs[blocks:])
    assert poses[135] == poses[140]
    assert max(stopped_audio.get(elapsed, 0) for elapsed in range(4, 12)) <= 96, stopped_audio
    assert max(stopped_audio.get(elapsed, 0) for elapsed in range(12, 20)) > 96, stopped_audio
    assert max(stopped_audio.get(elapsed, 0) for elapsed in range(108, 140)) <= 96, stopped_audio
    assert peak < (37000 if cockpit else 30000), peak
    assert 0 < recovery_cycles < 12000, recovery_cycles
    print(f"Wall replay in {'cockpit' if cockpit else 'chase'} view: 18 cartridge poses and recovery, "
          f"audible PCM peak {max(stopped_audio.values())}, worst update {peak} GBA cycles, "
          f"recovery {recovery_cycles} cycles")
    print(f"Wall replay positions: {starting_distance}, {impact_distance}, {state[0]}")


def test_cockpit(image, elf, output):
    scene = {}
    pictures = 0
    last_picture = None
    last_art = None
    steady_peak = upload_peak = 0

    def probe(frame, memory):
        nonlocal last_art, steady_peak, upload_peak
        view, = read_symbol(memory, elf, "native_cockpit", "<B")
        y, _, tile = struct.unpack("<HHH", ctypes.string_at(memory[0x07000000], 6))
        peak, = read_symbol(memory, elf, "native_render_peak", "<I")
        scene[frame] = (view, y, tile, peak, traffic_state(memory, elf))
        if frame > READY_FRAME:
            mark, = read_symbol(memory, elf, "road_mark_frame", "<I")
            art = (view, mark)
            if art != last_art:
                # A camera change can restore its tiles and transfer the
                # current straightaway drawing to the other camera's bank.
                upload_peak = max(upload_peak, peak)
            else:
                steady_peak = max(steady_peak, peak)
            last_art = art
        write_symbol(memory, elf, "native_render_peak", bytes(4))

    def video_probe(frame, video):
        nonlocal pictures, last_picture
        if READY_FRAME + 60 < frame <= READY_FRAME + 120:
            current = zlib.crc32(video[2])
            pictures += last_picture is not None and current != last_picture
            last_picture = current

    run(image, AT_LAUNCH + ["60 chase A", "12 cockpit-entry A UP", "48 cockpit-running A",
                            "12 chase-return A UP", "28 chase-running A"],
        output, probe=probe, video_probe=video_probe)
    assert scene[READY_FRAME + 60][0] == 0 and scene[READY_FRAME + 60][1] in (83, 84, 85)
    assert scene[READY_FRAME + 60][2] == 0, scene[READY_FRAME + 60]
    cockpit_frames = range(READY_FRAME + 61, READY_FRAME + 121)
    assert all(scene[frame][:2] == (1, 108) for frame in cockpit_frames)
    assert {scene[frame][2] for frame in cockpit_frames} == {292, 516}
    assert scene[READY_FRAME + 132][0] == 0 and scene[READY_FRAME + 132][1] in (83, 84, 85)
    assert scene[READY_FRAME + 132][2] == 0, scene[READY_FRAME + 132]
    assert pictures >= 55 and 0 < steady_peak < 22000 and upload_peak < 32000, (
        pictures, steady_peak, upload_peak)
    baseline = []
    run(image, AT_LAUNCH + ["160 input A"],
        probe=lambda frame, memory: baseline.append(traffic_state(memory, elf)))
    assert scene[READY_FRAME + 160][4] == baseline[-1], (scene[READY_FRAME + 160], baseline[-1])
    print(f"Cockpit replay: {pictures} visible updates in 59 intervals, "
          f"steady peak {steady_peak}, art upload peak {upload_peak} GBA cycles")


def test_left_wall(image, elf):
    impact = recovery = None

    def probe(frame, memory):
        nonlocal impact, recovery
        distance, speed, lateral, _, _, wall = traffic_state(memory, elf)
        if wall == 141 and impact is None:
            impact = (frame, distance, speed, lateral)
        if impact and not wall and recovery is None:
            recovery = (frame, distance, speed, lateral)

    run(image, AT_LAUNCH + ["60 input A", "42 input A LEFT", "60 input B LEFT", "180 input A"],
        probe=probe)
    assert impact is not None and recovery is not None, (impact, recovery)
    assert impact[2:] == (0, -128 * 16) and recovery[2:] == (34, -126 * 16), (impact, recovery)
    assert recovery[0] - impact[0] == 141 and recovery[1] > impact[1], (impact, recovery)
    print("Left wall replay: 2 lateral units of clearance on recovery")


def test_cockpit_rail(image, elf, output):
    peaks = []
    coverage = {}
    samples = {122: "straight", 174: "entry", 186: "steering", 198: "wall", 235: "chase"}

    def probe(_frame, memory):
        peaks.append(read_symbol(memory, elf, "native_render_peak", "<I")[0])

    def video_probe(frame, video):
        name = samples.get(frame - READY_FRAME)
        if not name:
            return
        width, height, raw = video
        step = len(raw) // (width * height)
        row = raw[(63 * width + 170) * step:(63 * width + 215) * step]
        # Count rail ink (LCD indices 2–4), excluding the lightest background.
        if step == 4:
            coverage[name] = sum(red < 192 for red in row[2::4])
        else:
            coverage[name] = sum((pixel >> 11) < 24 for (pixel,) in struct.iter_unpack("<H", row))

    run(image, AT_LAUNCH + ["60 input A", "1 input A UP", "61 cockpit-straight A",
                            "52 cockpit-bend A", "12 cockpit-turn A RIGHT",
                            "12 cockpit-rail A RIGHT", "24 input A RIGHT", "1 input A UP",
                            "12 after-cockpit-turn A"],
        output, probe=probe, video_probe=video_probe)
    assert coverage["straight"] <= 5 and coverage["chase"] >= 10, coverage
    assert min(coverage[name] for name in ("entry", "steering", "wall")) >= 10, coverage
    assert len(coverage) == 5 and max(peaks) < 33000, (coverage, max(peaks))
    print(f"Cockpit rail: {coverage['entry']}/{coverage['steering']}/{coverage['wall']} dark pixels "
          f"on the outside scanline, peak {max(peaks)} GBA cycles")


def test_cockpit_steering(image, elf, output):
    sequence = []
    peak = 0
    neutral_tiles = []
    restored_treads = set()
    previous_treads = (0, 0)

    def probe(frame, memory):
        nonlocal peak, previous_treads
        if frame <= READY_FRAME:
            return
        pose, = read_symbol(memory, elf, "native_race", "<27xb")
        peak = max(peak, read_symbol(memory, elf, "native_render_peak", "<I")[0])
        if not sequence or sequence[-1] != pose:
            sequence.append(pose)
        tread_poses = read_symbol(memory, elf, "cockpit_in_vram", "<2B")
        vram = memory[0x06000000] + 0x10000 + 292 * 32
        stride = 224 * 32
        if not neutral_tiles:
            assert tread_poses == (0, 0)
            neutral_tiles.extend(ctypes.string_at(vram + tread * stride, stride) for tread in range(2))
            assert tuple(map(zlib.crc32, neutral_tiles)) == (0x8ae83808, 0x088f170b)
        for tread, (old_pose, new_pose) in enumerate(zip(previous_treads, tread_poses)):
            if old_pose and not new_pose:
                assert ctypes.string_at(vram + tread * stride, stride) == neutral_tiles[tread]
                restored_treads.add(tread)
        previous_treads = tread_poses

    tape = AT_LAUNCH + ["1 input A UP", "29 wheel-center A",
                       "12 wheel-right-1 A RIGHT", "12 wheel-right-2 A RIGHT", "12 wheel-right-3 A RIGHT",
                       "36 wheel-return A", "14 wheel-left-1 B LEFT", "16 wheel-left-2 B LEFT",
                       "20 wheel-left-3 B LEFT", "80 wheel-neutral"]
    run(image, tape, output, probe=probe)
    assert sequence == [0, 1, 2, 3, 4, 3, 2, 1, 0, -1, -2, -3, -4, -3, -2, -1, 0], sequence
    assert restored_treads == {0, 1}, restored_treads
    assert peak < 33000, peak
    print(f"Cockpit steering: all nine poses and both returns to center, peak {peak} GBA cycles")


def test_curve(image, elf, output):
    results = {}
    for name, keys in (("throttle-left", "A LEFT"), ("brake-left", "B LEFT"), ("brake-only", "B")):
        samples = {}

        def probe(frame, memory):
            if frame in (READY_FRAME + 174, READY_FRAME + 210):
                distance, speed, lateral, _, _, wall = traffic_state(memory, elf)
                samples[frame] = (distance, speed, lateral // 16, wall)

        run(image, AT_LAUNCH + ["174 curve-entry A", f"36 {name} {keys}"],
            output, probe=probe)
        assert samples[READY_FRAME + 174][1] == 226 and samples[READY_FRAME + 210][3] == 0, samples
        results[name] = samples[READY_FRAME + 210]
    assert results["throttle-left"][1:3] == (226, 84), results
    assert results["brake-only"][1] == 156 and results["brake-only"][2] > 28, results
    assert results["brake-left"][1] == 198 and results["brake-left"][2] < 0, results
    print("Tight bend replay: above 192 mph, Left with throttle drifts outward. "
          "Braking with Left corrects inward at 198 mph, versus 156 mph with B alone.")


def test_menu_audio(image, elf):
    playing = 0
    events = []
    peaks = {}
    prompt_frames = []

    def probe(frame, memory):
        nonlocal playing
        effect, = read_symbol(memory, elf, "native_audio_effect", "<B")
        if effect and playing != effect:
            events.append(effect)
            if effect == 0x0b:
                prompt_frames.append(frame)
        playing = effect

    def sound(chunk):
        if playing:
            level = max(map(abs, array("h", chunk)), default=0)
            peaks[playing] = max(level, peaks.get(playing, 0))

    run(image, SKIP_STARTUP + ["2 input A", "70 input", "2 input RIGHT", "20 input",
                "2 input A", "70 input", "2 input RIGHT", "20 input"] + MT_ENTRY +
                ["2 input START", "35 input"],
        probe=probe, audio_probe=sound)
    assert events == [7, 9, 9, 0x0b, 9, 9, 0x0d, 0x0e, 0x0f, 0x10, 0x11, 0x12, 0x13, 8], events
    assert prompt_frames == [TITLE_FRAME + 141], prompt_frames
    assert min(peaks[effect] for effect in (7, 8, 9, 0x0b)) > 96, peaks
    print("Menu and pause cues: selection, transmission prompt and pause produced Direct Sound output")


def test_unlatched_menu_cue(image, elf):
    entry = SKIP_STARTUP + ["2 input A", "70 input"]
    delayed_at = sum(int(line.split()[0]) for line in entry)
    active = []

    def probe(frame, memory):
        if frame == delayed_at:
            word, = read_symbol(memory, elf, "audio_frame", "<I")
            assert word == 1, word
            # Model a car selection cue published just after the line-192 latch.
            write_symbol(memory, elf, "audio_frame", struct.pack("<I", word | (9 << 16)))
        elif frame > delayed_at:
            effect, = read_symbol(memory, elf, "native_audio_effect", "<B")
            active.append(effect)

    run(image, entry + ["60 input"], probe=probe)
    assert active[0] == 9 and active[-1] == 0 and set(active) == {0, 9}, active
    assert active.count(9) == active.index(0), active
    print("Audio latch: a late car selection cue plays once on the next frame")


def test_first_entry(image, elf, output):
    scene = {}
    banners = {}
    playing = 0
    cues = []
    roll_audio_frames = []
    peaks = {}
    intro_frames = {}
    current_phase = 0
    shown_phase = 0
    started = READY_FRAME - 195 - 141
    line = READY_FRAME - 141
    confirmed = started - 563

    def probe(frame, memory):
        nonlocal playing, current_phase, shown_phase
        phase, = read_symbol(memory, elf, "native_intro_page", "<B")
        shown_phase = current_phase if current_phase == phase and confirmed <= frame < started else 0
        current_phase = phase
        if frame == started:
            assert read_symbol(memory, elf, "cached_frames", "<I") == (18,)
            words, = read_symbol(memory, elf, "wall_cache_start", "<68xI")
            packed, = read_symbol(memory, elf, "wall_cache", f"<{words * 4}s")
            assert zlib.crc32(packed.ljust(81760, b"\0")) == 0xdabb284d
            vram = memory[0x06000000]
            bezel = bytearray(ctypes.string_at(vram + 30 * 2048, 2048))
            for y in range(2):
                assert struct.unpack_from("<4H", bezel, 64 * y + 46) == tuple(range(256 + 4 * y, 260 + 4 * y))
                bezel[64 * y + 46:64 * y + 54] = bytes(8)
                assert struct.unpack_from("<4H", bezel, 64 * (y + 1) + 6) == tuple(range(264 + 4 * y, 268 + 4 * y))
                bezel[64 * (y + 1) + 6:64 * (y + 1) + 14] = bytes(8)
            for offset in range(0, len(bezel), 2):
                tile, = struct.unpack_from("<H", bezel, offset)
                struct.pack_into("<H", bezel, offset, tile & 511)
            assert zlib.crc32(bezel) == 0x3e66206d
            for block in (23, 25):
                assert ctypes.string_at(vram + block * 2048, 2048) == bytes(2048)
            io = memory[0x04000000]
            left_control, right_control = struct.unpack("<HH", ctypes.string_at(io + 0x0c, 4))
            assert (left_control, right_control) == (0x5808, 0x5608)
            left_scroll, _, right_scroll = struct.unpack("<HHH", ctypes.string_at(io + 0x18, 6))
            assert (left_scroll, right_scroll) == (178, 350)
            road, = read_symbol(memory, elf, "road", "<I")
            for phase, block in enumerate((28, 29, 31)):
                start = road - 0x08000000 + phase * 832
                assert ctypes.string_at(vram + block * 2048 + 7 * 64, 832) == image[start:start + 832]
            entry_cycles, = read_symbol(memory, elf, "native_race_entry_cycles", "<I")
            assert 0 < entry_cycles < 83776, entry_cycles
            menu_peak, = read_symbol(memory, elf, "native_menu_peak", "<I")
            stage_peak, = read_symbol(memory, elf, "native_menu_stage_peak", "<I")
            assert 0 < menu_peak < 83776 and 0 < stage_peak < 280896, (menu_peak, stage_peak)
        if frame in (started, started + 43, started + 142, started + 174, line, line + 12):
            y, _, tile = struct.unpack("<HHH", ctypes.string_at(memory[0x07000000] + 21 * 8, 6))
            banners[frame] = (y, tile)
        if frame in (confirmed, started, line - 1, line, READY_FRAME):
            screen, = read_symbol(memory, elf, "native_screen", "<B")
            roll, = read_symbol(memory, elf, "native_roll", "<B")
            position, velocity, *_ = read_symbol(memory, elf, "native_race", "<IHh")
            clock, = read_symbol(memory, elf, "native_trial_clock", "<I")
            scene[frame] = (screen, roll, position, velocity >> 8, clock)
        effect, = read_symbol(memory, elf, "native_audio_effect", "<B")
        if effect == 0x11:
            roll_audio_frames.append(frame)
        if effect != playing and 0x0c <= effect <= 0x13:
            cues.append((frame, effect))
        playing = effect

    def sound(chunk):
        if 0x0c <= playing <= 0x13:
            peaks[playing] = max(peaks.get(playing, 0), max(map(abs, array("h", chunk)), default=0))

    def video(_frame, snapshot):
        if shown_phase and shown_phase not in intro_frames:
            width, height, raw = snapshot
            stride = len(raw) // height
            assert width == 240
            intro_frames[shown_phase] = zlib.crc32(raw[50 * stride:107 * stride])

    run(image, AT_LAUNCH, output, probe=probe, video_probe=video, audio_probe=sound)
    assert set(intro_frames) == set(range(1, 35))
    assert len(set(intro_frames.values())) == 34
    assert scene[confirmed][0] == 9, scene
    assert scene[started] == (3, 195, 57364, 160, 0), scene
    assert scene[line - 1][1] == 1 and scene[line - 1][3] == 160, scene
    assert scene[line] == (3, 0, 7, 155, 0), scene
    assert scene[READY_FRAME] == (3, 0, 3571, 60, 47 * 141), scene
    assert banners[started][0] == 0x200, banners
    assert banners[started + 43] == banners[started + 142] == (0x4040, 0x1000 | 836), banners
    assert banners[started + 174] == banners[line] == (0x4030, 0x1000 | 900), banners
    assert banners[line + 12][0] == 0x200, banners
    expected = [(confirmed + delay, effect) for delay, effect in [(44, 12), (118, 14), (239, 15), (400, 16)]]
    expected += [(started + delay, effect) for delay, effect in [(0, 17), (142, 18), (174, 19)]]
    assert cues == expected, (cues, expected)
    assert len(roll_audio_frames) in (133, 134, 135) and roll_audio_frames[-1] < started + 142
    assert all(peaks.get(effect, 0) > 96 for _, effect in cues), peaks
    scene.clear()
    run(image, SETUP + AT_ENTRY[:-2] + ["195 input A", "141 input A"], probe=probe)
    assert scene[line] == (3, 0, 7, 160, 0), scene
    assert scene[READY_FRAME][3] > 160, scene

    states = []

    def cancel_probe(_frame, memory):
        screen, = read_symbol(memory, elf, "native_screen", "<B")
        effect, = read_symbol(memory, elf, "native_audio_effect", "<B")
        states.append((screen, effect))

    run(image, SETUP + ["2 input A", "50 input", "2 input B", "2 input"], probe=cancel_probe)
    assert (9, 12) in states and states[-1] == (2, 0), states[-8:]
    print("First qualification: narrated setup and starter cues, 160 mph roll, line and neutral coast to 60 mph")


def test_sound_test(image, elf, output):
    playing = 0
    menu = None
    tracks = []
    peaks = {}
    sound_ids = {2, 3, 4, 5, 0x1c}

    def probe(_frame, memory):
        nonlocal playing, menu
        menu = (*read_symbol(memory, elf, "native_screen", "<B"),
                read_symbol(memory, elf, "native_options", "<4B")[2])
        effect, = read_symbol(memory, elf, "native_audio_effect", "<B")
        if menu[0] == 7 and effect != playing and effect in sound_ids:
            tracks.append(effect)
        playing = effect

    def sound(chunk):
        if playing in sound_ids:
            level = max(map(abs, array("h", chunk)), default=0)
            peaks[playing] = max(level, peaks.get(playing, 0))

    def tape():
        yield from OPEN_OPTIONS
        yield "2 input DOWN"
        yield "70 sound-test"
        for track in range(5):
            assert menu == (7, track), menu
            yield "2 input A"
            yield "120 input"
            yield "2 input RIGHT"
            yield "20 input"
        assert menu == (7, 0), menu
        yield "2 input LEFT"
        yield "20 sound-test-wrap"
        assert menu == (7, 4), menu
        yield "2 input B"
        assert menu[0] == 0, menu

    run(image, tape(), output, probe=probe, audio_probe=sound)
    assert tracks == [2, 3, 4, 5, 0x1c], tracks
    assert min(peaks[effect] for effect in tracks) > 96, peaks
    print("Sound Test: all five cartridge cues played, with selection wrapping both ways")


def test_rain(image, elf, output):
    results = {}
    for rain in (False, True):
        launch = RAIN_SETUP + RACE_SETUP + AT_ENTRY if rain else AT_LAUNCH
        ready_frame = sum(int(line.split()[0]) for line in launch)
        sky = None
        first_wall = None
        saw_spray = False
        peak = 0

        def probe(frame, memory):
            nonlocal first_wall, saw_spray, peak
            if frame < ready_frame:
                return
            options = read_symbol(memory, elf, "native_options", "<4B")
            assert options[1:4] == (0, 0, int(rain)), options
            peak, = read_symbol(memory, elf, "native_render_peak", "<I")
            if traffic_state(memory, elf)[5] and first_wall is None:
                first_wall = frame - ready_frame
            attr, = struct.unpack("<H", ctypes.string_at(memory[0x07000000] + 46 * 8, 2))
            saw_spray |= (attr & 0xff) == 124 and not (attr & 0x200)

        def picture(frame, video):
            nonlocal sky
            if frame == ready_frame:
                sky = video[2][:36 * 240 * (len(video[2]) // (160 * 240))]

        target = None
        if output is not None:
            target = output / ("rain" if rain else "sun")
            target.mkdir(exist_ok=True)
        run(image, launch + ["180 bend A", "50 wet-wall A"], target, probe=probe, video_probe=picture)
        assert saw_spray == rain, (rain, saw_spray)
        assert peak < 24000, (rain, peak)
        results[rain] = (sky, first_wall, peak)
    assert results[False][0] != results[True][0], "Weather did not change the sky"
    assert results[False][1] is None, results[False][1]
    assert results[True][1] is not None and abs(results[True][1] - 200) <= 25, results[True][1]
    print(f"Rain replay: separate sky and spray sprites, first wall after {results[True][1]} periods, "
          f"worst update {results[True][2]} GBA cycles")


def test_straightaway_marks(image, elf):
    launch = RAIN_SETUP + RACE_SETUP + AT_ENTRY
    ready = sum(int(row.split()[0]) for row in launch)
    poses, spray_states, strip_changes = set(), set(), []
    previous_line = None

    def probe(frame, memory):
        nonlocal previous_line
        if frame < ready:
            return
        sampled, = read_symbol(memory, elf, "road_draw_position", "<I")
        line, = read_symbol(memory, elf, "road_line", "<I")
        wait, = read_symbol(memory, elf, "road_draw_wait", "<I")
        pose, = read_symbol(memory, elf, "road_mark_frame", "<I")
        page = (sampled >> 8) & 255
        assert page < 0x28, page
        assert pose == min(page & 15, 6), (sampled, pose)
        poses.add(pose)
        if previous_line is not None and line != previous_line:
            strip_changes.append(frame)
        previous_line = line
        if wait == 6:
            clock, = read_symbol(memory, elf, "native_traffic_clock", "<H")
            objects = ctypes.string_at(memory[0x07000000] + 46 * 8, 16)
            left, left_x, _, _, right, right_x, _, _ = struct.unpack("<8H", objects)
            visible = (left & 0x200) == 0
            assert visible == ((right & 0x200) == 0) == ((clock & 1) == 0), (clock, left, right)
            if visible:
                assert (left_x & 511, right_x & 511) == (47, 148)
            spray_states.add(visible)

    run(image, launch + ["440 input"], probe=probe)
    assert poses == set(range(7)) and spray_states == {False, True}
    assert len(strip_changes) > 20 and all((b - a) % 6 == 0 for a, b in zip(strip_changes, strip_changes[1:]))
    print("Straightaway: all six mark poses, six-period strip updates and both spray clock states")


def test_rear_passes(image, elf):
    launch = AT_LAUNCH + ["5700 input A", "76 input", "76 input A", "312 input"]
    start = READY_FRAME + 6164
    moving_passes = []
    previous_place = None

    def neutral_probe(frame, memory):
        nonlocal previous_place
        if frame < start:
            if read_symbol(memory, elf, "native_ranked_mode", "<B") != (1,):
                return
            roll, = read_symbol(memory, elf, "native_roll", "<B")
            if roll or frame == start - 113:
                objects = ctypes.string_at(memory[0x07000000], 36 * 8)
                visible = sum((struct.unpack_from("<H", objects, slot * 8)[0] & 0x300) != 0x200
                              for slot in (20, 34, 35))
                assert visible == int(roll == 0), (frame, roll, visible)
                if not roll:
                    assert read_symbol(memory, elf, "native_grid", "<24xhbB") == (0xcf8, -18, 12)
            return
        place, = read_symbol(memory, elf, "native_grid", "<40xB")
        assert traffic_state(memory, elf)[1] == 60
        assert read_symbol(memory, elf, "native_audio_effect", "<B") != (0x1c,)
        if previous_place is None:
            assert read_symbol(memory, elf, "native_trial_result", "<10xB") == (place,)
        elif place != previous_place:
            assert place == previous_place + 1, (frame, previous_place, place)
            moving_passes.append(frame - start)
        previous_place = place

    run(image, launch + ["600 input"], probe=neutral_probe)
    assert 2 <= len(moving_passes) <= 3 and 130 <= moving_passes[0] <= 240, moving_passes
    print(f"Ranked coast: qualified place held at 60 mph, then rear passes at {moving_passes} without the stopped cue")

    for steering, side in (("", -1), ("LEFT", 1), ("RIGHT", -1)):
        place = None
        passes = []
        first_record = None
        first_released = None
        audible_passes = set()
        passing_lanes = []
        frame_now = 0
        effect = 0

        def probe(frame, memory):
            nonlocal place, frame_now, effect, first_record, first_released
            if frame < start:
                return
            frame_now = frame - start
            effect, = read_symbol(memory, elf, "native_audio_effect", "<B")
            if first_record is not None and first_released is None:
                slot, inserted, origin, travel = first_record
                elapsed = frame_now - inserted
                if elapsed == 1:
                    assert grid_records(memory, elf)[slot][0] == origin + travel
                if grid_records(memory, elf)[slot][1] == -128:
                    first_released = elapsed
            next_place, = read_symbol(memory, elf, "native_grid", "<40xB")
            _, speed, _, contacts, _, _ = traffic_state(memory, elf)
            assert not contacts, (frame, contacts)
            if place is None:
                place = next_place
                assert speed == 60
                qualified, = read_symbol(memory, elf, "native_trial_result", "<10xB")
                assert place == qualified, (frame, place, qualified)
            if frame > start + 700:
                assert next_place <= place + 1, (frame, place, next_place, speed)
                place = next_place
                return
            if next_place != place:
                assert next_place == place + 1 and speed == 0, (frame, place, next_place, speed)
                gap, passing_lane = read_symbol(memory, elf, "native_grid", "<24xhb")
                player, = read_symbol(memory, elf, "native_race", "<I")
                expected_gap = 0x200 - (player & 0xff)
                assert gap == expected_gap and 13 <= passing_lane * side <= 24, (frame, gap, passing_lane)
                passing_lanes.append(passing_lane)
                if first_record is None:
                    occupied = [(i, record) for i, record in enumerate(grid_records(memory, elf))
                                if record[1] != -128]
                    assert len(occupied) == 1
                    slot, (_, _, nominal) = occupied[0]
                    first_record = (slot, frame_now, player + gap, (nominal >> 2) * 6)
                passes.append(frame - start)
                place = next_place

        def sound(chunk):
            if effect == 0x1c and passes and 0 <= frame_now - passes[-1] < 10:
                if max(map(abs, array("h", chunk)), default=0) > 96:
                    audible_passes.add(passes[-1])

        run(image, launch + [f"30 input B {steering}", "100 input B", "570 input", "130 input A"],
            probe=probe, audio_probe=sound)
        assert 3 <= len(passes) <= 6 and 80 <= passes[0] <= 240, passes
        assert audible_passes == set(passes), (audible_passes, passes)
        assert first_released is not None and 15 <= first_released <= 25, first_released
        print(f"Ranked rear passes ({steering or 'center'}): periods {passes}, lanes {passing_lanes}, "
              f"first slot released after {first_released} periods, audible cues")


def test_rail_rules(image, elf):
    # Speed, lateral offset, drive input, brake hold, wall lock,
    # expected impact and final lateral offset.
    cases = [
        (54, 127, "", 0, 0, False, 127),
        (55, 127, "", 0, 0, True, 127),
        (55, 127, "A", 0, 0, False, 127),
        (54, 127, "A RIGHT", 0, 0, True, 127),
        (1, -128, "", 0, 0, True, -128),
        (0, -128, "", 0, 0, True, -128),
        (60, -127, "", 0, 0, False, -122),
        (60, 126, "", 0, 0, False, 121),
        (155, -128, "", 4, 0, False, -128),
        (155, 127, "", 4, 0, False, 127),
        (155, 127, "RIGHT", 0, 1, False, 127),
    ]
    for speed, lateral, keys, brake, lock, hit, expected_lateral in cases:
        def probe(frame, memory):
            if frame == RANKED_READY:
                setup_traffic(memory, elf, 0x12900, speed=speed, lateral=lateral)
                write_symbol(memory, elf, "native_race", bytes([lock]), 18)
                write_symbol(memory, elf, "native_race", bytes([brake]), 24)
            elif frame == RANKED_READY + 1:
                _, current_speed, current_lateral, _, _, wall = traffic_state(memory, elf)
                assert (bool(wall), current_lateral) == (hit, expected_lateral * 16), (speed, keys, wall, current_lateral)
                assert (current_speed == 0) == (hit or speed == 0), (speed, keys, current_speed)

        run(image, RANKED_LAUNCH + [f"1 input {keys}"], probe=probe)
    print("Ranked rails: left and right thresholds, adjacent offsets, brake hold and impact lock")


def test_damaged_rail_guard(image, elf):
    cases = [
        (30, 0x0c, 60, "RIGHT", True),
        (31, 0x0c, 60, "RIGHT", False),
        (31, 0x24, 60, "RIGHT", True),
        (31, 0x80, 60, "RIGHT", False),
        (31, 0x9f, 60, "RIGHT", True),
        (31, 0x0c, 60, "A RIGHT", True),
        (31, 0x0c, 0, "RIGHT", True),
    ]
    for damage, page, speed, keys, hit in cases:
        def probe(frame, memory):
            if frame == RANKED_READY:
                setup_traffic(memory, elf, 0x10000 | (page << 8),
                              damage=damage, speed=speed, lateral=127)
            elif frame == RANKED_READY + 1:
                _, _, lateral, _, _, wall = traffic_state(memory, elf)
                assert bool(wall) == hit and lateral == 127 * 16, (damage, page, speed, keys, wall, lateral)

        run(image, RANKED_LAUNCH + [f"1 input {keys}"], probe=probe)
    print("Ranked rails: damage guard is limited to two course ranges and off-throttle steering")


def test_ranked_rail_recovery(image, elf):
    if "advance_traffic_mixes" not in elf:
        return
    sign_cases = ((30, 0x12, False), (31, 0x04, False), (31, 0x05, True),
                  (31, 0x23, True), (31, 0x24, False), (31, 0x7f, False),
                  (31, 0x80, True), (31, 0x9e, True), (32, 0x9f, False))

    def sign_probe(frame, memory):
        stage = frame - RANKED_READY
        if 1 <= stage <= len(sign_cases):
            _, _, visible = sign_cases[stage - 1]
            oam = memory[0x07000000]
            shape, x, tiles = struct.unpack("<3H", ctypes.string_at(oam + 43 * 8, 6))
            if visible:
                assert (shape, x, tiles & 0x0c00) == (0x4020, 0x80b4, 0), (stage, shape, x, tiles)
            else:
                assert shape == 0x200, (stage, shape)
        if 0 <= stage < len(sign_cases):
            damage, page, _ = sign_cases[stage]
            setup_traffic(memory, elf, 0x10080 | (page << 8), speed=60, lateral=32, damage=damage)

    run(image, RANKED_LAUNCH + [f"{len(sign_cases)} input"], probe=sign_probe)
    player = 0x1126a
    checkpoints = {1: (1111, 60), 387: (725, 0), 679: (433, 160), 1111: (1, 160)}
    pit_pictures = set()
    start_clock = 0

    def probe(frame, memory):
        nonlocal start_clock
        stage = frame - RANKED_READY
        if 1 <= stage <= 1111:
            picture, = read_symbol(memory, elf, "pit_picture", "<I")
            assert picture
            pit_pictures.add(picture)
        if stage == 0:
            setup_traffic(memory, elf, player, speed=60, lateral=32, damage=31)
            start_clock, = read_symbol(memory, elf, "native_ranked_clock", "<I")
        elif stage in checkpoints:
            distance, speed, lateral, _, _, wall = traffic_state(memory, elf)
            remaining, = read_symbol(memory, elf, "native_race", "<28xH")
            assert (remaining, speed) == checkpoints[stage], (stage, remaining, speed)
            assert (distance, lateral, wall) == (player, 32 * 16, 0)
            assert read_symbol(memory, elf, "native_damage", "<B") == (0,)
            assert read_symbol(memory, elf, "native_ranked_clock", "<I") == (start_clock - stage * 47,)
        elif stage == 1112:
            assert read_symbol(memory, elf, "native_race", "<28xH") == (0,)
            assert read_symbol(memory, elf, "pit_picture", "<I") == (0,)
            assert traffic_state(memory, elf)[0] > player

    run(image, RANKED_LAUNCH + ["1 input RIGHT", "1111 input"], probe=probe)
    assert len(pit_pictures) >= 15, len(pit_pictures)
    print(f"Pit stop: {len(pit_pictures)} poses, damage clears, position holds through 60/0/160 mph, then driving resumes")

    cases = ((True, False, 0, 2, (1, 2, 2)), (True, True, 1, 2, (1, 2, 2)),
             (True, False, 1, 2, (0, 0, 3)), (False, False, 1, 1, (0, 2, 2)))

    def rear_probe(frame, memory):
        stage = frame - RANKED_READY
        if not 0 <= stage <= len(cases):
            return
        if stage:
            place, rear, delay = read_symbol(memory, elf, "native_grid", "<40xB4xB3xB")
            assert (delay, rear, place) == cases[stage - 1][4], (stage, delay, rear, place)
        if stage < len(cases):
            recovery, occupied, delay, rear, _ = cases[stage]
            records = ((player + 0x1600, -18, 130),) if occupied else ()
            setup_traffic(memory, elf, player, records, speed=60, rear=rear, timer=True)
            write_symbol(memory, elf, "native_grid", bytes([delay]), 49)
            if recovery:
                write_symbol(memory, elf, "native_race", struct.pack("<H", 100), 28)

    run(image, RANKED_LAUNCH + [f"{len(cases)} input"], probe=rear_probe)
    print("Ranked rail recovery: two eligible checks advance rear admission and an occupied car blocks the divider")

    def depth_probe(frame, memory):
        stage = frame - RANKED_READY
        if stage == 0:
            records = ((player + 250, -18, 120), (player + 1200, 5, 2), (player + 4256, 22, 0))
            setup_traffic(memory, elf, player, records, speed=60, lateral=32)
            write_symbol(memory, elf, "native_race", struct.pack("<H", 100), 28)
            set_traffic_timer(memory, elf, 245760, ticks=0)
        elif stage == 1:
            assert len(active_records(memory, elf)) == 3
            set_traffic_timer(memory, elf, 245760, rearm=90000, ticks=0, ready=1500)
        elif stage == 2:
            assert not active_records(memory, elf)
            assert read_symbol(memory, elf, "native_grid", "<40xB") == (2,)

    run(image, RANKED_LAUNCH + ["2 input"], probe=depth_probe)
    print("Ranked rail recovery: the ready depth pass releases all three slots without changing place")

    def contact_probe(frame, memory):
        if frame == RANKED_READY:
            setup_traffic(memory, elf, player, ((player + 15, 0, 2),), speed=160, random=0x0f00)
            write_symbol(memory, elf, "native_race", struct.pack("<H", 100), 28)
            if "indy_traffic_idle" in elf:
                # The old fixture established contact by crossing longitudinally.
                # Scheduled motion reads the pending overlap from the last draw.
                write_symbol(memory, elf, "native_grid", b"\x02", 89)
        elif frame == RANKED_READY + 1:
            assert read_symbol(memory, elf, "native_race", "<22xBB") == (18, 6)
            assert read_symbol(memory, elf, "native_race", "<28xH") == (0,)

    run(image, RANKED_LAUNCH + ["1 input"], probe=contact_probe)
    print("Ranked rail recovery: a new traffic impact replaces the recovery countdown")


def test_coasting_drift(image, elf):
    pulses = []
    wall = None

    def probe(frame, memory):
        nonlocal wall
        if frame < RANKED_READY or wall:
            return
        distance, speed, lateral, _, _, hold = traffic_state(memory, elf)
        period = frame - RANKED_READY
        if hold:
            assert speed == 0 and lateral == 127 * 16
            wall = period, distance & 0xffff
        elif lateral and (not pulses or lateral != pulses[-1][1]):
            assert speed == 60
            pulses.append((period, lateral))

    run(image, RANKED_LAUNCH + ["1200 input"], probe=probe)
    assert [offset for _, offset in pulses] == [7 * 16 * i for i in range(1, 18)] + [121 * 16], pulses
    assert all((b[0] - a[0]) in (6, 12, 18) for a, b in zip(pulses, pulses[1:])), pulses
    assert wall is not None and abs(wall[0] - 884) <= 45 and abs(wall[1] - 14315) <= 700, wall
    print(f"Ranked dry coast: right rail at period {wall[0]}, lap position {wall[1]}")

    release = RANKED_READY + 154
    wall = None

    def powered_probe(frame, memory):
        nonlocal wall
        if frame < release or wall:
            return
        distance, speed, lateral, _, _, hold = traffic_state(memory, elf)
        if frame == release:
            assert (distance & 0xffff, speed, lateral) == (11408, 215, 0)
        if hold:
            wall = frame - release, distance & 0xffff

    # The cartridge releases A at 215 mph and position 11,413, then
    # reaches the rail 254 periods later at 19,840.
    run(image, RANKED_LAUNCH + ["149 input A", "5 input B", "500 input"], probe=powered_probe)
    assert wall is not None and abs(wall[0] - 254) <= 45 and abs(wall[1] - 19840) <= 700, wall
    print(f"Ranked coast after throttle: right rail after {wall[0]} periods at {wall[1]}")


def test_ranked_depth(image, elf):
    player = 0x7ff80
    cases = [
        ((370, 805, 1381), ((54, 47), (46, 36), (45, 25))),
        ((2156, 3006, 4006), ((30, 16), (23, 11), (11, 5))),
        ((360, 4796, 65536 + 100), ((54, 47), (11, 5))),
        ((255, 256), ((54, 47),)),
        ((-1, 0, -768), ((35, 68), (39, 56))),
        ((-1, 0, -768), ((35, 68), (39, 56))),
    ]

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if stage < 0:
            return
        if stage:
            _, sizes = cases[stage - 1]
            oam = ctypes.string_at(memory[0x07000000], 36 * 8)
            for slot, sprite in enumerate((20, 34, 35)):
                attr, = struct.unpack_from("<H", oam, sprite * 8)
                if slot >= len(sizes):
                    assert attr == 0x200
                    continue
                assert attr & 0x300 == 0x300
                width, height = sizes[slot]
                assert struct.unpack_from("<H", oam, slot * 32 + 6) == (33 * 256 // width,)
                assert struct.unpack_from("<H", oam, slot * 32 + 30) == (30 * 256 // height,)
                if height in (56, 68):
                    center = 111 if height == 56 else 124
                    assert attr & 255 == center - 32 - (5 if stage == len(cases) else 0)
        if stage < len(cases):
            setup_traffic(memory, elf, player, [(player + gap, -18, 2) for gap in cases[stage][0]])

    run(image, RANKED_LAUNCH + [f"{len(cases) - 1} input", "1 input UP"], probe=probe)
    print("Ranked traffic: all eight sizes, both cameras at close range and lap clipping")


def test_ranked_slots(image, elf):
    player = 0x72078

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if stage == 0:
            setup_traffic(memory, elf, player, [(player + 0x600, 12, 1)] * 3,
                          timer=True, damage=32, rear=7)
        elif stage == 1:
            assert len(active_records(memory, elf)) == 3
            assert read_symbol(memory, elf, "native_grid", "<40xB4xB") == (2, 0)
            setup_traffic(memory, elf, player, [(player + 0x600, 12, 1), EMPTY_RECORD,
                                              (player + 0x700, -12, 2)], timer=True, damage=32, rear=7)
        elif stage == 2:
            records = grid_records(memory, elf)
            assert records[1][0] == (player & ~255) + 0x200
            assert records[1][2] == 190
            assert records[0][2] == 1 and records[2][2] == 2
            assert read_symbol(memory, elf, "native_grid", "<40xB") == (3,)

    run(image, RANKED_LAUNCH + ["2 input"], probe=probe)
    print("Ranked slots: three occupied records block insertion, and only the free slot is reused")


def test_rear_pass_admission(image, elf):
    player = 0x72078
    for gap, allowed in ((0x500, False), (0x1000, True)):
        def probe(frame, memory):
            stage = frame - RANKED_READY
            if stage == 0:
                setup_traffic(memory, elf, player, [(player + gap, 18, 160)],
                              place=30, timer=True, rear=2)
            elif stage == 1:
                assert len(active_records(memory, elf)) == 1 + allowed
                assert read_symbol(memory, elf, "native_grid", "<40xB4xB") == (30 + allowed, 0)

        run(image, RANKED_LAUNCH + ["1 input"], probe=probe)
    print("Ranked rear passes: spacing rejection spends the check counter")


def test_traffic_random(image, elf):
    values = [(0x0000, 0), (0xffff, 0), (0x55aa, 0), (0x0000, 2), (0xffff, 2), (0xaa55, 2)]
    fixtures = {frame + offset: (seed, phase, minute, second)
                for frame, minute, second in ((0, 1, 58), (100, 2, 0))
                for offset, (seed, phase) in enumerate(values)}
    startup_frame = None

    def probe(frame, memory):
        nonlocal startup_frame
        if startup_frame is None:
            screen, = read_symbol(memory, elf, "native_screen", "<B")
            if screen == 10:
                startup_frame = frame
        if startup_frame is not None:
            elapsed = (frame - startup_frame) * 280896 // (1 << 24)
            minute, second = divmod(elapsed, 60)
            clock, = read_symbol(memory, elf, "native_traffic_clock", "<H")
            assert clock == ((minute % 60) << 8) | second, (frame, startup_frame, clock)
        stage = frame - RANKED_READY
        if stage - 1 in fixtures:
            seed, phase, minute, second = fixtures[stage - 1]
            reverse = bool(phase & 2)
            f0 = ((seed & 255) + (-1 if reverse else 1)) & 255
            low, high = mix(f0, seed >> 8, minute, second, 0, reverse)
            assert read_symbol(memory, elf, "native_grid", "<36xH6xB") == (low | (high << 8), phase)
        if stage in fixtures:
            seed, phase, _, _ = fixtures[stage]
            setup_traffic(memory, elf, 0x12078, random=seed, ea=phase)

    run(image, RANKED_LAUNCH + [f"{max(fixtures) + 1} input"], probe=probe)
    print("Traffic random state matches both cartridge rotations across a minute rollover")


def test_rear_speed_gate(image, elf):
    player = 0x12078
    # Transmission, speed, damage, F0/F1, place and expected rear insertion.
    cases = [(0, 180, 0, 0x61a0, 10, True), (0, 181, 0, 0x61a0, 10, False),
             (1, 100, 0, 0x61a0, 10, True), (1, 101, 0, 0x61a0, 10, False),
             (1, 101, 32, 0xffff, 10, True), (1, 100, 0, 0x61a1, 10, False),
             (1, 100, 0, 0x3000, 33, False), (1, 100, 0, 0x3100, 33, True)]

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if 0 < stage <= len(cases):
            _, _, damage, _, place, expected = cases[stage - 1]
            rear = [rec for rec in active_records(memory, elf) if rec[0] < player + 0xa00]
            assert bool(rear) == expected, (stage, rear)
            assert read_symbol(memory, elf, "native_grid", "<40xB4xB") == (
                min(33, place + expected), 0 if expected else 7 if damage else 2)
        if 0 <= stage < len(cases):
            manual, speed, damage, seed, place, _ = cases[stage]
            ordinary = [(player + 0x1000, 18, 160)] if not manual else []
            setup_traffic(memory, elf, player, ordinary, speed=speed, place=place, random=seed,
                          timer=True, rear=7 if damage else 2, damage=damage, manual=manual)

    run(image, RANKED_LAUNCH + [f"{len(cases)} input"], probe=probe)
    print("Ranked rear gates: automatic/manual thresholds, high damage and both clock bytes")


def test_rear_lane(image, elf):
    course = image[elf["assets"] - 0x08000000 + 32:elf["assets"] - 0x08000000 + 288]
    sharp = 0x70078 + (course.index(6) << 8)
    straight = 0x70078 + (course.index(0) << 8)
    cases = [(straight, 95, 3, 16), (straight, 127, 3, 16), (straight, -112, -6, -32),
             (straight, -111, 0, 0), (straight, -80, 0, 0), (sharp, -31, 20, 111),
             (sharp, 0, -12, -64), (sharp, 15, -12, -64), (sharp, 16, -10, -56),
             (sharp, 32, -9, -48), (sharp, 48, -6, -32), (sharp, 64, -4, -24),
             (sharp, 79, -4, -24), (sharp, 80, 0, 0)]

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if 0 < stage <= len(cases):
            player, lateral, lane, lane_byte = cases[stage - 1]
            assert read_symbol(memory, elf, "native_grid", "<24xhb") == (0x200 - (player & 255), lane), (
                stage, lateral, lane)
            assert read_symbol(memory, elf, "native_grid", "<6xb") == (lane_byte,), (stage, lateral, lane_byte)
        if 0 <= stage < len(cases):
            player, lateral, _, _ = cases[stage]
            setup_traffic(memory, elf, player, lateral=lateral, timer=True, rear=2)

    run(image, RANKED_LAUNCH + [f"{len(cases)} input"], probe=probe)
    print(f"Ranked rear lanes: {len(cases)} wall and tight-turn fixtures")


def test_ranked_record_review(image, elf):
    player = 0x72000

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if stage == 0:
            setup_traffic(memory, elf, player, [(player + 0x1200, -18, 160), (player - 0x1000, 18, 160)],
                          place=10, review=3)
        elif 1 <= stage <= 3:
            assert read_symbol(memory, elf, "native_grid", "<24xh2xh2xh") == (0, 0, 0)
            assert len(active_records(memory, elf)) == (2 if stage < 3 else 0)
            assert read_symbol(memory, elf, "native_grid", "<40xB") == ((10 if stage < 3 else 9),)

    run(image, RANKED_LAUNCH + ["3 input"], probe=probe)
    print("Ranked record review: hidden records retain their slots until a depth review")


def test_ranked_inner_lane_motion(image, elf, scheduled=False):
    course_start = elf["assets"] - 0x08000000 + 32
    course = image[course_start:course_start + 256]
    position = 0x10000 + course.index(6) * 256
    rival_position = position + 1200

    def probe(frame, memory):
        if frame == RANKED_READY:
            setup_traffic(memory, elf, position, [(rival_position, 3, 110)], speed=110)
            if scheduled:
                set_traffic_timer(memory, elf, 245760, draw=1500, ticks=2)
        elif frame == RANKED_READY + 1:
            passes = 15 if scheduled else 12
            assert active_records(memory, elf)[0] == (rival_position + passes, 3, 110)

    run(image, RANKED_LAUNCH + ["1 input"], probe=probe)
    print("Ranked inner lane: the 110 mph record still advances when the shift rounds to zero")


def test_rear_pass_at_limit(image, elf):
    player = 0x72078

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if 0 <= stage < 8:
            if stage:
                assert not active_records(memory, elf)
                assert read_symbol(memory, elf, "native_grid", "<45xB") == (stage,)
            setup_traffic(memory, elf, player, place=33, timer=True, damage=32, rear=stage)
        elif stage == 8:
            record, = active_records(memory, elf)
            assert record[0] == (player & ~255) + 0x200 and record[2] == 190
            assert read_symbol(memory, elf, "native_audio_effect", "<B") == (0x1c,)
            assert read_symbol(memory, elf, "native_grid", "<40xB4xB") == (33, 0)
            setup_traffic(memory, elf, player, [(player - 0x600, 18, 190)], place=33, review=1, damage=32)
        elif stage == 9:
            assert not active_records(memory, elf)
            assert read_symbol(memory, elf, "native_grid", "<40xB") == (32,)

    run(image, RANKED_LAUNCH + ["9 input"], probe=probe)
    print("Ranked last place: eight timer checks admit a car, clearance improves place")


def test_rear_pass_with_obstacles(image, elf):
    player = 0x72078

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if 0 < stage <= 3:
            assert len(active_records(memory, elf)) == (1 if stage == 1 else 2)
            assert read_symbol(memory, elf, "native_grid", "<40xB4xB") == ((1, 7) if stage == 1 else (2, 0))
        if 0 <= stage < 3:
            setup_traffic(memory, elf, player, [(player + 0x600, 18, stage)],
                          place=1, timer=True, damage=32, rear=7)

    run(image, RANKED_LAUNCH + ["3 input"], probe=probe)
    print("Ranked rear clock: type zero blocks a pass, hazards 1 and 2 allow it")


def test_ranked_front_spawn(image, elf):
    player = 0x72080
    cases = [(127, 0, False, False), (128, 0, False, False), (129, 0, False, True),
             (129, 32, False, False), (129, 0, True, False)]

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if 0 < stage <= len(cases):
            speed, _, occupied, expected = cases[stage - 1]
            records = active_records(memory, elf)
            assert len(records) == occupied + expected, (stage, records)
            assert read_symbol(memory, elf, "native_grid", "<40xB") == (12,)
            if expected:
                distance, = read_symbol(memory, elf, "native_race", "<I")
                assert records[0][0] == (distance & ~255) + 0x1100
        if 0 <= stage < len(cases):
            speed, damage, occupied, _ = cases[stage]
            records = [(player + 0x500, -12, 180)] if occupied else []
            setup_traffic(memory, elf, player, records, speed=speed, place=12, damage=damage)

    run(image, RANKED_LAUNCH + [f"{len(cases)} input"], probe=probe)
    print("Ranked front spawn: speed, damage and occupancy determine admission")


def test_ranked_leading_traffic(image, elf):
    player = 0x12080
    cases = [(1, 0, 129, 1, 0x8800, True, 0), (1, 0, 129, 1, 0x0000, False, 0),
             (3, 0x500, 130, 1, 0x8800, True, 1), (3, 0x500, 130, 1, 0x0000, False, 0),
             (3, 0x900, 130, 1, 0x8800, False, 1)]

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if 0 < stage <= len(cases):
            place, gap, speed, review, seed, expected, attempt = cases[stage - 1]
            records = active_records(memory, elf)
            assert len(records) == bool(gap) + expected, (stage, records)
            assert read_symbol(memory, elf, "native_grid", "<40xB2xB") == (place, attempt)
            if expected and gap:
                assert records[0][1] > 0 and records[1][1] < 0
            if place == 1:
                summed = ((seed & 255) + (seed >> 8)) & 255
                # A moving review at 129 mph changes EA from zero to one.
                low, high = mix((summed + 1) & 255, seed >> 8, 1, 58, 0, False)
                assert read_symbol(memory, elf, "native_grid", "<36xH") == (low | (high << 8),)
        if 0 <= stage < len(cases):
            place, gap, speed, review, seed, _, _ = cases[stage]
            records = [(player + gap, 18, 180)] if gap else []
            setup_traffic(memory, elf, player, records, speed=speed, place=place, random=seed, review=review)

    run(image, RANKED_LAUNCH + [f"{len(cases)} input"], probe=probe)
    print("Ranked leading traffic: byte-wrapped speed lookup, opposite lane and depth rejection")


def test_ranked_front_lane_adjustment(image, elf):
    cases = [(0x8877, 0, 6, 1), (0xf020, 1, -9, 2), (0xf060, 1, -15, 2), (0x8877, 2, 0, 2)]

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if 0 < stage <= len(cases):
            seed, used, lane, final_count = cases[stage - 1]
            record = active_records(memory, elf)[0]
            assert record[1] == lane
            assert (record[2] == 0) == (used < final_count), (stage, record)
            assert read_symbol(memory, elf, "native_grid", "<47xB") == (final_count,)
            for _ in range(1 + (used < final_count)):
                low, high = mix(((seed & 255) + 1) & 255, seed >> 8, 1, 58, 0, False)
                seed = low | (high << 8)
            assert read_symbol(memory, elf, "native_grid", "<36xH") == (seed,)
        if 0 <= stage < len(cases):
            seed, used, _, _ = cases[stage]
            setup_traffic(memory, elf, 0x72080, speed=160, place=12, random=seed, lane_adjustments=used)

    run(image, RANKED_LAUNCH + [f"{len(cases)} input"], probe=probe)
    print("Ranked front lanes: both signs, two type-zero insertions per lap and the extra mixer update")


def test_ranked_hazard_spawn(image, elf):
    # Position, lap count, seed, rotation, extra draws, hazard type and lane.
    cases = [(0x12000, 0, 0x40f8, 0, 0, 0, 0), (0x22000, 0, 0x0039, 0, 1, 0, 0),
             (0x22000, 2, 0x40f8, 0, 2, 0, 0), (0x22014, 0, 0x40f8, 0, 2, 1, 9),
             (0x22014, 0, 0x0c1b, 0, 2, 2, 9), (0x22014, 0, 0xef3a, 0, 2, 1, -12),
             (0x2f044, 0, 0x5c03, 2, 2, 2, 17)]

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if 0 < stage <= len(cases):
            player, used, random, phase, draws, kind, lane = cases[stage - 1]
            assert len(active_records(memory, elf)) == bool(kind)
            assert read_symbol(memory, elf, "native_grid", "<40xBB") == (1, used + bool(kind))
            for _ in range(draws + 1):
                f0 = ((random & 255) + (-1 if phase else 1)) & 255
                low, high = mix(f0, random >> 8, 1, 58, 0, bool(phase))
                random = low | (high << 8)
            assert read_symbol(memory, elf, "native_grid", "<36xH6xB") == (random, phase)
            if kind:
                position = (player & ~0xffff) | ((player + 0x1100) & 0xffff)
                assert active_records(memory, elf) == ((position, lane, kind),)
                assert read_symbol(memory, elf, "native_grid", "<24xh") == (0x1100 if position > player else 0,)
        if 0 <= stage < len(cases):
            player, used, random, phase, _, _, _ = cases[stage]
            ea = phase if "advance_traffic_mixes" in elf else phase + 1
            setup_traffic(memory, elf, player, place=1, random=random, review=1, ea=ea, hazards=used)

    run(image, RANKED_LAUNCH + [f"{len(cases)} input"], probe=probe)
    print("Ranked hazards: mixer order, lap limit, type threshold and same-lap wrap")


def test_ranked_place_events(image, elf):
    early, late, line = 0x42000, 0x72000, 0x80080
    # Gap after movement, nominal speed, F1, deferred, starting place and expected result.
    cases = [
        (early, 0, 160, 0, 0, 2, 2, 0),
        (early, -0x2ff, 160, 0, 0, 2, 2, 0),
        (early, -0x300, 160, 0, 0, 2, 1, 0),
        (early, -0x300, 2, 0, 0, 2, 2, 0),
        (early, -0x300, 160, 0, 0, 1, 1, 0),
        (late, -0x300, 160, 0x50, 0, 7, 7, 1),
        (late, -0x300, 160, 0x50, 1, 7, 7, 2),
        (late, -0x300, 160, 0x50, 2, 7, 6, 2),
        (late, -0x300, 160, 0x51, 0, 7, 6, 0),
        (late, -0x300, 160, 0x50, 0, 8, 7, 0),
        (line, -0x101, 160, 0x51, 0, 2, 2, 0),
        (line, -0x300, 160, 0x51, 0, 2, 1, 0),
        (line, -0xff, 160, 0x51, 0, 2, 1, 0),
        (line, -0x10100, 160, 0x51, 0, 2, 2, 0),
        (line, -0x10300, 160, 0x51, 0, 2, 1, 0),
    ]

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if 0 < stage <= len(cases):
            actual = read_symbol(memory, elf, "native_grid", "<40xB5xB")
            assert actual == cases[stage - 1][-2:], (stage, actual)
            if stage in (len(cases) - 1, len(cases)):
                assert len(active_records(memory, elf)) == int(stage == len(cases) - 1)
        if 0 <= stage < len(cases):
            player, gap, nominal, f1, deferred, place, _, _ = cases[stage]
            travel = 240 if nominal > 3 else 0
            setup_traffic(memory, elf, player, [(player + gap - travel, 18, nominal)],
                          place=place, review=1, random=f1 << 8, deferred=deferred)

    run(image, RANKED_LAUNCH + [f"{len(cases)} input"], probe=probe)
    print("Ranked place: clearance thresholds, late-pass deferral and previous-lap wrap")


def test_qualifying_presentation_independent(image, elf):
    samples = []

    for pause in ([], ["1 input A START", "3 input A", "1 input A START"]):
        tape = AT_LAUNCH + ["5700 input A"] + pause + ["76 input"]
        results_frame = READY_FRAME + 5776 + (5 if pause else 0)
        def probe(frame, memory):
            if frame == results_frame:
                assert read_symbol(memory, elf, "native_screen", "<B") == (5,)
                steps, = read_symbol(memory, elf, "native_steps", "<I")
                presented, = read_symbol(memory, elf, "native_frames", "<I")
                result = read_symbol(memory, elf, "native_trial_result", "<5HB")
                samples.append((steps, presented, result))

        run(image, tape, probe=probe)

    uninterrupted, resumed = samples
    assert resumed == (uninterrupted[0], uninterrupted[1] + 1, uninterrupted[2]), samples
    print(f"Qualification: pause after finishing preserves the time, rivals and grid place {resumed[2][-1]}")


def check_qualifying_departure(image, elf, memory, age):
    oam = memory[0x07000000]
    attr, _, tile = struct.unpack("<3H", ctypes.string_at(oam + 20 * 8, 6))
    if attr & 0x300 != 0x300:
        return None
    depth = max(0, 5 - age // 6)
    art, = read_symbol(memory, elf, "rival_art", "<I")
    index = art - 0x08000000
    loaded, = read_symbol(memory, elf, "rival_in_vram", "<I")
    assert loaded in image[index + 3 * depth:index + 3 * depth + 3], (age, loaded)
    start = index + 140 + 1028 * loaded + 4
    vram = memory[0x06000000] + 0x10000 + 32 * tile
    assert ctypes.string_at(vram, 1024) == image[start:start + 1024]
    return depth


def test_qualifying_cockpit_finish(image, elf):
    if "rival_art" not in elf:
        return
    poses = set()

    def probe(frame, memory):
        wait, = read_symbol(memory, elf, "native_finish_frames", "<B")
        if not wait:
            return
        assert read_symbol(memory, elf, "native_cockpit", "<B") == (1,)
        assert 1 <= wait <= 120, (frame, wait)
        assert read_symbol(memory, elf, "finish_art_on_screen", "<I") == (0xffffffff,)
        if wait > 60:
            depth = check_qualifying_departure(image, elf, memory, 120 - wait)
            if depth is not None:
                poses.add(depth)

    run(image, AT_LAUNCH + ["1 input A UP", "7000 input A"], probe=probe)
    assert len(poses) >= 4, poses
    print("Qualifying cockpit finish: the ordinary car recedes without a ranked finish overlay")


def test_finish(image, elf, output, expect_timeout=False, difficulty=0, compare_frame=None):
    state = None
    finished_at = None
    departure_steps = set()
    wall_stops = []
    trial_clock = 0
    ranked_state = None
    ranked_start = ranked_finish = 0
    bonuses = []
    damage_stops = 0
    was_wall = False
    expected_damage = 0
    ranked_impacts = []
    impact_state = None
    impact_cues = set()
    rolling_updates = 0
    rolling_crc = None
    last_ranked_step = None
    last_effect = 0
    roll_cues = []
    bonus_cues = []
    cue_peaks = {}
    initial_clock = 9619 * 141
    ranked_target = (16, 11, 21)[difficulty]
    retry_run = None
    podium = None
    board_phase = 0
    board_random = 0
    retry_audio = 0
    retry_cues = []
    retirement_poses = set()

    def probe(frame, memory):
        nonlocal state, finished_at, trial_clock
        screen, = read_symbol(memory, elf, "native_screen", "<B")
        finished, = read_symbol(memory, elf, "native_finished", "<B")
        wait, = read_symbol(memory, elf, "native_finish_frames", "<B")
        elapsed, = read_symbol(memory, elf, "native_elapsed", "<I")
        trial_clock, = read_symbol(memory, elf, "native_trial_clock", "<I")
        distance, _, _, _, _, wall = traffic_state(memory, elf)
        if wall == 141:
            wall_stops.append(frame)
        banner, = struct.unpack("<H", ctypes.string_at(memory[0x07000000] + 21 * 8, 2))
        state = (screen, finished, wait, elapsed, distance, banner)
        if finished and finished_at is None:
            assert (screen, wait, distance >> 16, banner) == (3, 120, 4, 0x8040), state
            finished_at = (frame, elapsed, distance, trial_clock)
        if finished_at and screen == 3:
            frame_at, elapsed_at, distance_at, clock_at = finished_at
            assert elapsed == elapsed_at and distance == distance_at, state
            assert trial_clock == clock_at, (frame, trial_clock, clock_at)
            assert wait == max(0, 120 - (frame - frame_at)), state
            assert banner == (0x8040 if wait else 0x200), state
            age = frame - frame_at
            if "rival_art" in elf and age < 60:
                depth = check_qualifying_departure(image, elf, memory, age)
                if depth is not None:
                    departure_steps.add(depth)

    def tape():
        if difficulty:
            yield from OPEN_OPTIONS
            yield "2 input LEFT" if difficulty == 1 else "2 input RIGHT"
            yield "4 difficulty"
            yield from BACK_TO_START
            yield from RACE_SETUP + AT_ENTRY
        else:
            yield from AT_LAUNCH
        for _ in range(20):
            yield "300 input A"
            if finished_at and not state[2]:
                break
        assert state[:3] == (3, 1, 0), state
        yield "1 finish-wait A"
        yield "75 input"
        assert state[0] == 3, state
        yield "1 results"
        assert state[0] == 5 and state[3] == finished_at[1], state
        yield "75 input A"
        assert state[0] == 5, state
        yield "1 ranked-grid A"
        assert ranked_state[:8] == (3, 199, 0, 160, result[-1], initial_clock, 0, 0), ranked_state
        assert ranked_state[8] == 0, ranked_state
        yield "198 rolling-start"
        assert ranked_state[:6] == (3, 1, 0, 160, result[-1], initial_clock), ranked_state
        yield "1 line-crossing"
        assert ranked_state[:6] == (3, 0, 1, 160, result[-1], initial_clock), ranked_state
        yield f"{(113, 189, 185)[difficulty]} ranked-coast"
        assert ranked_state[3] == 60 and ranked_state[5] < initial_clock, ranked_state
        for _ in range(140):
            yield "300 input A B" if expect_timeout else "300 input A"
            if ranked_state[6]:
                break
        assert ranked_state[2] == (1 if expect_timeout else ranked_target), ranked_state
        assert ranked_state[6:8] == (1, expect_timeout), ranked_state
        if expect_timeout:
            assert ranked_state[5] == 0, ranked_state
        yield "120 ranked-timeout A" if expect_timeout else "120 ranked-finish A"
        yield "152 ranked-standings" if expect_timeout else "151 ranked-standings"
        assert state[0] == 6, state
        if expect_timeout:
            yield "1 after-standings A"
            assert state[0] == 0, state
            return
        yield "75 standings-confirm A"
        assert state[0] == 6, state
        yield "1 after-standings A"
        assert state[0] == 8, state
        yield "4 input"
        if difficulty == 1:
            yield "2 input DOWN"
            yield "4 retry-no"
            assert state == (8, 1), state
        else:
            assert state == (8, 0), state
        yield "41 input A" if difficulty == 1 else "38 input A"
        assert state[0] == 8, state
        yield "1 retry-answer A"
        if difficulty == 1:
            assert state[0] == 0, state
        else:
            assert retry_run == (3, 207, 57374, 160, 2), retry_run
            yield "206 retry-roll"
            # The probe can sample the retry transition one GBA frame
            # before the first driving step. Check the course step itself.
            if retry_run == (3, 2, 65369, 160, 2):
                yield "1 input"
            assert retry_run == (3, 1, 65408, 160, 2), retry_run
            yield "1 retry-line"
            assert retry_run == (3, 0, 13, 160, 2), retry_run
            yield "113 retry-ready"
            assert retry_run[3:] == (60, 2), retry_run

    result = None

    def results_probe(frame, memory):
        nonlocal result, state, ranked_state, damage_stops, ranked_start, ranked_finish, last_ranked_step, last_effect
        nonlocal impact_state, expected_damage, was_wall
        nonlocal retry_run, podium, board_phase, board_random, retry_audio
        ranked, = read_symbol(memory, elf, "native_ranked_mode", "<B")
        if ranked:
            screen, = read_symbol(memory, elf, "native_screen", "<B")
            distance, speed, _, _, _, wall = traffic_state(memory, elf)
            roll, = read_symbol(memory, elf, "native_roll", "<B")
            finished, = read_symbol(memory, elf, "native_finished", "<B")
            timeout, = read_symbol(memory, elf, "native_timed_out", "<B")
            place, = read_symbol(memory, elf, "native_grid", "<40xB")
            clock, = read_symbol(memory, elf, "native_ranked_clock", "<I")
            peak, = read_symbol(memory, elf, "native_render_peak", "<I")
            if screen == 3:
                audio_line, = read_symbol(memory, elf, "native_audio_publish_line", "<H")
                assert 160 <= audio_line < 192, (frame, audio_line)
                step, = read_symbol(memory, elf, "native_steps", "<I")
                if last_ranked_step is not None:
                    assert step == last_ranked_step + 1, (frame, step, last_ranked_step)
                last_ranked_step = step
            else:
                last_ranked_step = None
            objects = ctypes.string_at(memory[0x07000000], 36 * 8)
            visible = sum((struct.unpack_from("<H", objects, slot * 8)[0] & 0x300) != 0x200
                          for slot in (20, 34, 35))
            damage, = read_symbol(memory, elf, "native_damage", "<B")
            if wall and not was_wall and not finished:
                damage_stops += 1
                if expected_damage < 32:
                    expected_damage += 3
            was_wall = bool(wall)
            hold, impact = read_symbol(memory, elf, "native_race", "<22xBB")
            if hold and not finished:
                if impact_state and impact_state[0] > 1:
                    old_hold, old_impact, old_distance, old_speed = impact_state
                    assert (hold, impact, distance, speed) == (old_hold - 1, old_impact, old_distance, old_speed), (
                        frame, impact_state, (hold, impact, distance, speed), wall)
                else:
                    assert hold == {2: 146, 6: 18, 7: 58}[impact], (impact, hold)
                    # Traffic types 1 and 2 can interrupt at any moving speed.
                    assert speed == 0 if impact == 2 else speed > 0, (impact, speed)
                    ranked_impacts.append(impact)
                    if impact != 2:
                        expected_damage += 1
                    elif expected_damage < 32:
                        expected_damage += 3
                impact_state = hold, impact, distance, speed
            else:
                if impact_state and not finished:
                    assert impact_state[0] == 1, impact_state
                    if wall:
                        assert speed == 0, (impact_state, speed, wall)
                    elif impact_state[1] == 2 and "indy_traffic_idle" in elf:
                        assert (speed, distance) == (0, impact_state[2]), (impact_state, speed, distance)
                    elif impact_state[1] == 2:
                        assert speed == 33, (impact_state, speed)
                    else:
                        assert speed >= 33, (impact_state, speed)
                impact_state = None
            assert damage == expected_damage, (damage_stops, damage, expected_damage)
            if damage >= 32:
                assert speed <= 160, (frame, damage, speed)
            lap = distance >> 16
            if not ranked_start:
                ranked_start = frame
                actual_target, = read_symbol(memory, elf, "native_ranked_target", "<B")
                assert actual_target == ranked_target, actual_target
            if finished and not ranked_finish:
                ranked_finish = frame
                assert ranked_state and place == ranked_state[4], (frame, place, ranked_state)
                if timeout:
                    y, _, tile = struct.unpack_from("<HHH", objects, 21 * 8)
                    assert (y, tile) == (0x8040, 0x14d4 + 2 * " /:ABCDEFGHILMNOPRSTVY".index("G")), (y, tile)
            if finished and timeout and screen == 3:
                pose, = read_symbol(memory, elf, "finish_art_on_screen", "<I")
                if pose != 0xffffffff:
                    retirement_poses.add(pose)
            if ranked_state and clock > ranked_state[5]:
                assert clock - ranked_state[5] in range(1200 * 141 - 47, 1200 * 141), ranked_state
                bonuses.append(lap)
            if screen == 3 and (not ranked_state or clock // 2820 != ranked_state[5] // 2820):
                minutes, seconds = divmod(clock // 2820, 60)
                digits = tuple("0123456789:".index(digit) for digit in f"{minutes % 100:02d}:{seconds:02d}")
                font, = read_symbol(memory, elf, "clock_font", "<I")
                vram = memory[0x06000000]
                for row in range(3):
                    tilemap = vram + 30 * 2048 + row * 64 + 10 * 2
                    tiles = struct.unpack("<11H", ctypes.string_at(tilemap, 22))
                    assert tiles == tuple(range(338 + row * 11, 349 + row * 11)), tiles
                    shown = struct.unpack("<88I", ctypes.string_at(vram + tiles[0] * 32, 352))
                    for column, digit in enumerate(digits):
                        source = font - 0x08000000 + (digit * 6 + row * 2) * 32
                        glyph = struct.unpack_from("<16I", image, source)
                        start = column * 16
                        for y in range(8):
                            left, middle, right = shown[start + y: start + y + 17: 8]
                            assert (
                                (left >> 16 | middle << 16) & 0xffffffff,
                                middle >> 16 | (right & 0xffff) << 16,
                            ) == (glyph[y], glyph[y + 8]), (frame, clock, column, row, y)
            effect, = read_symbol(memory, elf, "native_audio_effect", "<B")
            if hold and ((impact == 2 and hold >= 144 and effect == 4) or
                         (impact == 7 and hold >= 56 and effect == 2)):
                impact_cues.add(impact)
            if effect != last_effect:
                if effect in (0x11, 0x12, 0x13):
                    roll_cues.append((199 - roll, effect))
                if effect == 5:
                    bonus_cues.append(lap)
            last_effect = effect
            if ranked_state and ranked_state[6]:
                assert (lap, place) == (ranked_state[2], ranked_state[4]), ranked_state
                assert clock in (ranked_state[5], max(0, ranked_state[5] - 47)), (clock, ranked_state)
            # Allow the peak of the denser front-traffic route while keeping
            # every chase update below 9% of the 280,896-cycle frame budget.
            assert 1 <= place <= 33 and peak < (45000 if timeout else 35000), (place, peak)
            ranked_state = (screen, roll, lap, speed, place, clock, finished, timeout, visible, peak)
            state = (screen,)
            if screen == 6 and podium is None:
                podium = read_symbol(memory, elf, "native_standings", "<4HBB")
                board_phase = (distance >> 6) % 6
                board_random, = read_symbol(memory, elf, "native_grid", "<36xH")
            if screen == 8:
                no, = read_symbol(memory, elf, "native_retry_no", "<B")
                assert read_symbol(memory, elf, "native_options", "<4B") == (0, 0, 0, 0)
                state = (screen, no)
        elif ranked_start:
            screen, = read_symbol(memory, elf, "native_screen", "<B")
            roll, = read_symbol(memory, elf, "native_roll", "<B")
            distance, speed, _, _, _, _ = traffic_state(memory, elf)
            settings = read_symbol(memory, elf, "native_options", "<4B")
            effect, = read_symbol(memory, elf, "native_audio_effect", "<B")
            if effect != retry_audio and effect in (0x11, 0x12, 0x13):
                retry_cues.append((207 - roll, effect))
            retry_audio = effect
            retry_run = (screen, roll, distance, speed, settings[1])
            state = (screen,)
        else:
            probe(frame, memory)
        if state[0] == 5 and result is None:
            result = read_symbol(memory, elf, "native_trial_result", "<5HB")

    def ranked_picture(_frame, video):
        nonlocal rolling_updates, rolling_crc
        if compare_frame:
            compare_frame(_frame, video)
        if ranked_state and ranked_state[1]:
            digest = zlib.crc32(video[2])
            rolling_updates += rolling_crc is not None and digest != rolling_crc
            rolling_crc = digest

    def ranked_sound(chunk):
        if last_effect in (2, 4, 5, 0x11, 0x12, 0x13):
            level = max(map(abs, array("h", chunk)), default=0)
            cue_peaks[last_effect] = max(level, cue_peaks.get(last_effect, 0))

    captures = None
    if output is not None:
        captures = output / ("timeout" if expect_timeout else ("championship", "easy", "hard")[difficulty])
        captures.mkdir(exist_ok=True)
    run(image, tape(), captures, probe=results_probe, video_probe=ranked_picture, audio_probe=ranked_sound)
    if "rival_art" in elf:
        assert len(departure_steps) >= 4, departure_steps
    assert len(wall_stops) == 14, wall_stops
    driving_periods = finished_at[1] - 141
    assert abs(driving_periods - 5377) <= 270, finished_at
    recorded_ticks = trial_clock // 141
    assert abs(recorded_ticks - 1692) <= 40, recorded_ticks
    player, first, second, third, cutoff, rank = result
    assert player == recorded_ticks and 3 < rank < 33, result
    spacing = third - second
    assert second - first == 2 * spacing and cutoff == first + spacing * 42, result
    previous = first + spacing * ((rank - 2) + (rank // 3))
    next_time = first + spacing * ((rank - 1) + ((rank + 1) // 3))
    assert previous < player <= next_time, result
    assert roll_cues == [(0, 0x11), (146, 0x12), (170, 0x13)], roll_cues
    assert all(cue_peaks.get(effect, 0) > 96 for _, effect in roll_cues), cue_peaks
    if not expect_timeout and difficulty != 1:
        assert retry_cues == [(0, 0x11), (149, 0x12), (173, 0x13)], retry_cues
    race_time, first, second, third, place, retired = podium
    assert (place, retired) == (ranked_state[4], expect_timeout), podium
    if expect_timeout:
        assert not bonuses, bonuses
        assert retirement_poses == set(range(1, 11)), retirement_poses
        lap_time = 800 + ((board_random >> 8) & 127)
        estimate = ranked_target * lap_time + (board_random & 255)
        spacing = lap_time & 255
        assert (first, second, third) == (estimate, estimate + spacing, estimate + 3 * spacing), podium
        periods = ranked_finish - ranked_start
        assert abs(periods - 29408) < 450, periods
        print(f"Ranked timeout: retired on lap 1 after {periods} periods, then standings")
    else:
        print(f"Time-trial replay: {len(wall_stops)} stops, lap 5 reached after {driving_periods} periods from 60 mph, "
              f"time {recorded_ticks / 20:.2f} s, rank {rank}")
        assert bonuses == bonus_cues == list(range(4, ranked_target - 1, 4)), (bonuses, bonus_cues)
        assert damage_stops >= 11, damage_stops
        assert cue_peaks.get(5, 0) > 96, cue_peaks
        assert impact_cues == set(ranked_impacts) & {2, 7}, (ranked_impacts, impact_cues)
        assert all(cue_peaks.get({2: 4, 7: 2}[impact], 0) > 96 for impact in impact_cues), cue_peaks
        assert rolling_updates >= 125 and ranked_state[4] > rank, (rolling_updates, ranked_state)
        step = (168, 36, 116, 36, 188, 36)[board_phase]
        assert (first, second, third) == (race_time - 5 * step, race_time - 3 * step, race_time - step), podium
        print(f"Ranked race: rolling start through lap {ranked_target} and standings, place {ranked_state[4]}, "
              f"{damage_stops} wall stops, {ranked_finish - ranked_start} periods, "
              f"{rolling_updates} rolling image changes, worst update {ranked_state[-1]} GBA cycles, "
              f"opponent impacts {ranked_impacts}")


def test_ranked_contact_order(image, elf):
    launch = AT_LAUNCH + ["5700 input A", "76 input", "76 input A", "312 input"]
    start = READY_FRAME + 6164
    track = 0x12000
    cases = [
        ((14, 1), (8, 0), 0b11, (1, 162, 0, 0)),
        ((1, 14), (8, 0), 0b11, (1, 162, 0, 0)),
        ((1, 14), (18, 0), 0b11, (1, 0, 146, 2)),
        ((14, 1), (18, 0), 0b01, (0, 226, 0, 0)),
    ]

    for gaps, lanes, active, expected in cases:
        def probe(frame, memory):
            if frame == start:
                assert read_symbol(memory, elf, "native_ranked_mode", "<B") == (1,)
                records = [(track + gap, lane, 120) for i, (gap, lane) in enumerate(zip(gaps, lanes))
                           if active & (1 << i)]
                setup_traffic(memory, elf, track, records, speed=226)
            elif frame == start + 1:
                _, speed, _, contacts, _, _ = traffic_state(memory, elf)
                hold, impact = read_symbol(memory, elf, "native_race", "<22xBB")
                assert (contacts, speed, hold, impact) == expected, (contacts, speed, hold, impact)

        run(image, launch + ["1 input A"], probe=probe)
    print("Ranked contact: the first eligible slot determines the impact")
    if "indy_player_bounds" not in elf:
        return

    def stored_probe(frame, memory):
        stage = frame - start
        if stage == 0:
            records = [(track - 160, 10, 120), (track - 160, 0, 120)]
            setup_traffic(memory, elf, track, records, speed=226, lateral=12)
            write_symbol(memory, elf, "native_grid", bytes((58,)), 6)
            write_symbol(memory, elf, "native_cockpit", b"\x01")
            write_symbol(memory, elf, "native_grid", b"\x05", 90)
            set_traffic_timer(memory, elf, 245760, rearm=90000, ticks=0, ready=1500)
        elif stage == 1:
            assert read_symbol(memory, elf, "native_grid", "<72x8B") == (134, 90, 66, 68, 53, 90, 104, 58)
            assert read_symbol(memory, elf, "native_grid", "<88xB") == (1,)
            setup_traffic(memory, elf, track, speed=226)
            set_traffic_timer(memory, elf, 245760, ticks=0)
        elif stage == 2:
            assert read_symbol(memory, elf, "native_grid", "<88xB") == (1,)
            records = [EMPTY_RECORD, (track - 160, 0, 120)]
            setup_traffic(memory, elf, track, records, speed=226, lateral=12)
            write_symbol(memory, elf, "native_grid", b"\x05", 90)
            set_traffic_timer(memory, elf, 245760, rearm=90000, ticks=0, ready=1500)
        elif stage == 3:
            assert read_symbol(memory, elf, "native_grid", "<88xB") == (4,)

    run(image, launch + ["3 input A"], probe=stored_probe)
    print("Stored contact: the first overlap retains priority until the next ready depth pass")


def test_ranked_road_phase(image, elf, scheduled_throttle=False):
    if "indy_grid_road_advance" not in elf:
        return
    # High-speed pass before draw and two after rearm, low-speed page
    # carry, and a brake decrement above the cartridge's 64 mph gate.
    carry_phase = (0, 0) if scheduled_throttle else (0, 5)
    cases = ((226, 0x12000, 50000, 0, (2, 0)),
             (120, 0x120fe, 90000, 0, carry_phase),
             (75, 0x12000, 90000, 4, carry_phase))

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if 0 < stage <= len(cases):
            assert read_symbol(memory, elf, "native_grid", "<90xBB") == cases[stage - 1][4]
        if 0 <= stage < len(cases):
            speed, position, rearm, brake, _ = cases[stage]
            setup_traffic(memory, elf, position, speed=speed)
            write_symbol(memory, elf, "native_grid", b"\x05", 90)
            write_symbol(memory, elf, "native_race", bytes((brake,)), 8)
            set_traffic_timer(memory, elf, 245760, rearm=rearm, ticks=0, ready=1500)

    run(image, RANKED_LAUNCH + ["2 input A", "1 input B"], probe=probe)
    print("Ranked road phase: draw latch, subsequent passes, page carry and brake decrement")


def test_ranked_contact_thresholds(image, elf):
    track = 0x1004d
    cases = (
        (64, 0, 32, (0, 1, 0, 0, 0)),
        (65, 0, 32, (1, 1, 0, 0, 0)),
        (100, 0, 32, (36, 1, 0, 0, 0)),
        (101, 0, 32, (101, 1, 18, 6, 1)),
        (200, 0, 32, (200, 1, 18, 6, 1)),
        (201, 0, 32, (0, 1, 146, 2, 3)),
        (201, 8, 32, (137, 1, 0, 0, 0)),
        (201, 10, 32, (201, 0, 0, 0, 0)),
        (201, 8, 0, (0, 1, 146, 2, 3)),
    )
    for speed, lane, nominal, expected in cases:
        def probe(frame, memory):
            if frame == RANKED_READY:
                setup_traffic(memory, elf, track, [(track + 1, lane, nominal)], speed=speed)
            elif frame == RANKED_READY + 1:
                _, result_speed, _, contacts, _, _ = traffic_state(memory, elf)
                hold, impact = read_symbol(memory, elf, "native_race", "<22xBB")
                damage, = read_symbol(memory, elf, "native_damage", "<B")
                actual = (result_speed, contacts, hold, impact, damage)
                assert actual == expected, (speed, lane, actual, expected)
                if nominal == 0:
                    assert active_records(memory, elf)[0][0] == track + 1 - 36

        run(image, RANKED_LAUNCH + ["1 input"], probe=probe)
    print("Ranked ordinary impacts: 64/65, 100/101 and 200/201 mph boundaries, edge impact and miss")


def test_ranked_timer_order(image, elf):
    if "indy_grid_roll_clock" not in elf:
        return
    # Tick timing, pending rearm, next draw check, pending rear check, ticks, PCM, and rear count.
    cases = (
        (dict(tick=82334), (47, 0, 856, 0, 1, 0, 0)),
        (dict(tick=1550), (165023, 3510, 0, 0, 0, 0, 1)),
        (dict(tick=3000), (166473, 3510, 0, 0, 0, 0, 0)),
        (dict(tick=82200, draw=357), (245673, 84010, 0, 539, 0, 0, 0)),
        (None, (163386, 1723, 0, 0, 0, 0, 1)),
        (dict(tick=2000, ticks=0, rearm=1999), (165473, 0, 1355, 0, 1, 0, 0)),
        (dict(tick=2000, ticks=0, rearm=2001), (165473, 0, 1357, 0, 2, 0, 0)),
        (dict(tick=52920, ticks=2, pcm=True), (237201, 0, 856, 0, 1, 0, 0)),
    )
    direction_after = (0, 255, 255, 0, 255, 0, 0, 0)
    pending_after = (0, 0, 0, 4010, 0, 0, 0, 0)
    measured = (
        cases[0][1], (165023, 110, 0, 0, 0, 0, 1), (166473, 110, 0, 0, 0, 0, 0),
        (245673, 80610, 0, 539, 0, 0, 0), (163386, 0, 21123, 0, 2, 0, 1),
        (165473, 0, 2670, 0, 1, 0, 0), (165473, 0, 2672, 0, 2, 0, 0), cases[7][1],
    )

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if not 0 <= stage <= len(cases):
            return
        if stage:
            rear, = read_symbol(memory, elf, "native_grid", "<45xB")
            timer = read_symbol(memory, elf, "native_grid", "<52xIIIH2xBB")
            expected = measured[stage - 1] if "advance_traffic_mixes" in elf else cases[stage - 1][1]
            assert (*timer, rear) == expected, (stage, timer, rear)
            if "advance_traffic_mixes" in elf:
                assert read_symbol(memory, elf, "native_grid", "<44xB") == (direction_after[stage - 1],)
                assert read_symbol(memory, elf, "native_grid", "<66xH") == (pending_after[stage - 1],)
        if stage < len(cases) and cases[stage][0] is not None:
            setup_traffic(memory, elf, 0x1004d)
            set_traffic_timer(memory, elf, **cases[stage][0])

    run(image, RANKED_LAUNCH + [f"{len(cases)} input"], probe=probe)
    print("Ranked timer order: expiry window, cross-frame check, rearm order and PCM divider retention")

    if "advance_traffic_mixes" not in elf:
        return

    def pcm_probe(frame, memory):
        if frame == RANKED_READY - 1:
            write_symbol(memory, elf, "pending_effect", struct.pack("<I", 5))
        elif frame == RANKED_READY:
            assert read_symbol(memory, elf, "native_audio_effect", "<B") == (5,)
            setup_traffic(memory, elf, 0x1004d, speed=226)
            set_traffic_timer(memory, elf, 249600, rearm=82280, ticks=0, pcm=True)
        elif frame == RANKED_READY + 1:
            timer = read_symbol(memory, elf, "native_grid", "<52xIII4xBB")
            assert timer == (167313, 0, 67493, 2, 1), timer

    run(image, RANKED_LAUNCH + ["1 input"], probe=pcm_probe)
    print("Ranked timer order: a PCM draw check can remain more than 65,535 cycles after rearm")


def test_ordered_traffic_mixer(image, elf):
    if "advance_traffic_mixes" not in elf:
        return
    expected = None

    def probe(frame, memory):
        nonlocal expected
        stage = frame - RANKED_READY
        if not 0 <= stage <= 2:
            return
        clock, = read_symbol(memory, elf, "native_traffic_clock", "<H")
        if stage:
            seed, rear, clock_at_entry = expected
            assert clock == clock_at_entry
            assert read_symbol(memory, elf, "native_grid", "<36xH7xB") == (seed, rear)
        if stage == 2:
            return

        def step(state):
            low, high = mix(((state & 255) + 1) & 255, state >> 8, clock >> 8, clock & 255, 0, False)
            return low | (high << 8)

        # The seed passes the rear gate before the first mixer call and
        # fails it after that call. Both timelines execute 19 mixer calls.
        seed = next(value for value in range(0x6000, 0x60a1) if step(value) & 255 > 0xa0)
        setup_traffic(memory, elf, 0x1004d, random=seed)
        set_traffic_timer(memory, elf, 245760, draw=1500, rear=1000 if stage == 0 else 2000, ticks=2)
        for _ in range(19):
            seed = step(seed)
        expected = seed, int(stage == 0), clock

    run(image, RANKED_LAUNCH + ["2 input"], probe=probe)
    print("Ranked mixer order: the rear gate samples the state of the preceding pass")


def test_ordered_traffic_direction(image, elf):
    if "advance_traffic_mixes" not in elf:
        return
    expected = (0x509c, 2)
    entry_clock = None

    def probe(frame, memory):
        nonlocal expected, entry_clock
        stage = frame - RANKED_READY
        if not 0 <= stage <= 3:
            return
        clock, = read_symbol(memory, elf, "native_traffic_clock", "<H")
        if stage == 0:
            entry_clock = clock
        else:
            assert clock == entry_clock
            assert read_symbol(memory, elf, "native_grid", "<36xH6xB") == expected
        if stage == 3:
            return
        if stage <= 1:
            setup_traffic(memory, elf, 0x1004d, random=expected[0], review=1, ea=2)
        if stage == 1:
            set_traffic_timer(memory, elf, 1600)

        # The review alone leaves EA unchanged. At the ready draw, two
        # preceding passes use the old direction. After rearm, all 14
        # completed passes in the next period use the new direction.
        seed, ea = expected
        reverse = bool(ea & 2)
        for _ in range((1, 2, 14)[stage]):
            f0 = ((seed & 255) + (-1 if reverse else 1)) & 255
            low, high = mix(f0, seed >> 8, clock >> 8, clock & 255, 0, reverse)
            seed = low | (high << 8)
        expected = seed, 1 if stage >= 1 else 2

    run(image, RANKED_LAUNCH + ["3 input"], probe=probe)
    print("Ranked mixer direction: pending draw separates old and new rotations")


def test_qualifying_mixer_carry(image, elf):
    if "indy_grid_trial_clock" not in elf:
        return
    seeds = set()
    sentinel = (0x1234, 3)
    phase_model = "indy_grid_road_advance" in elf
    wrote_seed = entered_ranked = False

    def probe(frame, memory):
        nonlocal wrote_seed, entered_ranked
        if entered_ranked:
            return
        screen, = read_symbol(memory, elf, "native_screen", "<B")
        ranked, = read_symbol(memory, elf, "native_ranked_mode", "<B")
        seed, direction = read_symbol(memory, elf, "native_grid", "<36xH6xB")
        if screen == 3 and not ranked:
            seeds.add(seed)
        if frame == RANKED_READY - 327:
            assert screen == 5 and not ranked
            write_symbol(memory, elf, "native_grid", b"\x99", 44)
            pcm, = read_symbol(memory, elf, "native_audio_effect", "<B")
            set_traffic_timer(memory, elf, 245760, rearm=79999, ticks=0, pcm=bool(pcm))
        elif frame == RANKED_READY - 326:
            assert direction == 2
        if frame == RANKED_READY - 313:
            assert screen == 5 and not ranked
            write_symbol(memory, elf, "native_grid", struct.pack("<H", sentinel[0]), 36)
            write_symbol(memory, elf, "native_grid", bytes([sentinel[1]]), 44)
            pcm, = read_symbol(memory, elf, "native_audio_effect", "<B")
            set_traffic_timer(memory, elf, 245760, rearm=79999, ticks=0, pcm=bool(pcm))
            if phase_model:
                write_symbol(memory, elf, "native_grid", b"\x05", 90)
            wrote_seed = True
        if ranked:
            assert wrote_seed and (seed, direction) == sentinel, (frame, seed, direction)
            if phase_model:
                assert read_symbol(memory, elf, "native_grid", "<90xB") == (5,)
            entered_ranked = True

    run(image, RANKED_LAUNCH, probe=probe)
    assert entered_ranked and len(seeds) > 1
    print("Qualifying mixer: live state carries through the results screen into ranked racing")


def test_qualifying_mixer_catch_up(image, elf):
    if "native_trial_complete_peak" not in elf:
        return
    snapshots = []
    grid_size = 92 if "indy_grid_road_advance" in elf else 72
    for catch_up in (False, True):
        start = None
        final_frame = READY_FRAME + (1 if catch_up else 7)

        def probe(frame, memory):
            nonlocal start
            if frame == READY_FRAME:
                assert read_symbol(memory, elf, "native_audio_effect", "<B") == (0,)
                start = tuple(read_symbol(memory, elf, name, "<I")[0]
                              for name in ("native_steps", "native_frames"))
                write_symbol(memory, elf, "native_race", bytes(2), 4)
                write_symbol(memory, elf, "native_grid", b"\x99", 44)
                write_symbol(memory, elf, "native_traffic_clock", struct.pack("<H", 0x1234))
                write_symbol(memory, elf, "traffic_clock_phase", bytes(4))
                if catch_up:
                    sequence, = read_symbol(memory, elf, "indy_vblank_frame", "<I")
                    sample = struct.pack("<I", (0x1234 << 16) | 1)
                    for index in range(1, 7):
                        write_symbol(memory, elf, "indy_vblank_samples", sample, (sequence + index) % 8 * 4)
                    write_symbol(memory, elf, "indy_vblank_frame", struct.pack("<I", sequence + 6))
            elif frame == final_frame:
                now = tuple(read_symbol(memory, elf, name, "<I")[0]
                            for name in ("native_steps", "native_frames"))
                assert now == (start[0] + 7, start[1] + (1 if catch_up else 7)), (start, now)
                assert read_symbol(memory, elf, "native_race", "<4xH")[0] > 0
                snapshots.append(tuple(read_symbol(memory, elf, name, layout) for name, layout in (
                    ("native_race", "<28s"), ("native_grid", f"<{grid_size}s"), ("native_trial_clock", "<I"))))

        run(image, AT_LAUNCH + ["1 input A" if catch_up else "7 input A"], probe=probe)

    assert len(snapshots) == 2 and snapshots[0] == snapshots[1]
    print("Qualifying mixer catch-up: seven deferred steps match uninterrupted acceleration from zero")


def test_ranked_frame_budget(image, elf, projection=False):
    course_offset = elf["assets"] - 0x08000000 + 32
    course = image[course_offset:course_offset + 256]
    bend = next(i for i in range(255) if course[i] == course[i + 1] == 8)
    track = 0x10000 + bend * 256
    # Resume into the cockpit and vary the wheel, tread and camera while
    # keeping three active opponent OBJs on a tight bend.
    cases = [(left, pressure) for pressure in (4, 16, 32, 48) for left in (True, False)] * 2
    sampled = 0
    peak = latest_audio = audible = 0
    previous = None
    previous_poses = None
    rendered_poses = set()
    projected = 0
    prior_rail = None
    steady_peak = 0
    check_bounds = projection and "indy_rival_bounds" in elf

    def probe(frame, memory):
        nonlocal sampled, peak, latest_audio, previous, previous_poses, projected, prior_rail, steady_peak
        stage = frame - RANKED_READY - 3
        if stage == -1:
            assert read_symbol(memory, elf, "native_screen", "<B") == (4,)
            write_symbol(memory, elf, "native_race", b"\x01", 19)
            write_symbol(memory, elf, "native_cockpit", b"\x01")
        if stage >= 0:
            rail, = read_symbol(memory, elf, "rail_variant", "<I")
            steps, = read_symbol(memory, elf, "native_steps", "<I")
            frames, = read_symbol(memory, elf, "native_frames", "<I")
            poses = read_symbol(memory, elf, "cockpit_in_vram", "<2B")
            if stage:
                sampled += 1
                assert (steps, frames) == (previous[0] + 1, previous[1] + 1), (stage, steps, frames)
                assert read_symbol(memory, elf, "native_audio_effect", "<B") == (5,)
                assert read_symbol(memory, elf, "native_screen", "<B") == (3,)
                oam = ctypes.string_at(memory[0x07000000], 36 * 8)
                rivals = tuple(struct.unpack_from("<H", oam, i * 8)[0] for i in (20, 34, 35))
                if "native_menu_stage_peak" in elf and "apply_stored_contact" in elf:
                    assert assert_ranked_objects(memory, elf, image) >= 2
                else:
                    assert all((attr & 0x300) == 0x300 for attr in rivals), (stage, rivals)
                dma, = struct.unpack("<H", ctypes.string_at(memory[0x04000000] + 0xba, 2))
                assert dma & 0xf000 == 0xa000, (stage, dma)
                if check_bounds:
                    bounds = read_symbol(memory, elf, "native_grid", "<72x3I")
                    assert all(bound != 0xffffffff for bound in bounds), (stage, bounds)
                    assert read_symbol(memory, elf, "native_grid", "<84x4B") == (64, 124, 136, 160)
                    projected += sum(bool(bound >> 16) for bound in bounds)
                changed = [pose for old, pose in zip(previous_poses, poses) if old != pose]
                assert len(changed) == 1 and changed[0] != 0, (stage, previous_poses, poses)
                rendered_poses.add(changed[0])
                cycles, = read_symbol(memory, elf, "native_render_peak", "<I")
                peak = max(peak, cycles)
                if rail == prior_rail:
                    steady_peak = max(steady_peak, cycles)
                latest_audio = max(latest_audio, read_symbol(memory, elf, "native_audio_publish_line", "<H")[0])
            previous, previous_poses = (steps, frames), poses
            prior_rail = rail
            if stage == len(cases):
                return
            left, pressure = cases[stage]
            player = track + (stage & 1) * 128
            records = [(player + gap, lane, speed) for gap, lane, speed in (
                (250, -18, 110), (1200, 5, 160), (4256, 22, 200))]
            setup_traffic(memory, elf, player, records, speed=226, lateral=-24 + stage % 4 * 16)
            if projection:
                if check_bounds:
                    write_symbol(memory, elf, "native_grid", b"\xff" * 12, 72)
                set_traffic_timer(memory, elf, 249600, rearm=90000, ticks=0, pcm=True, ready=1500)
            elif "advance_traffic_mixes" in elf:
                set_traffic_timer(memory, elf, 249600, ticks=2, pcm=True)
            write_symbol(memory, elf, "native_race", bytes((pressure, 0) if left else (0, pressure)), 25)
            if stage == 0:
                write_symbol(memory, elf, "pending_effect", struct.pack("<I", 5))
            write_symbol(memory, elf, "native_render_peak", bytes(4))
            write_symbol(memory, elf, "native_audio_publish_line", bytes(2))

    def sound(chunk):
        nonlocal audible
        if sampled:
            audible = max(audible, max(map(abs, array("h", chunk)), default=0))

    tape = RANKED_LAUNCH + ["1 input START", "1 input", "1 input START"]
    tape += ["1 input A LEFT" if left else "1 input A RIGHT" for left, _ in cases]
    run(image, tape, probe=probe, audio_probe=sound)
    assert sampled == len(cases) and rendered_poses == set(range(1, 9)) and audible > 96
    budget = 28000 if projection else 24000
    upload_budget = 44000 if "rival_art" in elf else 35000
    assert 160 <= latest_audio < 192 and 0 < steady_peak < budget and peak < upload_budget, (
        latest_audio, steady_peak, peak)
    if check_bounds:
        assert projected
    detail = " and a ready depth pass" if projection else ""
    print(f"Ranked cockpit stress: {sampled} frames with three rivals, PCM and wheel uploads{detail}, "
          f"peak {peak} cycles, audio by line {latest_audio}")


def test_ranked_catch_up(image, elf, finish_cue=False, manual=False):
    course_offset = elf["assets"] - 0x08000000 + 32
    course = image[course_offset:course_offset + 256]
    bend = next(i for i in range(254) if course[i:i + 3] == bytes((8, 8, 8)))
    player = 0x10000 + bend * 256
    records = [(player + gap, lane, speed) for gap, lane, speed in (
        (1500, -18, 110), (2300, 5, 160), (3250, 22, 200))]
    grid_size = 72 if "indy_grid_roll_clock" in elf else 48
    if "indy_player_bounds" in elf:
        grid_size = 92 if "indy_grid_road_advance" in elf else 90
    snapshots = []
    catch_up_cost = audio_line = 0

    for catch_up in (False, True):
        start_steps = start_frames = 0
        actions = ["1 input A RIGHT"] if catch_up else ["5 input A LEFT", "2 input A RIGHT"]
        final_frame = RANKED_READY + (1 if catch_up else 7)

        def probe(frame, memory):
            nonlocal start_steps, start_frames, catch_up_cost, audio_line
            if frame == RANKED_READY - 1:
                write_symbol(memory, elf, "pending_effect", struct.pack("<I", 5))
            if frame == RANKED_READY:
                start_steps, = read_symbol(memory, elf, "native_steps", "<I")
                start_frames, = read_symbol(memory, elf, "native_frames", "<I")
                setup_traffic(memory, elf, player, records, speed=226, review=1 if finish_cue else 2)
                write_symbol(memory, elf, "native_race", b"\x01", 19)
                write_symbol(memory, elf, "native_cockpit", b"\x01")
                if manual:
                    write_symbol(memory, elf, "native_manual", b"\x01")
                    write_symbol(memory, elf, "native_gear", b"\x05")
                    write_symbol(memory, elf, "native_race", b"\xf0", 31)
                write_symbol(memory, elf, "native_traffic_clock", struct.pack("<H", 0x1234))
                write_symbol(memory, elf, "traffic_clock_phase", bytes(4))
                write_symbol(memory, elf, "native_render_peak", bytes(4))
                write_symbol(memory, elf, "native_audio_publish_line", bytes(2))
                if catch_up:
                    # Insert six VBlank samples before the next real interrupt.
                    sequence, = read_symbol(memory, elf, "indy_vblank_frame", "<I")
                    for index, keys in enumerate((0x21, 0x21, 0x21, 0x21, 0x21, 0x11), 1):
                        slot = (sequence + index) % 8
                        write_symbol(memory, elf, "indy_vblank_samples",
                                     struct.pack("<I", (0x1234 << 16) | 0x400 | keys), slot * 4)
                    write_symbol(memory, elf, "indy_vblank_frame", struct.pack("<I", sequence + 6))
            if finish_cue and frame == final_frame - 1:
                # End the cue before the final sample in both timelines.
                assert read_symbol(memory, elf, "native_audio_effect", "<B") == (5,)
                write_symbol(memory, elf, "native_audio_effect", b"\x00")
            if frame == final_frame:
                steps, = read_symbol(memory, elf, "native_steps", "<I")
                frames, = read_symbol(memory, elf, "native_frames", "<I")
                assert (steps - start_steps, frames - start_frames) == (7, 1 if catch_up else 7)
                assert read_symbol(memory, elf, "native_audio_effect", "<B") == (0 if finish_cue else 5,)
                oam = memory[0x07000000]
                opponents = [struct.unpack("<H", ctypes.string_at(oam + index * 8, 2))[0]
                             for index in (20, 34, 35)]
                if "native_menu_stage_peak" in elf and "apply_stored_contact" in elf:
                    assert assert_ranked_objects(memory, elf, image) >= 2
                else:
                    assert all((attr & 0x300) == 0x300 for attr in opponents), opponents
                snapshots.append((
                    read_symbol(memory, elf, "native_race", "<IHh17xBBb"),
                    read_symbol(memory, elf, "native_grid", f"<{grid_size}s"),
                    read_symbol(memory, elf, "native_race", "<31xB") if manual else (),
                ))
                if catch_up:
                    catch_up_cost, = read_symbol(memory, elf, "native_render_peak", "<I")
                    audio_line, = read_symbol(memory, elf, "native_audio_publish_line", "<H")

        run(image, RANKED_LAUNCH + actions, probe=probe)

    assert len(snapshots) == 2 and snapshots[0] == snapshots[1], snapshots
    # Sound must reach the line-192 latch. The complete affine and rail
    # update also has a tighter budget than the 83,776-cycle VBlank window.
    complete_budget = 65000 if "rival_art" in elf else 60000
    assert 160 <= audio_line < 192 and 0 < catch_up_cost < complete_budget, (audio_line, catch_up_cost)
    cue = "with a PCM transition" if finish_cue else "with active PCM"
    transmission = "manual" if manual else "automatic"
    print(f"Ranked {transmission} catch-up {cue}: seven input steps and one presentation, peak {catch_up_cost} cycles, "
          f"audio by line {audio_line}")


def test_ranked_short_impact(image, elf):
    launch = AT_LAUNCH + ["5700 input A", "76 input", "76 input A", "312 input"]
    start = READY_FRAME + 6164
    track = 0x10373  # The clock byte would reject a hazard here. An ordinary hit must still interrupt.
    hit_position = track + 60
    noise_states = set()
    impact_samples = []
    period = -1

    def probe(frame, memory):
        nonlocal period
        stage = frame - start
        period = stage
        if stage < 0:
            return
        if not stage:
            setup_traffic(memory, elf, track, [(track + 1, 0, 120)], speed=160)
            return

        position, speed, _, contacts, _, _ = traffic_state(memory, elf)
        hold, impact = read_symbol(memory, elf, "native_race", "<22xBB")
        assert contacts == 1 and read_symbol(memory, elf, "native_damage", "<B") == (1,)
        if stage <= 18:
            assert (position, speed, hold, impact) == (hit_position, 160, 19 - stage, 6)
            assert read_symbol(memory, elf, "pitch_index", "<I") == (57,)
            assert read_symbol(memory, elf, "native_audio_effect", "<B") == (0,)
            noise_states.add(read_symbol(memory, elf, "impact_noise_lfsr", "<I")[0])
        else:
            assert position > hit_position and (hold, impact) == (0, 0)
            assert 0 < read_symbol(memory, elf, "pitch_index", "<I")[0] < 57

    def sound(chunk):
        if 2 <= period <= 16:
            impact_samples.extend(array("h", chunk))

    run(image, launch + ["19 input A"], probe=probe, audio_probe=sound)
    assert len(noise_states) == 18 and 0x89abcdef not in noise_states
    assert impact_samples and max(map(abs, impact_samples)) > 96
    print("Ranked short impact: 18 periods, synthesized rasp, one damage point and immediate resumption")


def test_ranked_hazard_contact(image, elf):
    launch = AT_LAUNCH + ["5700 input A", "76 input", "76 input A", "312 input"]
    start = READY_FRAME + 6164
    track = 0x1004d
    cases = [(1, 0x413e, 0x6000, 0, 0), (1, 0x31fe, 0x6106, 58, 7),
             (1, 0x5600, 0xaf1e, 58, 7), (1, 0x463e, 0xb000, 18, 6),
             (2, 0x7afe, 0x6000, 0, 0), (2, 0x3b00, 0x6106, 58, 7),
             (2, 0x4efe, 0xb000, 58, 7), (2, 0x0f00, 0xb106, 18, 6)]
    for kind, seed, expected_random, duration, mode in cases:
        def probe(frame, memory):
            stage = frame - start
            if stage == 0:
                setup_traffic(memory, elf, track, [(track + 15, 0, kind)], speed=160, random=seed)
            elif 1 <= stage <= max(1, duration):
                position, speed, _, contacts, _, _ = traffic_state(memory, elf)
                hold, impact = read_symbol(memory, elf, "native_race", "<22xBB")
                assert (position, speed, contacts) == (track + 60, 160, int(bool(duration)))
                assert (hold, impact) == (max(0, duration + 1 - stage), mode)
                assert read_symbol(memory, elf, "native_damage", "<B") == (int(bool(duration)),)
                if stage == 1:
                    assert read_symbol(memory, elf, "native_grid", "<36xH") == (expected_random,)
            elif stage == duration + 1:
                assert read_symbol(memory, elf, "native_race", "<22xBB") == (0, 0)

        run(image, launch + [f"{duration + 1} input A"], probe=probe)

    obstacle = (track + 1, 0, 2)
    rival = (track + 15, 0, 120)
    for records, expected in (((obstacle, rival), (0, 0, 0)), ((rival, obstacle), (1, 18, 6))):
        def probe(frame, memory):
            if frame == start:
                setup_traffic(memory, elf, track, records, speed=160, random=0x7afe)
            elif frame == start + 1:
                contacts = traffic_state(memory, elf)[3]
                hold, impact = read_symbol(memory, elf, "native_race", "<22xBB")
                assert (contacts, hold, impact) == expected, (records, contacts, hold, impact)

        run(image, launch + ["1 input A"], probe=probe)
    print("Ranked hazard impacts: type 1 draws again, both types use the exact 60/B0 boundaries")


def test_ranked_hazard_latch(image, elf):
    track = 0x1004d
    cases = (
        ([(track + 15, 0, 2)], 0x7afe, 0, 2, (0, 0, 0, 1)),
        ([(track - 1, 0, 2), (track + 15, 0, 2)], 0x3b00, 1, 2, (0, 0, 0, 1)),
        ([(track - 0x300, 0, 4), (track + 15, 0, 2)], 0x3b00, 1, 1, (0, 0, 0, 1)),
        ([(track - 0x300, 0, 2), (track + 15, 0, 2)], 0x3b00, 1, 1, (1, 58, 7, 1)),
    )

    def probe(frame, memory):
        stage = frame - RANKED_READY
        if 0 < stage <= len(cases):
            contacts = traffic_state(memory, elf)[3]
            hold, impact = read_symbol(memory, elf, "native_race", "<22xBB")
            latched, = read_symbol(memory, elf, "native_grid", "<48xB")
            actual = contacts, hold, impact, latched
            assert actual == cases[stage - 1][-1], (stage, actual)
        if 0 <= stage < len(cases):
            records, seed, latched, review, _ = cases[stage]
            setup_traffic(memory, elf, track, records, speed=160, random=seed, review=review,
                          hazard_latched=latched)

    run(image, RANKED_LAUNCH + [f"{len(cases)} input A"], probe=probe)
    print("Ranked hazard latch: a rejected contact blocks the next until a hazard clears")


def test_ranked_finish_place(image, elf):
    launch = AT_LAUNCH + ["5700 input A", "76 input", "76 input A", "312 input"]
    start = READY_FRAME + 6164
    line = 16 << 16
    # Both cars can cross on the same step, with either one reaching the
    # line first. Standings should use the place from the race HUD.
    for player_gap, rival_gap, expected in ((24, 23, 2), (24, 14, 1), (84, 67, 4), (24, -1, 3)):
        last = start + (372 if expected == 1 else 272)
        winner_pictures = set()

        def probe(frame, memory):
            if frame == start:
                assert read_symbol(memory, elf, "native_ranked_mode", "<B") == (1,)
                setup_traffic(memory, elf, line - player_gap, [(line - rival_gap, -18, 160)],
                              speed=226, place=expected)
                if "indy_traffic_idle" in elf:
                    # Give the scheduled path the same 12 passes as the fixed-step fixture.
                    set_traffic_timer(memory, elf, 245760, draw=14500, ticks=2)
                write_symbol(memory, elf, "native_ranked_elapsed", struct.pack("<I", 3700 * 141))
            elif frame == start + 1:
                assert read_symbol(memory, elf, "native_finished", "<B") == (1,)
                assert read_symbol(memory, elf, "native_race", "<I") == (line - player_gap + 84,)
                assert read_symbol(memory, elf, "native_grid", "<40xB") == (expected,)
            elif frame == start + 7:
                attr, = struct.unpack("<H", ctypes.string_at(memory[0x07000000] + 20 * 8, 2))
                if "rival_art" in elf:
                    assert attr & 0x300 == 0x300, hex(attr)
            elif frame == start + 197:
                assert read_symbol(memory, elf, "native_screen", "<B") == ((11 if expected == 1 else 3),)
            elif frame == last:
                assert read_symbol(memory, elf, "native_screen", "<B") == (6,)
                time, first, second, third, place, retired = read_symbol(memory, elf, "native_standings", "<4HBB")
                assert (place, retired) == (expected, 0)
                if place <= 3:
                    assert (first, second, third)[place - 1] == time

        def video(frame, snapshot):
            if expected == 1 and start + 198 <= frame < last:
                winner_pictures.add(zlib.crc32(snapshot[2]))

        run(image, launch + ["121 input A", f"{last - start - 121} input"], probe=probe, video_probe=video)
        if expected == 1:
            assert len(winner_pictures) >= 7, len(winner_pictures)
    print("Ranked finish: the car departs, first place plays the winner scene, and standings retain place")

    def cockpit_probe(frame, memory):
        stage = frame - start
        if stage == 0:
            setup_traffic(memory, elf, line - 24, speed=226, place=3)
            write_symbol(memory, elf, "native_cockpit", b"\x01")
            if "indy_traffic_idle" in elf:
                set_traffic_timer(memory, elf, 245760, draw=14500, ticks=2)
        elif stage == 1:
            assert read_symbol(memory, elf, "native_finish_frames", "<B") == (138,)
        elif stage in (6, 12, 19):
            pose, = read_symbol(memory, elf, "finish_art_on_screen", "<I")
            assert pose == {6: 11, 12: 12, 19: 0xffffffff}[stage], (stage, pose)

    run(image, launch + ["19 input A"], probe=cockpit_probe)


def test_disqualified(image, elf):
    def probe(frame, memory):
        stage = frame - READY_FRAME
        if stage == 0:
            write_symbol(memory, elf, "native_race", struct.pack("<IHh", 0x3ffff, 226 * 256, 0))
            write_symbol(memory, elf, "native_trial_clock", struct.pack("<I", 12000 * 141))
        elif stage == 197:
            assert read_symbol(memory, elf, "native_screen", "<B") == (5,)
            assert read_symbol(memory, elf, "native_trial_result", "<10xB")[0] > 33
        elif stage == 198:
            assert read_symbol(memory, elf, "native_screen", "<B") == (0,)

    run(image, AT_LAUNCH + ["121 input A", "76 input", "1 input A"], probe=probe)
    print("Disqualified trial: the result reports the elimination and A returns to the title")


def test_pause_resume(image, elf, scheduled=False):
    for ranked in (False, True):
        resume_periods = 4 if ranked and scheduled else 1
        launch = AT_LAUNCH + (["5700 input A", "76 input", "76 input A", "312 input"] if ranked else [])
        before_pause = sum(int(line.split()[0]) for line in launch) + 120
        samples = {}
        trial_grid = None

        def probe(frame, memory):
            nonlocal trial_grid
            period = frame - before_pause
            if period in (0, 1, 102, 103) or 104 <= period < 104 + resume_periods:
                screen, mode = (read_symbol(memory, elf, name, "<B")[0]
                                for name in ("native_screen", "native_ranked_mode"))
                race = read_symbol(memory, elf, "native_race", "<IHh")
                clock = read_symbol(memory, elf, "native_ranked_clock" if ranked else "native_trial_clock", "<I")[0]
                step = read_symbol(memory, elf, "native_steps", "<I")[0]
                oam = memory[0x07000000]
                hud = tuple(ctypes.string_at(oam + slot * 8, 6)
                            for slot in (*range(4, 7), 8, 9, *range(11, 16), *range(36, 46)))
                pause_title = struct.unpack("<H", ctypes.string_at(oam + 16 * 8, 2))[0]
                assert pause_title == (0x4010 if screen == 4 else 0x200), (screen, pause_title)
                samples[period] = (screen, mode, race, clock, step, hud)
            if ranked and period > 104 and trial_grid is None and (
                read_symbol(memory, elf, "native_screen", "<B") == (3,) and
                read_symbol(memory, elf, "native_ranked_mode", "<B") == (0,)
            ):
                oam = memory[0x07000000]
                trial_grid = tuple(struct.unpack("<H", ctypes.string_at(oam + slot * 8, 2))[0]
                                   for slot in range(36, 46))

        tape = launch + ["120 input A", "12 input START", "90 input", "1 input START LEFT A",
                         f"{resume_periods} input A"]
        if ranked:
            tape += ["1 input START", "1 input DOWN", "1 input A", "1 input"]
        run(image, tape, probe=probe)
        before, paused, held, resumed = (samples[n] for n in (0, 1, 102, 103))
        assert before[:2] == (3, ranked) and paused[0] == 4, samples
        assert paused == held and before == resumed and before[1:] == paused[1:], samples
        previous = resumed
        for period in range(104, 104 + resume_periods):
            driving = samples[period]
            assert driving[:2] == (3, ranked), driving[:5]
            assert driving[3] < previous[3] if ranked else driving[3] > previous[3], driving[:5]
            assert driving[4] == previous[4] + 1, driving[:5]
            assert driving[2][0] >= previous[2][0], driving[:5]
            previous = driving
        # A ranked draw in progress can delay the next cartridge motion pass.
        assert previous[2][0] > resumed[2][0], (resumed[:5], previous[:5])
        if ranked:
            assert tuple(struct.unpack_from("<H", entry)[0] for entry in before[5][-10:]) == (
                (0x8000,) * 5 + (0x200,) * 5), before
            assert trial_grid == (0x200,) * 10, trial_grid
    print("Pause and resume: both race modes present the frozen state before the next simulation step")


def test_pause_during_wall_crash(image, elf):
    state = None
    frame = 0
    pause_at = None
    restarted = False
    fresh_objects = None
    samples = {}
    pictures = {}
    scenery = {}

    def probe(period, memory):
        nonlocal state, frame, fresh_objects
        frame = period
        state = traffic_state(memory, elf)
        if pause_at is None:
            return
        offset = frame - pause_at
        if offset in (0, 1, 8, 9, 10):
            screen, = read_symbol(memory, elf, "native_screen", "<B")
            pose, = read_symbol(memory, elf, "wall_frame", "<I")
            peak, = read_symbol(memory, elf, "native_render_peak", "<I")
            samples[offset] = (screen, state, pose, peak)
        if offset == 8:
            write_symbol(memory, elf, "native_render_peak", struct.pack("<I", 0))
        if restarted:
            screen, = read_symbol(memory, elf, "native_screen", "<B")
            if screen == 3 and fresh_objects is None:
                oam = memory[0x07000000]
                fresh_objects = (
                    struct.unpack("<H", ctypes.string_at(oam, 2))[0],
                    all(struct.unpack("<H", ctypes.string_at(oam + slot * 8, 2))[0] == 0x200
                        for slot in range(50, 114)),
                )

    def video(period, picture):
        if pause_at is not None and period - pause_at in (0, 1, 8, 9):
            offset = period - pause_at
            width, height, raw = picture
            pictures[offset] = zlib.crc32(raw)
            stride = len(raw) // height
            # Pixels outside the two pause-text rectangles must stay frozen.
            pixel = stride // width
            visible = bytearray(raw)
            for left, top, right, bottom in ((100, 16, 140, 32), (87, 48, 160, 96)):
                for y in range(top, bottom):
                    start = y * stride + left * pixel
                    visible[start:start + (right - left) * pixel] = bytes((right - left) * pixel)
            scenery[offset] = zlib.crc32(visible)

    def tape():
        nonlocal pause_at, restarted
        yield from AT_LAUNCH
        yield "120 input A"
        for _ in range(8):
            if state[1] == 202:
                break
            yield "1 input A"
        assert state[1] == 202, state
        yield "26 input A RIGHT UP"
        assert state[5] == 141, state
        pause_at = frame + 42
        yield "42 input A"
        yield "1 input START"
        yield "7 input"
        yield "1 input START"
        yield "1 input"
        yield "1 input START"
        yield "1 input UP"
        yield "1 input A"
        yield "1 input"
        restarted = True
        yield from RACE_SETUP
        yield from AT_ENTRY

    run(image, tape(), probe=probe, video_probe=video)
    before, paused, held, resumed, driving = (samples[n] for n in (0, 1, 8, 9, 10))
    assert before[0] == resumed[0] == driving[0] == 3 and paused[0] == held[0] == 4, samples
    assert before[1:3] == paused[1:3] == held[1:3] == resumed[1:3], samples
    assert driving[1][5] == resumed[1][5] - 1, samples
    assert pictures[0] == pictures[9] and pictures[0] != pictures[1] == pictures[8], pictures
    assert len(set(scenery.values())) == 1, scenery
    assert fresh_objects in ((83, True), (84, True), (85, True)), fresh_objects
    assert 0 < resumed[3] < 10000, resumed
    print(f"Pause during wall crash: same pose on resume in {resumed[3]} GBA cycles, "
          "fresh race clears the crash sprites")


def test_pause_navigation(image, elf):
    start = READY_FRAME + 60
    expected = {1: (3, None), 2: (4, 0), 3: (4, 0), 4: (4, 1), 6: (4, 2),
                8: (4, 0), 9: (3, None), 11: (4, 0), 12: (4, 2), 13: (0, None)}

    def probe(frame, memory):
        stage = frame - start
        if stage not in expected:
            return
        screen, choice = expected[stage]
        assert read_symbol(memory, elf, "native_screen", "<B") == (screen,), stage
        if choice is not None:
            vram = memory[0x06000000]
            # X=87 is the left edge drawn only on the selected row.
            pixels = tuple(ctypes.c_uint8.from_address(vram + 32 * (272 + 22 * item) + 3).value >> 4
                           for item in range(3))
            assert pixels == tuple(4 if item == choice else 0 for item in range(3)), (stage, pixels)

    run(image, AT_LAUNCH + ["60 input A", "1 input SELECT", "1 input START", "1 input SELECT",
                            "1 input DOWN", "1 input", "1 input DOWN", "1 input",
                            "1 input DOWN", "1 input A", "1 input", "1 input START",
                            "1 input UP", "1 input A"], probe=probe)
    print("Pause menu: Up/Down moves the outline, A continues or exits, and Select leaves the screen alone")


def test_wet_manual_win(image, elf, require_clean=True):
    course_start = elf["assets"] - 0x08000000 + 32
    course = image[course_start:course_start + 256]
    gear_limit_offset = course_start + 256 + 16 + 256 + 8
    gear_limits = image[gear_limit_offset:gear_limit_offset + 8]
    state = {}
    standings = None
    saw_leading_traffic = False
    previous_period = None
    previous_picture = None
    visible_intervals = visible_changes = 0
    previous_motion = False
    moving_intervals = moving_changes = 0

    def probe(frame, memory):
        nonlocal standings, saw_leading_traffic, previous_period
        for field in ("screen", "car", "manual", "gear", "roll", "ranked_mode", "finished",
                      "timed_out", "ranked_target", "damage"):
            state[field], = read_symbol(memory, elf, "native_" + field, "<B")
        for field in ("steps", "frames", "render_peak"):
            state[field], = read_symbol(memory, elf, "native_" + field, "<I")
        state["rain"], = read_symbol(memory, elf, "native_options", "<3xB")
        state["distance"], state["speed"], state["lateral"], state["contacts"], _, state["wall"] = (
            traffic_state(memory, elf))
        state["rival_hold"], = read_symbol(memory, elf, "native_race", "<22xB")
        if state["ranked_mode"]:
            rivals = active_records(memory, elf)
            state["rivals"] = sorted((pos - state["distance"], lane) for pos, lane, _ in rivals)
            if not saw_leading_traffic and state["distance"] >> 16 >= 2 and any(
                    pos > state["distance"] and speed > 3 for pos, _, speed in rivals):
                place, = read_symbol(memory, elf, "native_grid", "<40xB")
                saw_leading_traffic = place == 1
        if state["ranked_mode"] and state["screen"] == 3 and not state["finished"]:
            state["audio_line"], = read_symbol(memory, elf, "native_audio_publish_line", "<H")
            assert 160 <= state["audio_line"] < 192, (frame, state["audio_line"])
            period = (frame, state["steps"], state["frames"])
            if previous_period is not None:
                assert period == tuple(value + 1 for value in previous_period), (previous_period, period)
            previous_period = period
        else:
            previous_period = None
        if state["screen"] == 6:
            standings = read_symbol(memory, elf, "native_standings", "<4HBB")
            menu_line, = read_symbol(memory, elf, "native_menu_audio_publish_line", "<H")
            menu_peak, = read_symbol(memory, elf, "native_menu_peak", "<I")
            assert 160 <= menu_line < 192 and 0 < menu_peak < 83776, (frame, menu_line, menu_peak)

    def video_probe(_frame, video):
        nonlocal previous_picture, visible_intervals, visible_changes
        nonlocal previous_motion, moving_intervals, moving_changes
        if previous_period is None or state["roll"]:
            previous_picture = None
            return
        picture = zlib.crc32(video[2])
        motion = state["speed"] > 0 and not state["wall"] and not state["rival_hold"]
        if previous_picture is not None:
            visible_intervals += 1
            visible_changes += picture != previous_picture
            if motion and previous_motion:
                moving_intervals += 1
                moving_changes += picture != previous_picture
        previous_picture = picture
        previous_motion = motion

    def drive():
        yield "1 input A UP"
        for _ in range(4500):
            if state["finished"]:
                return
            speed, lateral = state["speed"], state["lateral"]
            gear = state["gear"]
            # An impact can now send a manual car back to first. Shift
            # within each gear's limiter band while climbing back to sixth.
            if gear < 6 and speed >= min(140, gear_limits[gear] - 10) and not state["wall"]:
                yield "1 input A L"
                yield "1 input A"
                continue
            keys = "A"
            periods = 6
            if not state["wall"]:
                bend = course[state["distance"] >> 8 & 255]
                if bend >= 4 and lateral > 30 * 16:
                    keys = "B LEFT" if speed >= 190 else "A LEFT"
                elif bend < 4 and abs(lateral) > 24 * 16:
                    keys = "A LEFT" if lateral > 0 else "A RIGHT"
                if state["ranked_mode"]:
                    for gap, lane in state["rivals"]:
                        if 0 < gap <= 4352:
                            periods = 3
                            clearance = lateral * 3 // 16 - lane * 16
                            if lane >= 0:
                                # In a tight turn, inward steering only moves on a curve tick.
                                next_bend = course[((state["distance"] >> 8) + 1) & 255]
                                margin = 336 if max(bend, next_bend) >= 4 else 192
                                # Leave room for the next inward kick near the rail.
                                if clearance > -margin and lateral > -86 * 16:
                                    keys = "B LEFT" if bend >= 4 and speed >= 190 else "A LEFT"
                                else:
                                    keys = "A"
                            elif clearance < 192:
                                keys = "A RIGHT"
                            elif clearance < 288 or bend < 4:
                                keys = "A"
                            else:
                                # This car is clear, so plan for the next one ahead.
                                continue
                            break
            yield f"{periods} input {keys}"
        raise AssertionError(state)

    def tape():
        yield from RAIN_SETUP
        yield from ["2 input A", "6 input", "2 input LEFT", "6 input",
                    "2 input A", "6 input", "2 input RIGHT", "6 input"]
        yield "1 input"
        yield from MT_ENTRY
        assert (state["car"], state["manual"], state["rain"], state["roll"]) == (4, 1, 1, 0), state
        yield from drive()
        yield "138 input A"
        yield "76 input"
        assert state["screen"] == 5, state
        yield "76 input A"
        assert state["screen"] == 3 and state["ranked_mode"], state
        yield f"{state['roll']} input"
        yield from drive()
        assert state["distance"] >> 16 == state["ranked_target"] == 16 and not state["timed_out"], state
        assert state["steps"] == state["frames"] and state["render_peak"] < 40000, state
        if require_clean:
            assert visible_intervals and visible_changes * 100 >= visible_intervals * 99, (
                visible_changes, visible_intervals)
            assert state["damage"] == state["contacts"] == 0, state
            assert saw_leading_traffic
        print(f"Wet manual race: {state['steps']} periods through the finish, "
              f"{visible_changes}/{visible_intervals} visible updates after the roll, "
              f"peak {state['render_peak']} GBA cycles, latest audio publication at line {state['audio_line']}")
        if not require_clean:
            print(f"Wet manual motion: {moving_changes}/{moving_intervals} visible updates, "
                  f"{state['contacts']} contacts")
        yield "138 input A"
        yield "76 input"
        yield "175 input" if state["screen"] == 11 else "75 input"
        assert standings is not None, state
        time, first, second, third, place, retired = standings
        assert retired == 0 and first < second < third, standings
        if require_clean:
            assert (first, place) == (time, 1), standings
            print("Wet manual standings: car E won, with no collisions")
        else:
            assert 1 <= place <= 33, standings
            print(f"Wet manual standings: car E finished in place {place}")
            assert moving_intervals and moving_changes * 100 >= moving_intervals * 99, (
                moving_changes, moving_intervals)

    run(image, tape(), probe=probe, video_probe=video_probe)


def test_ranked_campaign(image, elf, output):
    for difficulty in range(3):
        test_finish(image, elf, output, difficulty=difficulty)
    test_finish(image, elf, output, expect_timeout=True)


def test(rom, elf_path, output):
    elf = symbols(elf_path)
    image = rom.read_bytes()
    scheduled_throttle = "indy_traffic_idle" in elf
    checkpoints = {}
    pictures = 0
    last = None
    completed = 0
    audible = 0
    peak = 0
    last_tick = None

    def probe(frame, memory):
        nonlocal completed, last_tick
        completed = frame
        def read(name, layout):
            return read_symbol(memory, elf, name, layout)

        if READY_FRAME <= frame <= READY_FRAME + 1800:
            tick = (*read("native_steps", "<I"), *read("native_frames", "<I"))
            if last_tick is not None:
                assert tick == (last_tick[0] + 1, last_tick[1] + 1), (frame, tick, last_tick)
            last_tick = tick
            if frame - READY_FRAME in (0, 60, 120, 180, 1800):
                checkpoints[frame] = (*read("native_race", "<IHh"), *tick, *read("native_render_peak", "<I"))

    def picture(frame, video):
        nonlocal last, pictures
        if READY_FRAME <= frame <= READY_FRAME + 180:
            current = zlib.crc32(video[2])
            pictures += last is not None and current != last
            last = current

    def sound(chunk):
        nonlocal audible, peak
        if READY_FRAME <= completed < READY_FRAME + 180:
            samples = array("h", chunk)
            level = max((abs(sample) for sample in samples), default=0)
            audible += level > 96
            peak = max(peak, level)

    if output is not None:
        output.mkdir(parents=True, exist_ok=True)
    run(image, AT_LAUNCH + ["60 accel60 A", "60 accel120 A", "60 accel180 A", "1620 course A"],
        output, probe=probe, video_probe=picture, audio_probe=sound)
    start, second, third, running, course = (checkpoints[t] for t in sorted(checkpoints))
    assert start[1] == 60 * 256 and start[1] < second[1] < third[1] < running[1] == 226 * 256, checkpoints
    assert running[3] - start[3] == running[4] - start[4] == 180, checkpoints
    assert running[2] > 0, checkpoints
    assert course[0] >= 65536 and course[3] - start[3] == course[4] - start[4] == 1800, checkpoints
    assert pictures >= 150 and course[5] < 24000 and audible >= 170, (pictures, peak, audible, checkpoints)
    assert "sm8500_run" not in elf and "gc_run_frame" not in elf
    print(f"{len(image)} bytes, {pictures} visible changes over 180 GBA frames, "
          f"worst update {course[5]} GBA cycles, audio peak {peak} in {audible} audible batches")
    print("Speeds at start and after 60/120/180 frames:", *(p[1] >> 8 for p in (start, second, third, running)))
    print(f"Distance during acceleration: {running[0] - start[0]} lap units")
    test_startup(image, elf, output)
    test_setup_animation(image)
    test_selections(image, elf, output)
    test_brake(image, elf)
    test_manual_limiter(image, elf)
    test_traffic(image, elf, output)
    test_wall(image, elf, output, cockpit=False)
    test_wall(image, elf, output, cockpit=True)
    test_left_wall(image, elf)
    test_cockpit(image, elf, output)
    test_cockpit_rail(image, elf, output)
    test_cockpit_steering(image, elf, output)
    test_curve(image, elf, output)
    test_menu_audio(image, elf)
    test_unlatched_menu_cue(image, elf)
    test_pause_resume(image, elf, scheduled=scheduled_throttle)
    test_pause_navigation(image, elf)
    test_pause_during_wall_crash(image, elf)
    test_first_entry(image, elf, output)
    test_sound_test(image, elf, output)
    test_rain(image, elf, output)
    test_straightaway_marks(image, elf)
    if scheduled_throttle:
        from test_stored_contacts import test_ranked_runtime

        test_qualifying_mixer_carry(image, elf)
        test_qualifying_mixer_catch_up(image, elf)
        test_qualifying_presentation_independent(image, elf)
        test_qualifying_cockpit_finish(image, elf)
        test_ranked_rail_recovery(image, elf)
        test_ranked_finish_place(image, elf)
        test_disqualified(image, elf)
        test_ranked_catch_up(image, elf)
        test_ranked_runtime(image, elf, scheduled_throttle=True)
        test_ranked_campaign(image, elf, output)
        return
    test_ranked_timer_order(image, elf)
    test_ordered_traffic_mixer(image, elf)
    test_ordered_traffic_direction(image, elf)
    test_qualifying_mixer_carry(image, elf)
    test_qualifying_mixer_catch_up(image, elf)
    test_rear_passes(image, elf)
    test_rail_rules(image, elf)
    test_damaged_rail_guard(image, elf)
    test_ranked_rail_recovery(image, elf)
    test_coasting_drift(image, elf)
    test_ranked_depth(image, elf)
    test_ranked_slots(image, elf)
    test_rear_pass_admission(image, elf)
    test_traffic_random(image, elf)
    test_rear_speed_gate(image, elf)
    test_rear_lane(image, elf)
    test_rear_pass_at_limit(image, elf)
    test_rear_pass_with_obstacles(image, elf)
    test_ranked_record_review(image, elf)
    test_ranked_inner_lane_motion(image, elf)
    test_ranked_front_spawn(image, elf)
    test_ranked_leading_traffic(image, elf)
    test_ranked_front_lane_adjustment(image, elf)
    test_ranked_hazard_spawn(image, elf)
    test_ranked_place_events(image, elf)
    test_ranked_contact_order(image, elf)
    test_ranked_road_phase(image, elf)
    test_ranked_contact_thresholds(image, elf)
    test_ranked_frame_budget(image, elf)
    if "indy_rival_bounds" in elf:
        test_ranked_frame_budget(image, elf, projection=True)
    test_ranked_catch_up(image, elf)
    test_ranked_catch_up(image, elf, finish_cue=True)
    test_ranked_short_impact(image, elf)
    test_ranked_hazard_contact(image, elf)
    test_ranked_hazard_latch(image, elf)
    test_ranked_finish_place(image, elf)
    test_disqualified(image, elf)
    test_qualifying_presentation_independent(image, elf)
    test_ranked_campaign(image, elf, output)
    test_wet_manual_win(image, elf)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, help="directory with a native build")
    parser.add_argument("--rom", type=Path)
    parser.add_argument("--elf", type=Path)
    parser.add_argument("--screenshots", type=Path, help="retain checkpoint screenshots in this directory")
    args = parser.parse_args()
    directory = args.directory or ROOT / "dist"
    rom = args.rom or directory / "indy-500.gba"
    if args.directory and not args.rom and not rom.is_file():
        rom = directory / "indy-500-native.gba"
    elf = args.elf or ELF
    if args.directory and not args.elf and (directory / "runtime.elf").is_file():
        elf = directory / "runtime.elf"
    test(rom, elf, args.screenshots)
