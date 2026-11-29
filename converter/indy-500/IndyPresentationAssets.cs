using System;
using System.Collections.Generic;
using System.IO;

internal static class IndyPresentationAssets
{
    private const int RoadTile = 641; // After the bezel tiles.

    private static void WriteRoad(BinaryWriter output, byte[] cart)
    {
        var indices = new Dictionary<string, int>();
        using (var graphics = new MemoryStream())
        {
            // 80:52BC and 80:529A use E6 modulo three for the road fill
            // and the page 44/45 streaks. Keep the streaks in LCD coordinates.
            int[] fillTop = {46, 52, 56};
            for (int phase = 0; phase < 3; ++phase)
            {
                int top = phase == 0 ? 114 : 115;
                var road = new byte[104, 256];
                for (int y = 56; y < 160; ++y)
                    for (int x = 0; x < 256; ++x)
                    {
                        int screenX = x - 24;
                        byte pixel = Tiles.Pixel(cart, 0x19, 200 + (screenX + 40) % 20, y - fillTop[phase]);
                        if (y >= top && y < top + 45 && screenX >= 0 && screenX < 200)
                        {
                            int sourceX = phase == 2 ? 199 - screenX : screenX;
                            byte color = Tiles.Pixel(cart, 4, sourceX, 211 + y - top);
                            if (color != 1) pixel = color;
                            if (Tiles.Pixel(cart, 5, sourceX, 211 + y - top) != 1) pixel = 1;
                        }
                        road[y - 56, x] = pixel;
                    }
                using (var packed = new MemoryStream())
                {
                    using (var writer = new BinaryWriter(packed, System.Text.Encoding.UTF8, true))
                        Tiles.Write(writer, road);
                    byte[] tiles = packed.ToArray();
                    for (int at = 0; at < tiles.Length; at += 32)
                    {
                        string key = Convert.ToBase64String(tiles, at, 32);
                        int index;
                        if (!indices.TryGetValue(key, out index))
                        {
                            index = RoadTile + indices.Count;
                            indices.Add(key, index);
                            graphics.Write(tiles, at, 32);
                        }
                        output.Write(checked((ushort)index));
                    }
                }
            }
            if (RoadTile + indices.Count > 1024)
                throw new InvalidDataException("Indy road graphics need " + indices.Count + " tiles.");
            output.Write(indices.Count);
            output.Write(graphics.ToArray());
        }
    }

    private static void WriteRails(BinaryWriter output, byte[] cart)
    {
        // The bend table at 82:9114 picks the base rail drawing. Keep the
        // cropped left and right views as independent GBA background maps.
        const int variants = 6;
        long table = output.BaseStream.Position;
        for (int i = 0; i < variants; ++i) output.Write(0u);
        var offsets = new uint[variants];
        for (int i = 0; i < variants; ++i)
        {
            offsets[i] = checked((uint)(output.BaseStream.Position - table));
            int entry = 0x5114 + i * 2;
            int descriptor = 0x515c + 5 * (cart[entry] << 8 | cart[entry + 1]);
            int width = Math.Min(200, (int)cart[descriptor]);
            int height = cart[0x50e4 + i * 2];
            int page = cart[descriptor + 4] & 63;
            int tileCount = ((height + 7) / 8) * 32;
            var rail = new byte[tileCount / 4, 256];
            for (int y = 0; y < height; ++y)
                for (int x = 0; x < width; ++x)
                {
                    int address = ((cart[descriptor + 2] + x) * 256 + cart[descriptor + 3] + y) & 65535;
                    byte color = Tiles.Pixel(cart, page, address >> 8, address & 255);
                    byte mask = Tiles.Pixel(cart, page + 1, address >> 8, address & 255);
                    rail[y, x] = mask > 1 ? (byte)1 : color > 1 ? color : (byte)0;
                }
            var right = new ushort[tileCount];
            var left = new ushort[tileCount];
            var indices = new Dictionary<string, ushort>();
            using (var packed = new MemoryStream())
            using (var graphics = new MemoryStream())
            {
                using (var writer = new BinaryWriter(packed, System.Text.Encoding.UTF8, true))
                    Tiles.Write(writer, rail);
                byte[] tiles = packed.ToArray();
                indices.Add(Convert.ToBase64String(new byte[32]), 0);
                graphics.Write(new byte[32], 0, 32);
                for (int tile = 0; tile < tileCount; ++tile)
                {
                    string key = Convert.ToBase64String(tiles, tile * 32, 32);
                    ushort index;
                    if (!indices.TryGetValue(key, out index))
                    {
                        index = checked((ushort)indices.Count);
                        indices.Add(key, index);
                        graphics.Write(tiles, tile * 32, 32);
                    }
                    right[tile] = index;
                    left[tile ^ 31] = (ushort)(index | 1 << 10);
                }
                if (indices.Count > 384) throw new InvalidDataException("Indy rail exceeds background memory.");
                output.Write(indices.Count);
                output.Write(tileCount / 2);
                foreach (ushort tile in right) output.Write(tile);
                foreach (ushort tile in left) output.Write(tile);
                output.Write(graphics.ToArray());
            }
        }
        long end = output.BaseStream.Position;
        output.BaseStream.Position = table;
        foreach (uint offset in offsets) output.Write(offset);
        output.BaseStream.Position = end;
    }

    private static void WriteRoadMarks(BinaryWriter output, byte[] cart)
    {
        // 80:5BA4 indexes the six straightaway drawings by the low nibble of C8.
        long table = output.BaseStream.Position;
        var offsets = new uint[6];
        foreach (uint offset in offsets) output.Write(offset);
        for (int phase = 0; phase < offsets.Length; ++phase)
        {
            offsets[phase] = (uint)(output.BaseStream.Position - table);
            int entry = 0x4b34 + 2 * phase;
            int id = cart[entry] << 8 | cart[entry + 1];
            int x = cart[entry + 12], y = cart[entry + 13];
            var image = new byte[160, 200];
            NativeRaceAssets.DrawDescriptor(image, cart, id, x << 8 | y, false);
            var objects = new List<uint>();
            using (var data = new MemoryStream())
            using (var tiles = new BinaryWriter(data))
            {
                int record = 0x515c + 5 * id;
                int right = Math.Min(200, x + cart[record]);
                int bottom = Math.Min(160, y + cart[record + 1]);
                for (int top = y; top < bottom; top += 32)
                    for (int left = x; left < right; left += 32)
                    {
                        int minX = 32, minY = 32, maxX = -1, maxY = -1;
                        for (int row = 0; row < 32 && top + row < bottom; ++row)
                            for (int col = 0; col < 32 && left + col < right; ++col)
                                if (image[top + row, left + col] != 0)
                                {
                                    minX = Math.Min(minX, col);
                                    minY = Math.Min(minY, row);
                                    maxX = Math.Max(maxX, col);
                                    maxY = Math.Max(maxY, row);
                                }
                        if (maxX < 0) continue;
                        minX &= ~7;
                        minY &= ~7;
                        int w = maxX - minX < 8 ? 8 : maxX - minX < 16 ? 16 : 32;
                        int h = maxY - minY < 8 ? 8 : maxY - minY < 16 ? 16 : 32;
                        int shape = w == h ? 0 : w > h ? 1 : 2;
                        int size = w == h ? (w == 8 ? 0 : w == 16 ? 1 : 2) :
                                   Math.Max(w, h) == 16 ? 0 : Math.Min(w, h) == 8 ? 1 : 2;
                        objects.Add((uint)((top + minY) | shape << 14 |
                                          (20 + left + minX) << 16 | size << 30));
                        objects.Add((uint)(data.Position / 32));
                        var block = new byte[h, w];
                        for (int row = 0; row < h && minY + row < 32 && top + minY + row < bottom; ++row)
                            for (int col = 0; col < w && minX + col < 32 && left + minX + col < right; ++col)
                                block[row, col] = image[top + minY + row, left + minX + col];
                        Tiles.Write(tiles, block);
                    }
                if (objects.Count > 24 || data.Length > 128 * 32)
                    throw new InvalidDataException("Indy road marks exceed their OBJ budget.");
                output.Write((ushort)(objects.Count / 2));
                output.Write((ushort)(data.Length / 32));
                foreach (uint word in objects) output.Write(word);
                output.Write(data.ToArray());
            }
        }
        long end = output.BaseStream.Position;
        output.BaseStream.Position = table;
        foreach (uint offset in offsets) output.Write(offset);
        output.BaseStream.Position = end;
    }

    internal static void Write(BinaryWriter output, byte[] cart)
    {
        long start = output.BaseStream.Position;
        output.Write(0u);
        WriteRoad(output, cart);
        // 80:5835 and 58C3 share these chase views and mirror negative poses.
        for (int pose = 1; pose <= 4; ++pose)
        {
            int entry = 0x4f5a + 2 * pose;
            NativeRaceAssets.WriteChaseCar(output, cart, cart[entry] << 8 | cart[entry + 1]);
        }
        long rivalOffset = output.BaseStream.Position;
        output.Write(0u);
        output.Write(0u);
        output.Write(0u);
        WriteRails(output, cart);
        long rivals = output.BaseStream.Position;
        WriteRivals(output, cart);
        long marks = output.BaseStream.Position;
        WriteRoadMarks(output, cart);
        long pit = output.BaseStream.Position;
        IndyPitAssets.Write(output, cart);
        long menus = output.BaseStream.Position;
        IndyMenuAssets.Write(output, cart);
        long end = output.BaseStream.Position;
        output.BaseStream.Position = start;
        output.Write((uint)(menus - start));
        output.BaseStream.Position = rivalOffset;
        output.Write((uint)(rivals - rivalOffset));
        output.Write((uint)(marks - rivalOffset));
        output.Write((uint)(pit - rivalOffset));
        output.BaseStream.Position = end;
    }

    private static void WriteRivals(BinaryWriter output, byte[] cart)
    {
        // 81:65B7 and the adjacent clipped branches choose these three
        // descriptor tables. Equal descriptors share one OBJ image.
        int[] tables = { 0x59cd, 0x5a29, 0x5a85 };
        var indices = new Dictionary<int, byte>();
        var descriptors = new List<int>();
        for (int i = 0; i < 46; ++i)
            foreach (int table in tables)
            {
                int source = table + i * 2;
                int id = cart[source] << 8 | cart[source + 1];
                byte tile;
                if (!indices.TryGetValue(id, out tile))
                {
                    tile = checked((byte)descriptors.Count);
                    indices.Add(id, tile);
                    descriptors.Add(id);
                }
                output.Write(tile);
            }
        output.Write((ushort)0);
        foreach (int id in descriptors)
        {
            int record = 0x515c + 5 * id;
            int width = cart[record], height = cart[record + 1];
            int scale = System.Math.Max((width + 63) / 64, (height + 31) / 32);
            int w = (width + scale - 1) / scale, h = (height + scale - 1) / scale;
            output.Write((byte)width);
            output.Write((byte)height);
            output.Write((byte)w);
            output.Write((byte)h);
            var sprite = new byte[32, 64];
            int page = cart[record + 4] & 63;
            for (int y = 0; y < h; ++y)
                for (int x = 0; x < w; ++x)
                {
                    int source = ((cart[record + 2] + x * scale) << 8) + cart[record + 3] + y * scale;
                    byte color = Tiles.Pixel(cart, page, source >> 8 & 255, source & 255);
                    byte mask = Tiles.Pixel(cart, page + 1, source >> 8 & 255, source & 255);
                    sprite[16 - h / 2 + y, 32 - w / 2 + x] = mask > 1 ? (byte)1 : color > 1 ? color : (byte)0;
                }
            Tiles.Write(output, sprite);
        }
    }
}
