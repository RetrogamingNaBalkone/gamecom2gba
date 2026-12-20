using System;
using System.IO;
using System.Reflection;

internal sealed partial class BatmanConversion
{
    readonly byte[] cart;
    readonly byte[] bios;
    BatmanConversion(byte[] data, byte[] font) { cart = data; bios = font; }

    // BIOS service 56 expands columns of four vertically packed shades.
    byte[,] Card(int index)
    {
        var result = new byte[160, 240];
        Expand(result,0x57dbe + index * 3,20,200,false);
        Bezel.Draw(result);
        return result;
    }

    void Expand(byte[,] result, int p, int left, int width, bool masked)
    {
        int source = cart[p] * 8192 + (cart[p + 1] & 31) * 256 + cart[p + 2];
        int run = 0, packed = 0;
        for (int x = left; x < left+width; x++)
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
                for (int k = 0; k < 4; k++) {
                    int color = (packed >> (6 - k * 2)) & 3;
                    if (!masked || color != 0) result[y+k,x] = (byte)(1+color);
                }
            }
    }

    // 24:7F1F uses a static backdrop, two independently positioned
    // runners and five masked strips of lettering.
    void Ending(byte[,] layer, int index)
    {
        if (index == 127) {
            Expand(layer,0x57e24,20,200,false);
            Bezel.Draw(layer);
        } else if (index == 128) {
            for (int i = 0; i < 5; ++i)
                Paint(layer,0x57e57+5*i,61+cart[0x57e70+2*i],43+cart[0x57e71+2*i],0);
        } else {
            int frame = index-129;
            Expand(layer,0x57e27+3*frame,20+cart[0x57e0c+frame],cart[0x57e04+frame],true);
            Expand(layer,0x57e3f+3*frame,20+cart[0x57e1c+frame],cart[0x57e14+frame],true);
        }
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

    void Label(byte[,] layer, int address, int left, int top = 32, int font = 32, int single = 0)
    {
        for (; single != 0 || cart[address] != 0; address++, left += 8) {
            int glyph = (single != 0 ? single : cart[address]) - 48;
            for (int page = 0x3a; page >= 0x39; page--)
                for (int y = 0; y < 16; y++)
                    for (int x = 0; x < 8; x++) {
                        byte c = Tiles.Pixel(cart, page, glyph % 32 * 8 + x, font + (glyph / 32) * 16 + y);
                        if (c != 1) layer[top + y, 20 + left + x] = (byte)(page == 0x3a ? 1 : c);
                    }
            if (single != 0) break;
        }
    }

    // Each layer has its own 4bpp tile dictionary and 32-column screen map.
    static void Layer(BinaryWriter output, byte[,] image, int capacity = 512)
    {
        var atlas = new TileAtlas();
        int highest = atlas.Add(new byte[32]);
        var entries = new System.Collections.Generic.List<uint>();
        using (var stream = new MemoryStream()) {
            Tiles.Write(new BinaryWriter(stream), image);
            byte[] data = stream.ToArray();
            for (int y = 0; y < 20; y++) {
                for (int x = 0; x < 30; x++) {
                    var tile = new byte[32];
                    Array.Copy(data, (y * 30 + x) * 32, tile, 0, 32);
                    int id = atlas.Add(tile);
                    highest = Math.Max(highest, id);
                    if (id != 0) entries.Add((uint)((id << 16) | (32*y+x)));
                }
            }
        }
        if (highest >= capacity) throw new InvalidDataException("Batman character block overflow.");
        output.Write(entries.Count);
        output.Write(highest + 1);
        foreach (uint entry in entries) output.Write(entry);
        atlas.Write(output);
    }

    void Assets(BinaryWriter output)
    {
        long table = output.BaseStream.Position;
        const int count = 140;
        output.Write(new byte[count * 4]);
        output.Write(cart, 0x57ddc, 40);
        for (int i = 0; i < count; i++) {
            long start = output.BaseStream.Position;
            output.BaseStream.Position = table + 4 * i;
            output.Write((int)(start - table));
            output.BaseStream.Position = start;
            if (i == 105) { Tunnel(output); continue; }
            if (i == 106) { Layer(output,TunnelShade(),448); continue; }
            if (i == 126) {
                var room = new byte[384,440];
                Scenery(room,13,true);
                CompactMap(output,room,65535);
                continue;
            }
            if (i == 124) { IceWall(output); continue; }
            if (i == 121 || i == 122) { Yard(output,i == 122); continue; }
            if (i == 119) { AimRoom(output); continue; }
            if (i == 117) { BossRoom(output); continue; }
            if (i == 114) { Elevator(output); continue; }
            if (i == 113 || i == 115) { SecondStreet(output,i == 115 ? 7 : 5); continue; }
            if (i == 111) { Plant(output,false,4); continue; }
            if (i == 110) { Plant(output,false,3); continue; }
            if (i == 107 || i == 108) { Plant(output,i == 108); continue; }
            if (i == 78) { Audio(output, calibrated, bios); continue; }
            if (i == 76) { Scene(output); continue; }
            if (i < 2) { Layer(output, Card(i == 0 ? 9 : 0)); continue; }
            var layer = new byte[160, 240];
            if (i == 139) {
                // 28:72C8 reaches the first pass of 774F on the E of EXIT.
                int glyph = cart[0x516c9] - 48;
                for (int y = 0; y < 16; ++y)
                    for (int x = 0; x < 8; ++x)
                        if (Tiles.Pixel(cart,0x3a,glyph%32*8+x,32+glyph/32*16+y) != 1)
                            layer[32+y,156+x] = 1;
                Layer(output,layer,5);
                continue;
            }
            if (i == 138) {
                // BIOS service 81 draws the E before the rest of ENTER
                // and the choices. Keep the question and credit count.
                for (int y = 96; y < 112; ++y)
                    for (int x = 80; x < 168; ++x) layer[y,x] = 1;
                for (int y = 128; y < 144; ++y)
                    for (int x = 96; x < 144; ++x) layer[y,x] = 1;
                SystemLine(layer,"E",80,128,8);
                Layer(output,layer,16);
                continue;
            }
            // 28:6E6E omits the counter for both unlimited throw slots.
            if (i == 137) Paint(layer,0x527a6+5*14,105,10,128);
            else if (i >= 127) Ending(layer,i);
            else if (i == 125) StageCard(layer,13);
            else if (i == 123) StageCard(layer,12);
            else if (i == 120) Paint(layer,0x527a6+5*13,105,10,128);
            else if (i == 118) StageCard(layer,9);
            else if (i == 116) StageCard(layer,8);
            else if (i == 112) StageCard(layer,5);
            else if (i == 109) StageCard(layer,3);
            else if (i >= 79) Recovery(layer,i);
            else if (i == 77) Pause(layer);
            else if (i >= 65) Hud(layer, i-65);
            else if (i == 64) StageCard(layer);
            else if (i >= 47) Equipment(layer, i);
            else if (i >= 33) Heroes(layer, i);
            else if (i >= 18) Options(layer, i);
            else if (i == 2) Part(layer, 11);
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
            // Reserve tiles 624..639 above the Continue prompt for layer 138.
            Layer(output, layer, i == 16 ? 507 : i >= 80 && i < 95 ? 304 : i >= 79 && i < 103 ? 320 : 512);
        }
    }

    bool calibrated;

    internal static readonly string[] Names = { "batman-robin", "batman-robin-arranged" };

    internal static void CheckInput(string directory, string input)
    {
        foreach (string name in Names)
            if (String.Equals(Path.Combine(directory, name + ".gba"), input, StringComparison.OrdinalIgnoreCase))
                throw new IOException("Input and output must be different files.");
    }

    internal static void Write(byte[] cart, string directory, string input, Palette palette, byte[] bios)
    {
        CheckInput(directory, input);
        string[] paths = Array.ConvertAll(Names, name => Path.Combine(directory, name + ".gba"));
        string[] tmp = new string[paths.Length];
        try {
            for (int i = 0; i < paths.Length; ++i) {
                using (var output = new BinaryWriter(Program.CreateTemporary(paths[i], out tmp[i]))) {
                    // Preserve the internal resource IDs used by isolated converter builds.
                    bool useCalibration = i == 0;
                    string resource = useCalibration ? "batman-robin-calibrated" : "batman-robin";
                    using (var runtime = Assembly.GetExecutingAssembly().GetManifestResourceStream(resource))
                        runtime.CopyTo(output.BaseStream);
                    palette.Write(output);
                    new BatmanConversion(cart, bios) { calibrated = useCalibration }.Assets(output);
                }
            }
            for (int i = 0; i < paths.Length; ++i) {
                Program.Publish(tmp[i], paths[i]);
                Console.WriteLine("Batman & Robin: " + paths[i]);
            }
        } finally {
            foreach (string file in tmp) if (file != null) File.Delete(file);
        }
    }
}
