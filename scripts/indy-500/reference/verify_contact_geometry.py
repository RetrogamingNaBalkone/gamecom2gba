"""Check collision slot order and geometry against a Tigerbyte contacts.csv capture."""

import argparse
from collections import Counter
import csv
import ctypes
from pathlib import Path

from capture import SHA256, SIZE, read_verified_archive


def contact(player, rival):
    """Predict overlap and edge classification from the stored LCD bounds."""
    if not any(rival):
        return None
    left, top, right, bottom = player
    x, y, width, height = rival
    # 81:79AE adds packed coordinate pairs before testing individual bytes.
    end = ((x << 8) | y) + ((width << 8) | height)
    end_x, end_y = (end & 0xffff).to_bytes(2, "big")
    if not (x <= left <= end_x or x <= right <= end_x):
        return None
    if not (y <= top <= end_y or y <= bottom <= end_y):
        return None
    if (left <= end_x <= ((left + 3) & 255) or
            x <= right <= ((x + 3) & 255) or top <= end_y <= ((top + 3) & 255)):
        return "glancing"
    return "direct"


def check_scan(scan, counts, native=None):
    entry = scan[0]
    bounds = bytes.fromhex(entry["rectangles"])
    records = bytes.fromhex(entry["records"])
    if len(bounds) != 16 or len(records) != 15:
        raise ValueError("Invalid rectangle or record payload")

    matches = []
    for slot in range(3):
        rival = bounds[4 + slot * 4:8 + slot * 4]
        kind = contact(bounds[:4], rival)
        if native is not None:
            native.check_contact(entry, bounds[:4], rival, kind)
        if kind:
            matches.append((slot, kind))
    slot, kind = matches[0] if matches else (None, None)
    probes = [row["pc"] for row in scan if row["pc"] in ("42de", "42e3", "42e9")]
    expected_probes = ["42de", "42e3", "42e9"][:3 if slot is None else slot + 1]
    dispatches = [int(row["r0"]) for row in scan if row["pc"] == "42fe"]
    expected_type = None if slot is None else records[slot * 5 + 1]
    expected_dispatches = [] if expected_type is None else [expected_type]
    if probes != expected_probes or dispatches != expected_dispatches:
        where = f"frame {entry['frame']}, cycle {entry['cycle']}"
        raise ValueError(f"{where}: predicted {expected_probes} / {expected_dispatches}, "
                         f"traced {probes} / {dispatches}")

    counts["scans"] += 1
    if any(bounds[4:]):
        counts["scans with rival bounds"] += 1
    if slot is None:
        counts["misses"] += 1
        return
    counts[f"slot {slot + 1}"] += 1
    lane, _, low, high, lap = records[slot * 5:slot * 5 + 5]
    player = (int(entry["lap"]) << 16) | int(entry["distance"])
    position = (lap << 16) | (high << 8) | low
    if lane != 0x80 and position < player:
        counts["selected records behind player"] += 1
    if len(matches) > 1:
        counts["multiple overlaps"] += 1
    if expected_type in (1, 2):
        return
    if expected_type == 0:
        kind = "direct"
    # A low-speed direct hit subsequently reaches the same speed-loss branch.
    response = next((row["pc"] for row in scan if row["pc"] in ("43e1", "43fc")), None)
    expected_response = "43e1" if kind == "glancing" else "43fc"
    if response != expected_response:
        raise ValueError(f"frame {entry['frame']}: predicted {kind} ({expected_response}), got {response}")
    counts[kind] += 1


def verify(path, native=None):
    counts = Counter()
    scan = []
    with path.open(newline="") as capture:
        for row in csv.DictReader(capture):
            pc = row["pc"]
            if pc == "42de":
                if scan:
                    raise ValueError(f"frame {row['frame']}: missing return from preceding scan")
                scan = [row]
            elif scan:
                scan.append(row)
                if pc == "40db":
                    check_scan(scan, counts, native)
                    scan = []
    if not counts["scans"]:
        raise ValueError("No complete collision scans in the capture")
    if scan:
        counts["incomplete final scan"] += 1
    return counts


def verify_rectangle_writes(path, watch_path):
    """Reconstruct the four stored rectangles from the CPU write watch."""
    def timestamp(row):
        return int(row["frame"]), int(row["cycle"])

    bounds = bytearray(16)
    last_write = [None] * 4
    contact_ages = []
    samples = 0
    slot = None
    with path.open(newline="") as capture, watch_path.open(newline="") as watched:
        writes = iter(csv.DictReader(watched))
        write = next(writes, None)
        for row in csv.DictReader(capture):
            at = timestamp(row)
            while write is not None and timestamp(write) < at:
                address = int(write["address"], 16) - 0x220
                if 0 <= address < len(bounds):
                    bounds[address] = int(write["value"], 16)
                    last_write[address // 4] = timestamp(write)
                write = next(writes, None)
            actual = bytes.fromhex(row["rectangles"])
            if bounds != actual:
                raise ValueError(f"frame {at[0]}, cycle {at[1]}: reconstructed {bounds.hex()}, "
                                 f"traced {actual.hex()} at {row['pc']}")
            samples += 1
            pc = row["pc"]
            if pc in ("42de", "42e3", "42e9"):
                slot = ("42de", "42e3", "42e9").index(pc)
            elif pc == "42fe" and slot is not None:
                updated = last_write[slot + 1]
                if updated is None:
                    raise ValueError(f"frame {at[0]}: no rectangle write for slot {slot + 1}")
                contact_ages.append(at[0] - updated[0])
    if not samples:
        raise ValueError("No rectangle samples in the capture")
    return samples, contact_ages


def verify_player_projection(path, native=None):
    """Check the two chase paths and the fixed cockpit bounds."""
    counts = Counter()
    origin = extent = None
    with path.open(newline="") as capture:
        for row in csv.DictReader(capture):
            pc = row["pc"]
            if pc in ("584b", "58d1"):
                origin = (int(row["r0"]) << 8) | int(row["r1"])
                extent = None
                continue
            elif pc in ("5853", "58d9"):
                extent = (int(row["r0"]) << 8) | int(row["r1"])
                continue
            elif pc in ("58a6", "592c") and origin is not None and extent is not None:
                # 80:5857 adds the packed coordinate words. 80:5949 and
                # 80:5955 gate the later horizontal shift.
                end = (origin + extent) & 0xffff
                lateral = int(row["lateral_byte"])
                if 0x50 <= lateral <= 0x7f:
                    shift = lateral & 0x2f
                    counts["chase right lane writes"] += 1
                elif 0x80 <= lateral <= 0xaf:
                    shift = -(~lateral & 0x2f)
                    counts["chase left lane writes"] += 1
                else:
                    shift = 0
                expected = bytes((((origin >> 8) + shift) & 255, origin & 255,
                                  ((end >> 8) + shift) & 255, end & 255))
                origin = extent = None
                counts["chase player writes"] += 1
            elif pc == "596f":
                expected = bytes((64, 124, 136, 160))
                counts["cockpit player writes"] += 1
            else:
                continue
            actual = bytes.fromhex(row["rectangles"])[:4]
            if actual != expected:
                raise ValueError(f"frame {row['frame']}, cycle {row['cycle']}, PC {pc}: "
                                 f"predicted player bounds {expected.hex()}, saw {actual.hex()}")
            if native is not None:
                native.check_player(row, actual)
    if not counts["chase player writes"] and not counts["cockpit player writes"]:
        raise ValueError("No complete player projection writes in the capture")
    return counts


def verify_road_phase(path):
    """Reconstruct E6 from the three ranked advance sites and check each road draw."""
    sites = {"751f": "fast motion", "754c": "course-byte carry", "78e2": "brake decrement"}
    counts = Counter()
    phase = None
    with path.open(newline="") as capture:
        for row in csv.DictReader(capture):
            pc = row["pc"]
            if pc != "5183" and pc not in sites:
                continue
            actual = int(row["road_phase"])
            if actual >= 6 or (phase is not None and actual != phase):
                raise ValueError(f"Frame {row['frame']}, PC {pc}: E6 is {actual}, expected {phase}")
            phase = actual
            if pc == "5183":
                counts["road phase draw samples"] += 1
            else:
                phase = (phase + 1) % 6
                counts[sites[pc]] += 1
    if not counts["road phase draw samples"]:
        raise ValueError("No road phase draw samples in the capture")
    return counts


def verify_projection_updates(path):
    """Check rival rectangle writes using the state at each routine entry."""
    counts = Counter()
    expected = None
    with path.open(newline="") as capture:
        for row in csv.DictReader(capture):
            pc = row["pc"]
            if pc not in ("6079", "60af", "60c0", "60f8", "6128"):
                continue
            where = f"frame {row['frame']}, cycle {row['cycle']}, PC {pc}"
            bounds = bytearray.fromhex(row["rectangles"])
            records = bytearray.fromhex(row["records"])
            if len(bounds) != 16 or len(records) != 15:
                raise ValueError(f"{where}: invalid rectangle or record payload")
            if pc in ("6079", "60f8"):
                if expected is not None:
                    raise ValueError(f"{where}: preceding projection update did not return")
                if pc == "60f8":
                    race_flags = int(row["race_flags"])
                    traffic_flags = int(row["traffic_flags"])
                    repair = race_flags & 8 and int(row["impact_mode"]) == 3
                    if race_flags & 1 or not traffic_flags & 8 or not (repair or race_flags & 4):
                        raise ValueError(f"{where}: unexpected bulk clear outside its race mode")
                    # 81:6108 clears the first two bytes of each rival rectangle.
                    # Width and height are left as they were.
                    for slot in range(3):
                        bounds[4 + 4 * slot:6 + 4 * slot] = b"\0\0"
                        records[5 * slot] = 0x80
                    expected = "6128", bounds, records, "bulk origin clears"
                    counts["rail repair bulk entries" if repair else "full-stop bulk entries"] += 1
                    continue
                slot = int(row["draw_slot"], 16) - 0x220
                if slot not in (4, 8, 12):
                    raise ValueError(f"{where}: unexpected rival slot {row['draw_slot']}")
                special = 1 <= int(row["draw_type"]) <= 3
                if special != bool(int(row["draw_phase"])):
                    expected = "60af", bounds, records, "retained rectangles"
                elif int(row["r0"]) == 0x80:
                    bounds[slot:slot + 4] = bytes(4)
                    expected = "60af", bounds, records, "empty slot clears"
                else:
                    bounds[slot:slot + 4] = bytes.fromhex(row["draw_candidate"])
                    expected = "60c0", bounds, records, "rival writes"
            elif expected is not None:
                end, predicted_bounds, predicted_records, label = expected
                if (pc, bounds, records) != (end, predicted_bounds, predicted_records):
                    raise ValueError(f"{where}: {label} predicted {end} / {predicted_bounds.hex()} / "
                                     f"{predicted_records.hex()}, saw {pc} / {bounds.hex()} / {records.hex()}")
                counts[label] += 1
                if pc == "6128" and any(bounds[6:8] + bounds[10:12] + bounds[14:16]):
                    counts["bulk clears preserving nonzero extent"] += 1
                expected = None
    if expected is not None:
        counts["incomplete final projection update"] += 1
    if not counts["rival writes"] and not counts["empty slot clears"] and not counts["bulk origin clears"]:
        raise ValueError("No complete rival projection writes in the capture")
    return counts


RIVAL_SHAPE_PATHS = ("645d", "655d", "65b7", "66d3", "6836", "6846", "6927", "6ae7")
RIVAL_DEPTH_CALLS = {"6144": ("6147", 0), "6181": ("6184", 1), "61be": ("61c1", 2)}
RIVAL_DEPTH_RETURNS = ("6147", "6184", "61c1")


def rival_depth_review(row, slot, cart):
    """Return the depth handler's status, index, Y bias and selected case."""
    start = slot * 5
    lane, _, low, high, rival_lap = bytes.fromhex(row["records"])[start:start + 5]
    previous_index = int(row["shape_index_base"])
    previous_bias = int(row["shape_y_bias"])
    if int(row["r0"]) != lane:
        raise ValueError(f"Frame {row['frame']}: depth input lane disagrees with slot {slot + 1}")
    if lane == 0x80:
        return lane, previous_index, previous_bias, "empty slot"
    lap = int(row["lap"])
    position = int(row["distance"])
    rival_position = (high << 8) | low
    if rival_lap < lap:
        clearance = (0xff00 - rival_position + position) & 0xffff
        if clearance < 0x200:
            return 7, 7, 0, "previous-lap close"
        return 0xff, 0xff, previous_bias, "previous-lap retired"
    if rival_lap > lap:
        depth = (0xff00 - position + rival_position) & 0xffff
        if rival_lap != lap + 1 or depth >= 0x1200:
            return 0xff, 0xff, previous_bias, "later-lap out of range"
        index = cart[0x5c7f + (depth >> 8)]
        return index, index, 0, "next-lap visible"
    if rival_position == position:
        return 6, 6, 0, "same-lap level"
    if rival_position < position:
        if position - rival_position < 0x300:
            return 7, 7, 0, "same-lap close"
        return 0xff, 0xff, previous_bias, "same-lap passed"
    depth = rival_position - position
    if depth >= 0x1200:
        return 0xff, 0xff, previous_bias, "same-lap out of range"
    index = cart[0x5c7f + (depth >> 8)]
    return index, index, 0, "same-lap ahead"


def road_edges(row, cart):
    """Predict the road fields written by 80:5180 before the depth pass."""
    curvature = int(row["curvature"])
    lateral = int(row["lateral_byte"])
    signed = lateral if lateral < 128 else lateral - 256
    first = min(200, max(0, cart[0x5120 + curvature] + signed))
    if first:
        return first, max(0, 116 - first)
    return first, min(200, (cart[0x512c + curvature] - lateral) & 255)


def flat_rival_placement(row, depth_index, edges):
    """Predict the origin and lane spread before lateral camera correction."""
    road_a = (edges[1] + 2) & 255
    road_b = (0xc6 - edges[0]) & 255
    origin = ((road_a + road_b) // 2 - depth_index * 5) & 255
    lane = int(row["shape_lane"])
    distance = min(lane, 256 - lane)
    spread = ((distance * 5) // 32 * (depth_index + 2)) & 255
    return ("6390" if lane < 128 else "6689"), origin, spread


def curved_rival_placement(row, depth_index, edges):
    """Predict both road edges and the scaled lane distance on a tight bend."""
    origin = max(0, ((200 - edges[0]) & 255) - 4)
    lane = int(row["shape_lane"])
    outer = min(255, origin + depth_index * 21)
    inner = (origin - 38 + (depth_index * 5 if lane < 128 else 0)) & 255
    distance = min(lane, 256 - lane)
    spread = (((outer - inner) & 255) * distance) // 128
    return inner, outer, spread


def rival_shape_index(base, kind, flags):
    if kind == 0:
        return (base + 0x17) & 255
    if kind <= 3:
        return (base + 0x26) & 255
    return base if flags & 0x10 else (base >> 1) + 0x0f


def rival_horizontal(row, base, cart, initial, curved, edges):
    """Return the cartridge clipping branch and its horizontal coordinate."""
    lateral = int(row["lateral_byte"])
    lane = int(row["shape_lane"])
    index = rival_shape_index(base, int(row["draw_type"]), int(row["race_flags"]))
    coarse_width = cart[0x5ae1 + index]
    if curved:
        inner, outer, spread = initial
        span = (outer - inner) & 255
        if lane < 128:
            crop = (-inner) & 255
            if inner >= outer and spread <= crop:
                crop -= spread
                if lateral > 0x30:
                    crop += span * (min(lateral, 0x6f) - 0x20) // 128
                return "6ae7", crop & 255
            x = (inner + spread) & 255
        elif inner >= outer:
            return "6ae7", (-inner + spread) & 255
        else:
            x = inner
    else:
        _, x, spread = initial

    if lane < 128:
        if not curved:
            pivot = (0xc6 - edges[0]) & 255
            x = (x if x < pivot else (-x) & 255) + spread
        if x >= 200:
            return None, 0
        if lateral < 0x30 or lateral > 0xd0:
            amount = 0
        elif lateral < 0x80:
            amount = min(lateral, 0x6f) - 0x20
        else:
            amount = 0x41 if lateral <= 0x90 else 0xd0 - lateral
    else:
        x = (x if x < 200 else (-x) & 255) - spread
        if x < 0:
            return "66d3", -x
        if lateral <= 0x30 or lateral > 0xd0:
            return "6927", x
        if lateral < 0x80:
            amount = min(lateral, 0x6f) - 0x30
        else:
            amount = 0xd0 - max(lateral, 0x90)

    if curved:
        correction = span * amount // 128
    else:
        correction = ((amount * 5) // 32 * (base + 2)) & 255
    if lateral < 0x80:
        x -= correction
        if x < 0:
            return ("645d" if lane < 128 else "66d3"), -x
    else:
        x = (x + correction) & 255
    if x >= 200:
        return None, 0
    if lane < 128:
        return ("65b7" if x + coarse_width <= 200 else "655d"), x
    return ("6836" if x + coarse_width <= 200 else "6846"), x


def rival_shape(row, cart, base, y_bias, placement):
    """Compute the final candidate after horizontal placement and shape selection."""
    index = rival_shape_index(base, int(row["draw_type"]), int(row["race_flags"]))
    if int(row["shape_page"]) != 0x82 or int(row["draw_slot"], 16) != index:
        raise ValueError(f"Unexpected rival shape page/index at frame {row['frame']}")
    lane = int(row["shape_lane"])
    curvature = int(row["curvature"])
    lateral = int(row["lateral_byte"])
    pc, coordinate = placement
    observed_x, observed_y, old_width, old_height = bytes.fromhex(row["draw_candidate"])
    observed_coordinate = observed_y if pc == "6ae7" else observed_x
    if row["pc"] != pc or observed_coordinate != coordinate:
        raise ValueError(f"Frame {row['frame']}: predicted placement {pc}/{coordinate}, "
                         f"saw {row['pc']}/{observed_coordinate}")
    x = coordinate
    y = (cart[0x599f + index] + y_bias) & 255
    if pc in ("645d", "66d3", "6ae7"):
        if pc == "6ae7":
            width = cart[0x5b3d + index] - coordinate
            height_table = 0x5bc7
        else:
            width = cart[0x5ae1 + index] - x
            sharp = curvature > (2 if pc == "645d" else 4)
            height_table = 0x5bc7 if sharp else 0x5b6b
        if width <= 0:
            return bytes((0, 0, old_width, old_height))
        if pc == "645d" and base == 7 and lateral >= 0x60 and lane <= 0x2a:
            width -= 12
        elif pc == "66d3" and base >= 6 and 0x60 <= lateral < 0x80 and (lane >= 0x80 or lane <= 0x10):
            width -= 12
        return bytes((0, y, width & 255, cart[height_table + index]))
    if pc in ("655d", "6846"):
        width = 200 - x
        if pc == "6846" and base == 7 and lateral <= 0x90 and lane >= 0xd0:
            width -= 18
            x += 18
            if width <= 0:
                return bytes((0, 0, width & 255, old_height))
        height_table = 0x5bc7 if pc == "6846" and curvature > 4 else 0x5b6b
        return bytes((x, y, width, cart[height_table + index]))
    if (pc == "65b7" and curvature > 2) or (pc == "6927" and curvature > 4):
        width_table, height_table, trim_table = 0x5b3d, 0x5bc7, 0x5c51
    elif (lane <= 0x30 if pc == "65b7" else lane > 0xcf):
        width_table, height_table, trim_table = 0x5ae1, 0x5b99, 0x5c23
    else:
        width_table, height_table, trim_table = 0x5b0f, 0x5b6b, 0x5bf5
    width = cart[width_table + index]
    height = cart[height_table + index]
    trim = cart[trim_table + index]
    return bytes((x, y, width, height - trim if height > trim else height))


class NativeCollisionView(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint8) for name in
                ("lateral", "curvature", "phase", "full_size", "edge_x", "edge_y")]


class NativeProjection:
    """Run the same collision source as the GBA against the captured inputs."""

    def __init__(self, library, cart):
        self.data = cart[0x5120:0x5138] + cart[0x599f:0x5c91] + bytes(2)
        self.library = ctypes.CDLL(str(library.resolve()))
        self.player_data = cart[0x4f72:0x4f8a]
        self.library.indy_player_bounds.argtypes = (ctypes.c_char_p, ctypes.c_uint, ctypes.c_int, ctypes.c_uint)
        self.library.indy_player_bounds.restype = ctypes.c_uint32
        self.library.indy_bounds_contact.argtypes = (ctypes.c_uint32, ctypes.c_uint32)
        self.library.indy_bounds_contact.restype = ctypes.c_uint
        self.library.indy_collision_road.argtypes = (ctypes.c_char_p, ctypes.POINTER(NativeCollisionView))
        self.library.indy_collision_road.restype = None
        self.library.indy_rival_bounds.argtypes = (ctypes.c_char_p, ctypes.POINTER(NativeCollisionView),
                                                 ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint32)
        self.library.indy_rival_bounds.restype = ctypes.c_uint32

    def check_player(self, row, expected):
        pose = int(row["player_pose"])
        if pose >= 128:
            pose -= 256
        actual = self.library.indy_player_bounds(self.player_data, row["pc"] == "596f",
                                                 pose, int(row["lateral_byte"])).to_bytes(4, "little")
        if actual != expected:
            raise ValueError(f"Frame {row['frame']}: native player bounds {actual.hex()}, expected {expected.hex()}")

    def check_contact(self, row, player, rival, expected):
        result = self.library.indy_bounds_contact(int.from_bytes(player, "little"), int.from_bytes(rival, "little"))
        actual = (None, "glancing", "direct")[result]
        if actual != expected:
            raise ValueError(f"Frame {row['frame']}: native classification {actual}, expected {expected}")

    def check_road(self, row, expected):
        view = NativeCollisionView(int(row["lateral_byte"]), int(row["curvature"]))
        self.library.indy_collision_road(self.data, ctypes.byref(view))
        actual = view.edge_x, view.edge_y
        if actual != expected:
            raise ValueError(f"Frame {row['frame']}: native road {actual}, expected {expected}")

    def check_shape(self, row, depth, phase, edges, expected):
        view = NativeCollisionView(int(row["lateral_byte"]), int(row["curvature"]), phase,
                                   bool(int(row["race_flags"]) & 16), *edges)
        scratch = int.from_bytes(bytes.fromhex(row["draw_candidate"]), "little")
        result = self.library.indy_rival_bounds(self.data, ctypes.byref(view), depth,
                                               int(row["shape_lane"]), int(row["draw_type"]), scratch)
        actual = result.to_bytes(4, "little")
        if actual != expected:
            raise ValueError(f"Frame {row['frame']}, path {row['pc']}: "
                             f"native bounds {actual.hex()}, expected {expected.hex()}")


def verify_rival_shapes(path, cart, native=None):
    """Check depth review, initial horizontal placement and clipped bounds."""
    counts = Counter()
    pending = None
    depth_pending = None
    depth_base = depth_bias = None
    y_bias = None
    phase = 0
    flat = None
    curved = None
    placement = None
    road_pending = edges = None
    checked_slots = [False] * 3
    probe_slot = None
    with path.open(newline="") as capture:
        for row in csv.DictReader(capture):
            pc = row["pc"]
            if pc == "5183":
                road_pending = road_edges(row, cart)
                if native is not None:
                    native.check_road(row, road_pending)
            elif pc == "51d3" and road_pending is not None:
                actual = int(row["road_e8"]), int(row["road_e9"])
                if actual != road_pending:
                    raise ValueError(f"Frame {row['frame']}: predicted road fields {road_pending}, saw {actual}")
                counts["road edge updates"] += 1
                edges = road_pending
                road_pending = None
            elif pc in RIVAL_DEPTH_CALLS:
                if depth_pending is not None:
                    raise ValueError(f"Frame {row['frame']}: unpaired depth review")
                return_pc, slot = RIVAL_DEPTH_CALLS[pc]
                depth_pending = return_pc, rival_depth_review(row, slot, cart)
            elif pc in RIVAL_DEPTH_RETURNS and depth_pending is not None:
                return_pc, (result, depth_base, depth_bias, case) = depth_pending
                actual = (int(row["r0"]), int(row["shape_index_base"]), int(row["shape_y_bias"]))
                if pc != return_pc or actual != (result, depth_base, depth_bias):
                    raise ValueError(f"Frame {row['frame']}: {case} predicted "
                                     f"{return_pc}/{(result, depth_base, depth_bias)}, saw {pc}/{actual}")
                counts[f"depth review {case}"] += 1
                depth_pending = None
            elif pc == "6314" and depth_bias is not None:
                # 80:4877 leaves E6 modulo three in R00. 81:631B
                # subtracts that remainder from the depth review's Y bias.
                phase = int(row["road_phase"])
                y_bias = (depth_bias - phase % 3) & 255
            elif pc == "632a" and depth_base is not None and edges is not None:
                flat = flat_rival_placement(row, depth_base, edges)
                placement = rival_horizontal(row, depth_base, cart, flat, False, edges)
            elif pc in ("6390", "6689") and flat is not None:
                actual = pc, int(row["r1"]), int(row["r7"])
                if actual != flat:
                    raise ValueError(f"Frame {row['frame']}: flat placement predicted {flat}, saw {actual}")
                counts[f"flat placement path {pc}"] += 1
                flat = None
            elif pc == "69ef" and depth_base is not None and edges is not None:
                curved = curved_rival_placement(row, depth_base, edges)
                placement = rival_horizontal(row, depth_base, cart, curved, True, edges)
            elif pc == "6a63" and curved is not None:
                actual = int(row["r1"]), int(row["r15"]), int(row["r7"])
                if actual != curved:
                    raise ValueError(f"Frame {row['frame']}: curved placement predicted {curved}, saw {actual}")
                counts["curved placement"] += 1
                curved = None
            elif pc in RIVAL_SHAPE_PATHS:
                if pending is not None:
                    raise ValueError(f"Frame {row['frame']}: unpaired rival shape")
                if y_bias is None and counts["rival candidates computed"]:
                    raise ValueError(f"Frame {row['frame']}: missing rival Y-bias input")
                if y_bias is not None and int(row["shape_y_bias"]) != y_bias:
                    raise ValueError(f"Frame {row['frame']}: incorrect rival Y-bias")
                pending = row
            elif pc == "6079":
                if flat is not None or curved is not None:
                    raise ValueError(f"Frame {row['frame']}: unfinished initial placement")
                computed = pending is not None and y_bias is not None and placement is not None
                if computed:
                    expected = rival_shape(pending, cart, depth_base, y_bias, placement)
                    actual = bytes.fromhex(row["draw_candidate"])
                    if actual != expected:
                        raise ValueError(f"Frame {row['frame']}, cycle {row['cycle']}, "
                                         f"path {pending['pc']}: predicted {expected.hex()}, saw {actual.hex()}")
                    if native is not None:
                        native.check_shape(pending, depth_base, phase, edges, actual)
                    counts["rival candidates computed"] += 1
                    counts[f"rival shape path {pending['pc']}"] += 1
                elif placement is not None:
                    if placement[0] is not None or row["draw_candidate"][:4] != "0000":
                        raise ValueError(f"Frame {row['frame']}: unmatched horizontal placement {placement}")
                    counts["offscreen origins cleared"] += 1
                special = 1 <= int(row["draw_type"]) <= 3
                if special == bool(int(row["draw_phase"])):
                    slot = (int(row["draw_slot"], 16) - 0x224) // 4
                    if slot not in (0, 1, 2):
                        raise ValueError(f"Frame {row['frame']}: unexpected rival rectangle slot")
                    checked_slots[slot] = computed and int(row["r0"]) != 0x80
                    if checked_slots[slot]:
                        counts["computed rival candidates stored"] += 1
                pending = None
                depth_base = depth_bias = None
                y_bias = None
                placement = None
            elif pc == "6128":
                checked_slots[:] = [False] * 3
            elif pc in ("42de", "42e3", "42e9"):
                probe_slot = ("42de", "42e3", "42e9").index(pc)
            elif pc == "42fe" and probe_slot is not None and checked_slots[probe_slot]:
                counts["contacts using computed candidates"] += 1
    if not counts["rival candidates computed"]:
        raise ValueError("No complete rival shapes on the traced paths")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--watch", type=Path, help="watch.csv from --watch 0220-022f")
    parser.add_argument("--projection", action="store_true", help="check draw-phase rectangle writes")
    parser.add_argument("--road-phase", action="store_true", help="check ranked E6 advances and draw samples")
    parser.add_argument("--rival-shapes", type=Path, metavar="CARTRIDGE_ZIP",
                        help="check rival depth, placement and dimensions against the verified ROM")
    parser.add_argument("--native-projection", type=Path, metavar="LIBRARY",
                        help="also check the host build of native_collision.c")
    args = parser.parse_args()
    if args.native_projection and not args.rival_shapes:
        parser.error("--native-projection requires --rival-shapes")
    cart = read_verified_archive(args.rival_shapes, "sha256", SHA256, SIZE) if args.rival_shapes else None
    native = NativeProjection(args.native_projection, cart) if args.native_projection else None
    for label, count in verify(args.capture, native).items():
        print(f"{label}: {count}")
    if args.projection:
        for label, count in (verify_player_projection(args.capture, native) +
                             verify_projection_updates(args.capture)).items():
            print(f"{label}: {count}")
    if args.road_phase:
        for label, count in verify_road_phase(args.capture).items():
            print(f"{label}: {count}")
    if args.rival_shapes:
        for label, count in verify_rival_shapes(args.capture, cart, native).items():
            print(f"{label}: {count}")
    if args.watch:
        samples, ages = verify_rectangle_writes(args.capture, args.watch)
        print(f"Rectangle samples matched: {samples}")
        if ages:
            print(f"Oldest selected rectangle: written {max(ages)} frames earlier")
            print(f"Contacts with rectangles from earlier video periods: {sum(age != 0 for age in ages)}")


if __name__ == "__main__":
    main()
