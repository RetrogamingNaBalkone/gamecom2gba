"""Play a ladder in mGBA through both bosses and the Victory animation."""
import argparse
import ctypes
from pathlib import Path
import test_port

class Tournament:
    def __init__(self, ladder, hard=False):
        self.ladder=ladder
        self.hard=hard
        self.scene=None
        self.towers=0
        self.bouts=0
        self.victory=False
        self.keys=""
        self.previous_health=(75,75)
        self.results=[]

    def __iter__(self):
        route=(test_port.HERE/"gba-first-fight.txt").read_text().splitlines()
        if self.hard:
            menu=route.index("4 menu")+1
            keys="RIGHT RIGHT A A RIGHT B B LEFT LEFT".split()
            route[menu:menu]=[line for key in keys for line in ("2 input "+key,"5 input")]
        through=route.index("20 destiny")+1
        yield from route[:through]
        for _ in range(self.ladder):
            yield "3 input RIGHT"
            yield "3 input"
        yield from route[through:route.index("160 idle")+1]
        for _ in range(90000):
            if self.victory: return
            yield "1 input "+self.keys

    def observe(self,frame,memory):
        oam=ctypes.string_at(memory[0x07000000],400)
        active=lambda i: not oam[8*i+1]&2
        scene="arena" if active(49) else "selector" if active(46) else "objects" if active(0) else "menu"
        if scene!=self.scene:
            if scene=="arena": self.bouts+=1
            if self.scene=="arena":
                self.results.append(self.previous_health)
                assert self.previous_health[1]==0 and self.previous_health[0]>0, ("Lost bout",self.bouts,frame,self.previous_health)
            self.scene=scene
        if scene=="arena":
            row=ctypes.string_at(memory[0x06000000]+0x8c00+2*30*32,30*32)
            def health(x0):
                return sum((row[x//8*32+(x%8)//2]>>((x&1)*4)&15)==3 for x in range(x0,x0+75))
            hp=health(28),health(141)
            if any(hp): self.previous_health=hp
            def x(slot):
                return int.from_bytes(oam[8*slot+2:8*slot+4],"little")&511
            forward="RIGHT" if x(43)>=x(21) else "LEFT"
            self.keys=("DOWN","DOWN "+forward,forward,"L")[(frame//5)%4]
        elif scene=="objects" and self.bouts==6+2*self.ladder and self.results:
            # Final 156x30 VICTORY image is five contiguous 32x32 objects.
            x0=int.from_bytes(oam[2:4],"little")&511
            self.victory=x0==42 and oam[0]==65 and active(4) and not active(5)
            self.keys=""
        else:
            assert not(self.bouts and scene=="selector"), "Returned to character selection before victory"
            self.keys="A" if frame%8<4 else ""

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom",type=Path)
    parser.add_argument("--ladder",type=int,choices=range(4),default=0)
    parser.add_argument("--hard",action="store_true",help="Set Hard in Options before selecting Noob")
    args=parser.parse_args()
    tournament=Tournament(args.ladder,args.hard)
    test_port.mgba.run(args.rom.read_bytes(),tournament,probe=tournament.observe)
    assert tournament.victory and len(tournament.results)==6+2*args.ladder
    print(f"{tournament.bouts} tournament bouts won; Victory graphic reached")
    print("Final round HP",tournament.results)
