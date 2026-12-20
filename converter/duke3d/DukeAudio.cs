using System;
using System.IO;

internal static class DukeAudio
{
    static int Word(byte[] cart,int p) { return cart[p]*256+cart[p+1]; }
    static int Triple(byte[] cart,int p) { return Word(cart,p)*256+cart[p+2]; }

    internal static void Write(byte[] cart,BinaryWriter output) {
        long start=output.BaseStream.Position;
        // Two score pointers per scene, from the driver's tables at 50a2/50ae.
        int[] tracksAt={0x8d6e,0x8e22,0x8000,0x81f5,0x82d0,0x84b9,0x8654,0x88a9,0x8c8d,0x8cdb};
        int[] trackBounds=(int[])tracksAt.Clone();
        Array.Sort(trackBounds);
        const int samples=27;
        for (int i=0;i<samples+tracksAt.Length+1;i++) output.Write(0);
        for (int id=0;id<samples;id++) {
            Duke.WriteDirectoryEntry(output,start,id);
            int p=Triple(cart,0x26*8192+0xc71+3*id);
            GameComAudio.WriteSample(cart,p,output);
        }
        for (int i=0;i<tracksAt.Length;i++) {
            Duke.WriteDirectoryEntry(output,start,samples+i);
            // Some voices have no terminator before the next score's data.
            int next=Array.BinarySearch(trackBounds,tracksAt[i])+1;
            int end=0x2b*8192+(next<trackBounds.Length ? trackBounds[next]-0x8000 : 8192);
            int p=0x2b*8192+(tracksAt[i]&8191);
            while (p+2<end && cart[p]!=0) {
                int pitch=cart[p],period=pitch==128 ? 0 : Word(cart,0x20*8192+0xdaa+2*(pitch-16));
                // One 16-bit phase turn per wave, clocked with the PCM timer.
                int frequency=period==0 ? 0 :
                    (int)Math.Round(65536.0*4915200*2130/(16777216.0*32*(period-1)));
                output.Write(checked((ushort)Math.Max(0,frequency)));
                output.Write(cart[p+1]); output.Write(cart[p+2]);
                p+=3;
            }
            output.Write(0);
        }
        Duke.WriteDirectoryEntry(output,start,samples+tracksAt.Length);
        GameComAudio.WriteWave(output,cart,0x41038,true);
        // 20:4C75 and 4D07 both select envelope 1. 4ADA/4B45
        // advance three bytes per envelope tick. 4A99 reserves every
        // fifth tick for the score, retaining the previous level.
        int envelope=Word(cart,0x40bb6)-0x4000+0x40000;
        int index=0, level=0;
        for (int i=0;i<32;i++) {
            if (i%5!=0) {
                level=Math.Max(0,2*(cart[envelope+index]-128));
                index+=3;
            }
            output.Write((byte)level);
        }
    }
}
