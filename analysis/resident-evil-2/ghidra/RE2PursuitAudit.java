//@category GameCom
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;

/** Read-only evidence from the imported cartridge; no port data is used. */
public class RE2PursuitAudit extends GhidraScript {
    private Address bank(String name, int cpu) throws Exception {
        var block=currentProgram.getMemory().getBlock(name);
        if (block==null) throw new Exception("Missing bank "+name);
        return block.getStart().add(cpu-(name.startsWith("MMU3")?0x6000:0x8000));
    }
    private void bytes(Address a,int count) throws Exception {
        StringBuilder s=new StringBuilder(a.toString()+":");
        for (int i=0;i<count;++i) s.append(String.format(" %02X",getByte(a.add(i))&255));
        println(s.toString());
    }
    public void run() throws Exception {
        // The partial SM8500 language does not decode all SM8521 opcodes.
        // Export raw bytes as well, so instruction boundaries can be checked.
        for (int[] range:new int[][]{{0x4d2f,0x4ebd}})
            for (int a=range[0];a<range[1];a+=16)
                bytes(toAddr(a),Math.min(16,range[1]-a));
        for (int a=0x6103;a<0x6370;a+=16)
            bytes(bank("MMU3_22",a),Math.min(16,0x6370-a));
        for (int a=0x731a;a<0x73d2;a+=16)
            bytes(bank("MMU3_23",a),Math.min(16,0x73d2-a));
        for (int a=0x61a6;a<0x6276;a+=16)
            bytes(bank("MMU3_24",a),Math.min(16,0x6276-a));
        int[] counts={33,76,41,43,112,78,37};
        for (int area=0;area<7;++area) {
            int dir=getShort(bank("MMU4_36",0x86f8+2*area))&65535;
            for (int cam=0;cam<counts[area];++cam) {
                int ptr=getShort(bank("MMU4_36",dir+2*cam))&65535;
                Address at=bank("MMU4_36",ptr);
                StringBuilder s=new StringBuilder(String.format("LINK %02X:%02X @%04X",area,cam,ptr));
                for (int n=0;(getByte(at)&255)!=255;++n,at=at.add(3)) {
                    if(n>=32) throw new Exception("Unterminated pursuit list");
                    s.append(String.format(" [%02X %02X %02X]",getByte(at)&255,getByte(at.add(1))&255,getByte(at.add(2))&255));
                }
                println(s.toString());
            }
        }
        println("RE2 pursuit cartridge evidence complete");
    }
}
