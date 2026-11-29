using System;
using System.Collections.Generic;
using System.IO;

// Every five-byte rectangle descriptor from 22:801E to 22:9301 as GBA OBJ
// pieces. Sprite N is the descriptor at 801E + 5N, drawn as a masked page pair.
internal static class SonicSprites
{
    internal const int First = 0x801e, Count = 967;

    static bool Valid(int w, int h)
    {
        if (w == h) return true;
        return w == 2 * h || w == 4 * h && w <= 4 || h == 2 * w || h == 4 * w && h <= 4;
    }

    // GBA shape/size code for a piece measured in tiles.
    static int Code(int w, int h)
    {
        int shape = w == h ? 0 : w > h ? 1 : 2;
        int big = Math.Max(w, h), small = Math.Min(w, h);
        int size = shape == 0 ? (w == 1 ? 0 : w == 2 ? 1 : w == 4 ? 2 : 3)
                 : big == 2 ? 0 : big == 4 && small == 1 ? 1 : big == 4 ? 2 : 3;
        return shape << 2 | size;
    }

    static void Split(int x, int y, int w, int h, List<int[]> pieces)
    {
        if (Valid(w, h)) { pieces.Add(new[] { x, y, w, h }); return; }
        if (w >= h) { Split(x, y, w / 2, h, pieces); Split(x + w / 2, y, w - w / 2, h, pieces); }
        else { Split(x, y, w, h / 2, pieces); Split(x, y + h / 2, w, h - h / 2, pieces); }
    }

    // The fewest pieces: blocks of up to 8x8 tiles, each covered by the
    // smallest GBA shape that holds it (with transparent padding).
    static readonly int[,] Shapes = { {1,1},{2,2},{4,4},{8,8},{2,1},{4,1},{4,2},{8,4},{1,2},{1,4},{2,4},{4,8} };
    static List<int[]> Cover(int columns, int rows)
    {
        var pieces = new List<int[]>();
        for (int y = 0; y < rows; y += 8)
            for (int x = 0; x < columns; x += 8) {
                int w = Math.Min(8, columns - x), h = Math.Min(8, rows - y), best = -1;
                for (int i = 0; i < Shapes.GetLength(0); i++)
                    if (Shapes[i, 0] >= w && Shapes[i, 1] >= h &&
                        (best < 0 || Shapes[i, 0] * Shapes[i, 1] < Shapes[best, 0] * Shapes[best, 1])) best = i;
                pieces.Add(new[] { x, y, Shapes[best, 0], Shapes[best, 1] });
            }
        return pieces;
    }

    static int Tiles(List<int[]> pieces)
    {
        int tiles = 0;
        foreach (var p in pieces) tiles += p[2] * p[3];
        return tiles;
    }

    static IEnumerable<int> Chunks(int tiles)
    {
        for (int at = 0; at < tiles;) {
            int size = tiles - at >= 8 ? 8 : tiles - at >= 4 ? 4 : tiles - at >= 2 ? 2 : 1;
            yield return at;
            yield return size;
            at += size;
        }
    }

    internal static void Write(BinaryWriter output)
    {
        var file = output.BaseStream;
        long start = file.Position;
        output.Write(Count);
        for (int i = 0; i < Count; i++) output.Write(0);
        for (int i = 0; i < Count; i++) {
            int desc = First + 5 * i;
            int w = SonicConversion.B(0x22, desc), h = SonicConversion.B(0x22, desc + 1);
            int columns = (w + 7) / 8, rows = (h + 7) / 8;
            var pieces = new List<int[]>();
            var cx = new List<int>(Chunks(columns));
            var cy = new List<int>(Chunks(rows));
            for (int a = 0; a < cy.Count; a += 2)
                for (int b = 0; b < cx.Count; b += 2)
                    Split(cx[b], cy[a], cx[b + 1], cy[a + 1], pieces);
            // OAM holds 128 pieces per frame and some scenes draw over a
            // hundred sprites (the bosses' explosions), so a sprite takes the
            // fewest pieces unless that more than doubles its tiles.
            var cover = Cover(columns, rows);
            if (cover.Count < pieces.Count && Tiles(cover) <= 2 * Tiles(pieces)) pieces = cover;
            int padW = 0, padH = 0;
            foreach (var p in pieces) { padW = Math.Max(padW, p[0] + p[2]); padH = Math.Max(padH, p[1] + p[3]); }
            var image = new byte[padH * 8, padW * 8];
            SonicConversion.Descriptor(image, desc, 0, 0, true);
            // Drop pieces without a visible pixel.
            pieces.RemoveAll(p => {
                for (int y = p[1] * 8; y < (p[1] + p[3]) * 8; y++)
                    for (int x = p[0] * 8; x < (p[0] + p[2]) * 8; x++)
                        if (image[y, x] != 0) return false;
                return true;
            });

            long here = file.Position;
            file.Position = start + 4 + 4 * i;
            output.Write((uint)(here - start));
            file.Position = here;
            output.Write((byte)w); output.Write((byte)h);
            output.Write((byte)pieces.Count); output.Write((byte)0);
            foreach (var p in pieces) {
                output.Write((byte)(p[0] * 8)); output.Write((byte)(p[1] * 8));
                output.Write((byte)Code(p[2], p[3])); output.Write((byte)(p[2] * p[3]));
            }
            foreach (var p in pieces)
                for (int ty = p[1]; ty < p[1] + p[3]; ty++)
                    for (int tx = p[0]; tx < p[0] + p[2]; tx++)
                        for (int y = 0; y < 8; y++)
                            for (int x = 0; x < 8; x += 2)
                                output.Write((byte)(image[ty * 8 + y, tx * 8 + x] | image[ty * 8 + y, tx * 8 + x + 1] << 4));
            SonicConversion.Align(output);
        }
    }
}
