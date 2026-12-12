"""Check the built ROM in silent mGBA. Stage spacing and CPU wait in disposable RAM."""
import ctypes
from pathlib import Path
import sys
from test_combat import native
from test_specials import COMMANDS

# Independent acceptance values in cartridge order, action 28 first.
EXPECTED = [(13,9),(8,8),(11,9),(10,15),(10,9),(8,12),(15,0),
            (8,11),(8,10),(18,16),(13,16),(16,8),(8,13)]

def check(rom, fighter, move, legacy=False, low=False, instant=False):
    gap={(0,28):145,(3,29):176,(6,28):100,(8,29):40,
         (9,28):26,(9,29):85,(11,28):12}.get((fighter,move),48)
    motion=[(1,"")]
    for token in COMMANDS[fighter][29-move].split():
        if token=="hold":
            motion.append((22,"A"))
        else:
            motion.append((5," ".join(dict(f="RIGHT",b="LEFT",d="DOWN").get(c,c)
                                      for c in token if c!="-")))
    def stage(actor,memory):
        m=(ctypes.c_int32*177).from_address(ctypes.addressof(actor))
        if m[136]==150:
            assert m[157]==6 and m[174]==m[175]==75 and m[176]==99
            assert m[143]==1 and m[159]==m[160]==0
            m[159]=int(low)
            m[160]=int(instant)
            m[173]=500  # opponent_input think countdown
            m[17]=(12 if gap>165 else 24)*16
            m[44]=m[17]+gap*16
    trace=native(rom,fighter,motion+[(240,"")],stage,intro=149)
    start=next(i for i,row in enumerate(trace) if row.move==move)
    hits=[(i,a.victim_hp-b.victim_hp,b.victim_move,b.move) for i,(a,b) in
          enumerate(zip(trace,trace[1:]),1) if b.victim_hp<a.victim_hp]
    expected=EXPECTED[fighter][move-28]
    if legacy and expected:
        expected=18
    if expected:
        expected+=6*instant-5*low
    print(fighter,move,start,hits,low,instant,flush=True)
    if expected:
        assert len(hits)==1 and hits[0][0]>=start and hits[0][1:3]==(expected,41)
    else:
        assert not hits and trace[-1].x!=trace[start].x

if __name__=="__main__":
    rom=Path(sys.argv[1]).read_bytes()
    for f in range(13):
        for move in (28,29):
            for low,instant in ((False,False),(True,False),(False,True),(True,True)):
                check(rom,f,move,"--legacy" in sys.argv,low,instant)
