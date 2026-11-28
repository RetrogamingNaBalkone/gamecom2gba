//@category GameCom
import java.io.ByteArrayInputStream;
import java.io.PrintWriter;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashSet;
import java.util.Set;
import java.util.TreeSet;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSet;
import ghidra.program.model.listing.CodeUnit;
import ghidra.program.model.symbol.RefType;
import ghidra.program.model.symbol.SourceType;

public class SonicJam extends GhidraScript {
    private Address bankAddress(int bank, int pc) {
        if (bank == 0x20 && pc >= 0x4000 && pc < 0x6000) return toAddr(pc);
        if (bank < 0x20 || bank > 0xff || pc < 0x2000 || pc >= 0xa000) return null;
        var block = currentProgram.getMemory().getBlock(blockName(bank, pc));
        return block == null ? null : block.getStart().add(pc & 0x1fff);
    }

    private String blockName(int bank, int pc) {
        return String.format("bank%02X_at_%04X", bank, pc & 0xe000);
    }

    private int hex(String value) {
        return Integer.parseInt(value, 16);
    }

    private Address mapBank(byte[] rom, int bank, int pc, boolean executable) throws Exception {
        Address address = bankAddress(bank, pc);
        if (address != null) return address;
        var overlay = currentProgram.getMemory().createInitializedBlock(blockName(bank, pc), toAddr(pc & 0xe000),
            new ByteArrayInputStream(rom, bank << 13, 0x2000), 0x2000, monitor, true);
        overlay.setWrite(false);
        overlay.setExecute(executable);
        return overlay.getStart().add(pc & 0x1fff);
    }

    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        // "flow" also follows untraced branches and fall-throughs from each traced start.
        boolean flow = args.length > 5 && args[5].equals("flow");
        byte[] rom = Files.readAllBytes(Path.of(args[0]));
        var memory = currentProgram.getMemory();
        var main = memory.getBlock(toAddr(0x4000));
        main.setName(blockName(0x20, 0x4000));
        main.setWrite(false);
        main.setExecute(true);
        var ram = memory.createUninitializedBlock("RAM_and_IO", toAddr(0), 0x1000, false);
        ram.setWrite(true);

        Set<Address> starts = new LinkedHashSet<>();
        for (String row : Files.readAllLines(Path.of(args[1]))) {
            String[] fields = row.split(" ");
            int bank = hex(fields[0]);
            int pc = hex(fields[1]);
            starts.add(mapBank(rom, bank, pc, true));
        }

        for (Address address : starts) {
            if (getInstructionAt(address) != null) continue;
            new DisassembleCommand(address, null, flow).applyTo(currentProgram, monitor);
        }
        long decoded = starts.stream().filter(a -> getInstructionAt(a) != null).count();
        if (decoded != starts.size())
            throw new IllegalStateException("Decoded " + decoded + " / " + starts.size() + " traced starts");

        Set<Address> namedFunctions = new TreeSet<>();
        for (String row : Files.readAllLines(Path.of(args[3]))) {
            if (row.isBlank() || row.startsWith("#")) continue;
            String[] fields = row.split("\\s+", 5);
            int bank = hex(fields[0]);
            int pc = hex(fields[1]);
            Address address = bankAddress(bank, pc);
            if (bank == 0) address = toAddr(pc);
            else if (address == null && fields[2].equals("data")) address = mapBank(rom, bank, pc, false);
            if (address == null) continue;
            createLabel(address, fields[3], true, SourceType.USER_DEFINED);
            if (fields.length == 5 && memory.contains(address))
                currentProgram.getListing().setComment(address, CodeUnit.PLATE_COMMENT, fields[4]);
            if (fields[2].equals("function") && starts.contains(address)) namedFunctions.add(address);
        }

        // Only cross-bank edges observed during a cartridge call are added here.
        Set<Address> entries = new TreeSet<>(namedFunctions);
        for (String row : Files.readAllLines(Path.of(args[2]))) {
            String[] fields = row.split(" ");
            Address from = bankAddress(hex(fields[0]), hex(fields[1]));
            Address dest = bankAddress(hex(fields[2]), hex(fields[3]));
            if (dest == null || !starts.contains(dest)) continue;
            entries.add(dest);
            if (from != null && getInstructionAt(from) != null && !from.hasSameAddressSpace(dest)) {
                currentProgram.getReferenceManager().addMemoryReference(from, dest, RefType.UNCONDITIONAL_CALL,
                    SourceType.USER_DEFINED, 0);
            }
        }
        int functions = 0;
        for (Address address : entries) {
            if (getFunctionAt(address) != null) continue;
            var symbol = getSymbolAt(address);
            String name = symbol != null && symbol.getSource() == SourceType.USER_DEFINED ? symbol.getName() : null;
            if (createFunction(address, name) != null) functions++;
        }

        Path output = Path.of(args[4]);
        Files.createDirectories(output);
        try (var listing = new PrintWriter(Files.newBufferedWriter(output.resolve("listing.txt")))) {
            for (var instruction : currentProgram.getListing().getInstructions(true)) {
                Address address = instruction.getAddress();
                var symbol = getSymbolAt(address);
                if (symbol != null && !symbol.isDynamic()) listing.println(symbol.getName() + ":");
                listing.printf("%-23s %s%n", address, instruction);
            }
        }
        var dec = new DecompInterface();
        int decompiled = 0;
        try (var pseudo = new PrintWriter(Files.newBufferedWriter(output.resolve("pseudocode.c")))) {
            dec.openProgram(currentProgram);
            for (var f : currentProgram.getFunctionManager().getFunctions(true)) {
                var result = dec.decompileFunction(f, 10, monitor);
                pseudo.println("// " + f.getEntryPoint() + " " + f.getName());
                if (result.decompileCompleted()) {
                    pseudo.println(result.getDecompiledFunction().getC());
                    decompiled++;
                } else {
                    pseudo.println("// " + result.getErrorMessage());
                }
            }
        } finally {
            dec.dispose();
        }
        println("Sonic Jam analysis exported: " + decoded + " instructions, " + functions +
            " functions, " + decompiled + " decompiled");
    }
}
