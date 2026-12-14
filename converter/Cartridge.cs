using System;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;

internal sealed class Cartridge
{
    readonly int expectedSize;
    readonly string expectedHash;
    internal readonly string Title;

    internal Cartridge(string title, int expectedSize, string expectedHash)
    {
        Title = title;
        this.expectedSize = expectedSize;
        this.expectedHash = expectedHash;
    }

    static byte[] Identify(Stream source, int size, Cartridge[] supported, out Cartridge identified, out string summary)
    {
        using (var reader = new BinaryReader(source))
        using (var sha = SHA256.Create())
        {
            var data = reader.ReadBytes(size);
            if (data.Length != size || source.ReadByte() != -1)
                throw new InvalidDataException("The file length changed or the ZIP entry is damaged.");
            string hash = BitConverter.ToString(sha.ComputeHash(data)).Replace("-", "").ToLowerInvariant();
            summary = size + " bytes\nSHA-256: " + hash;
            Diagnostics.Details.AppendLine(summary);
            identified = supported.FirstOrDefault(c => c.expectedSize == size && c.expectedHash == hash);
            return identified == null ? null : data;
        }
    }

    internal static byte[] Open(string path, out Cartridge identified, params Cartridge[] supported)
    {
        bool bios = supported.Length == 1;
        string role = bios ? "US external BIOS" : "game.com cartridge";
        Diagnostics.Stage = "Checking " + role + " (" + Path.GetFileName(path) + ")";
        Diagnostics.Details.AppendLine(Diagnostics.Stage);
        string hint = bios ? "Use the US external BIOS as the second file."
                           : "Use an unmodified US game.com cartridge dump. Check the extracted ROM's hash.";
        if (bios) hint += "\nExpected SHA-256: " + supported[0].expectedHash;
        identified = null;
        string summary = null;
        const int maxDiagnosticSize = 16 * 1024 * 1024;
        using (var file = File.OpenRead(path))
        {
            if (!String.Equals(Path.GetExtension(path), ".zip", StringComparison.OrdinalIgnoreCase))
            {
                if (file.Length > maxDiagnosticSize)
                    throw new InvalidDataException("Unsupported size: " + file.Length + " bytes.\n" + hint);
                var data = Identify(file, (int)file.Length, supported, out identified, out summary);
                if (data == null) throw new InvalidDataException("Unsupported " + role + ".\n" + summary + "\n" + hint);
                return data;
            }
            Diagnostics.Stage = "Reading ZIP for " + role + " (" + Path.GetFileName(path) + ")";
            using (var zip = new ZipArchive(file, ZipArchiveMode.Read))
            {
                var files = zip.Entries.Where(e => e.Name.Length > 0).ToArray();
                byte[] result = null;
                int candidates = 0, unreadable = 0;
                foreach (var entry in files)
                {
                    if (!supported.Any(c => c.expectedSize == entry.Length) &&
                        !(files.Length == 1 && entry.Length <= maxDiagnosticSize)) continue;
                    if (++candidates > 64)
                        throw new InvalidDataException("Too many ROM candidates. Extract one file and try again.");
                    Cartridge match;
                    byte[] data;
                    try {
                        using (var stream = entry.Open())
                            data = Identify(stream, (int)entry.Length, supported, out match, out summary);
                    } catch (InvalidDataException) { unreadable++; continue; }
                      catch (NotSupportedException) { unreadable++; continue; }
                    if (match == null || match == identified) continue;
                    if (identified != null)
                        throw new InvalidDataException("Multiple supported games: " + identified.Title + " and " +
                            match.Title + ".\nExtract the game you want and convert it separately.");
                    identified = match;
                    result = data;
                }
                if (unreadable > 0)
                    Console.Error.WriteLine("Skipped unreadable ZIP entries: " + unreadable + ". Try extracting the ROM first.");
                if (result != null) return result;
                if (files.Length == 1 && summary == null) summary = files[0].Length + " bytes";
                throw new InvalidDataException("ZIP contains no readable supported " + role + ".\n" +
                    (summary == null || candidates > 1 ? "" : summary + "\n") +
                    (unreadable > 0 ? "Extract the file and try again.\n" : "") + hint);
            }
        }
    }
}
