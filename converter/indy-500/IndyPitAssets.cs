using System;
using System.Collections.Generic;
using System.IO;

internal static class IndyPitAssets
{
    private const int Countdown = 23;

    internal static void Write(BinaryWriter output, byte[] cart)
    {
        long start = output.BaseStream.Position;
        for (int count = 1; count <= Countdown; ++count) output.Write(0u);
        var offsets = new uint[Countdown];
        var scenes = new Dictionary<string, uint>();
        for (int count = 1; count <= Countdown; ++count)
        {
            var scene = new byte[160, 200];
            DrawBackground(scene, cart, count);
            DrawService(scene, cart, count);

            byte[] tiles;
            using (var packed = new MemoryStream())
            {
                using (var writer = new BinaryWriter(packed, System.Text.Encoding.UTF8, true))
                    Tiles.Write(writer, scene);
                tiles = packed.ToArray();
            }
            string sceneKey = Convert.ToBase64String(tiles);
            if (scenes.TryGetValue(sceneKey, out offsets[count - 1])) continue;
            offsets[count - 1] = checked((uint)(output.BaseStream.Position - start));
            scenes.Add(sceneKey, offsets[count - 1]);
            var indices = new Dictionary<string, ushort>();
            using (var graphics = new MemoryStream())
                WriteScene(output, tiles, indices, graphics);
        }
        long end = output.BaseStream.Position;
        output.BaseStream.Position = start;
        foreach (uint offset in offsets) output.Write(offset);
        output.BaseStream.Position = end;
    }

    private static void WriteScene(BinaryWriter output, byte[] tiles, Dictionary<string, ushort> indices,
                                   MemoryStream graphics)
    {
        for (int row = 0; row < 20; ++row)
        {
            for (int col = 0; col < 25; ++col)
            {
                int offset = (row * 25 + col) * 32;
                string key = Convert.ToBase64String(tiles, offset, 32);
                ushort index;
                if (!indices.TryGetValue(key, out index))
                {
                    index = checked((ushort)indices.Count);
                    indices.Add(key, index);
                    graphics.Write(tiles, offset, 32);
                }
                output.Write(index);
            }
            for (int col = 25; col < 32; ++col) output.Write((ushort)0);
        }
        if (indices.Count > 384) throw new InvalidDataException("Indy pit art exceeds background VRAM.");
        output.Write(indices.Count);
        output.Write(graphics.ToArray());
    }

    private static void DrawBackground(byte[,] scene, byte[] cart, int count)
    {
        // 80:513C fills the pit lane in 20-pixel strips. 50D9 alternates
        // the two wall patterns and holds them on the middle countdowns.
        for (int x = 0; x < 200; x += 20)
            DrawWallStrip(scene, cart, x, 0x76, 200);
        if ((count & 1) != 0 || count > 7 && count <= 14)
        {
            foreach (int x in new[] {0, 96, 180}) DrawWallStrip(scene, cart, x, 0x59, 220);
            foreach (int x in new[] {48, 144}) DrawWallStrip(scene, cart, x, 0x76, 220);
        }
        else
        {
            foreach (int x in new[] {48, 144}) DrawWallStrip(scene, cart, x, 0x59, 220);
            DrawWallStrip(scene, cart, 96, 0x76, 220);
        }
    }

    private static void DrawWallStrip(byte[,] scene, byte[] cart, int x, int page, int sourceX)
    {
        for (int y = 0; y < 160; ++y)
            for (int col = 0; col < 20; ++col)
            {
                scene[y, x + col] = Tiles.Pixel(cart, page - 0x40, sourceX + col, y);
            }
    }

    private static void DrawService(byte[,] scene, byte[] cart, int count)
    {
        // 80:55EB dispatches the countdown to the car, crew and lollipop
        // blits. The entry and exit poses crop descriptor 87 at the LCD edge.
        switch (count)
        {
            case 23: NativeRaceAssets.DrawDescriptor(scene, cart, 0x87, 0x0060, false, skip: 87, widthOverride: 64); break;
            case 22: NativeRaceAssets.DrawDescriptor(scene, cart, 0x87, 0x0060, false, skip: 55, widthOverride: 96); break;
            case 21: NativeRaceAssets.DrawDescriptor(scene, cart, 0x87, 0x0060, false, widthOverride: 151); break;
            case 20:
            case 3:
            case 4: Draw(scene, cart, 0x87, 0x2260); break;
            case 19: Draw(scene, cart, 0x85, 0x2260); break;
            case 18:
            case 5: Draw(scene, cart, 0x84, 0x2860); break;
            case 17:
            case 6: Draw(scene, cart, 0x83, 0x3260); break;
            case 16: Draw(scene, cart, 0x82, 0x3260); break;
            case 14:
            case 13:
            case 12:
                Draw(scene, cart, count == 13 ? 0x6f : 0x70, count == 13 ? 0x8a60 : 0x9060);
                goto case 15;
            case 15:
            case 11:
                Draw(scene, cart, 0x73, 0x0028);
                Draw(scene, cart, 0x74, 0x2d28);
                goto case 10;
            case 10:
            case 9:
            case 8:
            case 7: Draw(scene, cart, 0x81, 0x305c); break;
            case 2: Draw(scene, cart, 0x87, 0x3060); break;
            case 1: NativeRaceAssets.DrawDescriptor(scene, cart, 0x87, 0x8260, false, widthOverride: 70); break;
        }
        if (count >= 12 && count <= 14)
        {
            Draw(scene, cart, 0x71, 0x0067);
            Draw(scene, cart, 0x72, 0x2a47);
        }
    }

    private static void Draw(byte[,] scene, byte[] cart, int id, int position)
    {
        NativeRaceAssets.DrawDescriptor(scene, cart, id, position, false);
    }
}
