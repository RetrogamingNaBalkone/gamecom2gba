using System;
using System.IO;
using System.Reflection;

internal static class IndyConversion
{
    private static void UnlockCars(byte[] cart)
    {
        // Bank 83 is mapped at 6000. In the car carousel, 6856 advances the
        // selection and 685A wraps it back to A. Always advance from C to D
        // and from D to E. Leave the cartridge's other C4 flags alone.
        foreach (int address in new[] { 0x6844, 0x6853 })
        {
            cart[address] = 0x98; // JMP T,6856
            cart[address + 1] = 0x68;
            cart[address + 2] = 0x56;
        }
    }

    internal static void Write(byte[] cart, byte[] bios, string directory, string input, string biosInput, Palette palette)
    {
        var assembly = Assembly.GetExecutingAssembly();
        bool compatibility = assembly.GetManifestResourceInfo("indy-500-compat") != null;
        string resource = compatibility ? "indy-500-compat" : "indy-500-native";
        string name = compatibility ? "indy-500-compat.gba" : "indy-500.gba";
        string path = Path.Combine(directory, name);
        if (String.Equals(input, path, StringComparison.OrdinalIgnoreCase) ||
            String.Equals(biosInput, path, StringComparison.OrdinalIgnoreCase))
            throw new IOException("Inputs and output must be different files.");
        string temp = null;
        try
        {
            using (var file = Program.CreateTemporary(path, out temp))
            using (var output = new BinaryWriter(file))
            {
                using (var runtime = assembly.GetManifestResourceStream(resource))
                    runtime.CopyTo(file);
                if (compatibility) WriteCompatibilityAssets(cart, bios, output, palette);
                else NativeRaceAssets.Write(cart, bios, output, palette);
            }
            Program.Publish(temp, path);
            Console.WriteLine(path);
        }
        finally { if (temp != null) File.Delete(temp); }
    }

    private static void WriteCompatibilityAssets(byte[] cart, byte[] bios, BinaryWriter output, Palette palette)
    {
        var file = output.BaseStream;
        long header = file.Position;
        output.Write(new[] { (byte)'G', (byte)'C', (byte)'A', (byte)'S' });
        uint[] offsets = new uint[5];
        foreach (var offset in offsets) output.Write(offset);
        offsets[0] = (uint)(file.Position - header);
        var game = (byte[])cart.Clone();
        UnlockCars(game);
        output.Write(game);
        offsets[1] = (uint)cart.Length;
        offsets[2] = (uint)(file.Position - header);
        output.Write(bios, 0, 0x5aa9);
        GameComAudio.WriteWave(output, bios, 0x5aa9, true);
        output.Write(bios, 0x5ab9, bios.Length-0x5ab9);
        offsets[3] = (uint)(file.Position - header);
        // 0 backdrop, 1-4 current LCD mapping, 5-6 bezel, 8-12 the LCD shades (MAME gamecom palette).
        palette.WriteCompatibility(output);
        offsets[4] = (uint)(file.Position - header);
        var bezel = new byte[160, 240];
        Bezel.Draw(bezel);
        Tiles.Write(output, bezel);
        while ((file.Position & 3) != 0) output.Write((byte)0);
        file.Position = header + 4;
        foreach (var offset in offsets) output.Write(offset);
    }
}
