using System;
using System.IO;

internal sealed partial class BatmanConversion
{
    // 20:577E starts with R1=55h. The SM8500 combines the code with R1
    // before doubling the byte index. For the first few nibbles this reads
    // beyond the 64 normal pairs. Only these nine transitions occur here.
    static int InitialStep(int lookup)
    {
        switch (lookup) {
            case 64: return 30<<8;
            case 65: return (30<<8)|2;
            case 66: return (73<<8)|54;
            case 68: return 73;
            case 75: return (5<<8)|38;
            case 85: return (214<<8)|87;
            case 87: return (1<<8)|222;
            case 94: return (177<<8)|64;
            case 95: return (167<<8)|1;
            default: throw new InvalidDataException("Unknown initial audio step.");
        }
    }

    // 20:5E3F writes the previous record's R8. 5ECA and 5ED2 write
    // the new DAC byte and 88h only 626 cycles apart. Tigerbyte
    // interpolates between writes. Sample each 631-cycle wave step
    // at its midpoint, using the median 21503-cycle refill interval.
    static double WaveDac(double cycle, int first, int middle, int next)
    {
        if (cycle < 680) return first + (middle-first)*cycle/680;
        if (cycle < 1306) return middle + (136-middle)*(cycle-680)/626;
        return 136 + (next-136)*(cycle-1306)/(21503-1306);
    }

    // 20:5E33 loads two packed 32-step waves and two DAC levels per refill.
    // Mix the 34-byte records here to keep combat within the frame budget.
    void Audio(BinaryWriter output, bool calibrated = false)
    {
        long start = output.BaseStream.Position;
        output.Write(new byte[32*4]);
        for (int i = 0; i < 32; ++i) {
            int packed = cart[0x41f70+i/2];
            output.Write((sbyte)(((packed >> (4*(i&1))) & 15)-8));
        }
        // 20:5A06 and 5A74 advance each envelope by three per update.
        int envelope = 0x3c000 + Word(0x41af7);
        for (int i = 0; i < 32; i++) {
            int v = cart[envelope+3*i];
            output.Write((byte)(v <= 128 ? 0 : (v-128)*2));
        }
        for (int id = 1; id <= 32; ++id) {
            long pos = output.BaseStream.Position;
            output.BaseStream.Position = start+4*(id-1);
            output.Write((int)(pos-start));
            output.BaseStream.Position = pos;
            if (id <= 20) {
                int ptr = 0x47e80+3*(id-1);
                int p = 256*Word(ptr)+cart[ptr+2];
                int blocks = id == 2 ? 54 : id == 8 ? 156 : id == 19 ? 128 : 0;
                if (blocks != 0) {
                    // Leave room for the street score under throws and damage cries.
                    double divisor = id == 8 || id == 19 ? 10.5 : 5.25;
                    output.Write(blocks*32);
                    for (int n = 0; n < blocks*32; ++n) {
                        int record = p+34*(n/32), shift = (n&1)*4;
                        int index = record+(n&31)/2;
                        int a = (cart[index] >> shift) & 15;
                        int b = (cart[index+16] >> shift) & 15;
                        double dc = WaveDac(((n&31)+0.5)*631, n >= 32 ? cart[record-1] : 128,
                                            cart[record+32], cart[record+33]);
                        // 20:5DA2/5DA5 set levels 31 and 2. Tigerbyte scales
                        // DAC four times as strongly. Keep signed 8-bit headroom.
                        int v = (int)Math.Round(((a-8)*31+(b-8)*2+4*(dc-128))/divisor);
                        output.Write((sbyte)Math.Max(-128,Math.Min(127,v)));
                    }
                    output.Write(0);
                } else if (id == 14 || id == 18) {
                    // 20:58B5 leaves 55h in R1. Start at the neutral ADPCM
                    // range instead of indexing beyond the BIOS step table.
                    // Preserve six timer ticks without decoding the next asset.
                    GameComAudio.WriteSample(cart,p,output, silentTail:6);
                } else {
                    GameComAudio.WriteSample(cart,p,output,0x55,3,InitialStep);
                }
                continue;
            }
            // 20:4488/4499 select the two voices. The lead terminator
            // restarts both parts. Bound the bass by the next score.
            int address = Word(0x4173d+2*(id-21));
            int end = 0x573d;
            for (int i = 0; i < 12; ++i) {
                int other = Word(0x4173d+2*i);
                if (other > address) end = Math.Min(end,other);
            }
            for (int pc = address; pc+2 < end; pc += 3) {
                int p = pc+0x3c000, note = cart[p];
                if (note == 0) break;
                int period = Word(0x41ce2+2*(note >= 16 && note < 86 ? note-16 : 0));
                // Empirical pitch fit to the recorded menu and street notes.
                // Keep score durations and the cartridge timer unchanged.
                double frequency = calibrated ? 5000000.0 / ((period+1)*32)
                                              : 4915200.0 / ((period-1)*32);
                output.Write(note == 128 ? 0u : (uint)Math.Round(frequency*924*256));
                output.Write((uint)(cart[p+1] | cart[p+2]<<8));
            }
            output.Write(0L);
        }
    }
}
