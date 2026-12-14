using System;
using System.Collections.Generic;
using System.IO;

// Intern identical records. Sprite descriptors use entry indices; the
// background dictionary uses byte offsets to its variable-size records.
internal sealed class TileAtlas
{
    readonly Dictionary<string,int> lookup=new Dictionary<string,int>();
    readonly List<byte[]> entries=new List<byte[]>();
    readonly List<int> offsets=new List<int>();
    int length;

    internal int Add(byte[] data)
    {
        string key=Convert.ToBase64String(data);
        int id;
        if (!lookup.TryGetValue(key,out id)) {
            id=entries.Count;
            lookup.Add(key,id);
            offsets.Add(length);
            length=checked(length+data.Length);
            entries.Add(data);
        }
        return id;
    }

    // Text BG entries can reuse a 4bpp tile with its hardware flip bits.
    // The returned value is a screen entry, not a byte offset or a tile ID.
    internal int TextEntry(byte[] tile)
    {
        if (tile.Length != 32) throw new ArgumentException("Expected a 4bpp tile");
        int id;
        if (lookup.TryGetValue(Convert.ToBase64String(tile),out id)) return id;
        var flipped = new byte[32];
        for (int flags = 1; flags <= 3; ++flags) {
            for (int i = 0; i < 32; ++i) {
                int x = (flags & 1) != 0 ? 3 : 0;
                int y = (flags & 2) != 0 ? 28 : 0;
                byte pair = tile[i ^ x ^ y];
                flipped[i] = x == 0 ? pair : (byte)((pair << 4) | (pair >> 4));
            }
            if (lookup.TryGetValue(Convert.ToBase64String(flipped),out id))
                return id | (flags << 10);
        }
        return Add(tile);
    }

    internal int AddOffset(byte[] data)
    {
        return offsets[Add(data)];
    }

    internal void Write(BinaryWriter output)
    {
        foreach (byte[] entry in entries) output.Write(entry);
    }

    internal void WriteSprites(BinaryWriter output, BackgroundAtlas backgrounds)
    {
        foreach (byte[] sprite in entries)
            for (int pos=0;pos<sprite.Length;pos+=32)
                output.Write(backgrounds.AddTile(sprite,pos));
    }
}
