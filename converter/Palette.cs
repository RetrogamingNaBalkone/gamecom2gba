using System;
using System.IO;
using System.Globalization;

internal sealed class Palette
{
    const int Case = 0xb3b4af, Logo = 0x292a2a;
    readonly string name, description;
    readonly int[] colors;

    Palette(string name, string description, params int[] colors)
    {
        this.name = name;
        this.description = description;
        this.colors = colors;
    }

    internal static readonly Palette Original =
        new Palette("original", "game.com", 0xdfff8f, 0x6f8f4f, 0x0f4f2f, 0);

    // Handheld references: Gambatte gbcpalettes.h (gbdmg, gbpoc, gblit).
    // Stretch DMG and Light contrast for the GBA display.
    static readonly Palette[] Presets = {
        Original,
        new Palette("olive", "Classic Olive Green LCD", 0xb9c48a, 0x84915a, 0x4c5931, 0x192310),
        new Palette("grayscale", "Neutral gray", 0xffffff, 0xaaaaaa, 0x555555, 0),
        new Palette("gb", "Game Boy DMG green", 0xc4d64a, 0x8bac0f, 0x306230, 0x0f380f),
        new Palette("pocket", "Game Boy Pocket", 0xa7b19a, 0x86927c, 0x535f49, 0x2a3325),
        new Palette("light", "Game Boy Light backlight", 0x92f4eb, 0x32c6cd, 0x187d90, 0x00394c),
        new Palette("amber", "Amber monitor", 0xffe399, 0xffac32, 0xa25209, 0x261200),
        new Palette("sepia", "Warm sepia", 0xffefd0, 0xcba678, 0x815b40, 0x321f19),
        new Palette("blue", "Cool blue", 0xe0f6ff, 0x87bce8, 0x425f9e, 0x101932),
        new Palette("highcontrast", "Unlit screens", 0xffffff, 0xc8c8c8, 0x383838, 0)
    };

    public override string ToString()
    {
        return name + " " + String.Join(",", Array.ConvertAll(colors, c => c.ToString("X6"))) + " " + description;
    }

    internal static void List()
    {
        foreach (Palette p in Presets) Console.WriteLine(p);
    }

    internal static Palette Parse(string value)
    {
        value = value.Trim();
        foreach (Palette p in Presets)
            if (String.Equals(p.name, value, StringComparison.OrdinalIgnoreCase)) return p;
        string[] fields = value.Split(',');
        if (fields.Length == 1 && !value.StartsWith("#") && !System.Text.RegularExpressions.Regex.IsMatch(value, "^[a-fA-F0-9]{6}$"))
            throw new ArgumentException("Unknown palette: " + value);
        if (fields.Length != 4) throw new ArgumentException("Expected exactly four comma-separated colors.");
        int[] rgb = new int[4];
        for (int i = 0; i < fields.Length; ++i) {
            string hex = fields[i].Trim();
            if (hex.StartsWith("#")) hex = hex.Substring(1);
            if (hex.Length != 6 || !Int32.TryParse(hex, NumberStyles.AllowHexSpecifier, CultureInfo.InvariantCulture, out rgb[i]))
                throw new ArgumentException("Color " + (i + 1) + " must contain six HEX digits (RRGGBB).");
        }
        return new Palette("custom", "User colors", rgb);
    }

    // gba/palette.inc reserves the same space in each runtime, before boot.
    void WriteBank(BinaryWriter output)
    {
        long end = output.BaseStream.Position;
        output.BaseStream.Position = 0xc0;
        int choice = Array.IndexOf(Presets, this);
        int count = Presets.Length + (choice < 0 ? 1 : 0);
        if (count > 11) throw new InvalidOperationException("Palette bank is full.");
        output.Write((ushort)count);
        output.Write((ushort)(choice < 0 ? Presets.Length : choice));
        for (int i = 0; i < count; ++i)
            foreach (int color in (i < Presets.Length ? Presets[i] : this).colors)
                output.Write(Tiles.Color(color));
        output.BaseStream.Position = end;
    }

    internal void Write(BinaryWriter output, bool darkBackdrop = false)
    {
        WriteBank(output);
        Tiles.Palette(output, darkBackdrop ? colors[3] : 0, colors[0], colors[1], colors[2], colors[3], Case, Logo);
    }

    internal void WriteRace(BinaryWriter output)
    {
        WriteBank(output);
        // Backdrop and road alias. OBJ index zero remains transparent.
        Tiles.Palette(output, colors[0], colors[0], colors[1], colors[2], colors[3], Case, Logo, colors[1]);
    }

    internal void WriteCompatibility(BinaryWriter output)
    {
        WriteBank(output);
        // The historical LCD debugger indexes a reverse lookup table by LCDC mode.
        // Indy uses 4,2,1,0. Slot 3 aliases slot 2 so no extra shade is introduced.
        // LCD-off periods expose the dark backdrop.
        Tiles.Palette(output, colors[3], colors[0], colors[1], colors[2], colors[3], Case, Logo, 0,
                      colors[3], colors[2], colors[1], colors[1], colors[0]);
    }
}
