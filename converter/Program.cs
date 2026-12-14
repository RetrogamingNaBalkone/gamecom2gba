using System;
using System.IO;
using System.Reflection;

internal static class Program
{
    static readonly Cartridge Batman = new Cartridge("Batman & Robin (USA)", 2097152,
        "30b889c30ede7f5994d96cf6a4cccbb5bc2b78864758f0a3ed5147555c768c47");
    static readonly Cartridge Duke = new Cartridge("Duke Nukem 3D (USA)", 2097152,
        "faf6912c5094477fa83a19864f43eb2acd5929166d8b9267689d6661f5ceb5bd");
    static readonly Cartridge ResidentEvil = new Cartridge("Resident Evil 2 (USA)", 2097152,
        "80d449b89d02ba07ec386c54724e02033eb5373cb6621d5762f7184029ff2cac");
    static readonly Cartridge Indy500 = new Cartridge("Indy 500 (USA)", 1048576,
        "58cc3a3a4c33fec49bb9260ae83650a6d22b1004b4767a61307d197f6e423d5a");
    static readonly Cartridge SonicJam = new Cartridge("Sonic Jam (USA)", 2097152,
        "72ec035f7225ad962639dbc07a9ad712d1e94a07c30ea7714fc5d772b3f06abe");
    static readonly Cartridge MortalKombat = new Cartridge("Mortal Kombat Trilogy (USA)", 2097152,
        "8b7a4382d1a4042b5d693a0b6694d949c3f818ca762d713c4b7b7659a8ba3044");
    static readonly Cartridge SystemFontBios = new Cartridge("game.com US external BIOS",262144,
        "4cade226b44f09ebf5897b137d5564e5579b4d11b23dcabacd308fb0d18e7077");

    internal static void Publish(string temporary,string path)
    {
        for (int attempt=0;;attempt++) {
            try {
                if (File.Exists(path)) File.Replace(temporary,path,null,ignoreMetadataErrors: true);
                else File.Move(temporary,path);
                return;
            } catch (IOException error) {
                int code=error.HResult&0xffff;
                // A Windows scanner may hold the destination briefly. A second
                // converter can also create it between Exists and Move.
                if (attempt==4 || !File.Exists(temporary) ||
                    (code!=32 && code!=33 && code!=80 && code!=183 && code!=1175)) throw;
                System.Threading.Thread.Sleep(50<<attempt);
            }
        }
    }

    static void Usage(TextWriter writer)
    {
        writer.WriteLine("Usage: gamecom2gba INPUT.zip|INPUT.tgc|INPUT.bin [EXTERNAL-BIOS.zip|EXTERNAL-BIOS.bin] [--palette NAME|RRGGBB,RRGGBB,RRGGBB,RRGGBB]");
        writer.WriteLine("Creates the GBA image(s) next to the executable. The default palette is original.");
        writer.WriteLine("Batman & Robin and Resident Evil 2 can use the US external BIOS for the system font. Indy 500 requires it.");
        writer.WriteLine("Use --list-palettes to see presets. Place --palette anywhere, lightest color first.");
        writer.WriteLine("Example: gamecom2gba game.zip --palette FFFFFF,AAAAAA,555555,000000");
    }

    static int Main(string[] args)
    {
        try
        {
            if (args.Length == 1 && args[0] == "--list-palettes") { Palette.List(); return 0; }
            if (args.Length == 1 && args[0] == "--help") { Usage(Console.Out); return 0; }
            var files = new System.Collections.Generic.List<string>();
            Palette palette = null;
            for (int i = 0; i < args.Length; i++) {
                if (args[i] == "--palette") {
                    if (palette != null) throw new ArgumentException("Specify --palette only once.");
                    if (++i == args.Length || args[i].StartsWith("--") || String.IsNullOrWhiteSpace(args[i]))
                        throw new ArgumentException("Missing value after --palette.");
                    palette = Palette.Parse(args[i]);
                } else if (args[i].StartsWith("--")) {
                    throw new ArgumentException("Unexpected option: " + args[i]);
                } else files.Add(args[i]);
            }
            args = files.ToArray();
            if (args.Length < 1 || args.Length > 2) { Usage(Console.Error); return 2; }
            string input = Path.GetFullPath(args[0]);
            string directory = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
            Cartridge identified;
            byte[] cart = Cartridge.Open(input, out identified, Duke, ResidentEvil, Indy500, SonicJam, MortalKombat, Batman);
            palette = palette ?? Palette.Original;
            Console.WriteLine("Palette: " + palette);
            if (identified == Batman) {
                byte[] font = null;
                if (args.Length == 2) {
                    Cartridge matched;
                    string path = Path.GetFullPath(args[1]);
                    if (String.Equals(path, Path.Combine(directory, "batman-robin.gba"), StringComparison.OrdinalIgnoreCase))
                        throw new IOException("BIOS input and output must be different files.");
                    font = Cartridge.Open(path, out matched, SystemFontBios);
                } else Console.WriteLine("Using cartridge lettering. Supply the US external BIOS for the original system font.");
                BatmanConversion.Write(cart, directory, input, palette, font);
            } else if (identified == MortalKombat) {
                if (Assembly.GetExecutingAssembly().GetManifestResourceInfo("mortal-kombat-trilogy")==null)
                    throw new InvalidOperationException("This converter was built without Mortal Kombat Trilogy.");
                if (args.Length != 1) throw new ArgumentException("Mortal Kombat Trilogy takes only a cartridge dump.");
                MortalConversion.Write(cart, directory, input, palette);
            } else if (identified == Indy500) {
                if (args.Length != 2) throw new ArgumentException("Indy 500 needs the US external BIOS as the second input.");
                string biosPath = Path.GetFullPath(args[1]);
                Cartridge matched;
                byte[] bios = Cartridge.Open(biosPath, out matched, SystemFontBios);
                IndyConversion.Write(cart, bios, directory, input, biosPath, palette);
            } else if (identified == SonicJam) {
#if SONIC_JAM
                if (args.Length!=1) throw new ArgumentException("Sonic Jam takes only a cartridge dump.");
                SonicConversion.Write(cart, directory, input, palette);
#else
                throw new InvalidOperationException("This converter was built without Sonic Jam.");
#endif
            } else if (identified == Duke) {
                if (args.Length!=1) throw new ArgumentException("Duke Nukem 3D takes only a cartridge dump.");
                DukeConversion.Write(cart, directory, input, palette);
            } else {
                byte[] fontBios=null;
                if (args.Length==2) {
                    string biosPath=Path.GetFullPath(args[1]);
                    if (String.Equals(biosPath,Path.Combine(directory,"resident-evil-2.gba"),StringComparison.OrdinalIgnoreCase))
                        throw new IOException("BIOS input and output must be different files.");
                    Cartridge matched;
                    fontBios=Cartridge.Open(biosPath,out matched,SystemFontBios);
                }
                ResidentEvilConversion.Write(cart,directory,input,fontBios, palette);
            }
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.Message);
            if (error is ArgumentException) Usage(Console.Error);
            return 1;
        }
    }
}
