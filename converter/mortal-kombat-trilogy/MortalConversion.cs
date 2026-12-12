using System;
using System.IO;
using System.Reflection;

internal static class MortalConversion
{
    // Native tiles are generated from the verified cartridge at conversion time.
    internal static void Blit(byte[,] dest, byte[] cart, int page, int sx, int sy, int w, int h,
                     int x, int y, int palette = 0xe4, bool opaque = true, int step = 1)
    {
        for (int dy = Math.Max(0,-y); dy < h && y + dy < dest.GetLength(0); dy++)
            for (int dx = Math.Max(0,-x); dx < w && x + dx < dest.GetLength(1); dx++) {
                int pixel = Tiles.Pixel(cart, page, (sx + step * dx) & 255, (sy + dy) & 255) - 1;
                if (opaque || pixel != 0)
                    dest[y + dy, x + dx] = (byte)(1 + (palette >> (2 * pixel) & 3));
            }
    }

    internal static void Mask(byte[,] dest, byte[] cart, int page, int sx, int sy, int w, int h,
                     int x, int y, int ink = 0xe4, int mask = 0, int step = 1)
    {
        Blit(dest, cart, page, sx, sy, w, h, x, y, ink, false, step);
        Blit(dest, cart, page + 1, sx, sy, w, h, x, y, mask, false, step);
    }

    static void Word(byte[,] dest, byte[] cart, string word, int x, int y, bool large)
    {
        int w = large ? 8 : 5, h = large ? 9 : 6;
        foreach (char c in word) {
            if (c != ' ') Mask(dest, cart, 0x5c, (c-'A')*w, large ? 0 : 36,
                w, h, x, y, large ? 0xe4 : 0xff, large ? 0 : 0xff);
            x += w;
        }
    }

    static void Background(BinaryWriter output, byte[] cart, int scene)
    {
        var bg = new byte[160,240];
        // Layouts use the cartridge LCD coordinates plus the left bezel width.
        if (scene == 0) Blit(bg,cart,0x2e,0,65,200,160,20,0);
        if (scene == 1) Blit(bg,cart,0x19,0,0,200,160,20,0);
        if (scene == 2 || scene == 3) {
            Blit(bg,cart,0x18,0,160,200,96,20,0,0xb8);
            Blit(bg,cart,0x1b,0,0,200,64,20,96,0xb8);
            // The first story page stays on page 2A. Only ink 3 fades in.
            if (scene==3)
                for(int y=0;y<95;y++)
                    for(int x=0;x<200;x++)
                        if(Tiles.Pixel(cart,0x2a,x,y)==4) bg[40+y,20+x]=7;
        }
        if (scene == 4) {
            Blit(bg,cart,0x19,0,160,200,96,20,0);
            Blit(bg,cart,0x1f,0,0,200,60,20,96);
        }
        if (scene == 5) Blit(bg,cart,0x1b,0,64,200,160,20,0);
        if (scene >= 6 && scene <= 9) {
            Blit(bg,cart,0x27,0,160,200,96,20,0);
            Blit(bg,cart,0x1a,0,145,200,64,20,96);
            Mask(bg,cart,0x56,0,247,142,8,50,17);
            for (int ladder=0;ladder<4;ladder++)
                for (int floor=0;floor<6+2*ladder;floor++)
                    Blit(bg,cart,0x55,156,95,22,10,41+46*ladder,150-10*floor);
            int choice=scene-6;
            Mask(bg,cart,0x5c,207,55,48,32,28+46*choice,115);
            string label=new[]{"NOVICE","WARRIOR","MASTER","CHAMPION"}[choice];
            Word(bg,cart,label,52+46*choice-label.Length*4,138,true);
        }
        if (scene==10) {
            Word(bg,cart,"WINS",28,4,true);
            Word(bg,cart,"WINS",168,4,true);
            foreach (int side in new[]{26,139}) {
                for(int y=14;y<26;y++)
                    for(int x=side;x<side+77;x++) bg[y,x]=4;
                for(int y=16;y<24;y++)
                    for(int x=side+2;x<side+75;x++) bg[y,x]=3;
            }
        }
        if ((scene>=11 && scene<=13) || scene==15) {
            Blit(bg,cart,0x27,0,160,200,96,20,0);
            Blit(bg,cart,0x1a,0,145,200,64,20,96);
            if(scene==13) {
                for(int row=0;row<4;row++) Blit(bg,cart,0x1a,0,209,86,40,77,40*row);
            }
            if(scene==11) {
                Blit(bg,cart,0x27,200,197,38,40,29,9);
                Blit(bg,cart,0x27,200,118,38,39,79,9);
                Blit(bg,cart,0x54,215,105,37,39,128,9);
                Blit(bg,cart,0x27,200,157,38,40,177,9);
            }
        }
        if(scene==14) {
            Blit(bg,cart,0x1a,0,0,200,72,20,0);
            Mask(bg,cart,0x5c,0,60,200,16,20,72);
            Mask(bg,cart,0x5c,0,76,200,16,20,72);
            Blit(bg,cart,0x1a,0,72,200,72,20,88);
        }
        Bezel.Draw(bg);
        Tiles.Write(output,bg);
    }

    static void Sprites(BinaryWriter output, byte[] cart)
    {
        foreach (int id in CombatArt.Fighters) {
            var label=new byte[8,64];
            int entry=0x41ae2+3*id;
            int text=0x40000+((cart[entry+1]*256+cart[entry+2])&8191);
            string name=System.Text.Encoding.ASCII.GetString(cart,text,cart[entry]);
            Word(label,cart,name,0,0,false);
            Tiles.Write(output,label);
        }
        var cursor=new byte[64,32];
        Mask(cursor,cart,0x5c,205,87,30,36,0,0,0xff,0xff);
        Tiles.Write(output,cursor);
    }

    static void Victory(BinaryWriter output,byte[] cart)
    {
        int[] records={0x4fb2b,0x4fb26,0x4fb21,0x4fb1c,0x4fb17,0x4fb08,0x4fb12,0x4fb0d};
        int[] x={70,56,53,47,70,69,42,22},y={68,51,21,6,60,47,47,65};
        using(var pool=new MemoryStream())
        using(var tiles=new BinaryWriter(pool)) {
            for(int i=0;i<records.Length;i++) {
                int p=records[i],w=cart[p],h=cart[p+1];
                int cols=(w+31)/32,rows=(h+31)/32;
                output.Write((byte)x[i]); output.Write((byte)y[i]);
                output.Write((byte)cols); output.Write((byte)rows);
                output.Write(64+(int)pool.Length);
                for(int row=0;row<rows;row++) for(int col=0;col<cols;col++) {
                    var block=new byte[32,32];
                    Mask(block,cart,cart[p+4],cart[p+2]+32*col,cart[p+3]+32*row,
                         Math.Min(32,w-32*col),Math.Min(32,h-32*row),0,0);
                    Tiles.Write(tiles,block);
                }
            }
            output.Write(pool.ToArray());
        }
    }

    internal static void Write(byte[] cart, string directory, string input, Palette palette)
    {
        string path=Path.Combine(directory,"mortal-kombat-trilogy.gba");
        if (String.Equals(input,path,StringComparison.OrdinalIgnoreCase))
            throw new IOException("Input and output must be different files.");
        string temp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
        try {
            using (var file=new FileStream(temp,FileMode.CreateNew,FileAccess.Write))
            using (var output=new BinaryWriter(file)) {
                using (var runtime=Assembly.GetExecutingAssembly().GetManifestResourceStream("mortal-kombat-trilogy"))
                    runtime.CopyTo(file);
                // Menu rows 156-159 expose BG color zero. OBJ index zero stays transparent.
                palette.Write(output, darkBackdrop: true);
                for(int scene=0;scene<16;scene++) Background(output,cart,scene);
                Sprites(output,cart);
                for (int digit=0;digit<10;digit++) {
                    var number=new byte[16,16];
                    Mask(number,cart,0x56,digit*12,188,12,12,0,0);
                    Tiles.Write(output,number);
                }
                foreach(int id in CombatArt.Fighters) {
                    int entry=0x4796a+2*id;
                    int desc=0x40000+(cart[entry]*256+cart[entry+1]);
                    var portrait=new byte[64,32];
                    Blit(portrait,cart,cart[desc+4],cart[desc+2],cart[desc+3],cart[desc],cart[desc+1],0,0);
                    Tiles.Write(output,portrait);
                }
                for(int letter=0;letter<26;letter++) {
                    var glyph=new byte[16,8];
                    Mask(glyph,cart,0x5c,letter*8,0,8,9,0,0);
                    Tiles.Write(output,glyph);
                }
                long directories=file.Position;
                output.Write(16);
                output.Write(0);
                output.Write(0);
                output.Write(0);
                CombatArt.Write(output,cart);
                long arenas=file.Position;
                ArenaArt.Write(output,cart);
                long victory=file.Position;
                Victory(output,cart);
                // 23:64E6 selects the masked result graphics on pages 16/17.
                // Store four tile rows per move immediately before the audio bank.
                int[] sx={151,0,0,0}, sy={0,27,50,0}, width={81,197,153,151};
                int[] height={26,23,18,27}, left={60,0,25,25};
                for(int i=0;i<4;i++) {
                    var banner=new byte[32,240];
                    Mask(banner,cart,0x16,sx[i],sy[i],width[i],height[i],20+left[i],2);
                    Tiles.Write(output,banner);
                }
                long audio=file.Position;
                var samples=new int[26];
                foreach(int offset in samples) output.Write(offset);
                for(int id=0;id<samples.Length;id++) {
                    int entry=0x41963+3*id;
                    int start=(cart[entry]<<16)|(cart[entry+1]<<8)|cart[entry+2];
                    samples[id]=(int)(file.Position-audio);
                    GameComAudio.WriteSample(cart,start,output);
                }
                file.Position=audio;
                foreach(int offset in samples) output.Write(offset);
                file.Position=directories+4;
                output.Write((int)(audio-directories));
                output.Write((int)(arenas-directories));
                output.Write((int)(victory-directories));
            }
            Program.Publish(temp,path);
            Console.WriteLine(path);
        } finally { if (File.Exists(temp)) File.Delete(temp); }
    }
}
