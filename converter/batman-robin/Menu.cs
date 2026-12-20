using System;
using System.IO;

internal sealed partial class BatmanConversion
{
    // Bank 28 uses paired ink and mask pages. Zero ink is transparent.
    void Stamp(byte[,] dest, int descriptor, int left, int top, int palette = 0xe4,
               bool mirror = false, bool mask = true)
    {
        int p = 0x50000 + descriptor - 0x6000;
        int w = cart[p], h = cart[p+1], page = cart[p+4];
        for (int y = 0; y < h; ++y)
            for (int x = 0; x < w; ++x) {
                int u = cart[p+2] + (mirror ? w-1-x : x), v = cart[p+3] + y;
                int ink = Tiles.Pixel(cart, page, u, v) - 1;
                if (mask && Tiles.Pixel(cart, page+1, u, v) != 1)
                    dest[top+y,20+left+x] = 1;
                else if (ink != 0)
                    dest[top+y,20+left+x] = (byte)(1 + ((palette >> (ink*2)) & 3));
            }
    }

    void Pattern(byte[,] dest, int palette)
    {
        for (int y = 0; y < 160; ++y)
            for (int x = 0; x < 200; ++x) {
                int c = Tiles.Pixel(cart, 0x37, x%54, 190+y%20) - 1;
                dest[y,20+x] = (byte)(1 + ((palette >> (2*c)) & 3));
            }
        Bezel.Draw(dest);
    }

    void Options(byte[,] dest, int id)
    {
        if (id == 18) {
            Pattern(dest, 0xe4);
            Label(dest, 0x516ce, 72, 0);
            Label(dest, 0x516c9, 160, 128);
            Label(dest, 0x516d6, 8, 24, 0);
            Label(dest, 0x516e8, 8, 74, 0);
            Label(dest, 0x516f2, 8, 99, 0);
            for (int j=0; j<5; ++j) Label(dest,0,8+8*j,49,0,"MUSIC"[j]);
            Stamp(dest, 0x7ee6, 120, 101);
            Label(dest, 0x5171a, 112, 74, 0);
        } else if (id < 23) {
            int[] names = {0x516ff, 0x51704, 0x5170b, 0x51710};
            Label(dest, names[id-19], 112, 24, 0);
        } else if (id < 29) {
            Label(dest, 0, 152, 74, 0, id-23+49);
        } else if (id >= 142) {
            string mix = id == 142 ? "ORIGINAL" : "ARRANGED";
            for (int j=0; j<mix.Length; ++j) Label(dest,0,112+8*j,49,0,mix[j]);
        } else if (id != 32) {
            int top = 22 + 25*(id == 141 ? 1 : id == 29 ? 0 : id-28);
            for (int x = 124; x < 204; x++) dest[top,x] = dest[top+20,x] = 1;
            for (int y = top; y < top+20; y++) dest[y,124] = dest[y,204] = 1;
        } else Stamp(dest, 0x7f81, 158, 127, 0x24, false, false);
    }

    void Heroes(byte[,] dest, int id)
    {
        if (id == 33) {
            for (int y = 0; y < 160; ++y)
                for (int x = 20; x < 220; ++x) dest[y,x] = 4;
            Stamp(dest, 0x7f8b, 0, 0);
        } else if (id == 34) Stamp(dest, 0x7f90, 0, 89);
        else if (id == 35) {
            Stamp(dest, 0x7f04, 0, 0);
            Stamp(dest, 0x7eff, 150, 10);
            Stamp(dest, 0x7eeb, 80, 110);
            Stamp(dest, 0x7ef0, 85, 120);
            Stamp(dest, 0x7ef5, 85, 130);
            Stamp(dest, 0x7efa, 68, 120, 0xe4, true);
            Stamp(dest, 0x7efa, 118, 120);
            Bezel.Draw(dest);
        } else {
            int pose = id-36;
            int a = pose <= 5 ? pose : 0, b = pose > 5 ? pose-5 : 0;
            Stamp(dest, 0x7f09+5*a, a == 2 ? 18 : 15, 2);
            Stamp(dest, 0x7f27+5*b, b == 2 ? 123 : b == 5 ? 90 : 120, 2);
        }
    }

    void Equipment(byte[,] dest, int id)
    {
        if (id == 47) {
            Pattern(dest, 0x90);
            for (int i = 0; i < 6; i++)
                Stamp(dest, 0x7f9a+10*i, 65, i == 0 ? 23 : 27+21*i, 0xe8);
        } else if (id < 54) {
            int i = id-48;
            Stamp(dest, 0x7f95+10*i, 65, i == 0 ? 23 : 27+21*i);
        } else {
            int i = (id-54)%5;
            Stamp(dest, 0x7f45+5*(id-54), 39, 21+21*i);
        }
    }

    // The cartridge menu alphabet has no period or question mark.
    // Draw these two 8x16 cells with the same outline as its capitals.
    void FallbackGlyph(byte[,] dest, char c, int left, int top)
    {
        if (c == ' ') return;
        if (c != '.' && c != '?') {
            Label(dest,0,left,top,0,char.ToUpperInvariant(c));
            return;
        }
        byte[] ink = {0,0,0x3c,0x7e,0xe7,0xe7,0x07,0x0e,0x1c,0x38,0x38,0,0,0x38,0x38,0x38};
        for (int y = c == '.' ? 13 : 2; y < 16; ++y)
            for (int x = 0; x < 8; ++x)
                if ((ink[y] & (128 >> x)) != 0)
                    dest[top+y,20+left+x] = 4;
        if (c == '?') {
            for (int x = 2; x <= 5; ++x) dest[top+3,20+left+x] = 1;
            for (int y = 4; y <= 5; ++y)
                dest[top+y,21+left] = dest[top+y,26+left] = 1;
            for (int y = 6; y <= 9; ++y) dest[top+y,20+left+12-y] = 1;
        }
        dest[top+14,23+left] = 1;
    }

    void Pause(byte[,] dest)
    {
        // US BIOS pause service. The box is opaque over the dimmed playfield.
        for (int y = 40; y <= 120; ++y)
            for (int x = 28; x <= 204; ++x)
                dest[y,x] = (byte)(x < 32 || x > 200 || y < 44 || y > 116 ? 4 : 1);
        string[] lines = {"Press PAUSE to", "continue."};
        for (int row = 0; row < 2; row++)
            for (int i = 0; i < lines[row].Length; i++) {
                char c = lines[row][i];
                int left = 40 + row*24 + i*8, top = 64 + row*16;
                if (bios == null) {
                    FallbackGlyph(dest,c,left,top);
                    continue;
                }
                for (int y = 0; y < 16; y++)
                    for (int x = 0; x < 8; x++)
                        dest[top+y,20+left+x] = Tiles.Pixel(bios, 6, 0x40+(c/16)*8+x, (c%16)*16+y);
            }
    }

    void SystemLine(byte[,] dest, string text, int left, int top, int width)
    {
        foreach (char ch in text) {
            if (ch != ' ') {
                if (bios == null)
                    FallbackGlyph(dest,ch,left+(width-8)/2,top);
                else {
                    int c = width == 16 && ch >= 65 ? ch-7 : ch;
                    int u = (width == 16 ? 0x90 : 0x40)+(c/16)*width;
                    for (int y = 0; y < 16; ++y)
                        for (int x = 0; x < width; ++x)
                            dest[top+y,20+left+x] = Tiles.Pixel(bios,6,u+x,(c%16)*16+y);
                }
            }
            left += width;
        }
    }

    void Recovery(byte[,] dest, int id)
    {
        // 2A:6225 reuses the service 56 cards as transparent masks.
        if (id >= 95 && id < 103) {
            byte[,] mask = Card(id-94);
            for (int y = 0; y < 160; ++y)
                for (int x = 20; x < 220; ++x)
                    if (mask[y,x] != 1) dest[y,x] = mask[y,x];
            return;
        }
        if (id >= 103) {
            for (int y = 0; y < 160; ++y)
                for (int x = 0; x < 200; ++x)
                    dest[y,x+20] = Tiles.Pixel(cart,0x6a,32+x,92+y);
            if (id == 103)
                for (int y = 0; y < 54; ++y)
                    for (int x = 0; x < 151; ++x)
                        dest[y+26,x+43] = Tiles.Pixel(cart,0x69,32+x,192+y);
            return;
        }
        for (int y = 0; y < 160; ++y)
            for (int x = 20; x < 220; ++x) dest[y,x] = 1;
        if (id == 79) {
            SystemLine(dest,System.Text.Encoding.ASCII.GetString(cart,0x544ef,9),32,64,16);
            return;
        }
        // 2A:658B draws a three-pixel frame around BIOS service 81.
        for (int y = 43; y < 149; ++y)
            for (int x = 27; x < 165; ++x)
                if (x < 30 || x >= 162 || y < 46 || y >= 146) dest[y,x+20] = 4;
        SystemLine(dest,System.Text.Encoding.ASCII.GetString(cart,0x545ef,10),56,64,8);
        SystemLine(dest,((id-80)/3+1).ToString(),144,64,8);
        SystemLine(dest,"YES",64,96,8);
        SystemLine(dest,"NO",128,96,8);
        SystemLine(dest,"ENTER",80,128,8);
        int focus = (id-80)%3;
        if (focus == 0) return;
        int start = focus == 1 ? 84 : 148;
        for (int y = 96; y < 112; ++y)
            for (int x = start; x < start+(focus == 1 ? 24 : 16); ++x)
                dest[y,x] = (byte)(5-dest[y,x]);
    }

    void StageCard(byte[,] dest, int section = 0)
    {
        Bezel.Draw(dest);
        for (int y = 0; y < 160; ++y)
            for (int x = 20; x < 220; ++x) dest[y,x] = 1;
        // 2A:6332 selects the strings in the level and stage pointer tables.
        int[] lines = { 0x54553, 0x5456f };
        for (int row = 0; row < 2; row++)
            for (int i = 0; i < 8; i++) {
                int address = 0x4e000 + Word(lines[row]+2*section);
                int c = cart[address+i];
                if (c == 0) break;
                if (c == 32) continue;
                if (bios == null) {
                    Label(dest, 0, 36+i*16, 48+row*32, 0, c);
                    continue;
                }
                if (c >= 65) c -= 7;
                for (int y = 0; y < 16; y++)
                    for (int x = 0; x < 16; x++)
                        dest[48+row*32+y,52+16*i+x] = Tiles.Pixel(bios, 6, 0x90+(c/16)*16+x, (c%16)*16+y);
            }
    }
}
