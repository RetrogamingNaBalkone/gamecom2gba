//@category GameCom
import ghidra.app.script.GhidraScript;
import java.nio.file.Files;
import java.nio.file.Path;
/** Read-only banks containing enemy decisions, attack tests and Leon's grabs. */
public class RE2EnemyAudit extends GhidraScript {
    public void run() throws Exception {
        Path out=Path.of(getScriptArgs()[0]);
        for(String name:new String[]{"MMU3_22","MMU3_23","MMU3_24"}) {
            byte[] data=new byte[8192];
            currentProgram.getMemory().getBytes(currentProgram.getMemory().getBlock(name).getStart(),data);
            Files.write(out.resolve(name+".bin"),data);
        }
        byte[] data=new byte[8192];
        currentProgram.getMemory().getBytes(toAddr(0x4000),data);
        Files.write(out.resolve("base20.bin"),data);
        currentProgram.getMemory().getBytes(toAddr(0x6000),data);
        Files.write(out.resolve("base21.bin"),data);
        println("RE2 enemy cartridge banks exported read-only");
    }
}
