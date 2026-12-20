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

    static int SignedWave(int value)
    {
        return ((value & 15) ^ 8) - 8;
    }

    // Recording fit for all three wave effects. Each refill spans the
    // leading DAC value, 32 signed wave pairs (levels 31:2), then the
    // trailing DAC value carried in R8. Match the street effects in level.
    void CalibratedWave(BinaryWriter output, int p, int blocks, int id)
    {
        double gain = id == 2 ? 0.58 : id == 8 ? 0.56 : 0.73;
        // The header counts logical timer steps. The audible cursor
        // consumes all 34 samples during the same 32-step interval.
        output.Write(blocks*32);
        for (int block = 0; block < blocks; ++block, p += 34) {
            output.Write((sbyte)Math.Round((cart[p+32]-128)*gain));
            for (int n = 0; n < 32; ++n) {
                int index = p+n/2, shift = (n&1)*4;
                int a = SignedWave(cart[index] >> shift);
                int b = SignedWave(cart[index+16] >> shift);
                output.Write((sbyte)Math.Round((15.5*a+b)*gain));
            }
            output.Write((sbyte)Math.Round((cart[p+33]-128)*gain));
        }
        output.Write(0); // interpolation guard and word alignment
    }

    // BIOS service 81 and the sweep both use 05:56A3 -> 357F.
    // 56B3 leaves 7F in R1. The first lookups extend past the step table.
    // Only the verified external BIOS is allowed to supply those bytes.
    static void KeySound(BinaryWriter output, byte[] external)
    {
        const int length = 638;
        if (external != null) {
            using (var stream = new MemoryStream())
            using (var data = new BinaryWriter(stream)) {
                GameComAudio.WriteSample(external, 0x3fdc6, data, 0x7f, 3,
                    i => external[0x56d4+2*i]*256 + external[0x56d5+2*i], gain:0.40);
                if (BitConverter.ToInt32(stream.GetBuffer(), 0) != length)
                    throw new InvalidDataException("Unexpected system cue length.");
                output.Write(stream.GetBuffer(), 4, length);
            }
        } else {
            // Cartridge-only conversion. Synthesize a short rising chirp
            // with a decaying tail, without embedding a BIOS sample.
            double phase = 0;
            for (int i = 0; i < length; ++i) {
                double pitch = Math.Min(0.096, 0.018 + Math.Max(0, i-64)*0.00042);
                phase += 2*Math.PI*pitch;
                double level = Math.Min(1, i/100.0)*Math.Exp(-Math.Max(0, i-290)/68.0);
                output.Write((sbyte)Math.Round(50*level*Math.Sin(phase)));
            }
        }
        output.Write((short)0);
    }

    // 20:5E33 loads two packed 32-step waves and two DAC levels per refill.
    // Mix the 34-byte records here to keep combat within the frame budget.
    void Audio(BinaryWriter output, bool calibrated, byte[] external)
    {
        long start = output.BaseStream.Position;
        output.Write(new byte[32*4]);
        for (int i = 0; i < 32; ++i) {
            int packed = cart[0x41f70+i/2];
            int nibble = (packed >> (4*(i&1))) & 15;
            output.Write((sbyte)(calibrated ? SignedWave(nibble) : nibble-8));
        }
        // 20:5A06 and 5A74 advance each envelope by three per update.
        int envelope = 0x3c000 + Word(0x41af7);
        for (int i = 0; i < 32; i++) {
            int v = cart[envelope+3*i];
            output.Write((byte)(v <= 128 ? 0 : (v-128)*2));
        }
        // Both mixes use the same effects and key chirp in bank 78.
        if (calibrated) KeySound(output, external);
        for (int id = calibrated ? 1 : 21; id <= 32; ++id) {
            long pos = output.BaseStream.Position;
            output.BaseStream.Position = start+4*(id-1);
            output.Write((int)(pos-start));
            output.BaseStream.Position = pos;
            if (id <= 20) {
                int ptr = 0x47e80+3*(id-1);
                int p = 256*Word(ptr)+cart[ptr+2];
                int blocks = id == 2 ? 54 : id == 8 ? 156 : id == 19 ? 128 : 0;
                if (blocks != 0) {
                    CalibratedWave(output, p, blocks, id);
                } else {
                    // The recorded attacks match the 55h start, including
                    // the opening. Keep header time without reading across
                    // the next sample boundary.
                    double gain = id == 1 ? 0.48 : id == 14 ? 0.50 : id == 18 ? 0.60 : 1.0;
                    GameComAudio.WriteSample(cart,p,output,0x55,0,InitialStep,6,gain);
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
