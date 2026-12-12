using System.Collections.Generic;
using System.IO;

// Runtime-ready graphics from the validated input cartridge. Source rectangles
// were identified from the race DMA trace.
internal static class NativeRaceAssets
{
    private const int WallCrashTileCount = 188; // Remaining OBJ tiles after WALL_CRASH_TILE in native_view.c.
    private const int CockpitUploadTileCount = 160; // COCKPIT_UPLOAD_TILES in native_view.c.
    private const int LzBlockBytes = 512;
    private static void WriteCurvature(BinaryWriter output, byte[] cart)
    {
        // Immediate operands in 80:53A3, which folds the lap coordinate into
        // one half before selecting a curvature class. Export the data relation.
        int[] thresholds = { 0x53ac, 0x53b1, 0x53b6, 0x53bb, 0x53c0, 0x53c5, 0x53ca, 0x53cf };
        int[] classes = { 0x53d6, 0x53dc, 0x53e0, 0x53e4, 0x53e8, 0x53e4, 0x53e0, 0x53dc, 0x53d6 };
        for (int position = 0; position < 256; ++position)
        {
            int folded = position < 128 ? position : 255 - position;
            int segment = 0;
            while (segment < thresholds.Length && folded >= cart[thresholds[segment] - 0x4000 + 1])
                ++segment;
            output.Write(cart[classes[segment] - 0x4000 + 1]);
        }
    }

    private static byte MaskedPixel(byte[] cart, int page, int x, int y)
    {
        byte color = Tiles.Pixel(cart, page, x, y);
        byte mask = Tiles.Pixel(cart, page + 1, x, y);
        return mask > 1 ? (byte)1 : color > 1 ? color : (byte)0;
    }

    private static void WriteSky(BinaryWriter output, byte[] cart, int page, int top)
    {
        var sky = new byte[56, 200];
        for (int y = 0; y < 56; ++y)
            for (int x = 0; x < 200; ++x)
                sky[y, x] = y < 46 ? Tiles.Pixel(cart, page, x, top + y) : (byte)1;
        Tiles.Write(output, sky);
    }

    private static void WriteSplash(BinaryWriter output, byte[] cart)
    {
        // The right-hand 51x27 water spray from the weather blits at 80:53EE.
        var spray = new byte[32, 64];
        for (int y = 0; y < 27; ++y)
            for (int x = 0; x < 51; ++x)
                spray[y, x] = MaskedPixel(cart, 0x08, 0xcd + x, y);
        Tiles.Write(output, spray);
    }

    private static void WriteCar(BinaryWriter output, byte[] cart)
    {
        WriteChaseCar(output, cart, 0x81);
    }

    internal static void WriteChaseCar(BinaryWriter output, byte[] cart, int id)
    {
        int record = 0x515c + 5 * id;
        int width = cart[record], height = cart[record + 1];
        int sx = cart[record + 2], sy = cart[record + 3], page = cart[record + 4] & 63;
        for (int top = 0; top < 128; top += 64)
            for (int left = 0; left < 128; left += 64)
            {
                var part = new byte[top == 0 ? 64 : 32, 64];
                for (int y = 0; y < part.GetLength(0) && top + y < height; ++y)
                    for (int x = 0; x < 64 && left + x < width; ++x)
                        part[y, x] = MaskedPixel(cart, page, sx + left + x, sy + top + y);
                Tiles.Write(output, part);
            }
    }

    private static void WriteRival(BinaryWriter output, byte[] cart)
    {
        // DMA pages 60/61: the forward-facing pair observed at frame 3966,
        // followed by the closer frame 4086 rectangle used as an affine OBJ.
        var far = new byte[16, 16];
        for (int y = 0; y < 10; ++y)
            for (int x = 0; x < 12; ++x)
                far[3 + y, 2 + x] = MaskedPixel(cart, 0x20, 0xe9 + x, 0x45 + y);
        Tiles.Write(output, far);
        var near = new byte[32, 64];
        for (int y = 0; y < 30; ++y)
            for (int x = 0; x < 33; ++x)
                near[1 + y, 15 + x] = MaskedPixel(cart, 0x20, 0xdc + x, 0x26 + y);
        Tiles.Write(output, near);
    }

    private static void MaskedPiece(byte[,] image, byte[] cart, int page,
                                     int sourceX, int sourceY, int x, int y, int width, int height,
                                     int direction)
    {
        // The DMA source wraps at a 16 KiB page boundary. Apply the mask
        // and color passes in cartridge draw order.
        for (int column = 0; column < width && x + column < 200; ++column)
            for (int row = 0; row < height && y + row < image.GetLength(0); ++row)
            {
                int source = ((sourceX + column * direction) * 256 + sourceY + row) & 0xffff;
                int sx = source >> 8, sy = source & 255;
                if (Tiles.Pixel(cart, page + 1, sx, sy) > 1) image[y + row, x + column] = 1;
                byte color = Tiles.Pixel(cart, page, sx, sy);
                if (color > 1) image[y + row, x + column] = color;
            }
    }

    internal static void DrawDescriptor(byte[,] image, byte[] cart, int id, int destination, bool reverse,
                                        int top = 0, int skip = 0, int widthOverride = 0)
    {
        // Five-byte records read by 80:4BE6. The destination words use LCD coordinates.
        int descriptor = 0x515c + id * 5;
        int width = cart[descriptor], height = cart[descriptor + 1];
        int sourceX = cart[descriptor + 2] + (reverse ? width - 1 : 0);
        int sourceY = cart[descriptor + 3];
        MaskedPiece(image, cart, cart[descriptor + 4] - 0x40, sourceX + (reverse ? -skip : skip), sourceY,
                     destination >> 8, (destination & 255) - top,
                     widthOverride == 0 ? width : widthOverride, height, reverse ? -1 : 1);
    }

    private static int TableWord(byte[] cart, int table, int index)
    {
        int offset = table - 0x4000 + index * 2;
        return (cart[offset] << 8) | cart[offset + 1];
    }

    private static void WriteFinishArt(BinaryWriter output, byte[] cart)
    {
        // 80:57F0 chooses each position and uses the opposite source direction
        // for countdowns below six. The GBA can flip the shared OBJ artwork.
        int[] descriptors = { 0x30, 0x32, 0x37, 0x3f, 0x41, 0x1b, 0x1a };
        long start = output.BaseStream.Position;
        foreach (int id in descriptors) output.Write(0u);
        for (int countdown = 0; countdown <= 10; ++countdown)
        {
            int id = TableWord(cart, 0x8c84, countdown);
            int position = TableWord(cart, 0x8cbc, countdown);
            output.Write((byte)(position >> 8));
            output.Write((byte)position);
            output.Write((byte)System.Array.IndexOf(descriptors, id));
            output.Write((byte)(countdown < 6 ? 1 : 0));
        }
        // 81:7349 precedes the regular departure in cockpit view. Each
        // near pose combines a forward and a reversed half at LCD X=100.
        output.Write(5u << 16);
        output.Write(6u << 16);
        var offsets = new uint[descriptors.Length];
        int cacheBytes = 0;
        for (int pose = 0; pose < descriptors.Length; ++pose)
        {
            var image = new byte[160, 224];
            var positions = new List<ushort>();
            int id = descriptors[pose];
            if (pose < 5) DrawDescriptor(image, cart, id, 0, false);
            else
            {
                int position = pose == 5 ? 0x015b : 0x0e5e;
                DrawDescriptor(image, cart, id, position, false);
                DrawDescriptor(image, cart, id, 0x6400 | (position & 255), true);
            }
            using (var graphics = new MemoryStream())
            using (var writer = new BinaryWriter(graphics))
            {
                for (int y = 0; y < 160; y += 32)
                    for (int x = 0; x < 224; x += 32)
                    {
                        var block = new byte[32, 32];
                        bool visible = false;
                        for (int row = 0; row < 32; ++row)
                            for (int col = 0; col < 32; ++col)
                            {
                                byte pixel = image[y + row, x + col];
                                block[row, col] = pixel;
                                visible |= pixel != 0;
                            }
                        if (!visible) continue;
                        positions.Add((ushort)(y << 8 | x));
                        Tiles.Write(writer, block);
                    }
                if (positions.Count > 28) throw new InvalidDataException("Finish art exceeds its OBJ tile range.");
                cacheBytes += positions.Count * 512;
                if (cacheBytes > 73728) throw new InvalidDataException("Finish art exceeds its work RAM cache.");
                offsets[pose] = checked((uint)(output.BaseStream.Position - start));
                output.Write((ushort)positions.Count);
                output.Write((ushort)cart[0x515c + id * 5]);
                foreach (ushort position in positions) output.Write(position);
                if ((positions.Count & 1) != 0) output.Write((ushort)0);
                byte[] data = graphics.ToArray();
                for (int offset = 0; offset < data.Length; offset += LzBlockBytes)
                    GbaLz77.WriteBlock(output, data, offset, LzBlockBytes);
            }
        }
        long end = output.BaseStream.Position;
        output.BaseStream.Position = start;
        foreach (uint offset in offsets) output.Write(offset);
        output.BaseStream.Position = end;
    }

    private static void WriteWallCrash(BinaryWriter output, byte[] cart)
    {
        const int frames = 18;
        var offsets = new uint[frames];
        int packedBytes = 0;
        using (var frameData = new MemoryStream())
        using (var frameWriter = new BinaryWriter(frameData))
        {
            for (int frame = 0; frame < frames; ++frame)
            {
                int countdown = 18 - frame;
                var image = new byte[160, 224];
                // 80:54B3 and 80:5580 draw in two different source directions.
                if (countdown >= 10)
                {
                    int i = countdown - 10;
                    int destination = TableWord(cart, 0x902c, i);
                    DrawDescriptor(image, cart, TableWord(cart, 0x9080, i), destination, false);
                    if (i <= 5)
                        DrawDescriptor(image, cart, TableWord(cart, 0x9068, i),
                                       destination + TableWord(cart, 0x9074, i), false);
                }
                else
                {
                    DrawDescriptor(image, cart, TableWord(cart, 0x9094, countdown),
                                   TableWord(cart, 0x9018, countdown), true);
                    if (countdown >= 4)
                        DrawDescriptor(image, cart, TableWord(cart, 0x9040, countdown),
                                       TableWord(cart, 0x9054, countdown), true);
                }

                var positions = new List<ushort>();
                var pixels = new List<byte>();
                for (int y = 0; y < 160; y += 16)
                    for (int x = 0; x < 224; x += 16)
                    {
                        var block = new byte[16, 16];
                        bool visible = false;
                        for (int row = 0; row < 16; ++row)
                            for (int column = 0; column < 16; ++column)
                            {
                                byte pixel = image[y + row, x + column];
                                block[row, column] = pixel;
                                visible |= pixel != 0;
                            }
                        if (!visible) continue;
                        using (var packed = new MemoryStream(128))
                        using (var writer = new BinaryWriter(packed))
                        {
                            Tiles.Write(writer, block);
                            byte[] bytes = packed.ToArray();
                            var occupied = new bool[4];
                            int count = 0;
                            for (int tile = 0; tile < 4; ++tile)
                            {
                                for (int offset = 0; offset < 32; ++offset)
                                    occupied[tile] |= bytes[tile * 32 + offset] != 0;
                                if (occupied[tile]) ++count;
                            }
                            if (count > 2) positions.Add((ushort)((y << 8) | (x + 20)));
                            for (int start = 0; start < bytes.Length; start += 32)
                            {
                                if (count <= 2)
                                {
                                    int tile = start / 32;
                                    if (!occupied[tile]) continue;
                                    int left = x + (tile & 1) * 8;
                                    int top = y + (tile >> 1) * 8;
                                    positions.Add((ushort)(((top | 1) << 8) | (left + 20)));
                                }
                                for (int b = start; b < start + 32; ++b) pixels.Add(bytes[b]);
                            }
                        }
                    }
                if (positions.Count > 64) throw new InvalidDataException("Wall crash exceeds reserved OBJ slots.");
                if (pixels.Count > WallCrashTileCount * 32) throw new InvalidDataException("Wall crash exceeds its OBJ tile range.");
                packedBytes += pixels.Count;

                offsets[frame] = checked((uint)frameData.Position);
                frameWriter.Write((ushort)positions.Count);
                frameWriter.Write((ushort)(pixels.Count / 32));
                foreach (ushort value in positions) frameWriter.Write(value);
                if ((positions.Count & 1) != 0) frameWriter.Write((ushort)0);
                byte[] data = pixels.ToArray();
                for (int start = 0; start < data.Length; start += LzBlockBytes)
                    GbaLz77.WriteBlock(frameWriter, data, start, System.Math.Min(LzBlockBytes, data.Length - start));
            }
            if (packedBytes > 86016) throw new InvalidDataException("Wall crash exceeds its work RAM cache.");
            uint headerSize = frames * 4;
            foreach (uint offset in offsets) output.Write(headerSize + offset);
            output.Write(frameData.ToArray());
        }
    }

    private static byte[][] CockpitFrames(byte[] cart)
    {
        var frames = new byte[18][];
        for (int pose = 0; pose < 9; ++pose)
        for (int phase = 0; phase < 2; ++phase)
        {
            var cockpit = new byte[64, 224];
            bool reverse = pose <= 4;
            int wheel = reverse ? pose : pose - 5;
            int even = TableWord(cart, phase == 0 ? 0x8fbe : 0x8fb4, wheel);
            int odd = TableWord(cart, phase == 0 ? 0x8fc8 : 0x8faa, wheel);
            DrawDescriptor(cockpit, cart, reverse ? even : odd,
                              TableWord(cart, reverse ? 0x8fe6 : 0x8fd2, wheel), reverse, 108);
            DrawDescriptor(cockpit, cart, reverse ? odd : even, TableWord(cart, 0x8fdc, wheel), reverse, 108);
            DrawDescriptor(cockpit, cart, 0x10, 0x236e, false, 108);
            DrawDescriptor(cockpit, cart, TableWord(cart, 0x8f8c, wheel),
                              TableWord(cart, reverse ? 0x8f96 : 0x8fa0, wheel), reverse, 108);
            using (var data = new MemoryStream())
            using (var frame = new BinaryWriter(data))
            {
                for (int part = 0; part < 4; ++part)
                {
                    int width = part == 3 ? 32 : 64;
                    var tile = new byte[64, width];
                    for (int y = 0; y < 64; ++y)
                        for (int x = 0; x < width; ++x)
                            tile[y, x] = cockpit[y, part * 64 + x];
                    Tiles.Write(frame, tile);
                }
                frames[pose * 2 + phase] = data.ToArray();
            }
        }
        return frames;
    }

    private static bool CockpitTileChanges(byte[][] frames, int tile)
    {
        // Each tread phase has its own VRAM slot, initially loaded with pose zero.
        for (int frame = 2; frame < frames.Length; ++frame)
            for (int b = tile * 32; b < (tile + 1) * 32; ++b)
                if (frames[frame][b] != frames[frame & 1][b]) return true;
        return false;
    }

    private static void WriteCockpit(BinaryWriter output, byte[] cart)
    {
        byte[][] frames = CockpitFrames(cart);
        var spans = new List<ushort>();
        int first = -1, last = -1, uploadTiles = 0;
        for (int tile = 0; tile < frames[0].Length / 32; ++tile)
        {
            if (!CockpitTileChanges(frames, tile)) continue;
            // Including a one-tile gap saves a second DMA setup.
            if (first >= 0 && tile > last + 2)
            {
                int count = last - first + 1;
                spans.Add((ushort)(first | count << 8));
                uploadTiles += count;
                first = -1;
            }
            if (first < 0) first = tile;
            last = tile;
        }
        if (first >= 0)
        {
            int count = last - first + 1;
            spans.Add((ushort)(first | count << 8));
            uploadTiles += count;
        }
        if (uploadTiles > CockpitUploadTileCount)
            throw new InvalidDataException("Cockpit pose exceeds the neutral tile cache.");
        output.Write((ushort)uploadTiles);
        output.Write((ushort)spans.Count);
        foreach (ushort span in spans) output.Write(span);
        if ((spans.Count & 1) != 0) output.Write((ushort)0);
        long turnsOffset = output.BaseStream.Position;
        output.Write(0u);
        for (int tread = 0; tread < 2; ++tread)
            for (int start = 0; start < frames[tread].Length; start += LzBlockBytes)
                GbaLz77.WriteBlock(output, frames[tread], start,
                                   System.Math.Min(LzBlockBytes, frames[tread].Length - start));
        long turnsStart = output.BaseStream.Position;
        output.BaseStream.Position = turnsOffset;
        output.Write(checked((uint)(turnsStart - turnsOffset)));
        output.BaseStream.Position = turnsStart;
        for (int frame = 2; frame < frames.Length; ++frame)
            foreach (ushort span in spans)
                output.Write(frames[frame], (span & 255) * 32, (span >> 8) * 32);
    }

    private static void WriteEngine(BinaryWriter output, byte[] cart, byte[] bios)
    {
        output.Write(bios, 0x5aa9, 16);
        // 80:4E6E classifies road speed. The AT table at 82:90D8 maps
        // that class to a gear.
        for (int speed = 0; speed < 256; ++speed)
        {
            int speedClass = speed == 0 ? 0 : 1;
            while (speedClass > 0 && speedClass <= 10 && speed > cart[0x0e77 + (speedClass - 1) * 5])
                ++speedClass;
            output.Write(cart[0x50d8 + speedClass]);
        }
        output.Write(cart, 0x4e23, 7); // RPM offsets in 81:7407
        output.Write((byte)0);
        output.Write(cart, 0x4e2a, 7); // 80:4EFC limits by manual gear
        output.Write((byte)0);
        output.Write(cart, 0x4b19, 5); // 81:783F top speeds
        for (int padding = 0; padding < 3; ++padding) output.Write((byte)0);
        for (int gear = 0; gear <= 6; ++gear)
        {
            int pointer = 0x4cd2 + gear * 2;
            int entry = (cart[pointer] << 8 | cart[pointer + 1]) - 0x4000;
            for (int rpm = 0; rpm < 8; ++rpm)
            {
                for (int channel = 0; channel < 2; ++channel)
                {
                    int sample = entry + rpm * 4 + channel * 2;
                    int period = cart[sample] | cart[sample + 1] << 8;
                    output.Write((600u << 16) / (uint)(period - 1));
                }
            }
        }
    }

    private static void WriteEffects(BinaryWriter output, byte[] cart)
    {
        // 80:5AC5 loads a three-byte descriptor from 82:8DA0. These
        // entries point to a three-byte length followed by packed PCM.
        const int entries = 0x1f, descriptorSize = 8;
        int[] ids = { 0x02, 0x03, 0x04, 0x05, 0x07, 0x08, 0x09,
                      0x0b, 0x0c, 0x0d, 0x0e, 0x0f, 0x10, 0x11, 0x12, 0x13, 0x1a, 0x1c, 0x1e };
        var start = new int[entries];
        var size = new int[entries];
        foreach (int id in ids)
        {
            int descriptor = 0x4da0 + id * 3;
            int header = (cart[descriptor] & 15) << 16 | cart[descriptor + 1] << 8 | cart[descriptor + 2];
            if (header > cart.Length - 3) throw new InvalidDataException("Invalid Indy 500 PCM pointer.");
            start[id] = header + 3;
            size[id] = cart[header] << 16 | cart[header + 1] << 8 | cart[header + 2];
            if (size[id] <= 0 || start[id] + size[id] > cart.Length)
                throw new InvalidDataException("Invalid Indy 500 PCM descriptor.");
        }
        int offset = entries * descriptorSize;
        for (int id = 0; id < entries; ++id)
        {
            output.Write(size[id] == 0 ? 0 : offset);
            output.Write(size[id]);
            offset += size[id];
        }
        for (int id = 0; id < entries; ++id)
            if (size[id] != 0) output.Write(cart, start[id], size[id]);
    }

    internal static void Write(byte[] cart, byte[] bios, BinaryWriter output)
    {
        long assetsStart = output.BaseStream.Position;
        // Tiles.Pixel reserves index 0 for transparency and maps LCD pixels to 1–4.
        Tiles.Palette(output, 0xdfff8f, 0xdfff8f, 0x8fcf8f, 0x6f8f4f,
                      0x0f4f2f, 0xb3b4af, 0x292a2a, 0x8fcf8f);
        WriteCurvature(output, cart);
        WriteEngine(output, cart, bios);
        var bezel = new byte[160, 240];
        Bezel.Draw(bezel);
        Tiles.Write(output, bezel);
        WriteSky(output, cart, 0x18, 56);
        WriteCar(output, cart);
        WriteRival(output, cart);
        WriteSky(output, cart, 0x36, 48);
        WriteSplash(output, cart);
        output.Write(bios, 0x56d4, 256);
        // Fast and slow time-trial limits selected by 81:7A1E and 81:79FE.
        for (int i = 0; i < 10; ++i)
        {
            int fast = 0x4f46 + i * 2, slow = 0x4f32 + i * 2;
            output.Write((ushort)(cart[fast] << 8 | cart[fast + 1]));
            output.Write((ushort)(cart[slow] << 8 | cart[slow + 1]));
        }
        // 81:7A7C reads overlapping words around 82:8F46 for podium spacing.
        output.Write(cart, 0x4f45, 8);
        // 81:602A selects a ranked rival speed from 82:9999.
        output.Write(cart, 0x5999, 6);
        output.Write((ushort)0); // Align the Direct Sound tables.
        long cockpitPointer = output.BaseStream.Position;
        output.Write(0u);
        output.Write(0u); // Wall crash offset
        output.Write(0u); // Finish art offset
        // 80:5225–5299 road edges and 81:6296–6B09 depth and rival bounds.
        output.Write(cart, 0x5120, 24);
        output.Write(cart, 0x599f, 0x2f2);
        output.Write((ushort)0);
        output.Write(cart, 0x4f72, 24); // 80:5835–5946 chase origins and extents
        long presentationPointer = output.BaseStream.Position;
        output.Write(0u);
        WriteEffects(output, cart);
        while (((output.BaseStream.Position - assetsStart) & 3) != 0) output.Write((byte)0);
        long cockpitStart = output.BaseStream.Position;
        WriteCockpit(output, cart);
        while (((output.BaseStream.Position - assetsStart) & 3) != 0) output.Write((byte)0);
        long crashStart = output.BaseStream.Position;
        WriteWallCrash(output, cart);
        long finishArtStart = output.BaseStream.Position;
        WriteFinishArt(output, cart);
        long presentationStart = output.BaseStream.Position;
        IndyPresentationAssets.Write(output, cart);
        long end = output.BaseStream.Position;
        output.BaseStream.Position = cockpitPointer;
        output.Write((uint)(cockpitStart - assetsStart));
        output.Write((uint)(crashStart - assetsStart));
        output.Write((uint)(finishArtStart - assetsStart));
        output.BaseStream.Position = presentationPointer;
        output.Write((uint)(presentationStart - assetsStart));
        output.BaseStream.Position = end;
    }
}
