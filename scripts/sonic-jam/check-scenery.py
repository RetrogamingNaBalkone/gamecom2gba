"""Compare cloud and waterfall shade pixels against original LCD checkpoints.

These are fed-input renderer diagnostics, not ordinary-controller acceptance.
Generate the reference captures named in CASES first (see the cartridge
capture scripts). --keep explicitly retains selected native PNGs.
"""
import argparse
from collections import Counter
import ctypes
import hashlib
import json
from pathlib import Path
import struct

from PIL import Image
import trace

ROOT = Path(__file__).resolve().parents[2]
CASES = {
    'cloud': ('reference-sonic3-full', '002659-stage-entry.png', 52, (0, 0, 200, 80)),
    'waterfall': ('reference-lift', '010439-rest.png', 1169, (90, 35, 170, 78)),
    # The LCD still uses camera X2608 at this checkpoint, so the column
    # begins at X144. The separate page3E/3F actor at X112..137 is outside
    # this asset comparison (bounded original DMA trace20705..20711).
    'pillar-before': ('reference-pillars-ordinary', '020710-before-column.png', 2967, (144, 138, 200, 160)),
    'rock-debris': ('reference-pillars-ordinary', '020710-before-column.png', 2967, (110, 128, 140, 158)),
    'pillar-contact': ('reference-pillars-ordinary', '020750-column-contact.png', 2974, (40, 100, 200, 160)),
    # Leave the bottom HUD portrait outside this terrain comparison.
    'sk-boss-camera': ('reference-sk-act3-clear', '049700-boss-hp3.png', 8306, (0, 32, 200, 140)),
}


def shades(im):
    data = list(im.convert('RGB').get_flattened_data())
    palette = sorted(Counter(data), key=lambda color: sum(color), reverse=True)
    if len(palette) > 4:
        raise ValueError('LCD checkpoint has more than four shades')
    return [palette.index(color) for color in data]


def check(rom, name, keep):
    capture, original_name, target, region = CASES[name]
    reference = ROOT / 'build/sonic-jam' / capture
    original = Image.open(reference / original_name).convert('RGB')
    feed = trace.inputs(reference)
    state = {'base': None, 'last': -1, 'shot': None}

    def probe(frame, memory):
        if 0x02000000 not in memory:
            return
        if state['base'] is None:
            data = ctypes.string_at(memory[0x02000000], 0x40000)
            offset = data.find(b'SONIC-JAM-RAM-1\0')
            if offset < 0:
                return
            state['base'] = memory[0x02000000] + offset
        data = ctypes.string_at(state['base'], 20)
        update = int.from_bytes(data[16:20], 'little')
        state['new'] = update != state['last']
        state['update'] = update
        if state['new']:
            state['last'] = update
            word = 0x100 | feed.get(update + 1, 0)
            ctypes.memmove(state['base'] + trace.FEED, word.to_bytes(4, 'little'), 4)

    def video(frame, shot):
        if state.get('update') != target or not state.get('new') or state['shot'] is not None:
            return
        width, height, raw = shot
        if len(raw) == width * height * 4:
            native = Image.frombytes('RGB', (width, height), raw, 'raw', 'BGRX')
        else:
            rgb = b''.join(bytes(((value >> 11 & 31) << 3, (value >> 5 & 63) << 2, (value & 31) << 3))
                           for (value,) in struct.iter_unpack('<H', raw))
            native = Image.frombytes('RGB', (width, height), rgb)
        state['shot'] = native

    menu_name = 'sonic-knuckles-tails.txt' if name == 'sk-boss-camera' else 'sonic3.txt'
    menus = (ROOT / 'scripts/sonic-jam' / menu_name).read_text().splitlines()
    menus = menus[:trace.gameplay_line(menus)]

    def tape():
        yield from menus
        for _ in range(target * 7 + 100):
            if state['shot'] is not None:
                return
            yield '1 input'

    trace.mgba.run(rom, tape(), probe=probe, video_probe=video)
    if state['shot'] is None:
        raise RuntimeError(f'{name}: native update{target} was not reached')
    native = state['shot'].crop((20, 0, 220, 160))
    before, after = shades(original), shades(native)
    left, top, right, bottom = region
    differences = [(x, y) for y in range(top, bottom) for x in range(left, right)
                   if before[y * 200 + x] != after[y * 200 + x]]
    if keep:
        keep.mkdir(parents=True, exist_ok=True)
        state['shot'].save(keep / f'{name}-update{target}.png')
    return {'case': name, 'original': str(reference / original_name), 'native_update': target,
            'region': region, 'pixel_differences': len(differences), 'first_differences': differences[:32]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom', type=Path, default=ROOT / 'build/sonic-jam/integrated/sonic-jam.gba')
    parser.add_argument('--case', choices=[*CASES, 'both', 'all'], default='both')
    parser.add_argument('--report', type=Path, default=ROOT / 'build/sonic-jam/scenery-pixel-report.json')
    parser.add_argument('--keep', type=Path, help='explicitly retain selected native frames here')
    args = parser.parse_args()
    rom = args.rom.read_bytes()
    names = list(CASES) if args.case == 'all' else ['cloud', 'waterfall'] if args.case == 'both' else [args.case]
    results = [check(rom, name, args.keep) for name in names]
    report = {'sha256': hashlib.sha256(rom).hexdigest(), 'rom_bytes': len(rom),
              'environment': 'mGBA libretro; original input and clock fed per update', 'results': results}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return int(any(item['pixel_differences'] for item in results))


if __name__ == '__main__':
    raise SystemExit(main())
