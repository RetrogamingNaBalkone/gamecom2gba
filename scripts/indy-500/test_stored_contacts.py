"""Check the ranked build that applies impacts from stored rectangles."""

import argparse
import ctypes
from pathlib import Path
import struct

import test_native as native


def test_dispatch(image, elf):
    position = 0x12000
    # Both fixtures reproduce the stored cockpit bounds from the
    # cartridge. Removing slot zero exposes the direct overlap in slot one.
    cases = (
        ((position - 160, 10, 120), 226, (1, 162, 0, 0, 0)),
        (native.EMPTY_RECORD, 226, (4, 0, 146, 2, 3)),
        (native.EMPTY_RECORD, 160, (4, 160, 18, 6, 1)),
    )
    for first, speed, expected in cases:
        drawn = None

        def probe(frame, memory):
            nonlocal drawn
            slot = (20, 34, 35)[(expected[0] - 1) // 2]
            oam = memory[0x07000000] + slot * 8
            if frame == native.RANKED_READY:
                records = [first, (position - 160, 0, 120)]
                native.setup_traffic(memory, elf, position, records, speed=speed, lateral=12)
                if first != native.EMPTY_RECORD:
                    native.write_symbol(memory, elf, "native_grid", bytes((58,)), 6)
                native.write_symbol(memory, elf, "native_cockpit", bytes((1,)))
                native.write_symbol(memory, elf, "native_grid", bytes((5,)), 90)
                native.set_traffic_timer(memory, elf, 245760, rearm=90000, ticks=0, ready=1500)
            elif frame == native.RANKED_READY + 1:
                assert native.traffic_state(memory, elf)[3] == 0
                assert native.read_symbol(memory, elf, "native_grid", "<88xBB") == (0, expected[0])
                assert native.assert_ranked_objects(memory, elf, image) > 0
                drawn = ctypes.string_at(oam, 6)
            elif frame == native.RANKED_READY + 2:
                _, resulting_speed, _, contacts, _, _ = native.traffic_state(memory, elf)
                hold, mode = native.read_symbol(memory, elf, "native_race", "<22xBB")
                match, = native.read_symbol(memory, elf, "native_grid", "<88xB")
                damage, = native.read_symbol(memory, elf, "native_damage", "<B")
                assert contacts == 1
                actual = match, resulting_speed, hold, mode, damage
                assert actual == expected, actual
                assert ctypes.string_at(oam, 6) == drawn, (expected, drawn)

        native.run(image, native.RANKED_LAUNCH + ["2 input"], probe=probe)
    print("Stored bounds drive all three impact responses and keep the striking car visible on contact")


def test_rejected_slot(image, elf):
    position = 0x12400

    def probe(frame, memory):
        if frame == native.RANKED_READY:
            records = [(position + 2200, 8, 2), (position + 3200, 0, 120)]
            native.setup_traffic(memory, elf, position, records, speed=160, random=0x6000)
            native.write_symbol(memory, elf, "native_grid",
                                bytes((134, 100, 16, 30, 132, 100, 16, 30, 0, 0, 0, 0,
                                       64, 124, 136, 160)), 72)
            native.write_symbol(memory, elf, "native_grid", bytes((1,)), 89)
            native.set_traffic_timer(memory, elf, 245760, rearm=10000, ticks=0)
        elif frame == native.RANKED_READY + 1:
            assert native.traffic_state(memory, elf)[3] == 0
            assert native.read_symbol(memory, elf, "native_grid", "<48xB") == (1,)
            assert native.read_symbol(memory, elf, "native_grid", "<88xB") == (1,)

    native.run(image, native.RANKED_LAUNCH + ["1 input"], probe=probe)
    print("Rejected hazard contact retains priority over a direct overlap in the next slot")


def test_contact_traffic_push(image, elf):
    for speed, overlap, displacement, response in ((226, 67, 512, (162, 0)), (160, 66, 1024, (160, 18))):
        results = []
        for hit in (False, True):
            def probe(frame, memory):
                if frame == native.RANKED_READY:
                    records = [(0x1ff20, 2, 120), (0x1fef0, 9, 2), (0x1fe55, 2, 160)]
                    native.setup_traffic(memory, elf, 0x1fe00, records, speed=speed)
                    native.set_traffic_timer(memory, elf, 245760, rearm=53000, ticks=0)
                    if hit:
                        bounds = bytes((overlap, 98, 10, 30)) + bytes(8) + bytes((50, 100, 70, 120))
                        native.write_symbol(memory, elf, "native_grid", bounds, 72)
                        native.write_symbol(memory, elf, "native_grid", bytes((1 if overlap == 67 else 2,)), 89)
                elif frame == native.RANKED_READY + 1:
                    state = native.traffic_state(memory, elf)
                    hold, = native.read_symbol(memory, elf, "native_race", "<22xB")
                    assert (state[1], hold) == (response if hit else (speed, 0)), (state, hold)
                    assert state[3] == int(hit), state
                    results.append(tuple(position for position, _, _ in native.active_records(memory, elf)))

            native.run(image, native.RANKED_LAUNCH + ["1 input"], probe=probe)
        control, hit = results
        assert tuple(a - b for a, b in zip(hit, control)) == (displacement, 0, displacement), results
        assert tuple(position >> 16 for position in hit) == (2, 1, 2), results
    print("Glancing and short ordinary contacts shift traffic across the lap boundary by two and four pages")


def test_stored_contact_eligibility(image, elf):
    for initial_speed, first_match, rival_left, expected in (
        (226, 1, 67, ((162, 1, 0, 0, 0), (98, 2, 0, 0, 0))),
        (0, 2, 66, ((0, 1, 146, 2, 3),)),
    ):
        def probe(frame, memory):
            period = frame - native.RANKED_READY
            if period == 0:
                records = [(0x1ff20, 2, 120), (0x1fef0, 9, 150)]
                native.setup_traffic(memory, elf, 0x1fe00, records, speed=initial_speed)
            if 0 < period <= len(expected):
                state = native.traffic_state(memory, elf)
                hold, mode = native.read_symbol(memory, elf, "native_race", "<22xBB")
                damage, = native.read_symbol(memory, elf, "native_damage", "<B")
                actual = (state[1], state[3], hold, mode, damage)
                assert actual == expected[period - 1], (initial_speed, period, actual)
            if 0 <= period < len(expected):
                bounds = bytearray(12) + bytes((50, 100, 70, 120))
                bounds[period * 4:period * 4 + 4] = bytes((rival_left, 98, 10, 30))
                native.write_symbol(memory, elf, "native_grid", bytes(bounds), 72)
                native.write_symbol(memory, elf, "native_grid", bytes((first_match + period * 2,)), 89)
                # Keep the next response in a separate period for this fixture.
                native.set_traffic_timer(memory, elf, 245760, draw=60000, ticks=2)

        native.run(image, native.RANKED_LAUNCH + [f"{len(expected)} input"], probe=probe)
    print("Ranked impacts: consecutive glances both respond, and a direct hit at rest starts a full stop")


def test_scan_before_draw(image, elf):
    position = 0x12400

    def probe(frame, memory):
        if frame == native.RANKED_READY:
            native.setup_traffic(memory, elf, position, [(position + 2200, 8, 120)], speed=160)
            native.write_symbol(memory, elf, "native_grid", bytes((2,)), 89)
            native.set_traffic_timer(memory, elf, 245760, rearm=90000, ticks=0, ready=1500)
        elif frame == native.RANKED_READY + 1:
            assert native.read_symbol(memory, elf, "native_grid", "<88xBB") == (2, 0)
            assert native.read_symbol(memory, elf, "native_race", "<22xBB") == (18, 6)
            assert native.traffic_state(memory, elf)[3] == 1

    native.run(image, native.RANKED_LAUNCH + ["1 input"], probe=probe)
    print("Ranked scan: a preceding pass uses the old overlap even when drawing replaces it")


def test_scan_after_draw(image, elf):
    position = 0x12000
    for rearm, expected in ((90000, (0, 1, 4)), (2000, (1, 4, 4))):
        def probe(frame, memory):
            if frame == native.RANKED_READY:
                records = [(position + 1500, 10, 2), (position - 160, 0, 120)]
                native.setup_traffic(memory, elf, position, records, speed=226, lateral=12, hazard_latched=1)
                native.write_symbol(memory, elf, "native_cockpit", b"\x01")
                native.write_symbol(memory, elf, "native_grid", b"\x01", 89)
                native.set_traffic_timer(memory, elf, 245760, rearm=rearm, ticks=0, ready=1500)
            elif frame == native.RANKED_READY + 1:
                contacts = native.traffic_state(memory, elf)[3]
                bounds = native.read_symbol(memory, elf, "native_grid", "<88xBB")
                assert (contacts, *bounds) == expected, (rearm, contacts, bounds)

        native.run(image, native.RANKED_LAUNCH + ["1 input"], probe=probe)
    print("Ranked scan: a rejected old overlap leaves a later scan free to use the new bounds")


def test_second_contact_after_speed_loss(image, elf):
    position = 0x12000
    for rearm, expected in ((53000, (1, 0, 1, 4)), (1000, (2, 18, 4, 4))):
        def probe(frame, memory):
            if frame == native.RANKED_READY:
                records = [(position - 160, 10, 120), (position - 672, 0, 120)]
                native.setup_traffic(memory, elf, position, records, speed=226, lateral=12)
                native.write_symbol(memory, elf, "native_cockpit", b"\x01")
                native.write_symbol(memory, elf, "native_grid", b"\x01", 89)
                native.set_traffic_timer(memory, elf, 245760, rearm=rearm, ticks=0)
            elif frame == native.RANKED_READY + 1:
                _, speed, _, contacts, _, _ = native.traffic_state(memory, elf)
                hold, = native.read_symbol(memory, elf, "native_race", "<22xB")
                bounds = native.read_symbol(memory, elf, "native_grid", "<88xBB")
                assert speed == 162 and (contacts, hold, *bounds) == expected, (rearm, contacts, hold, bounds)

        native.run(image, native.RANKED_LAUNCH + ["1 input"], probe=probe)
    print("Ranked scan: a glancing hit redraws and can expose a second contact in the same period")


def test_rear_draw_order(image, elf):
    position = 0x1004d

    for rear_cycle in (1000, 1500, 2000):
        def probe(frame, memory):
            if frame == native.RANKED_READY:
                native.setup_traffic(memory, elf, position, rear=2)
                native.set_traffic_timer(memory, elf, 245760, rearm=90000, rear=rear_cycle,
                                         ticks=0, ready=1500)
            elif frame == native.RANKED_READY + 1:
                assert len(native.active_records(memory, elf)) == 1
                bounds, = native.read_symbol(memory, elf, "native_grid", "<72xI")
                assert bool(bounds) == (rear_cycle < 1500), (rear_cycle, bounds)

        native.run(image, native.RANKED_LAUNCH + ["1 input"], probe=probe)
    print("Ranked draw: the rectangle includes a rear arrival only if admission precedes the draw")


def test_retired_bounds(image, elf):
    position = 0x12400
    old_bounds = bytes((12, 12, 3, 3))

    def probe(frame, memory):
        stage = frame - native.RANKED_READY
        if stage == 0:
            records = [(position - 832, 8, 2), (position - 832, 0, 120)]
            native.setup_traffic(memory, elf, position, records, speed=120, review=1, hazard_latched=1)
            native.write_symbol(memory, elf, "native_grid", old_bounds * 2, 72)
        if stage in (0, 1):
            native.set_traffic_timer(memory, elf, 245760, rearm=90000, ticks=0, ready=1500)
        if stage in (1, 2):
            assert not native.active_records(memory, elf)
            assert native.read_symbol(memory, elf, "native_grid", "<48xB") == (0,)
            expected = old_bounds + bytes(4) if stage == 1 else bytes(8)
            assert native.read_symbol(memory, elf, "native_grid", "<72x8s") == (expected,)

    native.run(image, native.RANKED_LAUNCH + ["2 input"], probe=probe)
    print("Ranked draw: a retired hazard retains its rectangle until the next draw")


def test_ranked_slot_retires_at_draw(image, elf):
    position = 0x12400

    def probe(frame, memory):
        stage = frame - native.RANKED_READY
        if stage == 0:
            native.setup_traffic(memory, elf, position, [(position - 832, 8, 120)], place=12, review=1)
            native.set_traffic_timer(memory, elf, 245760, rearm=90000, ticks=0)
        elif stage == 1:
            assert len(native.active_records(memory, elf)) == 1
            assert native.read_symbol(memory, elf, "native_grid", "<40xB") == (12,)
            native.set_traffic_timer(memory, elf, 245760, rearm=90000, ticks=0, ready=1500)
        elif stage == 2:
            assert not native.active_records(memory, elf)
            assert native.read_symbol(memory, elf, "native_grid", "<40xB") == (11,)

    native.run(image, native.RANKED_LAUNCH + ["2 input"], probe=probe)
    print("Ranked depth: an out-of-range slot and its place credit wait for the draw")


def test_ranked_front_waits_for_pass(image, elf):
    position = 0x12000

    def probe(frame, memory):
        stage = frame - native.RANKED_READY
        if stage == 0:
            native.setup_traffic(memory, elf, position, speed=160, place=12, review=6)
            native.set_traffic_timer(memory, elf, 245760, rearm=90000, ticks=0)
        elif stage == 1:
            assert not native.active_records(memory, elf)
            native.set_traffic_timer(memory, elf, 245760, draw=1500, ticks=2)
        elif stage == 2:
            assert len(native.active_records(memory, elf)) == 1
            assert native.read_symbol(memory, elf, "native_grid", "<40xB") == (12,)

    native.run(image, native.RANKED_LAUNCH + ["2 input"], probe=probe)
    print("Ranked front traffic: admission waits for a planned traffic pass")


def test_ranked_stop_skips_traffic(image, elf):
    pose_ages = (8, 17, 27, 35, 43, 51, 59, 67, 76, 84, 92, 100, 108, 116, 125, 133, 140)

    def probe(frame, memory):
        age = frame - native.RANKED_READY
        if age == 0:
            native.setup_traffic(memory, elf, 0x12000, random=0x3412, rear=2)
            native.write_symbol(memory, elf, "native_race", bytes((146, 2)), 22)
            native.set_traffic_timer(memory, elf, 245760, draw=1500, rear=2000, ticks=2)
        elif age == 1:
            assert native.read_symbol(memory, elf, "native_grid", "<36xH7xB") == (0x3412, 2)
            assert not native.active_records(memory, elf)
        elif age in pose_ages:
            assert native.read_symbol(memory, elf, "wall_frame", "<I") == (pose_ages.index(age) + 1,)
            oam = memory[0x07000000]
            assert struct.unpack("<H", ctypes.string_at(oam, 2)) == (0x200,)
            assert struct.unpack("<H", ctypes.string_at(oam + 50 * 8 + 4, 2)) == (0x1000 | 836,)
        elif age == 146:
            assert native.read_symbol(memory, elf, "wall_blocks", "<I") == (0,)

    native.run(image, native.RANKED_LAUNCH + ["146 input"], probe=probe)
    print("Ranked full stop: traffic pauses and all 17 displayed cartridge poses appear in order")


def test_draw_sample(image, elf):
    position = 0x12000
    motion = []

    for rearm, visible in ((2000, False), (90000, True)):
        def probe(frame, memory):
            if frame == native.RANKED_READY:
                native.setup_traffic(memory, elf, position, [(position + 4650, 18, 120)], speed=226)
                native.set_traffic_timer(memory, elf, 245760, rearm=rearm, ticks=0, ready=1500)
            elif frame == native.RANKED_READY + 1:
                bounds, = native.read_symbol(memory, elf, "native_grid", "<72xI")
                assert bool(bounds) == visible, (rearm, bounds)
                motion.append((native.traffic_state(memory, elf)[0], native.active_records(memory, elf)[0][0]))

        native.run(image, native.RANKED_LAUNCH + ["1 input"], probe=probe)
    assert motion[0] == motion[1], motion
    print("Ranked draw: the same timestamp samples different positions when later passes are blocked")


def test_scheduled_travel(image, elf):
    position = 0x12000
    cases = (
        (dict(tick=245760, rearm=90000, ticks=0), 0, False),
        (dict(tick=245760, rearm=90000, ticks=0, ready=1500), 7, False),
        (dict(tick=45000, draw=1500, ticks=1), 63, True),
    )
    for timer, advance, visible in cases:
        def probe(frame, memory):
            if frame == native.RANKED_READY:
                native.setup_traffic(memory, elf, position, [(position + 4640, 18, 120)], speed=226)
                native.write_symbol(memory, elf, "native_grid", bytes(18), 72)
                native.set_traffic_timer(memory, elf, **timer)
            elif frame == native.RANKED_READY + 1:
                bounds, = native.read_symbol(memory, elf, "native_grid", "<72xI")
                assert bool(bounds) == visible, (timer, bounds)
                actual = native.traffic_state(memory, elf)[:2]
                assert actual == (position + advance, 226), (timer, actual)

        native.run(image, native.RANKED_LAUNCH + ["1 input"], probe=probe)
    print("Ranked travel: zero, one and nine passes advance by 0, 7 and 63 units at 226 mph")


def test_camera_hold(image, elf):
    origin = native.RANKED_READY
    position = speed = start_clock = first_rival = 0

    def probe(frame, memory):
        nonlocal position, speed, start_clock, first_rival
        stage = frame - origin
        if stage < 0:
            return
        distance, mph, _, _, _, _ = native.traffic_state(memory, elf)
        camera, = native.read_symbol(memory, elf, "native_cockpit", "<B")
        hold, = native.read_symbol(memory, elf, "native_race", "<30xB")
        clock, = native.read_symbol(memory, elf, "native_ranked_clock", "<I")
        if stage == 0:
            position, speed, start_clock = distance, mph, clock
            first_rival = position + 0x800
            native.setup_traffic(memory, elf, position, [(first_rival, -18, 110)], speed=speed)
            return
        assert clock == start_clock - 47 * stage
        if 1 <= stage <= 17:
            assert (camera, hold, distance, mph) == (1, 17 - stage, position, speed)
            assert native.active_records(memory, elf)[0][0] > first_rival
        elif stage == 18:
            assert camera == 1 and hold == 0 and distance > position and mph > speed
            position, speed = distance, mph
        elif stage <= 35:
            assert (camera, hold, distance, mph) == (0, 35 - stage, position, speed)
        elif stage == 36:
            assert camera == 0 and hold == 0 and distance > position and mph > speed

    tape = native.RANKED_LAUNCH + ["1 input A UP", "1 input A", "1 input A UP", "15 input A",
                                  "1 input A UP", "17 input A"]
    native.run(image, tape, probe=probe)
    print("Ranked camera: both switches hold player motion while time and rival motion continue")


def test_scheduled_throttle(image, elf):
    position = 0x12000
    cases = (
        (127, 0, 0, dict(tick=245760, rearm=90000, ticks=0), (127, 0, 0)),
        (127, 0, 0, dict(tick=45000, draw=1500, ticks=1), (128, 32, 29)),
        (128, 0, 224, dict(tick=45000, draw=1500, ticks=1), (129, 128, 36)),
        (128, 4, 224, dict(tick=245760, rearm=90000, ticks=0, ready=1500), (133, 0, 4)),
    )
    for speed, car, phase, timer, expected in cases:
        def probe(frame, memory):
            if frame == native.RANKED_READY:
                native.setup_traffic(memory, elf, position, speed=speed)
                native.write_symbol(memory, elf, "native_grid", bytes(18), 72)
                native.write_symbol(memory, elf, "native_car", bytes((car,)))
                native.write_symbol(memory, elf, "native_race", bytes((phase,)), 31)
                native.set_traffic_timer(memory, elf, **timer)
            elif frame == native.RANKED_READY + 1:
                distance, mph = native.traffic_state(memory, elf)[:2]
                phase_after, = native.read_symbol(memory, elf, "native_race", "<31xB")
                actual = mph, phase_after, distance - position
                assert actual == expected, (timer, actual, expected)

        native.run(image, native.RANKED_LAUNCH + ["1 input A"], probe=probe)
    print("Ranked throttle: stalls, accumulator carries, speed threshold and car E's increment")


def test_scheduled_manual_throttle(image, elf):
    position = 0x12000
    single_pass = dict(tick=245760, rearm=90000, ticks=0, ready=1500)
    cases = (
        (158, 224, dict(tick=245760, rearm=90000, ticks=0), (158, 224, 0)),
        (158, 224, single_pass, (148, 240, 4)),
        (63, 224, single_pass, (64, 0, 2)),
        (64, 0, single_pass, (54, 32, 1)),
    )
    for speed, phase, timer, expected in cases:
        def probe(frame, memory):
            if frame == native.RANKED_READY:
                native.setup_traffic(memory, elf, position, speed=speed)
                native.write_symbol(memory, elf, "native_grid", bytes(18), 72)
                native.write_symbol(memory, elf, "native_manual", b"\x01")
                native.write_symbol(memory, elf, "native_gear", b"\x01")
                native.write_symbol(memory, elf, "native_race", bytes((phase,)), 31)
                native.set_traffic_timer(memory, elf, **timer)
            elif frame == native.RANKED_READY + 1:
                distance, mph = native.traffic_state(memory, elf)[:2]
                phase_after, = native.read_symbol(memory, elf, "native_race", "<31xB")
                actual = mph, phase_after, distance - position
                assert actual == expected, (speed, phase, timer, actual, expected)

        native.run(image, native.RANKED_LAUNCH + ["1 input A"], probe=probe)
    print("Ranked manual throttle: stalls, single limiter cuts and acceleration through the gear threshold")


def test_camera_traffic_timing(image, elf):
    for keys, expected in (("A", 2429), ("A UP", 3431)):
        def probe(frame, memory):
            if frame == native.RANKED_READY:
                native.setup_traffic(memory, elf, 0x12000, speed=60)
                native.set_traffic_timer(memory, elf, 245760, draw=1500, ticks=2)
            elif frame == native.RANKED_READY + 1:
                draw_in, = native.read_symbol(memory, elf, "native_grid", "<60xI")
                assert draw_in == expected, (keys, draw_in, expected)

        native.run(image, native.RANKED_LAUNCH + [f"1 input {keys}"], probe=probe)
    print("Ranked timer: the camera transition uses its own BIOS loop interval")


def test_cockpit_rearm_timing(image, elf):
    states = []
    for cockpit in (0, 1):
        def probe(frame, memory):
            if frame == native.RANKED_READY:
                native.setup_traffic(memory, elf, 0x12000, speed=160)
                native.write_symbol(memory, elf, "native_cockpit", bytes((cockpit,)))
                native.set_traffic_timer(memory, elf, 45000, draw=1500)
            elif frame == native.RANKED_READY + 1:
                distance, speed = native.traffic_state(memory, elf)[:2]
                tick, rearm = native.read_symbol(memory, elf, "native_grid", "<52xII")
                states.append((distance, speed, tick, rearm))

        native.run(image, native.RANKED_LAUNCH + ["1 input A"], probe=probe)
    chase, cockpit = states
    assert chase[:3] == cockpit[:3], states
    assert (chase[3], cockpit[3]) == (44753, 49853), states
    print("Ranked timer: the cockpit delays rearm while keeping the same draw check and tick phase")


def test_ranked_curve_timer(image, elf):
    # At 160 mph the simulated steering callback is 2,743 cycles after
    # the busy draw check. The same expiry can reach it in the next period.
    cases = ((3000, 1500, (320, 320)), (4600, 1500, (0, 0)),
             (81900, 81000, (0, 320)))
    for tick, draw, expected in cases:
        lateral = []

        def probe(frame, memory):
            if frame == native.RANKED_READY:
                native.setup_traffic(memory, elf, 0x13400, speed=160)
                native.set_traffic_timer(memory, elf, tick, draw=draw)
            elif native.RANKED_READY < frame <= native.RANKED_READY + 2:
                lateral.extend(native.read_symbol(memory, elf, "native_race", "<6xh"))

        native.run(image, native.RANKED_LAUNCH + ["2 input A"], probe=probe)
        assert tuple(lateral) == expected, (tick, draw, lateral, expected)
    print("Ranked steering: a timer expiry applies one outward pulse if it reaches the callback")


def test_mid_speed_cadence(image, elf):
    position = 0x12000
    for damage, passes in ((0, 14), (32, 13)):
        def probe(frame, memory):
            if frame == native.RANKED_READY:
                native.setup_traffic(memory, elf, position, speed=160, damage=damage)
                native.set_traffic_timer(memory, elf, 245760, draw=6800, ticks=2)
            elif frame == native.RANKED_READY + 1:
                assert native.traffic_state(memory, elf)[0] == position + passes * 5

        native.run(image, native.RANKED_LAUNCH + ["1 input A"], probe=probe)
    print("Ranked travel: the damage threshold changes the mid-speed BIOS loop cadence")


def test_ranked_wall_timer(image, elf):
    cases = (
        (0x12000, dict(tick=1000, draw=1500), [(17, 1, 0), (17, 1, 0)]),
        (0x13b2d, dict(tick=1000, draw=1500), [(18, 0, 1), (17, 1, 0)]),
        (0x12000, dict(tick=200000, ticks=0, ready=1500, rearm=75000), [(18, 1, 0), (18, 1, 0)]),
    )
    for position, timer, expected in cases:
        states = []

        def probe(frame, memory):
            if frame == native.RANKED_READY:
                native.setup_traffic(memory, elf, position, lateral=127)
                native.write_symbol(memory, elf, "native_race", bytes((18,)), 16)
                native.set_traffic_timer(memory, elf, **timer)
            elif native.RANKED_READY < frame <= native.RANKED_READY + 2:
                states.append(native.read_symbol(memory, elf, "native_race", "<16xB15xBB"))
                assert native.traffic_state(memory, elf)[:2] == (position, 0)

        native.run(image, native.RANKED_LAUNCH + ["2 input A"], probe=probe)
        assert states == expected, (hex(position), timer, states, expected)
    print("Ranked wall crash: slot zero advances the countdown on the crash draw in either period")


def test_ranked_crash_exit(image, elf):
    position = 0x12000
    for manual in (0, 1):
        for wall in (False, True):
            def probe(frame, memory):
                period = frame - native.RANKED_READY
                if period == 0:
                    native.setup_traffic(memory, elf, position, lateral=127 if wall else 0, manual=manual)
                    native.write_symbol(memory, elf, "native_gear", b"\x05")
                    native.write_symbol(memory, elf, "native_race", b"\xe0", 31)
                    native.set_traffic_timer(memory, elf, 245760, rearm=90000, ticks=0)
                    if wall:
                        native.write_symbol(memory, elf, "native_race", b"\x01", 16)
                        native.write_symbol(memory, elf, "native_race", b"\x01", 33)
                        native.write_symbol(memory, elf, "native_race", (1500).to_bytes(4, "little"), 36)
                    else:
                        native.write_symbol(memory, elf, "native_race", b"\x01\x02", 22)
                elif period == 1:
                    distance, speed, lateral, _, _, wall_hold = native.traffic_state(memory, elf)
                    hold, impact = native.read_symbol(memory, elf, "native_race", "<22xBB")
                    throttle, = native.read_symbol(memory, elf, "native_race", "<31xB")
                    assert (distance, speed, lateral) == (position, 32 if manual else 0, 111 * 16 if wall else 0)
                    assert (wall_hold, hold, impact, throttle) == (0, 0, 0, 224)
                    if manual:
                        assert native.read_symbol(memory, elf, "native_gear", "<B") == (1,)
                    native.set_traffic_timer(memory, elf, 245760, draw=60000, ticks=2)
                elif period == 2:
                    distance, speed = native.traffic_state(memory, elf)[:2]
                    assert distance > position and speed >= 33, (manual, wall, distance, speed)

            native.run(image, native.RANKED_LAUNCH + ["2 input A"], probe=probe)
    print("Ranked crash exit: AT stays at rest and MT selects first at 32 mph before travel resumes")


def test_ranked_restart_mixer(image, elf):
    position = 0x12000
    seed = 0x59ab
    low, high = seed & 255, seed >> 8
    for reverse in (False, False, True, True):
        low = (low + (-1 if reverse else 1)) & 255
        low, high = native.mix(low, high, 0x12, 0x34, 0, reverse)
    expected = low | (high << 8)

    def probe(frame, memory):
        if frame == native.RANKED_READY:
            native.setup_traffic(memory, elf, position, random=seed)
            native.write_symbol(memory, elf, "native_race", b"\xc0", 31)
            native.write_symbol(memory, elf, "native_traffic_clock", b"\x34\x12")
            native.write_symbol(memory, elf, "traffic_clock_phase", bytes(4))
            native.set_traffic_timer(memory, elf, 245760, draw=68000, ticks=2)
        elif frame == native.RANKED_READY + 1:
            assert native.traffic_state(memory, elf)[:2] == (position + 3, 33)
            assert native.read_symbol(memory, elf, "native_grid", "<36xH6xB") == (expected, 2)

    native.run(image, native.RANKED_LAUNCH + ["1 input A"], probe=probe)
    print("Ranked restart: only traffic passes after the first throttle carry use the reset direction")


def test_ranked_entry_rearm(image, elf):
    transition = native.RANKED_READY - 327
    seed = 0x1234

    def probe(frame, memory):
        if frame == transition - 2:
            assert native.read_symbol(memory, elf, "native_screen", "<B") == (5,)
            pcm, = native.read_symbol(memory, elf, "native_audio_effect", "<B")
            native.write_symbol(memory, elf, "native_grid", seed.to_bytes(2, "little"), 36)
            native.set_traffic_timer(memory, elf, 50000, rearm=90000, ticks=1, pcm=bool(pcm))
        elif frame == transition - 1:
            tick, rearm, _, _, _, ticks, pcm = native.read_symbol(
                memory, elf, "native_grid", "<52xIIIHHBB")
            assert (rearm, ticks) == (90000, 0)
            assert tick == 50000 + (249600 if pcm else 245760) - 82287
            assert native.read_symbol(memory, elf, "native_grid", "<36xH") == (seed,)
        if frame == transition:
            assert native.read_symbol(memory, elf, "native_screen", "<B") == (5,)
            pcm, = native.read_symbol(memory, elf, "native_audio_effect", "<B")
            native.write_symbol(memory, elf, "native_grid", seed.to_bytes(2, "little"), 36)
            native.set_traffic_timer(memory, elf, 50000, rearm=90000, rear=1400,
                                     ticks=0, pcm=bool(pcm), ready=1500)
        elif frame == transition + 1:
            tick, rearm, draw, rear, ready, ticks, pcm = native.read_symbol(
                memory, elf, "native_grid", "<52xIIIHHBB")
            assert (rearm, rear, ready, ticks) == (0, 0, 0, 2)
            assert tick == 50000 + (249600 if pcm else 245760) - 82287
            assert draw > 0
            assert native.read_symbol(memory, elf, "native_grid", "<36xH6xB") == (seed, 2)

    native.run(image, native.RANKED_LAUNCH, probe=probe)
    print("Ranked entry: rearm replaces queued qualification events and keeps the service phase")


def test_camera_routes(image, elf, scheduled=False):
    outcomes = []
    for cockpit in (False, True):
        first = None

        def probe(frame, memory):
            nonlocal first
            if frame <= native.RANKED_READY:
                return
            _, speed, _, contacts, _, _ = native.traffic_state(memory, elf)
            if contacts and first is None:
                mode, = native.read_symbol(memory, elf, "native_race", "<23xB")
                first = frame - native.RANKED_READY, speed, mode
            line, = native.read_symbol(memory, elf, "native_audio_publish_line", "<H")
            assert 160 <= line < 192, (frame, line)

        inputs = ["1 input A UP", "2519 input A"] if cockpit else ["2520 input A"]
        native.run(image, native.RANKED_LAUNCH + inputs, probe=probe)
        assert first is not None
        outcomes.append(first)
    chase, cockpit = outcomes
    assert chase[1:] == (0, 2)
    if scheduled:
        assert cockpit[1:] == (0, 2)
        print(f"Held throttle: chase stops at period {chase[0]}, cockpit stops at period {cockpit[0]}")
    else:
        assert cockpit[1] > 0 and cockpit[2] == 0
        print(f"Held throttle: chase stops at period {chase[0]}, cockpit brushes at period {cockpit[0]}")


def test_road_scroll(image, elf, scheduled=False):
    start = native.RANKED_READY
    base = (0x12000 // 1280) * 1280
    subdivisions = 8 if scheduled else 2
    phases = 20 * subdivisions
    maps = set()

    def probe(frame, memory):
        stage = frame - start
        if 0 < stage <= phases:
            distance = base + (stage - 1) * (64 // subdivisions)
            offsets = native.read_symbol(memory, elf, "scan_scroll", "<161I")
            page = (distance >> 8) & 255
            line = 50 + (page & 15) * 8 + (3 if distance & 128 else 0)
            expected = [492] * 56 + [4] * 104
            if line <= 155:
                for row in range(line, line + 2):
                    expected[row] |= (160 - row) << 16
            assert offsets == tuple(expected + expected[-1:]), distance
            control, = struct.unpack("<H", ctypes.string_at(memory[0x04000000] + 8, 2))
            phase = (stage - 1) % 3
            assert control >> 8 == (28, 29, 31)[phase]
            maps.add(ctypes.string_at(memory[0x06000000] + (control >> 8) * 2048 + 7 * 64, 13 * 64))
        if 0 <= stage < phases:
            native.setup_traffic(memory, elf, base + stage * (64 // subdivisions))
            native.write_symbol(memory, elf, "native_grid", bytes((stage % 3,)), 90)
            native.write_symbol(memory, elf, "road_draw_wait", struct.pack("<I", 1))

    native.run(image, native.RANKED_LAUNCH + [f"{phases} input"], probe=probe)
    assert len(maps) == 3
    print(f"Road scroll: all three cartridge maps and {phases} transverse-strip positions")


def test_ranked_runtime(image, elf, scheduled_motion=False, scheduled_throttle=False):
    test_dispatch(image, elf)
    test_rejected_slot(image, elf)
    test_contact_traffic_push(image, elf)
    test_stored_contact_eligibility(image, elf)
    test_scan_before_draw(image, elf)
    test_rear_draw_order(image, elf)
    scheduled = scheduled_motion or scheduled_throttle
    if scheduled:
        test_scheduled_travel(image, elf)
    else:
        test_draw_sample(image, elf)
    if scheduled_throttle:
        test_scan_after_draw(image, elf)
        test_second_contact_after_speed_loss(image, elf)
        test_scheduled_throttle(image, elf)
        test_scheduled_manual_throttle(image, elf)
        test_mid_speed_cadence(image, elf)
        test_ranked_curve_timer(image, elf)
        test_ranked_wall_timer(image, elf)
        test_ranked_crash_exit(image, elf)
        test_ranked_restart_mixer(image, elf)
        test_camera_traffic_timing(image, elf)
        test_cockpit_rearm_timing(image, elf)
        test_ranked_entry_rearm(image, elf)
        test_ranked_slot_retires_at_draw(image, elf)
        test_ranked_front_waits_for_pass(image, elf)
        test_ranked_stop_skips_traffic(image, elf)
    test_retired_bounds(image, elf)
    test_camera_hold(image, elf)
    native.test_ranked_inner_lane_motion(image, elf, scheduled=scheduled)
    test_road_scroll(image, elf, scheduled=scheduled)
    native.test_ranked_road_phase(image, elf, scheduled_throttle=scheduled_throttle)
    native.test_ranked_frame_budget(image, elf, projection=True)
    native.test_ranked_catch_up(image, elf, finish_cue=True)
    if scheduled_throttle:
        native.test_ranked_catch_up(image, elf, finish_cue=True, manual=True)
    test_camera_routes(image, elf, scheduled=scheduled)
    native.test_wet_manual_win(image, elf, require_clean=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--scheduled-motion", action="store_true")
    parser.add_argument("--scheduled-throttle", action="store_true")
    parser.add_argument("--full-race", action="store_true",
                        help="also exercise the menus, all ranked difficulties and retirement")
    args = parser.parse_args()
    image = (args.directory / "indy-500.gba").read_bytes()
    elf = native.symbols(args.directory / "runtime.elf")
    test_ranked_runtime(image, elf, scheduled_motion=args.scheduled_motion,
                        scheduled_throttle=args.scheduled_throttle)
    if args.full_race:
        native.test_startup(image, elf, None)
        native.test_selections(image, elf, None)
        native.test_sound_test(image, elf, None)
        native.test_pause_resume(image, elf, scheduled=args.scheduled_motion or args.scheduled_throttle)
        native.test_pause_during_wall_crash(image, elf)
        native.test_ranked_campaign(image, elf, None)


if __name__ == "__main__":
    main()
