using System;
using System.IO;
using System.Reflection;

internal static class DukeConversion
{
    internal static void Write(byte[] cart, string directory, string input, Palette palette)
    {
        string path = Path.Combine(directory, "duke3d.gba");
        if (String.Equals(input, path, StringComparison.OrdinalIgnoreCase))
            throw new IOException("Input and output must be different files.");
        string tmp = null;
        try {
            using (var output = new BinaryWriter(Program.CreateTemporary(path, out tmp))) {
                using (var runtime = Assembly.GetExecutingAssembly().GetManifestResourceStream("runtime"))
                    runtime.CopyTo(output.BaseStream);
                palette.Write(output);
                Duke.WriteOpening(cart, output);
            }
            Program.Publish(tmp, path);
            Console.WriteLine(path);
        } finally {
            if (tmp != null) File.Delete(tmp);
        }
    }
}
