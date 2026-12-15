using System;
using System.IO;

internal sealed partial class BatmanConversion
{
    int Word(int p) { return cart[p] * 256 + cart[p+1]; }

    // Mode 0 scenery. The two scroll planes have independent tile maps but
    // use one dictionary. Camera motion changes only the exposed tile strips.
    static void Plane(BinaryWriter output, TileAtlas atlas, byte[,] image, bool flips = false)
    {
        using (var stream = new MemoryStream()) {
            Tiles.Write(new BinaryWriter(stream), image);
            byte[] data = stream.ToArray();
            var tile = new byte[32];
            for (int i = 0; i < data.Length; i += 32) {
                Array.Copy(data, i, tile, 0, 32);
                var entry = (byte[])tile.Clone();
                int index = flips ? atlas.TextEntry(entry) : atlas.Add(entry);
                output.Write(checked((ushort)index));
            }
        }
    }

    // 28:671F. The parallax skyline repeats after 800 pixels. The pavement
    // has its own 16-pixel period and follows the foreground camera.
    byte[,] Skyline()
    {
        var image = new byte[320,800];
        for (int x = 0; x < 800; x++)
            for (int y = 0; y < 320; y++) {
                int page = x >> 8;
                image[y,x] = y < 256 ? Tiles.Pixel(cart, page == 3 ? 0x6a : 0x66+page, x&255, y)
                                    : Tiles.Pixel(cart, 0x69, x&255, 64*page + y-256);
            }
        return image;
    }

    byte Ink(int page, int u, int v, bool opaque)
    {
        byte color = Tiles.Pixel(cart, page, u&255, v&255);
        if (opaque) return color;
        if (Tiles.Pixel(cart, page+1, u&255, v&255) != 1) return 1;
        return color == 1 ? (byte)0 : color;
    }

    void Paint(byte[,] image, int descriptor, int left, int top, int flags, bool single = false, bool invert = false)
    {
        int w = cart[descriptor], h = cart[descriptor+1];
        for (int y = Math.Max(0, -top); y < h && top+y < image.GetLength(0); y++)
            for (int x = Math.Max(0, -left); x < w && left+x < image.GetLength(1); x++) {
                int u = cart[descriptor+2] + ((flags&4) != 0 ? w-x-1 : x);
                int v = cart[descriptor+3] + ((flags&8) != 0 ? h-y-1 : y);
                byte color = single ? Tiles.Pixel(cart,cart[descriptor+4],u,v)
                                    : Ink(cart[descriptor+4], u, v, (flags&128) != 0);
                if (single && color == 1) continue;
                if (invert && color > 1) color = (byte)(5-color);
                if (color != 0) image[top+y,left+x] = color;
            }
    }

    byte[,] Street(bool rails)
    {
        int width = Word(0x45693), height = Word(0x456af);
        var image = new byte[height,width];
        for (int y = 320; y < height; y++)
            for (int x = 0; x < width; x++) image[y,x] = Tiles.Pixel(cart, 0x6a, 32+(x&15), y-320);
        Scenery(image,0,rails);
        return image;
    }

    // Bank 28 tests the group at 6B28 and the object at 6CBF/6CFD.
    // Both must be visible from the same 200 by 160 camera position.
    // Do not clip artwork to group bounds: edge tiles can extend past them.
    bool CanDrawScenery(int group, int record, int descriptor)
    {
        int x = Word(record+3), y = Word(record+5);
        return x + cart[descriptor] - 1 >= Word(group) - 199 &&
               x <= Word(group+2) - 1 + 199 &&
               y + cart[descriptor+1] - 1 >= Word(group+4) - 159 &&
               y <= Word(group+6) - 1 + 159;
    }

    void Scenery(byte[,] image, int stage, bool rails, byte[,] railing = null)
    {
        int bank = (cart[0x45eaa+stage] << 13) - 0x8000;
        int header = bank + Word(0x45eb8+2*stage);
        int descriptors = bank + Word(0x45ed4+2*stage);
        // 28:620B visits five lists. Some groups end at the next group
        // header without a separate zero byte (notably 23:81B9).
        int second = bank + Word(header+2);
        int[] lists = { Word(header), Word(header+2), Word(second-2), Word(second-4), Word(second-6) };
        var groups = new System.Collections.Generic.SortedSet<int>();
        foreach (int list in lists)
            for (int t = bank+list; Word(t) != 0; t += 2) groups.Add(bank+Word(t));
        groups.Add(descriptors);
        // Two Stage 2 groups follow the descriptor array.
        if (stage == 3) groups.Add(bank+0x97d3);
        if (stage == 8) groups.Add(bank+0x9e3e);
        if (stage == 12) groups.Add(bank+0x9853);
        if (stage == 13) groups.Add(bank+0x9929);
        foreach (int list in lists)
            for (int t = bank+list; Word(t) != 0; t += 2) {
                int group = bank+Word(t);
                int end = groups.GetViewBetween(group+1,groups.Max).Min;
                for (int p = group+8; p+7 <= end && cart[p] != 0; p += 7) {
                    int descriptor = descriptors + (cart[p]-1)*5;
                    if (!CanDrawScenery(group,p,descriptor)) continue;
                    // The balcony rails move between actor layers and disappear
                    // during Continue. Leave the wall underneath intact.
                    if (railing != null && cart[p] == 40)
                        Paint(railing, descriptors + 39*5, Word(p+3), Word(p+5), cart[p+1]);
                    if (group != 0x462ab && (rails || Word(p+3) != 190 || cart[p] != cart[0x46387]))
                        Paint(image,descriptor,Word(p+3),Word(p+5),cart[p+1],(stage == 5 || stage == 7) && (cart[p+1]&2) != 0);
                }
            }
    }

    // Bank 28:714B mirrors a single transparent quadrant after drawing
    // the actors and before drawing the HUD.
    byte[,] TunnelShade()
    {
        int p = 0x51146;
        var image = new byte[160,240];
        for (int y = 0; y < 160; ++y)
            for (int x = 0; x < 200; ++x) {
                byte ink = Tiles.Pixel(cart,cart[p+4],cart[p+2]+Math.Max(x-100,99-x),
                                      cart[p+3]+Math.Min(y,159-y));
                if (ink != 1) image[y,x+20] = ink;
            }
        return image;
    }

    void Tunnel(BinaryWriter output)
    {
        // 28:64AD builds the tunnel from two end caps and 40-pixel spans.
        int width = Word(0x45695), height = Word(0x456b1);
        if (width != 800 || height != 160) throw new InvalidDataException("Unexpected tunnel size");
        var image = new byte[height,width];
        for (int x = 0; x < width; ++x) {
            int edge = Math.Min(x,width-1-x);
            int u = edge < 38 ? edge : 38+(x-38)%40;
            for (int y = 0; y < height; ++y) {
                if (y < 27) image[y,x] = Tiles.Pixel(cart,127,u,y);
                else if (y < 131) image[y,x] = edge < 28 ? (byte)3 : Tiles.Pixel(cart,127,u-28,y);
                else image[y,x] = edge < 28 ? Tiles.Pixel(cart,127,edge,y) : (byte)2;
            }
        }
        Scenery(image,1,true);
        int quota = 0x42000+Word(0x4b0ae);
        output.Write(cart,quota,8);
        int exit = 0x3c000+Word(0x45f28);
        for (int i = 1; i < 7; i += 2) output.Write((ushort)Word(exit+i));
        output.Write((ushort)Word(0x3c000+Word(0x45e66)));
        // 24:6586 installs three small patrols, updated by 26:6CF3.
        int bounds = 0x42000+Word(0x4a940);
        for (int i = 0; i < 3; ++i) {
            output.Write((ushort)Word(0x4aaf6+5*i));
            output.Write((ushort)Word(0x4aaf8+5*i));
            output.Write((ushort)Word(bounds+4*i));
            output.Write((ushort)Word(bounds+4*i+2));
        }
        CompactMap(output,image,576);
    }

    // 28:63BB and 63D4. The moving shaft and stationary car use
    // different BG planes. The car door is hidden at two stops.
    void Elevator(BinaryWriter output)
    {
        const int bank = 0x4e000;
        int gate = 0x3c000+Word(0x45f32);
        for (int i = 1; i < 7; i += 2) output.Write((ushort)Word(gate+i));
        output.Write(cart,0x458cd,10);
        int width = Word(0x4569f), height = Word(0x456bb);
        if (width != 200 || height != 1600) throw new InvalidDataException("Unexpected shaft size");
        var shaft = new byte[height,width];
        for (int y = 0; y < height; ++y)
            for (int x = 0; x < width; ++x)
                shaft[y,x] = Tiles.Pixel(cart,0x6f,x,198+y%40);
        int art = bank+Word(0x45ee0);
        int lists = bank+Word(0x45ec4);
        for (int t = bank+Word(lists); Word(t) != 0; t += 2)
            for (int p = bank+Word(t)+8; cart[p] != 0; p += 7)
                Paint(shaft,art+5*(cart[p]-1),Word(p+3),Word(p+5),cart[p+1],(cart[p+1]&2) != 0);
        CompactMap(output,shaft,512);
        var car = new byte[160,200];
        for (int p = 0x57a82; cart[p] != 255; p += 4)
            Paint(car,art+5*(cart[p+1]-1),cart[p+2],cart[p+3],cart[p] == 0 ? 128 : 0);
        int door = bank+Word(0x45f18);
        var atlas = new TileAtlas();
        long start = output.BaseStream.Position;
        output.Write(0);
        Plane(output,atlas,car);
        Paint(car,art+5*(cart[door]-1),Word(door+3),Word(door+5),cart[door+1]);
        Plane(output,atlas,car);
        long tiles = output.BaseStream.Position;
        atlas.Write(output);
        long end = output.BaseStream.Position;
        if (end-tiles > 512*32) throw new InvalidDataException("Lift tile overflow");
        output.BaseStream.Position = start;
        output.Write((int)((end-tiles)/4));
        output.BaseStream.Position = end;
    }

    void BossRoom(BinaryWriter output)
    {
        int width = Word(0x456a3), height = Word(0x456bf);
        if (width != 256 || height != 160) throw new InvalidDataException("Unexpected boss room size");
        var image = new byte[height,width];
        for (int y = 0; y < height; ++y)
            for (int x = 0; x < width; ++x)
                image[y,x] = Tiles.Pixel(cart,0x57,x,y);
        Scenery(image,8,true);
        CompactMap(output,image,576);
        long start = output.BaseStream.Position;
        output.Write(new byte[63*4]);
        output.Write(cart,0x4ad41,58);
        output.Write(cart,0x4ad81,64);
        output.Write(cart,0x4b12c,4);
        output.Write((ushort)Word(0x4ad3b));
        output.Write((ushort)Word(0x4ad3d));
        output.Write(cart,0x49c78,15);
        output.Write(cart,0x40c97,15);
        // 26:7837 and 24:6B36 select a packed D4 index. 28:6FF9
        // looks up the length in pixels, including non-linear rounding.
        for (int difficulty = 0; difficulty < 4; ++difficulty) {
            int row = (cart[0x4b130+difficulty] >> 4)-1;
            int widths = 0x4a000+Word(0x5103b+2*row);
            for (int hp = 0; hp < 16; ++hp)
                output.Write((byte)(hp > cart[0x4b12c+difficulty] ? 0 : cart[widths+hp]));
        }
        for (int i = 1; i <= 62; ++i) {
            int p = i == 62 ? 0x4b08c : i <= 28 ? 0x4a5df+7*(i-1) : 0x4a6dd+7*(i-29);
            long end = output.BaseStream.Position;
            output.BaseStream.Position = start+i*4;
            output.Write((int)(end-start));
            output.BaseStream.Position = end;
            Sprite(output,p,cart[p+5],cart[p+6]);
        }
    }

    void SecondStreet(BinaryWriter output, int section)
    {
        bool bridge = section == 7;
        int offset = bridge ? 4 : 0;
        int width = Word(0x4569d+offset), height = Word(0x456b9+offset);
        if (width != (bridge ? 4000 : 1600) || height != 400) throw new InvalidDataException("Unexpected Level 2 street size");
        var image = new byte[height,width];
        for (int y = 0; y < height; ++y)
            for (int x = y < 320 ? (bridge ? width : 800) : 0; x < width; ++x)
                image[y,x] = bridge || x < 800 ? Tiles.Pixel(cart,0x6a,32+(x&15),y-320) : (byte)1;
        byte[,] railing = bridge ? new byte[height,width] : null;
        Scenery(image,section,true,railing);
        output.Write(cart,0x42000+Word(0x4b0b6+offset),8);
        int limits = 0x42000+Word(0x4a948+offset);
        for (int i = 0; i < (bridge ? 15 : 14); ++i) {
            int p = (bridge ? (i < 8 ? 0x4abf5 : 0x4ac1e-40) : (i < 8 ? 0x4ab99 : 0x4abc7-40))+5*i;
            output.Write((ushort)Word(p));
            output.Write((ushort)Word(p+2));
            output.Write((ushort)Word(limits+4*i));
            output.Write((ushort)Word(limits+4*i+2));
            output.Write((ushort)cart[p+4]);
        }
        int bank = (cart[0x45eaa+section]<<13)-0x8000;
        int items = bank+Word(0x45f16+offset);
        int art = bank+Word(0x45ede+offset);
        for (int i = 0; i < (bridge ? 15 : 19); ++i) {
            int entry = items+7*i;
            output.Write((ushort)Word(entry+3));
            output.Write((ushort)Word(entry+5));
        }
        if (bridge) output.Write(new byte[6]);
        int gates = 0x3c000+Word(0x45e6e+offset);
        output.Write((ushort)Word(gates));
        output.Write((ushort)Word(gates+2));
        CompactMap(output,image,65535);
        if (bridge) {
            // 24:6340 selects a combined vine or separate stem and head.
            long start = output.BaseStream.Position;
            output.Write(new byte[132]);
            for (int i = 0; i < 2; ++i) {
                int p = 0x4ad2f+6*i;
                output.Write((ushort)Word(p));
                output.Write((ushort)Word(p+2));
            }
            output.Write(cart,0x4b12c,4);
            output.Write(cart,0x4b0a8,4);
            // Keep the plant and snake indices stable. Entry 37 is the
            // falling grille, followed by eight pairs of world coordinates.
            output.Write(0);
            for (int i = 0; i < 8; ++i) {
                int p = 0x4ac42+5*i;
                output.Write((ushort)Word(p));
                output.Write((ushort)Word(p+2));
            }
            output.Write(0); // entry 46, health
            output.Write(0); // entry 47, extra life
            // 28:62A1 draws these stationary objects behind descriptor 40.
            // Combine the overlapping pixels without an extra OBJ layer.
            int[] behind = {13,14,1,6,7,8,11};
            output.Write(new byte[20]);
            for (int i = 0; i < 34; ++i) {
                int p = i == 33 ? 0x4a873 : i < 2 ? art+5*(70+i) : i < 25 ? 0x4af17+7*(i-2) :
                        i < 31 ? 0x4afd4+7*(i-25) : i == 31 ? 0x4affe : 0x4b021;
                if (cart[p] == 0) continue;
                long end = output.BaseStream.Position;
                output.BaseStream.Position = start+(i == 33 ? 37 : i)*4;
                output.Write((int)(end-start));
                output.BaseStream.Position = end;
                Sprite(output,p,i < 2 ? 0 : cart[p+5],i < 2 ? 0 : cart[p+6]);
            }
            for (int i = 0; i < behind.Length; ++i) {
                int entry = items+7*behind[i];
                int x = Word(entry+3), y = Word(entry+5);
                int p = art+5*(cart[entry]-1);
                long end = output.BaseStream.Position;
                output.BaseStream.Position = start+4*(46+i);
                output.Write((int)(end-start));
                output.BaseStream.Position = end;
                output.Write(cart[p]);
                output.Write(cart[p+1]);
                output.Write((ushort)0);
                var tile = new byte[32,32];
                Paint(tile,p,0,0,0);
                for (int v = 0; v < cart[p+1]; ++v)
                    for (int u = 0; u < cart[p]; ++u)
                        if (railing[y+v,x+u] != 0) tile[v,u] = railing[y+v,x+u];
                Tiles.Write(output,tile);
            }
            return;
        }
        output.Write(12);
        output.Write(12+4+4*512);
        output.Write(12+8+5*512);
        Sprite(output,art+5*50,0,0,false,true);
        Sprite(output,art+5*56,0,0);
        Sprite(output,art+5*51,0,0);
    }

    void Plant(BinaryWriter output, bool partial, int section = 2)
    {
        int width = Word(0x45693+2*section), height = Word(0x456af+2*section);
        if (width != (section == 2 ? 800 : section == 3 ? 3200 : 264) || height != (section == 4 ? 160 : 400)) throw new InvalidDataException("Unexpected interior size");
        var image = new byte[height,width];
        // BIOS service 1C fills the viewport before 28:6937 paints scenery.
        // Mark only uncovered pixels with two extra indices. The static
        // reveal and vault keep their existing palette indices.
        // BG indices 5 and 6 are reserved for the case and logos.
        // Remap the two checker shades to 7 and 8 for interior_fill.
        int offset = !partial && (section == 2 || section == 3) ? 6 : 0;
        for (int y = 0; y < height; ++y)
            for (int x = 0; x < width; ++x)
                image[y,x] = (byte)(offset + Tiles.Pixel(cart,30,136+x%100,130+(y+61)%100));
        // 28:6937 uses ten-byte rectangles with inclusive image bounds
        // and exclusive fill bounds. The last group ends at the next table.
        const int bank = 0x4a000;
        int rectangles = section == 2 ? 0x52000 : section == 3 ? 0x52425 : bank+Word(0x45f68);
        for (int list = rectangles; Word(list) != 0; list += 2) {
            int p = bank+Word(list)+8;
            while (p < (section == 2 ? 0x52424 : 0x530ce) && cart[p] != 255) {
                int id = cart[p], flags = cart[p+1];
                int x = Word(p+2), right = Word(p+4), y = Word(p+6), bottom = Word(p+8);
                p += 10;
                if ((flags&2) != 0) {
                    // 28:6A90 includes the final scanline when the top
                    // is clipped, as it is above the first staircase.
                    if (y == 0) ++bottom;
                    for (int j = y; j < bottom && j < height; ++j)
                        for (int i = x; i < right && i < width; ++i)
                            image[j,i] = (byte)(id+1);
                    continue;
                }
                // The second stair pass is clipped at the entrance.
                if (section == 2 && flags == 5) continue;
                int desc = (section == 2 ? 0x527a6 : 0x5267f)+id*5;
                for (int j = y; j <= bottom && j < height; ++j)
                    for (int i = x; i <= right && i < width; ++i) {
                        int u = cart[desc+2]+((flags&4) != 0 ? right-i : i-x);
                        int v = cart[desc+3]+((flags&8) != 0 ? bottom-j : j-y);
                        byte ink = Ink(cart[desc+4],u,v,(flags&1) == 0);
                        if (ink != 0) image[j,i] = ink;
                    }
            }
        }
        if (partial) {
            // First refresh after the reveal. Only the first decoration
            // has reached the LCD, before the cabinets, hero and HUD.
            int entry = bank+Word(0x53a9b)+8;
            Paint(image,0x53b76+5*(cart[entry]-1),Word(entry+3),Word(entry+5),cart[entry+1]);
            var layer = new byte[160,240];
            for (int y = 0; y < 160; ++y)
                for (int x = 0; x < 200; ++x) layer[y,x+20] = image[y+239,x];
            Layer(output,layer,192);
            return;
        }
        Scenery(image,section,true);
        if (section == 4) {
            // 21:7AA8, 26:6396 and 28:6447. Both door states share one atlas.
            int gate = 0x3c000+Word(0x45f2e);
            for (int i = 1; i < 7; i += 2) output.Write((ushort)Word(gate+i));
            output.Write(cart,0x4b138,4);
            output.Write((ushort)0);
            var atlas = new TileAtlas();
            long start = output.BaseStream.Position;
            output.Write(0);
            Plane(output,atlas,image);
            int descriptors = 0x42000+Word(0x45edc);
            int items = 0x42000+Word(0x45f14);
            int door = items+7*6;
            Paint(image,descriptors+5*8,Word(door+3),Word(door+5),cart[door+1]);
            Plane(output,atlas,image);
            long tiles = output.BaseStream.Position;
            atlas.Write(output);
            long end = output.BaseStream.Position;
            if (end-tiles > 576*32) throw new InvalidDataException("Vault tile overflow");
            output.BaseStream.Position = start;
            output.Write((int)((end-tiles)/4));
            output.BaseStream.Position = end;
            // Bomb marker and six lock changes, including the final release.
            int[] ids = {3,4,5,6,7,8,2,11};
            for (int i = 0; i < ids.Length; ++i) output.Write(32+516*i);
            foreach (int id in ids) Sprite(output,descriptors+5*(id-1),0,0,false,id != 11,id == 11);
            return;
        }
        if (section == 3) {
            output.Write(cart,0x42000+Word(0x4b0b2),8);
            int gate = 0x3c000+Word(0x45f2c);
            for (int i = 1; i < 7; i += 2) output.Write((ushort)Word(gate+i));
            output.Write((ushort)Word(0x3c000+Word(0x45e6a)));
            int stairs = 0x3c000+Word(0x45f4a);
            for (int n = 0; n < 2; ++n, stairs += 9)
                for (int j = 1; j < 9; j += 2) output.Write((ushort)Word(stairs+j));
            CompactMap(output,image,65535);
            // 24:65B3 installs ten type 1 slots at F810 and seven
            // type 3 slots at F8CD. Bounds follow 26:893E in this order.
            int limits = 0x42000+Word(0x4a944);
            for (int i = 0; i < 17; ++i) {
                int entry = (i < 10 ? 0x4ab27 : 0x4ab5a-50)+5*i;
                output.Write((ushort)Word(entry));
                output.Write((ushort)Word(entry+2));
                output.Write((ushort)Word(limits+4*i));
                output.Write((ushort)Word(limits+4*i+2));
                output.Write((ushort)cart[entry+4]);
            }
            output.Write((ushort)Word(0x3c000+Word(0x45e6a)+2));
            GalleryObjects(output);
            return;
        }
        // The active object at 021E uses descriptor 0A from the local
        // list. The second slot (10h) is initially hidden.
        int fixture = bank+Word(0x45f10);
        Paint(image,bank+Word(0x45ed8)+5*(cart[fixture]-1),
              Word(fixture+3),Word(fixture+5),cart[fixture+1]);
        output.Write(cart,0x42000+Word(0x4b0b0),8);
        int exit = 0x3c000+Word(0x45f2a);
        for (int i = 1; i < 7; i += 2) output.Write((ushort)Word(exit+i));
        output.Write((ushort)Word(0x3c000+Word(0x45e68)));
        int bounds = 0x42000+Word(0x4a942);
        for (int i = 0; i < 4; ++i) {
            int p = i == 0 ? 0x4ab11 : 0x4ab17+5*(i-1);
            output.Write((ushort)Word(p));
            output.Write((ushort)Word(p+2));
            output.Write((ushort)Word(bounds+4*i));
            output.Write((ushort)Word(bounds+4*i+2));
            output.Write((ushort)cart[p+4]);
        }
        int slope = 0x3c000+Word(0x45f48);
        if (cart[slope] != 1 || cart[slope+9] != 0)
            throw new InvalidDataException("Unexpected stair list");
        for (int i = 1; i < 9; i += 2) output.Write((ushort)Word(slope+i));
        CompactMap(output,image,1024);
    }

    // 20:431D. The last three-byte entry is the tall door. Its
    // opaque rectangle is drawn above the opening in the background.
    void GalleryObjects(BinaryWriter output)
    {
        int items = 0x3e000+Word(0x45f12);
        int slots = 0x3e000+Word(0x46d78);
        int animation = 0x3e000+Word(0x45ef6);
        int[] art = {15,36,37,38,44,53,54,55,59,61,62};
        for (int i = 0; i < 23; ++i) {
            int flags = cart[slots+3*i], id = cart[slots+3*i+2];
            int entry = items+7*id;
            output.Write((ushort)Word(entry+3));
            output.Write((ushort)Word(entry+5));
            for (int phase = -1; phase < 12; ++phase) {
                int sprite = phase >= 0 && (flags&6) == 6 ?
                    cart[animation+12*(id-24)+phase] : cart[slots+3*i+1];
                int index = Array.IndexOf(art,sprite);
                if (sprite != 0 && index < 0) throw new InvalidDataException("Unknown gallery object");
                output.Write((byte)(index+1));
            }
            output.Write(cart[entry+1]);
            output.Write((byte)id);
            output.Write((byte)flags);
        }
        for (int i = 0; i < 8; i += 2) output.Write((ushort)Word(0x49aca+i));
        long offsets = output.BaseStream.Position;
        output.Write(new byte[4*art.Length]);
        // 24:69D9. Four direction/height tables indexed by FA31 minus 22.
        output.Write(cart,0x4aa6e,32);
        for (int i = 0; i < art.Length; ++i) {
            long pos = output.BaseStream.Position;
            output.BaseStream.Position = offsets+4*i;
            output.Write((int)(pos-offsets));
            output.BaseStream.Position = pos;
            int id = art[i];
            // 28:6C29 uses one transparent draw for the restroom signs.
            Sprite(output,0x3e000+Word(0x45eda)+5*(id-1),0,0,id == 62,
                   id == 36 || id == 59,id == 37 || id == 38);
        }
    }

    static void CompactMap(BinaryWriter output, byte[,] image, int capacity)
    {
        long start = output.BaseStream.Position;
        output.Write(0);
        var atlas = new TileAtlas();
        Plane(output,atlas,image,capacity == 1024);
        long tiles = output.BaseStream.Position;
        atlas.Write(output);
        long end = output.BaseStream.Position;
        if (end-tiles > capacity*32) throw new InvalidDataException("Background tile overflow: " + (end-tiles)/32 + " exceeds " + capacity);
        output.BaseStream.Position = start;
        output.Write((int)((end-tiles)/4));
        output.BaseStream.Position = end;
    }

    // 32x32 OBJ chunks, padded with transparent pixels outside each rectangle.
    void Sprite(BinaryWriter output, int p, int ox, int oy, bool flipY=false, bool opaque=false, bool single=false, bool invert=false)
    {
        int w = cart[p], h = cart[p+1];
        output.Write((byte)w);
        output.Write((byte)h);
        output.Write((byte)ox);
        output.Write((byte)oy);
        for (int top = 0; top < h; top += 32)
            for (int left = 0; left < w; left += 32) {
                var chunk = new byte[32,32];
                for (int y = 0; y < 32 && y+top < h; y++)
                    for (int x = 0; x < 32 && x+left < w; x++)
                        if (single) {
                            byte ink = Tiles.Pixel(cart,cart[p+4],cart[p+2]+left+x,cart[p+3]+top+y);
                            chunk[y,x] = ink == 1 ? (byte)0 : ink;
                        } else {
                            int u = cart[p+2]+left+x, v = cart[p+3]+(flipY ? h-1-top-y : top+y);
                            byte ink = Ink(cart[p+4],u,v,opaque);
                            // 2A:76C9 reverses only the color pass. A zero
                            // source still leaves the white mask visible.
                            if (invert && ink > 1) ink = (byte)(5-ink);
                            chunk[y,x] = ink;
                        }
                Tiles.Write(output, chunk);
            }
    }

    void Hud(byte[,] layer, int index)
    {
        const int baseAddress = 0x466be;
        if (index < 2) {
            Bezel.Draw(layer);
            Paint(layer, baseAddress + 5*(75+index), 28, 8, 0);
            for (int i = 0; i < 8; i++) Paint(layer, baseAddress + 5*64, 140+8*i, 16, 0);
            for (int y = 14; y < 24; y++)
                for (int x = 60; x < 102; x++)
                    layer[y,x] = (byte)(y == 14 || y == 23 || x == 60 || x == 101 ? 1 : 4);
        } else if (index < 6) {
            int[] lives = {5,3,3,1};
            Paint(layer, baseAddress+5*64, 44,16,0);
            Paint(layer, baseAddress+5*(64+lives[index-2]),50,16,0);
        } else {
            Paint(layer, 0x527a6+5*(13+index-6),105,10,128);
            if (index < 8) {
                Paint(layer,baseAddress+5*65,117,14,0);
                Paint(layer,baseAddress+5*64,125,14,0);
            }
        }
    }

    void Scene(BinaryWriter output)
    {
        long start = output.BaseStream.Position;
        // 20:431D resolves the stage list, animation table and coordinates.
        int items = 0x3e000 + Word(0x45f0c);
        int slots = 0x3e000 + Word(0x46d72);
        int animation = 0x3e000 + Word(0x45ef0);
        // The first three responses share a broken target. Only ID 0
        // also enables the hidden ammunition slot through 24:794D.
        int response = 0x3e000 + Word(0x46cb6);
        // 24:7908 changes IDs 5 and 6 to flags 03. The next 21:77AC
        // animation pass follows the pair of three-byte records at 8C8E.
        int pairs = 0x3e000 + Word(0x46c5d);
        int pair = 0x3e000 + Word(pairs);
        for (int id = 5; id <= 6; id++) {
            int hit = 0x3e000 + Word(0x46cb6+3*id);
            int next = 0x3e000 + Word(pairs+2*(id-cart[0x46c5f]));
            if (cart[hit] != 3 || cart[hit+1] != cart[next+1] ||
                cart[next+1] != cart[pair+1] || cart[next+4] != cart[pair+4] ||
                cart[next+3] != 1 || cart[next+5] != id)
                throw new InvalidDataException("Unexpected street object transition.");
        }
        int[] objects = {0x22,0x23,0x24,0x25,0x26,0x2a,0x0e,0x38,0x5b,
                         cart[response+1],cart[response+4],cart[pair+1],cart[pair+4],cart[0x462b3]};
        int spriteCount = 228+objects.Length+4+1+2;
        output.Write(new byte[(spriteCount+1)*4]);
        for (int i = 0; i < 17; i++) {
            int slot = slots+3*i, id = cart[slot+2], flags = cart[slot];
            output.Write((ushort)Word(items+7*id+3));
            output.Write((ushort)Word(items+7*id+5));
            for (int phase = -1; phase < 12; phase++) {
                int sprite = phase >= 0 && (flags&7) == 7 ?
                    cart[animation+12*id+phase] : cart[slot+1];
                int spriteIndex = Array.IndexOf(objects,sprite);
                if ((flags&1) == 0 || sprite == 0) output.Write((byte)0);
                else if (sprite == 0x53) output.Write((byte)226);
                else if (spriteIndex >= 0) output.Write((byte)(228+spriteIndex));
                else throw new InvalidDataException("Unknown street object");
            }
            output.Write(cart[items+7*id+1]);
            output.Write((byte)id);
            output.Write((byte)flags);
        }
        // 28:6B28 culls these two decorations before their last row
        // leaves the viewport. Keep their group bounds and anchors.
        for (int i = 0; i < 8; i += 2) output.Write((ushort)Word(0x462ab+i));
        for (int i = 0; i < 14; i += 7) {
            output.Write((ushort)Word(0x462b6+i));
            output.Write((ushort)Word(0x462b8+i));
        }
        // 24:6518 and 20:4E18 share the two street limits and terminator.
        int gates = 0x3c000 + Word(0x45e64);
        for (int i = 0; i < 6; i += 2) output.Write((ushort)Word(gates+i));
        output.Write((ushort)Word(0x492e1+2)); // 24:72E1 changes the exit object
        output.Write(cart, 0x47d3d, 2*99);
        output.Write((ushort)0);
        output.Write(cart, 0x47af5, 73*2*4);
        output.Write(cart, 0x4aab2, 4);
        for (int i = 0; i < 4; i++)
            output.Write(cart, 0x42000 + Word(0x4a415+2*i), 42);
        output.Write(cart, 0x42000 + Word(0x4a93e), 4);
        for (int i = 0; i < 4; i++)
            output.Write(cart, 0x42000 + Word(0x4a4ef+2*i), 38);
        // Bank 22. Resolve the 21:6027 input and 21:6F8D continuation
        // pointers at conversion time. Keep the original action and duration.
        foreach (int table in new int[]{0x8000,0x8246,0x82fa,0x8808})
            for (int i = 0; i < 64; i++) {
                int p = 0x3c000 + Word(0x3c000+table+2*i);
                if (table == 0x8808) output.Write(cart,p+1,5);
                else output.Write(cart,p,3);
            }
        // 21:625A checks the current pose before spending ammunition,
        // starting a hook or activating the cape.
        output.Write(cart,0x45311,64);
        // Crouch walk. 21:60FD selects the forward entry for pose 23,
        // 71B7 retains a running half-step, 7336 resolves the next pose.
        int crouch = 0x3c000 + Word(0x4417a+2*22)+5;
        output.Write(cart[crouch+1]);
        output.Write(cart[crouch+4]);
        output.Write(cart,0x3c000+Word(0x44eaf+2*23)+1,2);
        for (int action = 24; action <= 27; action++)
            output.Write(cart[0x3c000+Word(0x44b8e+2*(action-1))+7]);
        output.Write(cart,0x3c000+Word(0x44cfc+2*23)+1,2);
        output.Write(cart,0x3c000+Word(0x4495c+2*14),2);
        output.Write(cart,0x47ebc,32);
        for (int digit = 0; digit < 10; digit++) {
            var glyph = new byte[8,8];
            Paint(glyph,0x466be+5*(64+digit),0,0,0);
            Tiles.Write(output,glyph);
        }
        output.Write(cart,0x47e03,110);
        output.Write((ushort)0);
        // Timed strike queue (6F55), moving jump (7295), aerial strike
        // (7264) and descent at the end of upward travel (7399).
        for (int action = 4; action <= 9; action++)
            output.Write(cart,0x3c000+Word(0x44744+2*(action-1)),4);
        output.Write(cart,0x3c000+Word(0x44dda+2*14),5);
        output.Write(cart,0x3c000+Word(0x44cfc+2*11)+1,5);
        output.Write(cart,0x3c000+Word(0x44fcf+2*51)+1,5);
        // 21:7412 selects a shorter first stride when pose 52 times out.
        output.Write(cart[0x3c000+Word(0x45149+2*51)+4]);
        output.Write(cart,0x4b0a4,4);
        for (int i = 0; i < 4; i++) {
            int widths = 0x4a000+Word(0x5103b+2*i);
            for (int j = 0; j < 4; j++)
                output.Write((byte)(j == 0 || j > i+1 ? 0 : cart[widths+j]));
        }
        // Eight upper patrol slots. Bounds are big endian in the cartridge.
        int bounds = 0x42000+Word(0x4a93e);
        for (int i = 0; i < 8; i++) {
            output.Write((ushort)Word(0x4aab2+5*i));
            output.Write((ushort)Word(0x4aab4+5*i));
            output.Write((ushort)Word(bounds+4*i));
            output.Write((ushort)Word(bounds+4*i+2));
            output.Write((ushort)cart[0x4aab6+5*i]);
        }
        // Type 1 uses 34 poses, with independent timers for each difficulty.
        for (int i = 0; i < 4; ++i)
            output.Write(cart,0x42000 + Word(0x4a269+2*i),70);
        output.Write(cart,0x4a064,6);
        // 24:653A selects two street quotas per difficulty.
        output.Write(cart,0x42000+Word(0x4b0ac),8);
        output.Write((ushort)0);
        // 24:6557 follows the eight patrols with seven type 1 slots.
        for (int i = 0; i < 7; ++i) {
            output.Write((ushort)Word(0x4aa8e+5*i));
            output.Write((ushort)Word(0x4aa90+5*i));
            output.Write((ushort)Word(bounds+4*(8+i)));
            output.Write((ushort)Word(bounds+4*(8+i)+2));
            output.Write((ushort)cart[0x4aa92+5*i]);
        }
        // 26:748B compares timer 0112 against a threshold per difficulty.
        output.Write(cart,0x4b134,4);
        // 21:68F5 floors, ceilings, walls and 21:627A drop-through intervals.
        long terrain = output.BaseStream.Position;
        output.Write(new byte[10]);
        // 21:7295 accepts a second press during either rising jump.
        int boost = Word(0x44dda+2*11);
        if (boost != Word(0x44dda+2*51)) throw new InvalidDataException("Jump continuation mismatch");
        output.Write(cart,0x3c000+boost,5);
        output.Write((byte)0);
        int index = 0;
        output.Write(new byte[92]);
        // 21:7045 reads a separate minimum world Y for each section.
        for (int section = 0; section < 14; ++section)
            output.Write((ushort)Word(0x45ce4+2*section));
        foreach (int stage in new int[]{0,1,2,3,4,5,6,7,8,13})
        foreach (int table in new int[]{0x96cb,0x96e7,0x9703,0x971f,0x9d00}) {
            if (stage == 6) { ++index; continue; }
            long pos = output.BaseStream.Position;
            output.BaseStream.Position = terrain+2*index++ + (stage == 0 ? 0 : 6);
            output.Write(checked((ushort)((pos-terrain)/2)));
            output.BaseStream.Position = pos;
            int p = 0x3c000+Word(0x3c000+table+2*stage);
            while (Word(p) != 0xffff) {
                for (int j = 0; j < 6; j += 2) {
                    // Align both ground planes for the common actor simulation.
                    bool vertical = j == 4 || (j == 2 && (table == 0x9703 || table == 0x971f));
                    output.Write((ushort)(Word(p+j)+(vertical && stage == 1 ? 239 : 0)));
                }
                p += 6;
            }
            output.Write((ushort)0xffff);
        }
        // 21:690D replaces the floor list after the final boss falls.
        long platforms = output.BaseStream.Position;
        output.BaseStream.Position = terrain+106;
        output.Write(checked((ushort)((platforms-terrain)/2)));
        output.BaseStream.Position = platforms;
        for (int p = 0x45aa1; p <= 0x45ac5; p += 2) output.Write((ushort)Word(p));
        while ((output.BaseStream.Position & 3) != 0) output.Write((byte)0);
        for (int i = 0; i < spriteCount; i++) {
            long pos = output.BaseStream.Position;
            output.BaseStream.Position = start+i*4;
            output.Write((int)(pos-start));
            output.BaseStream.Position = pos;
            if (i < 146) {
                int p = (i < 73 ? 0x4781b : 0x47988)+5*(i%73);
                Sprite(output,p,0,0);
            } else if (i >= spriteCount-2) {
                int p = 0x4a87a+7*(i-spriteCount+2);
                Sprite(output,p,cart[p+5],cart[p+6]);
            } else if (i == spriteCount-3) {
                Sprite(output,0x50f5b,0,0);
            } else if (i >= 228+objects.Length) {
                Sprite(output,0x51132+5*(i-228-objects.Length),0,0);
            } else if (i >= 228) {
                Sprite(output,0x466be+5*(objects[i-228]-1),0,0,objects[i-228] == 0x5b);
            } else if (i == 227) {
                // The three balcony rails share descriptor 6 in lists 1..3.
                Sprite(output,0x466be+5*(cart[0x46387]-1),0,0);
            } else if (i == 226) {
                Sprite(output,0x466be+5*(cart[items+8*7]-1),0,0);
            } else if (i >= 221) {
                int p = 0x4a8b2+7*(i-221);
                Sprite(output,p,cart[p+5],cart[p+6]);
            } else if (i >= 187) {
                int p = 0x4a06a+7*(i-187);
                Sprite(output,p,cart[p+5],cart[p+6]);
            } else if (i >= 184) {
                Sprite(output,0x47e71+5*(i-184),0,0);
            } else {
                int p = i < 166 ? 0x4a158+7*(i-146) : 0x4a1e4+7*(i-166);
                Sprite(output,p,cart[p+5],cart[p+6]);
            }
        }
        long maps = output.BaseStream.Position;
        output.BaseStream.Position = start + spriteCount*4;
        output.Write((int)(maps-start));
        output.BaseStream.Position = maps;
        var atlas = new TileAtlas();
        atlas.Add(new byte[32]);
        Plane(output, atlas, Skyline());
        Plane(output, atlas, Street(true));
        // Extra map for the bare balcony wall during the Continue wipe.
        var wall = new byte[184,104];
        var bare = Street(false);
        for (int y = 0; y < 184; ++y)
            for (int x = 0; x < 104; ++x) wall[y,x] = bare[128+y,184+x];
        Plane(output, atlas, wall);
        output.Write((ushort)0); // Align the tile dictionary for DMA.
        atlas.Write(output);
    }
}
