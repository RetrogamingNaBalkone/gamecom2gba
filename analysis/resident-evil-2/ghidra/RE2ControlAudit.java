//@category GameCom
import ghidra.app.script.GhidraScript;
public class RE2ControlAudit extends GhidraScript {
    public void run() throws Exception {
        for (String spec : getScriptArgs()) {
            String[] fields=spec.split(":");
            var block=currentProgram.getMemory().getBlock(fields[0]);
            if (block==null) block=currentProgram.getMemory().getBlock(toAddr(0x6000));
            long base=block.getStart().getOffset();
            var at=block.getStart().add(Integer.parseInt(fields[1],16)-base);
            var end=block.getStart().add(Integer.parseInt(fields[2],16)-base);
            while (at.compareTo(end)<0) {
                disassemble(at);
                var instruction=getInstructionAt(at);
                if (instruction==null) { at=at.add(1); continue; }
                println(at+" "+instruction);
                at=instruction.getMaxAddress().add(1);
            }
        }
    }
}
