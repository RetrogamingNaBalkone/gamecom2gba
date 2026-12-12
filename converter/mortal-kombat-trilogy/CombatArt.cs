using System;
using System.Collections.Generic;
using System.IO;

// The action directory points into a fighter's 8 KiB bank mapped at CPU 8000.
// An action has a total time, a frame count and variable length frame records.
internal sealed class CombatArt
{
    // Fighter IDs in selection-screen order. Each directory entry in the ROM
    // contains an MMU bank followed by a big-endian address.
    internal static readonly int[] Fighters = {3,4,8,0,2,5,11,12,1,7,10,9,6};
    // Keep effect tracks 42..45 separate from cartridge victim actions 42..50.
    internal const int Actions=55;
    readonly byte[] cart;
    readonly TileAtlas blocks = new TileAtlas();
    int bank, fighter;
    CombatArt(byte[] cart) { this.cart=cart; }

    int Pointer(int p)
    {
        int address=cart[p]*256+cart[p+1];
        if (address==0) return 0;
        if (address<0x8000 || address>=0xa000)
            throw new InvalidDataException("Invalid fighter pointer at "+p.ToString("X"));
        return bank+(address&8191);
    }

    struct Block
    {
        internal int X,Y,Tile;

        internal void Write(BinaryWriter writer)
        {
            // Mileena's wide effect reaches x=160. Reserve the high tile
            // bit for positive offsets that cannot fit a signed byte.
            if(X < -128 || X > 255 || Y < -255 || Y > 0 || Tile >= 32768)
                throw new InvalidDataException("Animation block out of range");
            writer.Write(unchecked((byte)X));
            writer.Write(unchecked((byte)Y));
            writer.Write((ushort)(Tile | (X>=128?0x8000:0)));
        }
    }

    // Both body and accessory descriptors use the alignment handler at 20:4813.
    static int LocalX(int alignment,int width)
    {
        int x=alignment&63;
        if ((alignment&192)==0) return -x;
        if ((alignment&192)==128) return x;
        return -x-width;
    }

    int Piece(List<Block> pieces,int desc,int top)
    {
        int w=cart[desc+1], h=cart[desc+2];
        int x=LocalX(cart[desc],w);
        PiecePixels(pieces,desc+1,x,top-h,w,h);
        return x;
    }

    // Motaro's ink sheet at 0x1A0000 has an entirely blank companion
    // page (0x69). Hand-drawn patches in sheet coordinates restore the
    // light areas inside the silhouette. Never replace ink or fill a box.
    static readonly int[][] MotaroHighlights = {
        new[]{53,0,62,0,66,2,68,6,63,6,58,3,53,4},
        new[]{51,4,58,4,60,11,67,16,69,22,65,21,59,18,59,23,53,21,51,13},
        new[]{124,5,129,4,133,12,138,16,140,21,136,28,133,24,128,19,123,18,121,15},
        new[]{211,0,222,0,226,2,226,7,221,6,217,3,212,3},
        new[]{211,4,218,3,220,10,226,14,230,20,225,19,222,21,214,21,210,14},
        new[]{40,82,44,77,47,78,43,82,42,86,40,86},
        new[]{51,80,56,76,59,82,58,91,54,93,51,88},
        new[]{138,71,144,71,144,74,139,74,137,78,142,84,151,87,156,91,156,97,150,93,144,92,139,87},
        new[]{149,74,156,73,157,79,153,83,150,81},
        new[]{216,74,223,74,226,79,224,84,230,88,228,96,220,95,217,89,212,90,215,85,220,83},
        new[]{205,93,210,91,208,96,210,100,218,100,218,103,210,103},
        new[]{231,89,236,91,247,89,245,92,236,95},
        new[]{51,144,54,145,54,152,59,157,62,151,67,150,74,158,74,164,68,160,63,161,57,161,52,157},
        new[]{140,167,146,168,150,171,154,168,155,161,160,158,163,162,160,170,168,178,180,171,170,182,159,175,149,174},
        new[]{228,140,232,140,236,144,241,144,241,148,235,150,230,146},
        new[]{223,145,228,142,230,147,238,148,245,148,240,151,239,158,233,154,230,151,224,154},
        new[]{13,211,18,206,21,207,21,215,28,220,27,225,20,225,19,234,13,239,13,226,5,230,9,224,15,219},
        new[]{110,210,114,208,118,218,120,225,115,223,109,223,102,226,108,233,116,237,113,239,99,229,102,222,111,219},
        new[]{230,213,235,211,238,215,235,222,239,228,232,224,226,229,221,230,221,226,228,223}
    };

    // Bridge narrow highlights inside the tail, limbs and torso. Read
    // adjacent pixels from the same descriptor, including across OBJ seams.
    int InkDistance(int x,int y,int dx,int dy,int sx,int sy,int w,int h)
    {
        for(int i=1;i<=4;i++) {
            x+=dx; y+=dy;
            if(x<sx || y<sy || x>=sx+w || y>=sy+h) break;
            if(Tiles.Pixel(cart,0x68,x,y)!=1) return i;
        }
        return 10;
    }

    bool MotaroHighlight(int x,int y,int sx,int sy,int w,int h)
    {
        int axes=0;
        for(int i=0;i<4;i++) {
            int dx=i==0?0:1,dy=i==1?0:i==3?-1:1;
            int span=InkDistance(x,y,dx,dy,sx,sy,w,h)+InkDistance(x,y,-dx,-dy,sx,sy,w,h);
            if(span<=5 && ++axes==2) return true;
        }
        foreach (int[] points in MotaroHighlights) {
            bool inside=false;
            for(int i=0,j=points.Length-2;i<points.Length;j=i,i+=2) {
                int yi=points[i+1], yj=points[j+1];
                if((yi>y)!=(yj>y) && x<points[i]+(double)(points[j]-points[i])*(y-yi)/(yj-yi))
                    inside=!inside;
            }
            if(inside) return true;
        }
        return false;
    }

    void PiecePixels(List<Block> pieces,int desc,int x,int y,int w,int h)
    {
        
        int sx=cart[desc+2], sy=cart[desc+3], page=cart[desc+4]&127;
        for (int by=0;by<h;by+=32)
            for(int bx=0;bx<w;bx+=32) {
                var pixels=new byte[32,32];
                int ink=fighter==12?0xe9:0xe4, mask=fighter==12?0xe9:0;
                MortalConversion.Mask(pixels,cart,page,sx+bx,sy+by,Math.Min(32,w-bx),
                    Math.Min(32,h-by),0,0,ink,mask);
                if(fighter==9 && page==0x68)
                    for(int row=0;row<32 && by+row<h;row++)
                        for(int col=0;col<32 && bx+col<w;col++)
                            if(pixels[row,col]==0 && MotaroHighlight(sx+bx+col,sy+by+row,sx,sy,w,h))
                                pixels[row,col]=1;
                using (var bytes=new MemoryStream())
                using (var writer=new BinaryWriter(bytes)) {
                    Tiles.Write(writer,pixels);
                    int tile=blocks.Add(bytes.ToArray());
                    pieces.Add(new Block {X=x+bx,Y=y+by,Tile=tile});
                }
            }
    }

    void Accessory(List<Block> pieces,int upper)
    {
        int tag=cart[0x410d7+fighter];
        if (tag==255) return;
        // 20:4BE5 and 20:4D1B select one slot, even if the other tag matches.
        int slot=upper+((fighter==11 || fighter==5)?9:6);
        if(cart[slot]!=tag) return;
        int record=Pointer(slot+1);
        if(record==0) return;
        int shape=Pointer(record+2);
        if(shape!=0) PiecePixels(pieces,shape,LocalX(cart[record+1],cart[shape]),-cart[record]-cart[shape+1],
                                 cart[shape],cart[shape+1]);
    }

    int Delta(int encoded) { return (encoded&128)!=0?-(encoded&63):(encoded&63); }

    void Action(BinaryWriter writer,int action,int limit)
    {
        int n=cart[action+1], p=action+2;
        long countAt=writer.BaseStream.Position;
        writer.Write((byte)0);
        int remaining=cart[action],written=0;
        for(int frame=0;frame<n && remaining>0 && p+7<=limit;frame++) {
            int upper=Pointer(p),lower=Pointer(p+2),vx=cart[p+4],vy=cart[p+5],ticks=cart[p+6]&127;
            // Mileena's drop kick stores a zero before the duration in its three falling poses.
            if (fighter==4 && action==0x42e74 && frame>=2) ticks=cart[++p+6];
            // 20:5131 sets the action deadline independently of the pose timer.
            ticks=Math.Min(remaining,Math.Max(1,ticks));
            p+=7; remaining-=ticks; written++;
            int stepX=(vx&64)!=0?cart[p++]*((vx&128)!=0?-1:1):0;
            int stepY=(vy&64)!=0?cart[p++]*((vy&128)!=0?-1:1):0;
            var pieces=new List<Block>();
            int top=0, lx=0, ux=0;
            if (lower!=0) { lx=Piece(pieces,lower,top); top-=cart[lower+2]; }
            if (upper!=0) { ux=Piece(pieces,upper,top); Accessory(pieces,upper); }
            if(pieces.Count>12) throw new InvalidDataException("Animation exceeds its OBJ tile allocation");
            writer.Write((byte)ticks);
            writer.Write((sbyte)Delta(vx)); writer.Write((sbyte)Delta(vy));
            writer.Write((sbyte)stepX); writer.Write((sbyte)stepY);
            writer.Write((byte)pieces.Count);
            // Cyrax's crouching B extends the leg on pose three, but its
            // upper piece lacks the attack bit tested at 22:6793.
            bool cyraxKick=fighter==6 && action==0x4a6c1 && frame==2;
            writer.Write((byte)(cyraxKick || (upper!=0 && cart[upper+5]>=128)?1:0));
            writer.Write((sbyte)ux); writer.Write((sbyte)(upper!=0?top-cart[upper+2]:top));
            writer.Write((byte)(upper!=0?cart[upper+1]:0)); writer.Write((byte)(upper!=0?cart[upper+2]:0));
            writer.Write((sbyte)lx); writer.Write((sbyte)top);
            writer.Write((byte)(lower!=0?cart[lower+1]:0)); writer.Write((byte)(-top));
            writer.Write((byte)(upper!=0?cart[upper]:0));
            foreach(Block block in pieces) block.Write(writer);
        }
        long end=writer.BaseStream.Position;
        writer.BaseStream.Position=countAt; writer.Write((byte)written); writer.BaseStream.Position=end;
    }

    void Blood(BinaryWriter writer,int table)
    {
        fighter=0;
        writer.Write((byte)6);
        for(int i=0;i<6;i++) {
            int record=table+4*i;
            int shape=0x44000+((cart[record+2]*256+cart[record+3])&8191)+1;
            var pieces=new List<Block>();
            PiecePixels(pieces,shape,0,-cart[shape+1],cart[shape],cart[shape+1]);
            writer.Write(cart[record+1]);
            writer.Write(cart[record]);
            writer.Write(new byte[3]);
            writer.Write((byte)pieces.Count);
            writer.Write(new byte[10]);
            foreach(Block block in pieces) block.Write(writer);
        }
    }

    internal static void Write(BinaryWriter output,byte[] cart)
    {
        var art=new CombatArt(cart);
        using (var data=new MemoryStream())
        using (var writer=new BinaryWriter(data)) {
            int[] offsets=new int[Fighters.Length*Actions+3];
            int header=4*(offsets.Length+1);
            for (int f=0;f<Fighters.Length;f++) {
                art.fighter=Fighters[f];
                int entry=0x41a39+3*art.fighter;
                art.bank=cart[entry]<<13;
                int table=art.Pointer(entry+1);
                var offsetsByAction=new Dictionary<int,int>();
                for(int a=0;a<Actions;a++) {
                    int action;
                    if(a>=46) {
                        if(art.fighter==9 || art.fighter==10) continue;
                        action=art.Pointer(table+2*(a-4));
                    }
                    else if(a<42) action=art.Pointer(table+2*a);
                    else if(a<44) action=art.Pointer(0x41a60+4*art.fighter+2*(a-42));
                    else action=art.Pointer((a==44?0x41a94:0x41aae)+2*art.fighter);
                    if(action==0 || cart[action]==0) continue;
                    int offset;
                    if(!offsetsByAction.TryGetValue(action,out offset)) {
                        // Keep the 20:5131 action timer separate from individual pose times.
                        // Idle is the first directory entry and never needs a deadline.
                        if (a!=0) writer.Write(cart[action]);
                        offset=header+(int)data.Length;
                        offsetsByAction.Add(action,offset);
                        int limit=art.bank+8192;
                        int count=art.fighter==9 || art.fighter==10?42:51;
                        for(int next=0;next<count;next++) {
                            int start=art.Pointer(table+2*next);
                            if(start>action && start<limit) limit=start;
                        }
                        art.Action(writer,action,limit);
                    }
                    offsets[f*Actions+a]=offset;
                }
            }
            for(int i=0;i<3;i++) {
                offsets[Fighters.Length*Actions+i]=header+(int)data.Length;
                art.Blood(writer,0x45e22+24*i);
            }
            int pool=(header+(int)data.Length+3)&~3;
            output.Write(pool);
            foreach(int offset in offsets) output.Write(offset);
            output.Write(data.ToArray());
            for(int pad=header+(int)data.Length;pad<pool;pad++) output.Write((byte)0);
            art.blocks.Write(output);
        }
    }
}
