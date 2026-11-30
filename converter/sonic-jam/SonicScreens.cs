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

    // 24:69B1 has twenty drawing passes before the looping menu title.
    // 4414 clips the lower/right edges; 435D anchors a clipped picture by
    // its lower/right edge. The two light passes remap the image, but the
    // odd-page mask still paints shade zero.
    static byte[,] Opening(int frame)
    {
        // On the first title sequence the second sliding pass uses the
        // other, initially white LCD buffer (24:69F7; 20:41ED). Later
        // sequences start with both buffers already populated.
        bool coldBuffer = frame == 20;
        if (coldBuffer) frame = 2;
        var scene = new byte[160, 200];
        for (int y = 0; y < 160; ++y)
            for (int x = 0; x < 200; ++x) scene[y, x] = (byte)(coldBuffer ? 1 : 4);
        if (frame == 0) return scene;
        if (frame < 10) {
            int[] y = { 0, 0x9a, 0x91, 0x88, 0x7f, 0x77, 0x6e, 0x65, 0x5c, 0x53 };
            SonicConversion.Descriptor(scene, 0x8f8c, 4, y[frame], true);
            return scene;
        }
        SonicConversion.Descriptor(scene, 0x8f8c, 4, 0x53, true);
        if (frame < 12) {
            // Width C4h is retained; r8=ACh anchors the 98h-wide image at 14h.
            int height = frame == 10 ? 0x12 : 0x26;
            int desc = 0x8f91;
            int page = SonicConversion.B(0x22, desc + 4);
            SonicConversion.Blit(scene, page,
                SonicConversion.B(0x22, desc + 2),
                SonicConversion.B(0x22, desc + 3) + 0x26 - height,
                0x98, height, 0x14, frame == 10 ? 0 : 1, true);
            int palette = frame == 10 ? 0xfe : 0xf9;
            PaletteDescriptor(scene, 0x8127, 5, 0x11, palette);
            PaletteDescriptor(scene, 0x82f3, 0x66, 0x2c, palette);
            return scene;
        }
        SonicConversion.Descriptor(scene, 0x8127, 5, 0x11, true);
        SonicConversion.Descriptor(scene, 0x82f3, 0x66, 0x2c, true);
        // 6AD1 draws the bottom word again after the other two pictures.
        SonicConversion.Descriptor(scene, 0x8f8c, 4, 0x53, true);
        int[] bounce = { 0x15, 0x2a, 0x3f, 0x50, 0x5d, 0x53, 0x59, 0x59 };
        SonicConversion.Descriptor(scene, 0x8f91, 0x14, bounce[frame - 12], true);
        return scene;
    }

    static void PaletteDescriptor(byte[,] scene, int desc, int x, int y, int palette)
    {
        var image = new byte[160, 200];
        SonicConversion.Descriptor(image, desc, x, y, true);
        for (int row = 0; row < 160; ++row)
            for (int col = 0; col < 200; ++col) {
                int pixel = image[row, col];
                if (pixel != 0) scene[row, col] = (byte)(pixel == 1 ? 1 : 1 + ((palette >> (2 * (pixel - 1))) & 3));
            }
    }

    static byte[,] Hud()
    {
        // BG0 uses physical GBA coordinates: LCD X plus the 20-pixel bezel.
        // RINGS stays an OBJ because its bottom pixels share a map row with
        // the pause panel; the other labels fit entirely above that panel.
        var scene = new byte[160, 240];
        SonicConversion.Descriptor(scene, 0x9054, 28, 6, true);
        SonicConversion.Descriptor(scene, 0x905e, 28, 16, true);
        SonicConversion.Descriptor(scene, 0x8f7d, 69, 17, true);
        return scene;
    }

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
        if (columns == 30 && count > 58) throw new InvalidDataException("Sonic Jam HUD exceeds its BG0 tile allocation.");
        output.Write(count);
        foreach (var tile in map) output.Write(tile);
        tiles.Write(output);
    }

    internal static void Write(BinaryWriter output)
    {
        var file = output.BaseStream;
        long start = file.Position;
        int count = Screens.Length + 23;
        output.Write(count);
        for (int i = 0; i < count; ++i) output.Write(0);
        for (int i = 0; i < count; ++i) {
            SonicConversion.Align(output);
            long here = file.Position;
            file.Position = start + 4 + 4 * i;
            output.Write((uint)(here - start));
            file.Position = here;
            var scene = i < Screens.Length || i == Screens.Length + 22 ? new byte[160, 200] :
                i == Screens.Length + 21 ? Hud() : Opening(i - Screens.Length);
            if (i < Screens.Length)
                foreach (var d in Screens[i]) SonicConversion.Descriptor(scene, d.Desc, d.X, d.Y, d.Masked);
            if (i == Screens.Length + 22)
                SonicConversion.Descriptor(scene, 0x8ed3, 0, 0, false);
            WriteTiles(output, scene);
        }
    }
}
