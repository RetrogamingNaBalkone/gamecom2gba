using System;
using System.Collections.Generic;
using System.IO;

internal static class GbaLz77
{
    // The BIOS 0x10 stream format uses eight tokens per flag byte.
    public static void WriteBlock(BinaryWriter output, byte[] source, int offset, int count)
    {
        var encoded = new List<byte>();
        int end = offset + count;
        for (int position = offset; position < end;)
        {
            int flagIndex = encoded.Count;
            encoded.Add(0);
            for (int bit = 0x80; bit != 0 && position < end; bit >>= 1)
            {
                int limit = Math.Min(18, end - position);
                int length = 2, distance = 0;
                for (int match = position - 1; match >= Math.Max(offset, position - 4096); --match)
                {
                    if (source[match] != source[position]) continue;
                    int size = 1;
                    while (size < limit && source[match + size] == source[position + size]) ++size;
                    if (size <= length) continue;
                    length = size;
                    distance = position - match;
                    if (length == limit) break;
                }
                if (distance == 0)
                {
                    encoded.Add(source[position++]);
                    continue;
                }
                encoded[flagIndex] |= (byte)bit;
                int displacement = distance - 1;
                encoded.Add((byte)(((length - 3) << 4) | (displacement >> 8)));
                encoded.Add((byte)displacement);
                position += length;
            }
        }
        output.Write((uint)((count << 8) | 0x10));
        output.Write(encoded.ToArray());
        while ((output.BaseStream.Position & 3) != 0) output.Write((byte)0);
    }
}
