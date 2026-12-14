using System.IO;

internal sealed partial class BatmanConversion
{
    void IceWall(BinaryWriter output)
    {
        int width = Word(0x456ab), height = Word(0x456c7);
        if (width != 400 || height != 3800) throw new InvalidDataException("Unexpected ice wall size");
        var wall = new byte[height,width];
        for (int y = 0; y < height; ++y)
            for (int x = 0; x < width; ++x) wall[y,x] = 2;
        Scenery(wall,12,true);
        CompactMap(output,wall,65535);

        // 21:6559 and 70D4 test the actual handholds. The last group
        // contains the starting ledge, encoded as an FF rectangle.
        long header = output.BaseStream.Position;
        output.Write(0);
        for (int i = 0; i < 10; ++i) {
            int group = 0x4e000+Word(0x5771b+2*i);
            for (int p = group+8; cart[p] != 0; p += 7) {
                int id = cart[p];
                if (id == 255) {
                    output.Write((ushort)Word(p+1));
                    output.Write((ushort)Word(p+3));
                    output.Write((ushort)Word(p+5));
                    output.Write((ushort)height);
                    break;
                }
                if (id > 17) continue;
                int size = 0x576f7+2*id;
                int x = Word(p+3), y = Word(p+5);
                // 21:65F2 rejects groups below the climber before 658B
                // tests the handhold. At 0564CE the entire hold is more
                // than one viewport above its group.
                if (y + cart[size+1] + 159 < Word(group+4)) continue;
                output.Write((ushort)x);
                output.Write((ushort)(x+cart[size]));
                output.Write((ushort)y);
                output.Write((ushort)(y+cart[size+1]));
            }
        }
        long endHolds = output.BaseStream.Position;
        int stops = 0x3c000+Word(0x456ff);
        int end = stops;
        while (Word(end) != 65535) end += 6;
        output.Write((int)((end-stops)/6));
        for (int p = stops; p < end; p += 2) output.Write((ushort)Word(p));
        if ((end-stops)%4 != 0) output.Write((ushort)0);
        long start = output.BaseStream.Position;
        output.BaseStream.Position = header;
        output.Write((int)((endHolds-header-4)/8));
        output.BaseStream.Position = start;
        output.Write(new byte[72*4]);
        for (int i = 0; i < 27; ++i) {
            output.Write((ushort)Word(0x4aca7+5*i));
            output.Write((ushort)Word(0x4aca9+5*i));
        }
        // 26:7E3F indexes the next pose and delay by the current pose.
        output.Write(cart,0x4ae0b,50);
        output.Write((ushort)0);
        // 24:7AF9 compares both attack boxes against four rectangles.
        // 2A:64A1 gives each target ten hits. 24:745D sets the timer.
        for (int i = 0; i < 16; ++i) output.Write((ushort)Word(0x49ad2+2*i));
        output.Write(cart,0x4944e,4);
        for (int i = 0; i < 8; ++i) {
            output.Write((ushort)Word(0x5792a+7*i+3));
            output.Write((ushort)Word(0x5792a+7*i+5));
        }
        output.Write(cart,0x5796e,96);
        // 24:6029 builds the zigzag from seven line lengths. The four
        // horizontal hit regions use independent offsets at 25:913C.
        output.Write(cart,0x4b036,7);
        output.Write((byte)0);
        for (int i = 1; i <= 7; i += 2)
            for (int t = 0; t < 4; ++t)
                output.Write(checked((byte)Word(0x4b13c+16*t+2*i)));
        // Four reusable OBJ strips. Longer vertical lines overlap two.
        for (int i = 0; i < 4; ++i) {
            var strip = i < 2 ? new byte[8,32] : new byte[32,8];
            int length = i == 3 ? 32 : i == 1 ? 30 : 20;
            for (int j = 0; j < length; ++j)
                for (int k = 0; k < 3; ++k)
                    if (i < 2) strip[k,j] = 3;
                    else strip[j,k] = 3;
            Tiles.Write(output,strip);
        }
        // 24:6497 selects the first entry at 25:8F10 for every shard.
        var shard = new byte[16,8];
        Paint(shard,0x4af10,0,0,0);
        Tiles.Write(output,shard);
        for (int i = 1; i <= 71; ++i) {
            int p = i >= 36 ? 0x4ae6f+7*(i-36) : i >= 12 ? 0x4a7c4+7*(i-12) :
                    i < 8 ? 0x4b05b+7*(i-1) : i == 11 ? 0x4a8b2+15*7 : 0x4a06a+7*(30+i-8);
            long sprite = output.BaseStream.Position;
            output.BaseStream.Position = start+i*4;
            output.Write((int)(sprite-start));
            output.BaseStream.Position = sprite;
            if (i <= 57) Sprite(output,p,cart[p+5],cart[p+6]);
            else if (i < 62) Sprite(output,0x57854+5*(16+i-58),0,0);
            else Sprite(output,0x57e7a+5*(i-62),0,0);
        }
    }
}
