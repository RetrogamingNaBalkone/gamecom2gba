using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

// The menu layer is built from cartridge artwork, drawing descriptors and text.
internal sealed class IndyMenuAssets
{
    private const int Width = 200, Height = 160;
    private const string Font = "0123456789: /  ? ABCDEFGHIJKLMNOPQRSTUVWXYZ";
    private const string HudLetters = " /:ABCDEFGHILMNOPRSTVY";
    private readonly byte[] cart;
    private readonly byte[,] pixels = new byte[Height, Width];

    private IndyMenuAssets(byte[] cart) { this.cart = cart; }

    private void Fill(int x, int y, int width, int height, byte color)
    {
        for (int row = y; row < y + height; ++row)
            for (int column = x; column < x + width; ++column)
                pixels[row, column] = color;
    }

    private void Art(int page, int sx, int sy, int x, int y, int w, int h,
                     bool masked = true, bool reverse = false, int palette = 0xe4)
    {
        for (int col = 0; col < w && x + col < Width; ++col)
            for (int row = 0; row < h && y + row < Height; ++row)
            {
                int source = ((sx + (reverse ? -col : col)) * 256 + sy + row) & 65535;
                int color = Tiles.Pixel(cart, page, source >> 8, source & 255) - 1;
                if (!masked || color != 0)
                    pixels[y + row, x + col] = (byte)(1 + (palette >> (color * 2) & 3));
                if (masked && Tiles.Pixel(cart, page + 1, source >> 8, source & 255) != 1)
                    pixels[y + row, x + col] = 1;
            }
    }

    private void Descriptor(int id, int x, int y)
    {
        int record = 0x515c + 5 * id;
        Art(cart[record + 4] & 63, cart[record + 2], cart[record + 3], x, y,
            cart[record], cart[record + 1]);
    }

    private int Word82(int address)
    {
        int offset = address - 0x4000;
        return cart[offset] << 8 | cart[offset + 1];
    }

    private void Checkerboard()
    {
        for (int y = 0; y < Height; y += 66)
            for (int x = 0; x < Width; x += 80)
                Art(0x0a, 176, 0, x, y, 80, 66, false, palette: 0x90);
    }

    private byte GlyphPixel(char letter, int x, int y)
    {
        int glyph = Font.IndexOf(letter);
        if (letter == ' ' || glyph < 0) return 0;
        int sx = (glyph * 8 & 255) + x, sy = glyph / 32 * 16 + y;
        return FontPixel(sx, sy);
    }

    private void Text(int x, int y, string label)
    {
        foreach (char letter in label)
        {
            for (int row = 0; row < 16; ++row)
                for (int col = 0; col < 8 && x + col < Width; ++col)
                {
                    byte ink = GlyphPixel(letter, col, row);
                    if (ink != 0) pixels[y + row, x + col] = ink;
                }
            x += 8;
        }
    }

    private void Title(int choice)
    {
        Checkerboard();
        Art(6, 0, 0, 4, 6, 195, 52);
        Text(80, 80, "START");
        Text(72, 112, "OPTIONS");
        int y = choice == 0 ? 78 : 110;
        Fill(65, y, 70, 1, 4);
        Fill(65, y + 19, 70, 1, 4);
        Fill(65, y, 1, 20, 4);
        Fill(134, y, 1, 20, 4);
    }

    private void StartupCredits()
    {
        // 83:6925 passes this LCD-order bitmap from bank F9 to the BIOS bitmap routine.
        const int start = 0xf2000;
        for (int x = 0; x < Width; ++x)
            for (int y = 0; y < Height; ++y)
            {
                int packed = cart[start + x * (Height / 4) + y / 4];
                pixels[y, x] = (byte)(1 + ((packed >> (6 - 2 * (y & 3))) & 3));
            }
    }

    private void StartupLogoEntry(int phase)
    {
        Fill(0, 0, Width, Height, 1);
        if (phase == 0) return;
        // 83:694A draws the two clipped halves with separate position and size tables.
        int index = 2 * (phase - 1);
        StartupLogoHalf(Word82(0x833f + index), Word82(0x8349 + index), Word82(0x8353 + index));
        StartupLogoHalf(Word82(0x835d + index), Word82(0x8367 + index), Word82(0x8371 + index));
    }

    private void StartupLogoHalf(int position, int size, int source)
    {
        Art(6, source >> 8, source & 255, position >> 8, position & 255, size >> 8, size & 255);
    }

    private void StartupStadium(int phase)
    {
        // 83:7669 paints the stadium in four opaque rectangles from page 58.
        Art(0x18, 0, 0, 0, 0, Width, Height, false);
        Art(0x18, 0, 160, 0, 80, Width, 80, false);
        Art(0x18, 200, 0, 0, 0, 40, 80, false);
        Art(0x18, 200, 80, 40, 0, 40, 80, false);
        if (phase == 0) return;

        // 83:7617 dispatches two packed sprite commands per byte, high nibble first.
        // The header holds the command count and the offset to the XY pairs.
        int frame = Word82(0x88bb + 2 * phase);
        int header = Word82(frame);
        int positions = frame + 2 + (header & 255);
        for (int i = 0; i < header >> 8; ++i)
        {
            int command = cart[frame + 2 + i / 2 - 0x4000] >> (4 * (1 - (i & 1))) & 15;
            int record = 0x515c + 5 * Word82(0x88b5 + (command >> 2) * 2);
            int width = cart[record], height = cart[record + 1];
            int xy = Word82(positions + i * 2);
            int x = (xy >> 8) - ((command & 1) == 0 ? width : 0);
            int y = (xy & 255) - ((command & 2) == 0 ? height : 0);
            int left = Math.Max(0, -x), top = Math.Max(0, -y);
            Art(cart[record + 4] & 63, cart[record + 2] + left, cart[record + 3] + top,
                x + left, y + top, width - left, height - top);
        }
    }

    private void StartupLogoReveal(int phase)
    {
        Fill(0, 0, Width, Height, 4);
        if (phase == 0) return;
        // 83:697C selects opaque dither stages, then moves the final logo upward.
        int record = 0x515c + 5 * Word82(0x8393 + phase * 2);
        int position = Word82(0x837b + phase * 2);
        Art(cart[record + 4] & 63, cart[record + 2], cart[record + 3], position >> 8, position & 255,
            cart[record], cart[record + 1], false);
    }

    // 83:7D6E selects the flag entry in 82:889B. The BIOS expands a run
    // across consecutive packed columns (5BDE–5C28), with long counts LE.
    private void CarFlag()
    {
        int descriptor = 0x489b + 3 * 2;
        int source = ((cart[descriptor] & 0x7f) << 13) | ((cart[descriptor + 1] & 31) << 8) | cart[descriptor + 2];
        int run = 0, packed = 0;
        for (int x = 0; x < Width; ++x)
            for (int y = 0; y < Height; y += 4)
            {
                if (run == 0)
                {
                    packed = cart[source++];
                    run = 1;
                    if (packed >= 0xc0)
                    {
                        run = packed & 63;
                        if (run == 0)
                        {
                            run = cart[source] | cart[source + 1] << 8;
                            source += 2;
                        }
                        packed = cart[source++];
                    }
                }
                --run;
                for (int k = 0; k < 4; ++k)
                    pixels[y + k, x] = (byte)(1 + ((packed >> (6 - 2 * k)) & 3));
            }
    }

    private void Car(int car, int motion = 0)
    {
        CarFlag();
        Descriptor(0x125, 5, 102);
        if (car == 0 || car == 1)
        {
            Descriptor(0x129, 76, 138);
            Descriptor(0x12a, 76, 143);
        }
        else
        {
            Descriptor(0x127, 76, 133);
            Descriptor(0x12b, 76, 149);
        }
        int badge = Word82(0x8887 + 2 * car);
        int badgePosition = Word82(0x8891 + 2 * car);
        Descriptor(badge, badgePosition >> 8, badgePosition & 255);
        int[,] bars = { {3, 9, 6}, {6, 3, 9}, {9, 6, 3}, {9, 6, 6}, {9, 6, 9} };
        for (int row = 0; row < 3; ++row)
            for (int bar = 0; bar < bars[car, row]; ++bar)
                Descriptor(0x126, 103 + bar * 5, 106 + row * 8);
        int label = 0x4575 + car * 2;
        Descriptor(cart[label] * 256 + cart[label + 1], 176, 146);
        int position = Word82(0x857f + 2 * motion);
        int id = Word82((motion < 3 ? 0x8561 : 0x856b) + 2 * car);
        int x = position >> 8, y = position & 255;
        Descriptor(id, x, y);
        int record = 0x515c + 5 * id;
        if (x + cart[record] > Width)
            Art(cart[record + 4] & 63, cart[record + 2] + Width - x, cart[record + 3],
                0, y, x + cart[record] - Width, cart[record + 1]);
    }

    private void Transmission(int manual, int phase = 0)
    {
        Checkerboard();
        Descriptor(0x8f, 5, 6);
        Descriptor(0, 2, 68);
        Descriptor(0x93, 14, 38);
        Descriptor(0x94, 105, 38);
        Descriptor(0x65, 96, 69);
        int position = Word82(0x83d5 + 2 * phase);
        int record = 0x515c + 5 * Word82(0x83ab + 2 * phase);
        int source = cart[record + 2] + (phase >= 11 ? cart[record] - 1 : 0);
        Art(cart[record + 4] & 63, source, cart[record + 3], position >> 8, position & 255,
            cart[record], cart[record + 1], reverse: phase >= 11);
        // 83:7530/7539 alternates the selected panel's LCD palette.
        if (phase != 0 && (phase & 1) == 0)
        {
            int x = manual == 0 ? 14 : 105;
            for (int y = 38; y <= 60; ++y)
                for (int col = x; col <= x + 78; ++col)
                    pixels[y, col] = (byte)(5 - pixels[y, col]);
        }
    }

    private void Intro(int phase, int manual, bool rain = false)
    {
        byte[] layout = IndyIntroFrames.Layout[phase];
        if (phase < 4) Transmission(manual);
        else if (phase >= 30) IntroRoad(rain);
        else Fill(0, 0, Width, Height, 1);
        for (int y = 0; y < Height; y += 40)
            for (int x = layout[0]; x < layout[0] + layout[1]; x += 40)
                Art(0x0c, 210, 180, x, y, Math.Min(40, layout[0] + layout[1] - x), 40, false);
        for (int i = 0; i < layout[3]; ++i)
            Descriptor(0xed + (i & 1), layout[2] + i * 10, 0);
        for (int i = 4; i < layout.Length; i += 5)
        {
            int descriptor = 0x515c + 5 * (0xfb + layout[i]);
            int w = layout[i + 3] == 0 ? cart[descriptor] : layout[i + 3];
            int h = layout[i + 4] == 0 ? cart[descriptor + 1] : layout[i + 4];
            Art(cart[descriptor + 4] & 63, cart[descriptor + 2] + layout[i + 2],
                cart[descriptor + 3], layout[i + 1], 50, w, h);
        }
    }

    private void IntroRoad(bool rain)
    {
        // 83:635E draws the road and rolling-start banner before the
        // final flag slices uncover the right side of the viewport.
        Art(rain ? 0x36 : 0x18, 0, rain ? 48 : 0, 0, 0, Width, 46, false);
        for (int x = 0; x < Width; x += 20)
            Art(0x19, 200, 0, x, 46, 20, 114, false);
        Art(4, 0, 211, 0, 114, Width, 45);
        Art(0x0a, 0, 0, 142, 16, 58, 66);
        Art(0x0a, 57, 0, 0, 16, 58, 66, reverse: true);
        Art(2, 0, 0, 48, 92, 104, 68);
        Descriptor(0x80, 4, 64);
    }

    private void Board(string heading, bool trial)
    {
        Checkerboard();
        Text(8, 0, heading);
        Text(8, 32, "FIRST");
        Text(8, 48, "SECOND");
        Text(8, 64, "THIRD");
        if (trial) Text(8, 80, "THIRTY THREE");
        Text(8, 96, "PLAYER");
        if (trial) Text(8, 128, "RANKING");
        if (!trial) Text(160, 128, "EXIT");
    }

    private void Winner(int countdown)
    {
        // 81:7358 and 73BF draw the trophy, clipped lettering and confetti.
        Checkerboard();
        Descriptor(0x134, 71, 3);
        int position = Word82(0x82e7 + 2 * countdown);
        int extent = Word82(0x82fd + 2 * countdown);
        Art(0x1c, 0, 164, position >> 8, position & 255, extent >> 8, extent & 255);
        int confetti = Word82(0x8329 + 2 * countdown);
        for (int offset = Word82(0x8313 + 2 * countdown); offset >= 2; offset -= 2)
        {
            position = Word82(confetti + offset);
            Descriptor(Word82(0x8593 + offset), position >> 8, position & 255);
        }
    }

    private void Retry()
    {
        Checkerboard();
        Text(56, 0, "TRY A");
        Text(32, 16, "HIGHER LEVEL");
        Text(88, 64, "YES");
        Text(88, 96, "NO");
        for (int row = 0; row < 22; ++row)
            for (int col = 0; col < 16; ++col)
            {
                byte ink = FontPixel(192 + col, 64 + row);
                if (ink != 0) pixels[132 + row, 176 + col] = ink;
            }
    }

    private void Options()
    {
        Checkerboard();
        Text(72, 0, "OPTIONS");
        Text(8, 32, "DIFFICULTY:");
        Text(8, 64, "SOUND TEST:");
        Text(8, 96, "WEATHER:");
        Text(112, 64, "SFX");
        Art(0x1c, 228, 65, 176, 64, 16, 16);
        Text(160, 128, "EXIT");
    }

    internal static void Write(BinaryWriter output, byte[] cart)
    {
        var menu = new IndyMenuAssets(cart);
        var atlas = new Dictionary<string, ushort>();
        using (var graphics = new MemoryStream())
        {
            // Each screen uses the same 500 VRAM positions. Keep one copy
            // of shared tiles in ROM and send only the changed positions.
            for (int screen = 0; screen < 14; ++screen)
            {
                if (screen < 2) menu.Title(screen);
                else if (screen < 7) menu.Car(screen - 2);
                else if (screen < 9) menu.Transmission(screen - 7);
                else if (screen == 9) menu.Fill(0, 0, Width, Height, 1);
                else if (screen == 10) menu.Options();
                else if (screen == 11) menu.Board("TIME TRIAL RESULTS", true);
                else if (screen == 12) menu.Board("GAME STANDINGS", false);
                else if (screen == 13) menu.Retry();
                menu.WriteTileMap(output, graphics, atlas);
            }
            menu.StartupLogoEntry(0);
            menu.WriteTileMap(output, graphics, atlas);
            menu.StartupCredits();
            menu.WriteTileMap(output, graphics, atlas);
            for (int phase = 0; phase < 6; ++phase)
            {
                menu.StartupLogoEntry(phase);
                menu.WriteTileMap(output, graphics, atlas);
            }
            for (int phase = 0; phase < 25; ++phase)
            {
                menu.StartupStadium(phase);
                menu.WriteTileMap(output, graphics, atlas);
            }
            for (int phase = 0; phase < 12; ++phase)
            {
                menu.StartupLogoReveal(phase);
                menu.WriteTileMap(output, graphics, atlas);
            }
            for (int phase = 0; phase < IndyIntroFrames.Layout.Length; ++phase)
            {
                menu.Intro(phase, 0);
                menu.WriteTileMap(output, graphics, atlas);
            }
            for (int phase = 0; phase < 4; ++phase)
            {
                menu.Intro(phase, 1);
                menu.WriteTileMap(output, graphics, atlas);
            }
            for (int phase = 30; phase < IndyIntroFrames.Layout.Length; ++phase)
            {
                menu.Intro(phase, 0, true);
                menu.WriteTileMap(output, graphics, atlas);
            }
            for (int car = 0; car < 5; ++car)
                for (int motion = 1; motion <= 4; ++motion)
                {
                    menu.Car(car, motion);
                    menu.WriteTileMap(output, graphics, atlas);
                }
            for (int manual = 0; manual < 2; ++manual)
                for (int phase = 1; phase < 21; ++phase)
                {
                    menu.Transmission(manual, phase);
                    menu.WriteTileMap(output, graphics, atlas);
                }
            for (int phase = 0; phase <= 10; ++phase)
            {
                menu.Winner(phase);
                menu.WriteTileMap(output, graphics, atlas);
            }
            for (char letter = '0'; letter <= 'Z'; ++letter)
                for (int row = 0; row < 16; ++row)
                {
                    uint packed = 0;
                    for (int col = 0; col < 8; ++col)
                        packed |= (uint)menu.GlyphPixel(letter, col, row) << (4 * col);
                    output.Write(packed);
                }
            menu.WriteHud(output);
            output.Write(graphics.ToArray());
        }
    }

    private void WriteHud(BinaryWriter output)
    {
        for (int digit = 0; digit < 10; ++digit)
            for (int y = 0; y < 16; ++y)
            {
                uint row = 0;
                for (int x = 0; x < 8 && y < 12; ++x)
                    row |= (uint)FontPixel(digit * 8 + x, 86 + y) << (4 * x);
                output.Write(row);
            }
        foreach (char letter in HudLetters)
            for (int y = 0; y < 16; ++y)
            {
                uint row = 0;
                for (int x = 0; x < 8; ++x)
                    row |= (uint)GlyphPixel(letter, x, y) << (4 * x);
                output.Write(row);
            }
        Fill(0, 0, Width, Height, 0);
        Descriptor(0x64, 4, 0); // 80:77F0, mph suffix
        Descriptor(0x63, 4, 22); // 80:77DC, LAP at Y=14 within its tile rows
        WriteHudTiles(output, 0, 0, 32, 16);
        WriteHudTiles(output, 0, 16, 32, 16);

        // 80:4CAC uses the 16 by 22 font for the ranked clock.
        for (int glyph = 0; glyph <= 10; ++glyph)
        {
            var digit = new byte[24, 16];
            for (int y = 0; y < 22; ++y)
                for (int x = 0; x < 16; ++x)
                    digit[y, x] = FontPixel(glyph * 16 + x, 64 + y);
            Tiles.Write(output, digit);
        }

        // 80:472D–4751 and 83:7A66 draw the pause labels and the selected outline.
        Fill(0, 0, Width, Height, 0);
        Text(80, 16, "PAUSE");
        Text(72, 48, "CONTINUE");
        Text(72, 64, "RESTART");
        Text(72, 80, "EXIT");
        WriteHudTiles(output, 80, 16, 32, 16);
        WriteHudTiles(output, 112, 16, 8, 16);
        Fill(0, 0, 32, 16, 0);
        Descriptor(0x57, 0, 0); // 80:77BC, GEAR in manual transmission
        WriteHudTiles(output, 0, 0, 32, 16);

        // 80:5768–5777 draws up to three copies of the large left arrow.
        var arrow = new byte[32, 16];
        for (int y = 0; y < 22; ++y)
            for (int x = 0; x < 16; ++x)
                arrow[y, x] = FontPixel(192 + x, 64 + y);
        Tiles.Write(output, arrow);
        WriteHudTiles(output, 60, 48, 88, 48);
        for (int y = 48; y <= 80; y += 16)
        {
            Fill(67, y, 73, 1, 4);
            Fill(67, y + 15, 73, 1, 4);
            Fill(67, y, 1, 16, 4);
            Fill(139, y, 1, 16, 4);
            WriteHudTiles(output, 60, y, 88, 16);
        }
        WriteStartBanner(output, 0x80, 3);
        WriteStartBanner(output, 0x7f, 2);
        WriteStartBanner(output, 0x58, 1);
        Fill(0, 0, 40, 16, 0);
        Descriptor(0x56, 0, 0);
        WriteHudTiles(output, 0, 0, 32, 16);
        WriteHudTiles(output, 32, 0, 8, 16);
        Fill(0, 0, 32, 16, 0);
        Descriptor(0x75, 0, 0);
        WriteHudTiles(output, 0, 0, 32, 16);
    }

    private void WriteStartBanner(BinaryWriter output, int descriptor, int parts)
    {
        Fill(0, 0, Width, 32, 0);
        Descriptor(descriptor, 0, 0);
        for (int part = 0; part < parts; ++part)
            WriteHudTiles(output, part * 64, 0, 64, 32);
    }

    private void WriteHudTiles(BinaryWriter output, int left, int top, int width, int height)
    {
        var region = new byte[height, width];
        for (int y = 0; y < height; ++y)
            for (int x = 0; x < width; ++x)
                region[y, x] = pixels[top + y, left + x];
        Tiles.Write(output, region);
    }

    private byte FontPixel(int x, int y)
    {
        int color = Tiles.Pixel(cart, 0x1c, x, y);
        if (color > 1) return (byte)color;
        int mask = Tiles.Pixel(cart, 0x1d, x, y) - 1;
        return mask == 0 ? (byte)0 : (byte)(1 + (0x24 >> (mask * 2) & 3));
    }

    private void WriteTileMap(BinaryWriter output, Stream graphics, Dictionary<string, ushort> atlas)
    {
        using (var packed = new MemoryStream())
        {
            using (var writer = new BinaryWriter(packed, Encoding.UTF8, true))
                Tiles.Write(writer, pixels);
            byte[] tiles = packed.ToArray();
            for (int at = 0; at < tiles.Length; at += 32)
            {
                string key = Convert.ToBase64String(tiles, at, 32);
                ushort index;
                if (!atlas.TryGetValue(key, out index))
                {
                    index = checked((ushort)atlas.Count);
                    atlas.Add(key, index);
                    // The menu canvas uses the four LCD shades. Store four
                    // pixels per byte and expand to GBA tile nibbles in EWRAM.
                    for (int row = 0; row < 32; row += 2)
                    {
                        int left = tiles[at + row], right = tiles[at + row + 1];
                        int packedRow = (left & 15) - 1 | ((left >> 4) - 1) << 2 |
                                        ((right & 15) - 1) << 4 | ((right >> 4) - 1) << 6;
                        graphics.WriteByte((byte)packedRow);
                    }
                }
                output.Write(index);
            }
        }
    }
}
