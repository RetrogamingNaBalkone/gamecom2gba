using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;

// Renders each level into three GBA background layers that share a tile
// dictionary. The runtime streams the visible tiles into VRAM.
// Far: 20:4D76 scenery. Back: 24:601E terrain, 24:61E4 extra terrain, 20:4E0D scenery.
// Front, drawn after the player by 20:4CB9: 24:6216 terrain and 20:4FBD scenery.
internal static class SonicLevels
{
    const int Levels = 12;
    static int B(int bank, int pc) { return SonicConversion.B(bank, pc); }
    static int W(int bank, int pc) { return SonicConversion.W(bank, pc); }

    // 24:603A: header (width, height, section count), then six-byte section records.
    static void Terrain(byte[,] canvas, int bank, int page, int header)
    {
        int sections = B(bank, header + 4);
        for (int s = 0, p = header + 5; s < sections; s++, p += 6) {
            int section = W(bank, p), ox = W(bank, p + 2), oy = W(bank, p + 4);
            int placements = B(bank, section + 4);
            for (int k = 0, q = section + 5; k < placements; k++, q += 5) {
                int metatile = W(bank, 0x8000 + 2 * B(bank, q));
                int x = ox + W(bank, q + 1), y = oy + W(bank, q + 3);
                int width = B(bank, metatile), height = B(bank, metatile + 1);
                for (int c = 0; c < width * height; c++) {
                    int cell = B(bank, metatile + 2 + c);
                    SonicConversion.Blit(canvas, page, (cell & 15) * 16, cell & 0xf0, 16, 16,
                                         x + c % width * 16, y + c / width * 16, true);
                }
            }
        }
    }

    // 20:4533 draws one scenery record from bank 21.
    static void Record(byte[,] canvas, int pointer, int x, int y, List<string> notes)
    {
        bool flipX = (pointer & 0x4000) != 0, flipY = (pointer & 0x8000) != 0;
        int record = 0x8000 | (pointer & 0x1fff);
        int word = W(0x21, record);
        if ((word & 0x8000) != 0) {
            int desc = 0x8000 | (word & 0x1fff);
            if ((word & 0x2000) != 0) notes.Add(String.Format("palette override at 21:{0:x4}", record));
            // 20:4545 copies pointer bit13 to BIOS r15 bit0: source-zero
            // transparency. A single-pass waterfall leaves the clouds behind
            // it visible through zero pixels (DMC82, not opaque DMC83).
            SonicConversion.Descriptor(canvas, desc, x, y, (word & 0x4000) != 0, flipX, flipY,
                                       (pointer & 0x2000) != 0);
        } else if ((word & 0x4000) != 0) {
            // 20:45BB: solid rectangle of width r9 and height from the next byte.
            int w = word & 0xff, h = B(0x21, record + 2);
            int ch = canvas.GetLength(0), cw = canvas.GetLength(1);
            for (int ty = Math.Max(0, y); ty < Math.Min(ch, y + h); ty++)
                for (int tx = Math.Max(0, x); tx < Math.Min(cw, x + w); tx++)
                    canvas[ty, tx] = (byte)(1 + (word >> 8 & 3));
        } else {
            // 20:45C4: a descriptor source clipped to the record's width and height.
            int desc = 0x8000 | (word & 0x1fff), w = B(0x21, record + 2), h = B(0x21, record + 3);
            SonicConversion.Blit(canvas, B(0x22, desc + 4), B(0x22, desc + 2), B(0x22, desc + 3),
                                 Math.Min(w, B(0x22, desc)), Math.Min(h, B(0x22, desc + 1)), x, y,
                                 (word & 0x2000) != 0, flipX, flipY, (pointer & 0x2000) != 0);
        }
    }

    // 20:4466 walks groups in bank 24. Groups gated by a RAM flag (bit 15 of
    // the group word) are excluded and listed in the conversion notes.
    static void Scenery(byte[,] canvas, int list, List<string> notes, int offsetX = 0, int offsetY = 0)
    {
        if (list == 0) return;
        int groups = B(0x24, list + 4);
        for (int g = 0, p = list + 5; g < groups; g++) {
            int pointer = W(0x24, p), gx = W(0x24, p + 2), gy = W(0x24, p + 4);
            p += 6;
            if ((pointer & 0x8000) != 0) {
                notes.Add(String.Format("gated group 24:{0:x4} flag 0227+{1:x2}&{2:x2}", p - 6, B(0x24, p + 1), B(0x24, p)));
                p += 2;
                continue;
            }
            int group = 0x6000 | (pointer & 0x1fff);
            int head = B(0x24, group);
            bool words = (head & 0x80) != 0;
            int q = group + (words ? 5 : 3);
            for (int e = 0; e < (head & 0x3f); e++) {
                int x, y;
                if (words) { x = (short)W(0x24, q); y = (short)W(0x24, q + 2); q += 4; }
                else { x = B(0x24, q); y = B(0x24, q + 1); q += 2; }
                Record(canvas, W(0x24, q), gx + x + offsetX, gy + y + offsetY, notes);
                q += 2;
            }
        }
    }

    // Mixed static/animated scenery uses a compact sixteen-phase rectangle.
    // An otherwise empty far layer can scroll its phase-zero map in hardware.
    static int[] AnimatedBounds(int list, int width, int height)
    {
        int left = width, top = height, right = 0, bottom = 0;
        for (int n = B(0x24, list + 4), p = list + 5; n > 0; --n, p += 6) {
            int pointer = W(0x24, p), group = 0x6000 | (pointer & 0x1fff);
            int x = W(0x24, p + 2), y = W(0x24, p + 4);
            bool words = (B(0x24, group) & 0x80) != 0;
            int w = words ? W(0x24, group + 1) : B(0x24, group + 1);
            int h = words ? W(0x24, group + 3) : B(0x24, group + 2);
            left = Math.Min(left, x); top = Math.Min(top, y);
            right = Math.Max(right, x + w); bottom = Math.Max(bottom, y + h + 60);
            if ((pointer & 0x8000) != 0) p += 2;
        }
        return new[] {left / 16, top / 16, (Math.Min(width, right) + 15) / 16 - left / 16,
                       (Math.Min(height, bottom) + 15) / 16 - top / 16};
    }

    static bool Empty(byte[,] canvas)
    {
        foreach (byte pixel in canvas) if (pixel != 0) return false;
        return true;
    }

    sealed class Dictionary
    {
        readonly Dictionary<string, int> tiles = new Dictionary<string, int>();
        internal readonly List<byte[]> Tiles = new List<byte[]>();
        readonly Dictionary<ulong, int> blocks = new Dictionary<ulong, int>();
        internal readonly List<ulong> Blocks = new List<ulong>();

        internal Dictionary()
        {
            Tiles.Add(new byte[32]);
            tiles.Add(Convert.ToBase64String(new byte[32]), 0);
            Blocks.Add(0);
            blocks.Add(0, 0);
        }

        static byte[] Orient(byte[] tile, bool h, bool v)
        {
            var result = new byte[32];
            for (int y = 0; y < 8; y++)
                for (int x = 0; x < 8; x++) {
                    int sx = h ? 7 - x : x, sy = v ? 7 - y : y;
                    int p = tile[sy * 4 + sx / 2] >> (sx % 2 * 4) & 15;
                    result[y * 4 + x / 2] |= (byte)(p << (x % 2 * 4));
                }
            return result;
        }

        // Tile ID in bits 0-13 and horizontal/vertical flip in bits 14/15.
        // Flipped copies share a tile.
        internal int Tile(byte[] tile)
        {
            for (int o = 0; o < 4; o++) {
                int id;
                if (tiles.TryGetValue(Convert.ToBase64String(Orient(tile, (o & 1) != 0, (o & 2) != 0)), out id))
                    return id | o << 14;
            }
            if (Tiles.Count == 16384) throw new InvalidDataException("Too many terrain tiles.");
            tiles.Add(Convert.ToBase64String(tile), Tiles.Count);
            Tiles.Add(tile);
            return Tiles.Count - 1;
        }

        internal int Block(ulong entries)
        {
            int id;
            if (!blocks.TryGetValue(entries, out id)) {
                id = Blocks.Count;
                blocks.Add(entries, id);
                Blocks.Add(entries);
            }
            return id;
        }
    }

    static ushort[] Blocks(byte[,] canvas, Dictionary dictionary, int columns, int rows)
    {
        var map = new ushort[columns * rows];
        int height = canvas.GetLength(0), width = canvas.GetLength(1);
        var tile = new byte[32];
        for (int by = 0; by < rows; by++)
            for (int bx = 0; bx < columns; bx++) {
                ulong entries = 0;
                for (int t = 0; t < 4; t++) {
                    Array.Clear(tile, 0, 32);
                    bool empty = true;
                    int left = bx * 16 + t % 2 * 8, top = by * 16 + t / 2 * 8;
                    for (int y = 0; y < 8; y++)
                        for (int x = 0; x < 8; x++) {
                            int px = left + x, py = top + y;
                            int p = px < width && py < height ? canvas[py, px] : 0;
                            if (p != 0) empty = false;
                            tile[y * 4 + x / 2] |= (byte)(p << (x % 2 * 4));
                        }
                    ulong entry = empty ? 0u : (ulong)dictionary.Tile((byte[])tile.Clone());
                    entries |= entry << (16 * t);
                }
                int id = dictionary.Block(entries);
                if (id > 65535) throw new InvalidDataException("Too many terrain blocks.");
                map[by * columns + bx] = (ushort)id;
            }
        return map;
    }

    static void Dump(string path, byte[,] canvas)
    {
        int h = canvas.GetLength(0), w = canvas.GetLength(1);
        string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try {
            using (var file = new FileStream(temp, FileMode.CreateNew, FileAccess.Write))
            using (var gzip = new GZipStream(file, CompressionMode.Compress))
            using (var output = new BinaryWriter(gzip)) {
                output.Write(System.Text.Encoding.ASCII.GetBytes(String.Format("P5 {0} {1} 255\n", w, h)));
                var shade = new byte[] { 128, 255, 170, 85, 0 };
                var row = new byte[w];
                for (int y = 0; y < h; y++) {
                    for (int x = 0; x < w; x++) row[x] = shade[canvas[y, x]];
                    output.Write(row);
                }
            }
            Program.Publish(temp, path);
        } finally {
            File.Delete(temp);
        }
    }

    internal static void Write(BinaryWriter output)
    {
        string dump = Environment.GetEnvironmentVariable("GAMECOM2GBA_DUMP");
        string selection = Environment.GetEnvironmentVariable("GAMECOM2GBA_DUMP_LEVEL");
        int dumpLevel = -1;
        bool dumpAll = String.Equals(selection, "all", StringComparison.OrdinalIgnoreCase);
        if (!String.IsNullOrEmpty(dump) && !dumpAll &&
            (!Int32.TryParse(selection, NumberStyles.AllowHexSpecifier, CultureInfo.InvariantCulture, out dumpLevel) ||
             dumpLevel < 0 || dumpLevel >= Levels))
            throw new ArgumentException("Set GAMECOM2GBA_DUMP_LEVEL to a level from 00 to 0B, or to all.");

        var file = output.BaseStream;
        long start = file.Position;
        output.Write(Levels);
        for (int i = 0; i < Levels; i++) output.Write(0);
        for (int level = 0; level < Levels; level++) {
            SonicConversion.Align(output);
            long here = file.Position;
            file.Position = start + 4 + 4 * level;
            output.Write((uint)(here - start));
            file.Position = here;

            int pair = (level >> 1) & ~1;
            int bank = B(0x24, 0x6018 + pair), page = B(0x24, 0x6019 + pair);
            int main = W(0x24, 0x6000 + 2 * level), front = W(0x24, 0x61fe + 2 * level);
            int width = Math.Max(W(bank, main), W(bank, front)), height = Math.Max(W(bank, main + 2), W(bank, front + 2));
            int extra = level >= 8 ? W(0x24, 0x61dc + 2 * (level - 8)) : 0;
            if (extra != 0) { width = Math.Max(width, W(0x2a, extra)); height = Math.Max(height, W(0x2a, extra + 2)); }
            var notes = new List<string>();
            var far = new byte[height, width];
            if ((level & 0xc) == 0) {
                // 20:4D76: level00 first draws the static forest at24:7512.
                // Levels00/02/03 then draw the list at20:4DD5 lower by0258.
                if (level == 0) Scenery(far, 0x7512, notes);
            }
            int animatedList = level < 4 && level != 1 ? W(0x20, 0x4dd5 + 2 * level) : 0;
            byte[,] farStatic = far;
            bool farScroll = animatedList != 0 && Empty(farStatic);
            if (animatedList != 0) {
                far = (byte[,])farStatic.Clone();
                Scenery(far, animatedList, notes);
            }
            var back = new byte[height, width];
            Terrain(back, bank, page, main);
            if (extra != 0) Terrain(back, 0x2a, 0x4e, extra);
            Scenery(back, W(0x20, 0x4ddd + 2 * level), notes);
            // 20:4E35 draws the list of 20:4DF5 lower by 02B2/30, which advances every
            // update; the runtime draws it as sprites (objects_lift).
            var fore = new byte[height, width];
            Terrain(fore, bank, page, front);
            Scenery(fore, W(0x20, 0x4fa5 + 2 * level), notes);

            int columns = (width + 15) / 16, rows = (height + 15) / 16;
            var dictionary = new Dictionary();
            ushort[] backMap = Blocks(back, dictionary, columns, rows);
            ushort[] foreMap = Blocks(fore, dictionary, columns, rows);
            ushort[] farMap = Blocks(far, dictionary, columns, rows);
            int[] animated = animatedList == 0 ? null : AnimatedBounds(animatedList, width, height);
            ushort[][] phases = animated == null || farScroll ? null : new ushort[16][];
            if (phases != null) {
                int ox = animated[0] * 16, oy = animated[1] * 16;
                int aw = animated[2] * 16, ah = animated[3] * 16;
                for (int phase = 0; phase < 16; ++phase) {
                    var canvas = new byte[ah, aw];
                    for (int y = 0; y < ah && y + oy < height; ++y)
                        for (int x = 0; x < aw && x + ox < width; ++x)
                            canvas[y, x] = farStatic[y + oy, x + ox];
                    Scenery(canvas, animatedList, notes, -ox, -oy + 4 * phase);
                    phases[phase] = Blocks(canvas, dictionary, animated[2], animated[3]);
                }
            }
            if (dictionary.Tiles.Count > 16384)
                throw new InvalidDataException(String.Format("Level {0:x2} needs {1} tiles.", level, dictionary.Tiles.Count));
            if (!String.IsNullOrEmpty(dump) && (dumpAll || dumpLevel == level)) {
                Directory.CreateDirectory(dump);
                Dump(Path.Combine(dump, String.Format("level{0:x2}-far.pgm.gz", level)), far);
                Dump(Path.Combine(dump, String.Format("level{0:x2}-back.pgm.gz", level)), back);
                Dump(Path.Combine(dump, String.Format("level{0:x2}-front.pgm.gz", level)), fore);
            }
            if (Environment.GetEnvironmentVariable("GAMECOM2GBA_NOTES") != null)
                Console.Error.WriteLine("level {0:x2}: {1}x{2}, {3} blocks, {4} tiles{5}", level, width, height,
                    dictionary.Blocks.Count, dictionary.Tiles.Count, notes.Count == 0 ? "" : "; " + String.Join("; ", notes));

            // Header: pixel size, block columns/rows, then offsets from the level start.
            output.Write((ushort)width); output.Write((ushort)height);
            output.Write((ushort)columns); output.Write((ushort)rows);
            output.Write((ushort)dictionary.Blocks.Count); output.Write((ushort)dictionary.Tiles.Count);
            long table = file.Position;
            var parts = new long[6];
            foreach (var part in parts) output.Write(0);
            var maps = new[] { backMap, foreMap, farMap };
            for (int m = 0; m < 3; m++) {
                parts[m] = file.Position;
                foreach (var b in maps[m]) output.Write(b);
                SonicConversion.Align(output);
            }
            parts[3] = file.Position; foreach (var b in dictionary.Blocks) output.Write(b);
            parts[4] = file.Position; foreach (var t in dictionary.Tiles) output.Write(t);
            if (animated != null) {
                parts[5] = file.Position;
                // Rows bit15: the complete far layer translates, with no
                // static content. BG3 scrolls the ordinary phase-zero map.
                for (int i = 0; i < animated.Length; ++i)
                    output.Write((ushort)(animated[i] | (i == 3 && farScroll ? 0x8000 : 0)));
                long offsets = file.Position;
                for (int phase = 0; phase < 16; ++phase) output.Write(0);
                for (int phase = 0; !farScroll && phase < 16; ++phase) {
                    long data = file.Position;
                    file.Position = offsets + phase * 4;
                    output.Write((uint)(data - here));
                    file.Position = data;
                    foreach (var block in phases[phase]) output.Write(block);
                }
            }
            long end = file.Position;
            file.Position = table;
            foreach (var part in parts) output.Write(part == 0 ? 0u : (uint)(part - here));
            file.Position = end;
        }
    }
}
