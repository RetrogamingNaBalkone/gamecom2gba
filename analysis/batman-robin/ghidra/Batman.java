//@category GameCom
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import java.io.PrintWriter;
import java.nio.file.Path;

public class Batman extends GhidraScript {
    public void run() throws Exception {
        Path out = Path.of(getScriptArgs()[0]);
        String name = currentProgram.getName().split("[.]")[0];
        int[] entries;
        switch (name) {
            case "startup": entries = new int[]{0x402f, 0x444c, 0x45c4}; break;
            case "menu": entries = new int[]{0x71b1, 0x71e7, 0x72f8, 0x77a7, 0x7ae4}; break;
            case "intro": entries = new int[]{0x7e61, 0x7c87, 0x7c9b, 0x7d77}; break;
            default: throw new IllegalArgumentException(name);
        }
        for (int pc : entries) {
            disassemble(toAddr(pc));
            String label = switch (pc) {
                case 0x402f -> "startup";
                case 0x444c -> "call_menu";
                case 0x45c4 -> "menu_codes";
                case 0x71b1 -> "main_menu";
                case 0x7e61 -> "intro_init";
                case 0x7c87 -> "intro_tick";
                default -> null;
            };
            createFunction(toAddr(pc), label);
        }
        for (boolean changed = true; changed;) {
            changed = false;
            for (var ins : currentProgram.getListing().getInstructions(true)) {
                if (!ins.getFlowType().isCall()) continue;
                for (var a : ins.getFlows()) {
                    if (!currentProgram.getMemory().contains(a) || getFunctionAt(a) != null) continue;
                    if (getInstructionAt(a) == null) disassemble(a);
                    if (createFunction(a, null) != null) changed = true;
                }
            }
        }
        var dec = new DecompInterface();
        try (var asm = new PrintWriter(out.resolve(name + ".asm").toFile());
             var c = new PrintWriter(out.resolve(name + ".c").toFile())) {
            dec.openProgram(currentProgram);
            for (var i : currentProgram.getListing().getInstructions(true))
                asm.println(i.getAddress() + " " + i);
            for (var f : currentProgram.getFunctionManager().getFunctions(true)) {
                var r = dec.decompileFunction(f, 30, monitor);
                if (r.decompileCompleted()) c.println(r.getDecompiledFunction().getC());
                else printerr(f + " " + r.getErrorMessage());
            }
        } finally { dec.dispose(); }
    }
}
