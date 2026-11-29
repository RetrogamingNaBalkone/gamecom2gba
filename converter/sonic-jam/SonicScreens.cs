using System.Collections.Generic;
using System.IO;

// Full-screen menu pictures composed with the cartridge's draw lists.
// Coordinates come from the MOVW rr8 operands (X high byte, Y low byte).
internal static class SonicScreens
{
    struct Draw
    {
        internal int Desc, X, Y; internal bool Masked;
        internal Draw(int desc, int x, int y, bool masked) { Desc = desc; X = x; Y = y; Masked = masked; }
    }

    static Draw R(int desc, int x, int y) { return new Draw(desc, x, y, false); }
    static Draw P(int desc, int x, int y) { return new Draw(desc, x, y, true); }

    // Screen IDs used by gba/sonic-jam/main.c and level.c.
    static readonly Draw[][] Screens = {
        // 24:6996 boot picture.
        new[] { R(0x8ea1, 0, 0) },
        // 29:63C5 title; 29:63EA selects the animated overlay by 00D1.
        new[] { R(0x8ed3, 0, 0), P(0x8127, 5, 3), P(0x817c, 4, 0x45), P(0x84a1, 0x3e, 0x86), P(0x82f3, 0x66, 0x1f) },
        new[] { R(0x8ed3, 0, 0), P(0x8127, 5, 3), P(0x817c, 4, 0x45), P(0x84a1, 0x3e, 0x86), P(0x8bf4, 0x6a, 0x22) },
        new[] { R(0x8ed3, 0, 0), P(0x8127, 5, 3), P(0x817c, 4, 0x45), P(0x84a1, 0x3e, 0x86), P(0x8168, 0x4c, 0x27),
                P(0x8bf4, 0x6a, 0x22) },
        // 29:62D5 Game Select, one per 00D2.
        new[] { R(0x801e, 0, 0), R(0x8023, 0x30, 0x20), P(0x8294, 0x10, 0x70), P(0x8190, 0x8f, 0x5d) },
        new[] { R(0x801e, 0, 0), R(0x8028, 0x30, 0x20), P(0x8294, 0x10, 0x70), P(0x82b7, 0x8f, 0x5d) },
        new[] { R(0x801e, 0, 0), P(0x8177, 0x24, 0x20), P(0x8131, 0x21, 0x70) },
        // 29:6204 Character Select, one per 00D3: Sonic, Knuckles, Tails.
        new[] { R(0x8ed3, 0, 0), R(0x91f3, 0x18, 0x16), R(0x92d4, 0x1c, 0x52), R(0x9194, 0x99, 0x52), P(0x8eb0, 0x50, 0x34) },
        new[] { R(0x8ed3, 0, 0), R(0x91f3, 0x18, 0x16), R(0x92d4, 0x1c, 0x52), R(0x9194, 0x99, 0x52), P(0x8ee2, 0x47, 0x34) },
        new[] { R(0x8ed3, 0, 0), R(0x91f3, 0x18, 0x16), R(0x92d4, 0x1c, 0x52), R(0x9194, 0x99, 0x52), P(0x8eab, 0x44, 0x35) },
        // 25:6E7A GAME OVER.
        new[] { P(0x8ed3, 0, 0), P(0x926b, 0x32, 0x48) },
    };

    internal static void WriteTiles(BinaryWriter output, byte[,] scene)
    {
        var tiles = new TileAtlas();
        int rows = scene.GetLength(0) / 8, columns = scene.GetLength(1) / 8;
        var map = new ushort[rows * columns];
        for (int i = 0; i < map.Length; ++i) {
            var tile = new byte[32];
            for (int row = 0; row < 8; ++row)
                for (int pair = 0; pair < 4; ++pair) {
                    int y = i / columns * 8 + row, x = i % columns * 8 + pair * 2;
                    tile[row * 4 + pair] = (byte)(scene[y, x] | scene[y, x + 1] << 4);
                }
            map[i] = (ushort)tiles.Add(tile);
        }
        int count = 0;
        foreach (var tile in map) count = System.Math.Max(count, tile + 1);
        output.Write(count);
        foreach (var tile in map) output.Write(tile);
        tiles.Write(output);
    }

    internal static void Write(BinaryWriter output)
    {
        var file = output.BaseStream;
        long start = file.Position;
        output.Write(Screens.Length);
        foreach (var s in Screens) output.Write(0);
        for (int i = 0; i < Screens.Length; ++i) {
            SonicConversion.Align(output);
            long here = file.Position;
            file.Position = start + 4 + 4 * i;
            output.Write((uint)(here - start));
            file.Position = here;
            var scene = new byte[160, 200];
            foreach (var d in Screens[i]) SonicConversion.Descriptor(scene, d.Desc, d.X, d.Y, d.Masked);
            WriteTiles(output, scene);
        }
    }
}
