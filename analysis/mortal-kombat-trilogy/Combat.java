// Disassemble and export the shared combat handlers in bank 20.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import java.io.PrintWriter;
import ghidra.program.model.mem.Memory;

public class Combat extends GhidraScript {
    public void run() throws Exception {
        try (PrintWriter out = new PrintWriter(getScriptArgs()[0])) {
            String[] args=getScriptArgs();
            if(args.length>1 && args[1].startsWith("bank-")) {
                int bank=Integer.parseInt(args[1].substring(5),16);
                int[] seeds;
                switch(bank) {
                case 0x20: seeds=new int[]{0x4813,0x498e,0x4b61,0x4bd6,0x4d0c,0x4a9b,0x5086,0x50cc,0x5112,0x5692,0x5936}; break;
                case 0x22:
                    Memory memory=currentProgram.getMemory();
                    for(int i=0;i<13;i++) {
                        int handler=memory.getShort(toAddr(0x7c2e+2*i)) & 0xffff;
                        disassemble(toAddr(handler));
                    }
                    seeds=new int[]{0x6000,0x624c,0x6290,0x6716,0x6755,0x69b9,0x6cb7,0x701f,0x7253,0x733d,0x7dc4};
                    break;
                case 0x23: seeds=new int[]{0x64e6,0x6528,0x65b4,0x73f5,0x7932,0x7e8b}; break;
                case 0x24: seeds=new int[]{0x9c69}; break;
                case 0x27: seeds=new int[]{0x8000,0x9b30}; break;
                default: throw new IllegalArgumentException("Unknown bank "+bank);
                }
                for(int pc:seeds) disassemble(toAddr(pc));
            } else {
                for (int pc : new int[]{0x4813,0x498e,0x4bf9,0x4c0f,0x5692,0x56ad})
                    if (currentProgram.getMemory().contains(toAddr(pc))) disassemble(toAddr(pc));
                if (args.length>1)
                    for (String line : java.nio.file.Files.readAllLines(java.nio.file.Path.of(args[1])))
                        disassemble(toAddr(Integer.parseInt(line.trim(),16)));
            }
            InstructionIterator it=currentProgram.getListing().getInstructions(true);
            while(it.hasNext()) { Instruction i=it.next(); out.println(i.getAddress()+" "+i); }
        }
    }
}
