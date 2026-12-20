using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;

// Builds sonic-jam.gba from the verified cartridge. The runtime reads the
// section table that follows its code. Offsets are relative to that table.
internal static class SonicConversion
{
    internal const int Sections = 6;
    static byte[] cart;

    internal static int Offset(int bank, int pc) { return (bank << 13) | (pc & 0x1fff); }
    internal static int B(int bank, int pc) { return cart[Offset(bank, pc)]; }
    internal static int W(int bank, int pc) { return B(bank, pc) << 8 | B(bank, pc + 1); }
    static int Raw(int page, int x, int y) { return Tiles.Pixel(cart, page, x & 255, y & 255) - 1; }

    // Shade 1..4 for an opaque page pixel.
    internal static byte Opaque(int page, int x, int y) { return (byte)(1 + Raw(page, x, y)); }

    // The odd page of a pair masks the even page. A mask pixel draws the
    // lightest shade, and a zero image pixel stays transparent (20:4C13).
    internal static byte Masked(int page, int x, int y)
    {
        if (Raw(page + 1, x, y) != 0) return 1;
        int c = Raw(page, x, y);
        return c == 0 ? (byte)0 : (byte)(1 + c);
    }

    internal static void Blit(byte[,] canvas, int page, int sx, int sy, int w, int h, int x, int y,
                              bool masked, bool flipX = false, bool flipY = false, bool zeroTransparent = false)
    {
        int height = canvas.GetLength(0), width = canvas.GetLength(1);
        for (int row = 0; row < h; row++) {
            int ty = y + row;
            if (ty < 0 || ty >= height) continue;
            int v = sy + (flipY ? h - 1 - row : row);
            for (int col = 0; col < w; col++) {
                int tx = x + col;
                if (tx < 0 || tx >= width) continue;
                int u = sx + (flipX ? w - 1 - col : col);
                byte p = masked ? Masked(page, u, v) : Opaque(page, u, v);
                if (zeroTransparent && !masked && p == 1) continue;
                if (p != 0) canvas[ty, tx] = p;
            }
        }
    }

    // Five-byte rectangle descriptors in bank 22: width, height, source X/Y, page.
    internal static void Descriptor(byte[,] canvas, int desc, int x, int y, bool masked,
                                    bool flipX = false, bool flipY = false, bool zeroTransparent = false)
    {
        Blit(canvas, B(0x22, desc + 4), B(0x22, desc + 2), B(0x22, desc + 3), B(0x22, desc),
             B(0x22, desc + 1), x, y, masked, flipX, flipY, zeroTransparent);
    }

    internal static void Align(BinaryWriter output)
    {
        while ((output.BaseStream.Position & 3) != 0) output.Write((byte)0);
    }

    internal static void Write(byte[] image, string directory, string input, Palette palette)
    {
        cart = image;
        string path = Path.Combine(directory, "sonic-jam.gba");
        if (String.Equals(input, path, StringComparison.OrdinalIgnoreCase))
            throw new IOException("Input and output must be different files.");
        string temp = null;
        try {
            using (var file = Program.CreateTemporary(path, out temp))
            using (var output = new BinaryWriter(file)) {
                using (var runtime = Assembly.GetExecutingAssembly().GetManifestResourceStream("sonic-jam"))
                    runtime.CopyTo(file);
                Align(output);
                long header = file.Position;
                var offsets = new uint[Sections];
                foreach (var offset in offsets) output.Write(offset);
                Action<int> begin = index => { Align(output); offsets[index] = (uint)(file.Position - header); };

                begin(0);
                palette.Write(output);
                var bezel = new byte[160, 240];
                Bezel.Draw(bezel);
                Tiles.Write(output, bezel);
                begin(1);
                SonicScreens.Write(output);
                begin(2);
                SonicLevels.Write(output);
                begin(3);
                SonicSprites.Write(output);
                begin(4);
                // Banks 20-2F hold the scene, action, level, collision and ring
                // tables that the runtime interprets. Code in them is not executed.
                int start = Offset(0x20, 0), wave = Offset(0x20, 0x5ed1);
                output.Write(cart, start, wave-start);
                GameComAudio.WriteWave(output, cart, wave, true);
                output.Write(cart, wave+16, start+16*0x2000-wave-16);
                begin(5);
                SonicAudio.Write(output, cart);
                Align(output);
                file.Position = header;
                foreach (var offset in offsets) output.Write(offset);
            }
            Program.Publish(temp, path);
            Console.WriteLine(path);
        } finally {
            if (temp != null) File.Delete(temp);
        }
    }
}
