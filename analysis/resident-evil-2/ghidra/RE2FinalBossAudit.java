//@category GameCom
import ghidra.app.script.GhidraScript;
import java.nio.file.Files;
import java.nio.file.Path;

/** Read-only cartridge evidence for the final enemy's state machine. */
public class RE2FinalBossAudit extends GhidraScript {
    public void run() throws Exception {
        Path out=Path.of(getScriptArgs()[0]);
        for (String name:new String[]{"MMU3_22"}) {
            var block=currentProgram.getMemory().getBlock(name);
            byte[] data=new byte[8192];
            currentProgram.getMemory().getBytes(block.getStart(),data);
            Files.write(out.resolve(name+".bin"),data);
        }
        byte[] data=new byte[8192];
        currentProgram.getMemory().getBytes(toAddr(0x4000),data);
        Files.write(out.resolve("base20.bin"),data);
        println("RE2 final-boss cartridge banks exported");
    }
}
