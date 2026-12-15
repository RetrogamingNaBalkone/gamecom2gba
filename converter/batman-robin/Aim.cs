using System.IO;

internal sealed partial class BatmanConversion
{
    // 2A:78CA. The sky is stationary. DA scrolls the 300-pixel foreground.
    byte[,] AimWorld(int frame)
    {
        int damage = frame/10;
        frame %= 10;
        const int bank = 0x4e000;
        var world = new byte[160,304];
        Paint(world,bank+(frame < 5 ? 0x7f6e : 0x7f87),0,63,128);
        Paint(world,bank+0x7f87,98,128,128);
        Paint(world,bank+0x7f87,258,128,128);
        // Both moving props clip against the top of the room (7116).
        for (int i = 0; i < 2 && damage < 2; ++i) {
            int p = bank+0x75f4+20*i+4*(frame%5);
            int top = cart[p], left = Word(p+1);
            int art = bank+(i == 0 ? 0x7e60 : 0x7db6);
            if (damage == 1) {
                art = bank+(i == 0 ? 0x7e5b : 0x7ed8);
                if (i == 1) {
                    Paint(world,art,left,top+7,0);
                    continue;
                }
            }
            for (int y = top; y < cart[art+1]; y++)
                for (int x = 0; x < cart[art]; x++) {
                    byte color = Ink(cart[art+4],cart[art+2]+x,cart[art+3]+y,false);
                    if (color != 0) world[y-top,left+x] = color;
                }
        }
        int[] floor = {0x7f1e,0x7f19,0x7f14,0x7f82};
        for (int i = 0; i < 4; ++i) Paint(world,bank+floor[i],75*i,75,0,true);
        Paint(world,bank+0x7da7,162,0,0);
        Paint(world,bank+0x7eec,248,72,0);
        Paint(world,bank+0x7fc3,21,112,0);
        return world;
    }

    // 2A:79A1. The actors pass behind the stacked pipes and the car.
    void Yard(BinaryWriter output, bool last)
    {
        const int bank = 0x4e000;
        var back = new byte[160,304];
        int[] sky = {0x7ef6,0x7ef1,0x7f00,0x7efb};
        int[] road = {0x7f8c,0x7f50,0x7f4b,0x7f46};
        int[] fence = {0x7e92,0x7e97,0x7e8d,0x7e88};
        for (int i = 0; i < 4; i++) {
            Paint(back,bank+sky[i],i*75,0,128);
            Paint(back,bank+road[i],i*75,63,128);
        }
        // 2A:6DD4 clears EA and EB. The two calls to 7513 then use
        // the first position in each list pointed to by 75A4.
        int positions = bank+Word(bank+0x758a);
        int tractor = bank+Word(positions), truck = bank+Word(positions+2);
        // BG1 reserves one tile per cell. Damage replaces only the
        // 16 by 9 cells spanning the truck and the fence in front.
        for (int phase = 0; phase < (last ? 1 : 3); phase++) {
            var layer = (byte[,])back.Clone();
            if (last) Paint(layer,bank+0x7eb5,0,17,0);
            else if (phase < 2)
                Paint(layer,bank+(phase == 0 ? 0x7eba : 0x7eb5),
                      Word(truck+1),cart[truck]+cart[bank+0x77be]*phase,0);
            for (int i = 0; i < 4; i++) Paint(layer,bank+fence[i],i*75,17,0);
            Paint(layer,bank+0x7f9b,199,90,0,true);
            if (phase == 0) Tiles.Write(output,layer);
            else {
                var patch = new byte[72,128];
                for (int y = 0; y < 72; y++)
                    for (int x = 0; x < 128; x++) patch[y,x] = layer[16+y,32+x];
                Tiles.Write(output,patch);
            }
        }
        var front = new byte[160,304];
        Paint(front,bank+0x7ebf,102,85,0);
        Paint(front,bank+0x7e83,66,86,0);
        Paint(front,bank+0x7ec4,76,73,0);
        // 2A:7A62 and 7A78 suppress collected items. Keep their OBJ
        // sprites behind this plane, along with the two breakable props.
        // The last two props occupy separate columns. Keep one atlas in
        // VRAM and switch only the affected map cells on impact.
        var atlas = new TileAtlas();
        long start = output.BaseStream.Position;
        if (last) output.Write(0);
        for (int phase = 0; phase < 3; phase++) {
            var layer = (byte[,])front.Clone();
            if (last) {
                if (phase < 2) {
                    Paint(layer,bank+0x7ed3,0,33,0,false,phase == 1);
                    Paint(layer,bank+0x7faa,93,46,0,false,phase == 1);
                }
            } else if (phase < 2) {
                int pos = tractor+4*phase;
                Paint(layer,bank+(phase == 0 ? 0x7e65 : 0x7ee2),Word(pos+1),cart[pos],0);
            }
            Paint(layer,bank+0x7fbe,285,119,0);
            Paint(layer,bank+0x7de3,24,123,4);
            Paint(layer,bank+0x7de3,272,143,4);
            if (last) Plane(output,atlas,layer,true);
            else CompactMap(output,layer,384);
        }
        if (last) {
            long tiles = output.BaseStream.Position;
            atlas.Write(output);
            long end = output.BaseStream.Position;
            if (end-tiles > 384*32) throw new InvalidDataException("Last yard tile overflow");
            output.BaseStream.Position = start;
            output.Write((int)((end-tiles)/4));
            output.BaseStream.Position = end;
        }
    }

    void AimRoom(BinaryWriter output)
    {
        const int bank = 0x4e000;
        // The two moving parts occupy disjoint tile columns. They share
        // the gate's two frames and can be selected independently on GBA.
        var atlas = new TileAtlas();
        long startWorld = output.BaseStream.Position;
        output.Write(0); // sky offset in words
        output.Write(0); // atlas offset in words
        var maps = new ushort[30,760];
        using (var buffer = new MemoryStream()) {
            var writer = new BinaryWriter(buffer);
            for (int i = 0; i < 30; ++i) Plane(writer,atlas,AimWorld(i));
            buffer.Position = 0;
            var input = new BinaryReader(buffer);
            for (int i = 0; i < 30; ++i)
                for (int j = 0; j < 760; ++j)
                    maps[i,j] = input.ReadUInt16();
        }
        for (int j = 0; j < 760; ++j) output.Write(maps[0,j]);
        // Store only animated cells after the initial map. Each prop has
        // its own clock, and either may overlap the blinking gate.
        for (int part = 0; part < 2; ++part) {
            var cells = new System.Collections.Generic.List<ushort>();
            for (ushort j = 0; j < 760; ++j) {
                if ((j%38 < 8) != (part == 0)) continue;
                for (int i = 1; i < 30; ++i)
                    if (maps[i,j] != maps[0,j]) { cells.Add(j); break; }
            }
            output.Write((ushort)cells.Count);
            foreach (ushort cell in cells) output.Write(cell);
            for (int i = 0; i < 30; ++i)
                foreach (ushort cell in cells) output.Write(maps[i,cell]);
        }
        if (output.BaseStream.Position%4 != 0) output.Write((ushort)0);
        long tiles = output.BaseStream.Position;
        atlas.Write(output);
        long endWorld = output.BaseStream.Position;
        output.BaseStream.Position = startWorld;
        output.Write((int)((endWorld-startWorld)/4));
        output.Write((int)((tiles-startWorld)/4));
        output.BaseStream.Position = endWorld;
        var sky = new byte[160,200];
        Paint(sky,bank+0x7f69,0,0,128);
        CompactMap(output,sky,384);
        long start = output.BaseStream.Position;
        output.Write(new byte[65*4]);
        output.Write(cart,bank+0x6c85,48);
        output.Write(cart,bank+0x6cd3,30);
        output.Write(cart,bank+0x6d7c,92);
        output.Write(cart,bank+0x6d25,87);
        output.Write(cart,bank+0x6752,4);
        output.Write(new byte[3]);
        output.Write(cart,bank+0x7437,15);
        output.Write((byte)0);
        // 7ACB and 7B82 use the full retained byte, including offsets
        // beyond the animation records. Keep only the reachable tail.
        output.Write(cart,bank+0x6d7c+92,188);
        output.Write(cart,bank+0x7446,10);
        output.Write(cart,bank+0x74dd,15);
        output.Write(cart,bank+0x749c,65);
        // D5=0, only the two static objects also drawn at D5=4.
        output.Write(cart,bank+0x741e,10);
        output.Write(cart,bank+0x6e97,2);
        output.Write((ushort)0);
        for (int i = 0; i < 65; i++) {
            long end = output.BaseStream.Position;
            output.BaseStream.Position = start+i*4;
            output.Write((int)(end-start));
            output.BaseStream.Position = end;
            if (i >= 54) {
                int[] cover = {0x7fc3,0x7fd7,0x7fc8,0x7e74,0x7fbe,0x7ea6,0x7db1,0x7dac,0x7fc3,0x7e74,0x7fbe};
                int art = bank+cover[i-54];
                Sprite(output,art,0,0,false,false,false,i >= 62);
                continue;
            }
            int ptr = i < 10 ? Word(bank+0x6c71+2*i) :
                      i == 10 ? 0x7dd9 : i < 37 ? Word(bank+0x6cf1+2*(i-11)) :
                      i < 40 ? 0x7faf+5*(i-37) : Word(bank+0x6cb5+2*(i-39));
            Sprite(output,bank+ptr,0,0,false,false,i >= 3 && i < 10);
        }
    }
}
