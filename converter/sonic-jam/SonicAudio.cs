using System;
using System.IO;

// Resource extraction only. 20:488A dispatches two different formats:
// selectors 80-8C are unsigned PCM; 00-09 request the BIOS ADPCM service.
internal static class SonicAudio
{
    // This is the same adaptive differential PCM format used by GameComAudio.
    static readonly byte[,] Steps = {
        {0,1,2,4,6,8,12,16},{1,3,5,9,13,17,25,33},
        {2,5,8,14,20,26,38,50},{3,7,11,19,27,35,41,67},
        {4,9,14,24,34,44,64,84},{5,11,17,29,41,53,77,111},
        {6,13,20,34,48,62,90,118},{7,15,23,39,55,71,103,125}
    };
    internal static void Write(BinaryWriter output, byte[] cart)
    {
        long start = output.BaseStream.Position;
        var offsets = new uint[256];
        foreach (uint offset in offsets) output.Write(offset);
        for (int id = 0; id < 256; ++id) {
            
            if (!(id < 10 || (id >= 0x80 && id <= 0x8c))) continue;
            int entry = id < 10 ? 0x527c + id * 3 : 0x529a + (id - 0x80) * 3;
            int bank = SonicConversion.B(0x20, entry), address = SonicConversion.W(0x20, entry + 1);
            byte[] source = cart;
            int p = (bank << 13) + (address & 0x1fff);
            // BIOS service 33 accepts a 24-bit LINEAR CARTRIDGE address.
            // High selectors instead store bank:CPU-window addresses.
            if (id < 10) p = (bank << 16) + address;
            int bytes = source[p] * 65536 + source[p + 1] * 256 + source[p + 2];
            if (bytes < 3 || p + bytes > source.Length)
                throw new InvalidDataException("Invalid Sonic Jam audio sample.");
            SonicConversion.Align(output);
            offsets[id] = (uint)(output.BaseStream.Position - start);
            output.Write((uint)(id < 10 ? (bytes - 3) * 2 : bytes - 3));
            output.Write((uint)(id < 10 ? 832 : 510)); // crystal cycles/sample (BIOS PCM: captured handler cadence)
            if (id >= 0x80) {
                for (int i = p + 3; i < p + bytes; ++i) output.Write((byte)(source[i] ^ 128));
            } else {
                // Service 33 leaves r1=19h when Sonic installs its PCM handler.
                // Captured at 20:562A on each menu confirmation (selector 06).
                int level = 128, code = 0x19;
                for (int i = p + 3; i < p + bytes; ++i) for (int half = 0; half < 2; ++half) {
                    int nibble = (source[i] >> (4 * half)) & 15;
                    output.Write((byte)(level ^ 128));
                    int index = (nibble >> 1) | code;
                    int range = index >> 3, magnitude = index & 7;
                    int delta = Steps[range, magnitude];
                    int shift = magnitude < 2 ? -1 : magnitude < 4 ? 0 : magnitude < 6 ? 2 : magnitude - 3;
                    code = Math.Max(0, Math.Min(7, range + shift)) * 8;
                    level = Math.Max(0, Math.Min(255, level + ((nibble & 1) != 0 ? -delta : delta)));
                }
            }
        }
        long end = output.BaseStream.Position;
        output.BaseStream.Position = start;
        foreach (uint offset in offsets) output.Write(offset);
        output.BaseStream.Position = end;
    }
}
