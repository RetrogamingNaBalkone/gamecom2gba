using System;
using System.IO;
using System.Reflection;

internal sealed class BatmanConversion
{
    readonly byte[] cart;
    BatmanConversion(byte[] data) { cart = data; }

    // BIOS service 56 expands columns of four vertically packed shades.
    byte[,] Card(int index)
    {
        int p = 0x57dbe + index * 3;
        int source = cart[p] * 8192 + (cart[p + 1] & 31) * 256 + cart[p + 2];
        var result = new byte[160, 240];
        int run = 0, packed = 0;
        for (int x = 20; x < 220; x++)
            for (int y = 0; y < 160; y += 4) {
                if (run == 0) {
                    packed = cart[source++];
                    run = 1;
                    if (packed >= 192) {
                        run = packed & 63;
                        if (run == 0) {
                            run = cart[source] + 256 * cart[source + 1];
                            source += 2;
                        }
                        packed = cart[source++];
                    }
                }
                run--;
                for (int k = 0; k < 4; k++)
                    result[y + k, x] = (byte)(1 + ((packed >> (6 - k * 2)) & 3));
            }
        Bezel.Draw(result);
        return result;
    }

    // 24:7D52. The signal uses transparent zero and remaps all ink to shade one.
    void Part(byte[,] layer, int id)
    {
        int p = 0x47eda + 5 * id, pos = 0x47f2a + 2 * id;
        for (int y = 0; y < cart[p + 1]; y++)
            for (int x = 0; x < cart[p]; x++) {
                int page = cart[p + 4], u = x + cart[p + 2], v = y + cart[p + 3];
                byte color = Tiles.Pixel(cart, page, u, v);
                if (id < 11) color = (byte)(color == 1 ? 0 : 1);
                if (id == 12 || id == 14) {
                    if (Tiles.Pixel(cart, page + 1, u, v) != 1) color = 1;
                    else if (color == 1) continue;
                }
                layer[y + cart[pos + 1], 20 + x + cart[pos]] = color;
            }
    }

    void Label(byte[,] layer, int address, int left)
    {
        for (; cart[address] != 0; address++, left += 8) {
            int glyph = cart[address] - 48;
            for (int page = 0x3a; page >= 0x39; page--)
                for (int y = 0; y < 16; y++)
                    for (int x = 0; x < 8; x++) {
                        byte c = Tiles.Pixel(cart, page, glyph % 32 * 8 + x, 32 + (glyph / 32) * 16 + y);
                        if (c != 1) layer[32 + y, 20 + left + x] = (byte)(page == 0x3a ? 1 : c);
                    }
        }
    }

    // Each layer has its own 4bpp tile dictionary and 32-column screen map.
    static void Layer(BinaryWriter output, byte[,] image)
    {
        var atlas = new TileAtlas();
        int highest = atlas.Add(new byte[32]);
        using (var stream = new MemoryStream()) {
            Tiles.Write(new BinaryWriter(stream), image);
            byte[] data = stream.ToArray();
            for (int y = 0; y < 20; y++) {
                for (int x = 0; x < 30; x++) {
                    var tile = new byte[32];
                    Array.Copy(data, (y * 30 + x) * 32, tile, 0, 32);
                    int id = atlas.Add(tile);
                    highest = Math.Max(highest, id);
                    output.Write((ushort)id);
                }
                output.Write(0);
            }
        }
        if (highest >= 512) throw new InvalidDataException("Batman character block overflow.");
        output.Write((highest + 1) * 8);
        atlas.Write(output);
    }

    void Assets(BinaryWriter output)
    {
        long table = output.BaseStream.Position;
        const int count = 18;
        output.Write(new byte[count * 4]);
        output.Write(cart, 0x57ddc, 40);
        for (int i = 0; i < count; i++) {
            long start = output.BaseStream.Position;
            output.BaseStream.Position = table + 4 * i;
            output.Write((int)(start - table));
            output.BaseStream.Position = start;
            if (i < 2) { Layer(output, Card(i == 0 ? 9 : 0)); continue; }
            var layer = new byte[160, 240];
            if (i == 2) Part(layer, 11);
            else if (i < 14) Part(layer, i - 3);
            else {
                int first = (i & 1) == 0 ? 14 : 12;
                Part(layer, first);
                Part(layer, first + 1);
                if (i >= 16) {
                    Label(layer, 0x516e2, 16);
                    Label(layer, 0x516ce, 64);
                    Label(layer, 0x516c9, 136);
                }
                Bezel.Draw(layer);
            }
            Layer(output, layer);
        }
    }

    internal static void Write(byte[] cart, string directory, string input, Palette palette)
    {
        string path = Path.Combine(directory, "batman-robin.gba");
        if (String.Equals(path, input, StringComparison.OrdinalIgnoreCase))
            throw new IOException("Input and output must be different files.");
        string tmp = path + "." + Guid.NewGuid().ToString("N");
        try {
            using (var output = new BinaryWriter(File.Create(tmp))) {
                using (var runtime = Assembly.GetExecutingAssembly().GetManifestResourceStream("batman-robin"))
                    runtime.CopyTo(output.BaseStream);
                palette.Write(output);
                new BatmanConversion(cart).Assets(output);
            }
            Program.Publish(tmp, path);
            Console.WriteLine("Development preview (opening and menu navigation only): " + path);
        } finally { File.Delete(tmp); }
    }
}
