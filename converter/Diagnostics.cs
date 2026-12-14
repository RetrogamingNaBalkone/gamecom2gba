using System;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;

internal static class Diagnostics
{
    internal static string Stage = "Checking command line";
    internal static string Game;
    internal static readonly StringBuilder Details = new StringBuilder();

    [DllImport("kernel32.dll")]
    static extern uint GetConsoleProcessList([Out] uint[] processes, uint capacity);

    internal static void KeepErrorVisible()
    {
        // A shell shares its console. Explorer normally gives the EXE its own.
        try {
            if (Console.IsInputRedirected || Console.IsOutputRedirected || Console.IsErrorRedirected ||
                GetConsoleProcessList(new uint[2], 2) != 1) return;
            Console.Error.WriteLine("\nPress any key to close.");
            Console.ReadKey(true);
        } catch (Exception) { } // No usable console (e.g. a detached process).
    }

    static string Advice(Exception error)
    {
        int code = error.HResult & 0xffff;
        if (error is InvalidDataException && Stage.StartsWith("Reading ZIP", StringComparison.Ordinal)
            && !error.Message.StartsWith("Multiple supported", StringComparison.Ordinal))
            return "If the ZIP is damaged or encrypted, try the extracted BIN or TGC file.";
        if (error is PathTooLongException)
            return "Move the EXE and input files to a shorter path, such as C:\\Games.";
        if (error is FileNotFoundException || error is DirectoryNotFoundException)
            return "Check the path. Put quotes around names with spaces.";
        if (error is IOException && (code == 32 || code == 33))
            return "Close any emulator or other app using the file, then try again.";
        if (error is UnauthorizedAccessException)
            return "Check file permissions. Put the EXE in a folder you can write to.";
        if (error is IOException && (code == 112 || code == 39))
            return "Free up space on the drive containing the EXE.";
        return null;
    }

    static string Save(string report)
    {
        // Replace only our own report. Never truncate an input or a user's file.
        const string name = "gamecom2gba-error.log";
        for (int i = 0; i < 2; i++) {
            try {
                string folder = i == 0 ? Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location)
                                       : Path.GetTempPath();
                string path = Path.Combine(folder, i == 0 ? name : "gamecom2gba-" + Path.GetRandomFileName() + ".log");
                bool replace = File.Exists(path);
                if (replace) {
                    if (new FileInfo(path).Length > 1024 * 1024) continue;
                    using (var reader = File.OpenText(path))
                        if (reader.ReadLine() != Header) continue;
                }
                string temporary = Path.Combine(folder, Path.GetRandomFileName());
                var file = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write);
                try {
                    using (file)
                    using (var writer = new StreamWriter(file, Encoding.UTF8)) writer.Write(report);
                    if (replace) File.Replace(temporary, path, null, ignoreMetadataErrors: true);
                    else File.Move(temporary, path);
                    return path;
                } finally { File.Delete(temporary); }
            } catch (Exception) { } // Diagnostics must not obscure the conversion error.
        }
        return null;
    }

    const string Header = "gamecom2gba conversion report";
    internal static void Report(Exception error)
    {
        string message = Stage + " failed.\n" + error.Message;
        string advice = Advice(error);
        if (advice != null) message += "\n" + advice;
        Console.Error.WriteLine(message);
        if (Stage == "Checking command line") return;
        var report = new StringBuilder().AppendLine(Header)
            .AppendLine("Version: " + Assembly.GetExecutingAssembly().GetName().Version)
            .AppendLine("UTC: " + DateTime.UtcNow.ToString("u"))
            .AppendLine("Game: " + (Game ?? "unidentified"))
            .AppendLine(message).Append(Details).AppendLine(error.ToString());
        string path = Save(report.ToString());
        Console.Error.WriteLine(path == null ? "Could not save an error log. Copy the message above."
            : "Error log: " + path + "\nReview paths before sharing the log. Do not send ROMs or BIOS files.");
    }
}
