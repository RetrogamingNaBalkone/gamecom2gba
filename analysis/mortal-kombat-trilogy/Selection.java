// Ghidra post-script. Import file offset 04E000 as an 8 KiB bank at CPU 6000.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Instruction;

public class Selection extends GhidraScript {
    public void run() throws Exception {
        for (int pc : new int[]{0x763c, 0x7691}) {
            disassemble(toAddr(pc));
            Instruction i = getInstructionAt(toAddr(pc));
            for (int n = 0; i != null && n < 8; n++, i = i.getNext()) {
                println(i.getAddress() + "  " + i);
            }
        }
    }
}
