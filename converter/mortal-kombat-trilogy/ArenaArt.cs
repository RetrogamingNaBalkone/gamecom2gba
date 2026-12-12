using System;
using System.IO;

// Bank 27:8000 draws each six-byte object into one of two scrolling layers.
internal static class ArenaArt
{
    const int Bank=0x4e000;
    static int Word(byte[] cart,int at) { return cart[at]*256+cart[at+1]; }
    static int Pointer(byte[] cart,int at) { return Bank+(Word(cart,at)&8191); }

    internal static void Write(BinaryWriter output,byte[] cart)
    {
        var strips=new TileAtlas();
        int[][] columns=new int[20][];
        int[] widths=new int[20];
        for(int layer=0;layer<20;layer++) {
            int layout=Pointer(cart,Bank+0x199+2*(layer/2));
            int list=Pointer(cart,layout+2*(layer%2));
            int width=Word(cart,Bank+0x171+2*layer);
            widths[layer]=width;
            var plane=new byte[160,(width+7)&~7];
            int pos=list+1;
            for(int i=0;i<cart[list];i++,pos+=6) {
                int flags=cart[pos], x=Word(cart,pos+1), y=cart[pos+3];
                int image=Pointer(cart,pos+4);
                int w=cart[image],h=cart[image+1],step=(flags&1)!=0?-1:1;
                int sx=cart[image+2]+(step<0?w-1:0), sy=cart[image+3],page=cart[image+4];
                if((flags&2)!=0) MortalConversion.Mask(plane,cart,page,sx,sy,w,h,x,y,0xe4,0,step);
                else MortalConversion.Blit(plane,cart,page,sx,sy,w,h,x,y,0xe4,true,step);
            }
            columns[layer]=new int[plane.GetLength(1)/8];
            for(int col=0;col<columns[layer].Length;col++) {
                byte[] strip=new byte[640];
                for(int y=0;y<160;y++)
                    for(int x=0;x<8;x+=2)
                        strip[y*4+x/2]=(byte)(plane[y,col*8+x]|(plane[y,col*8+x+1]<<4));
                columns[layer][col]=strips.AddOffset(strip);
            }
        }
        int offset=20*8;
        foreach(int[] map in columns) offset+=map.Length*4;
        int mapOffset=20*8;
        for(int layer=0;layer<20;layer++) {
            output.Write(widths[layer]); output.Write(mapOffset);
            mapOffset+=columns[layer].Length*4;
        }
        foreach(int[] map in columns)
            foreach(int strip in map) output.Write(offset+strip);
        strips.Write(output);
    }
}
