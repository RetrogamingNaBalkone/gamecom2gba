"""Run isolated move probes and a deterministic native AI matrix using ROM assets."""
import argparse
import csv
import sys
from statistics import mean
import os
from pathlib import Path
import struct
import subprocess
import shutil
from uuid import uuid4
from test_specials import COMMANDS, t

def keypad():
    for pair in COMMANDS:
        for command in pair:
            tape=[]
            for token in command.split():
                if token=="hold":
                    tape.extend([1]*22)
                else:
                    tape.extend([sum(dict(f=16,b=32,d=128,A=1,B=2,C=512,D=256).get(k,0)
                                     for k in token)]*5)
            yield " ".join(map(str,[len(tape),*tape]))

def run(rom, seeds, legacy):
    source=t.ROOT/"gba/mortal-kombat-trilogy"
    data=rom.read_bytes()
    combat=data.index(struct.pack("<I",2876),320000)-4
    base=combat-16-(32+16*19200+13*256+1024+10*128+13*1024+26*64)
    assert base>0 and struct.unpack_from("<I",data,combat-16)[0]==16
    stage=t.ROOT/"build/mortal-kombat-trilogy"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        main=(source/"main.c").read_text()
        main=main.replace("extern const uint8_t assets[];",
                          "static uint8_t storage[4194304]; static const uint8_t *assets=storage;")
        main=main.replace("(*(volatile uint16_t *)(address))","dummy\nstatic uint16_t dummy;")
        (stage/"main.c").write_text(main)
        fight=(source/"fight.h").read_text()
        fight=fight[:fight.index("static void sound(")]+"static void sound(int id) {}\n"+fight[fight.index("static int clamp("):]
        assert fight.count("b->hp=clamp(b->hp-damage,0,75);")==1
        fight=fight.replace("b->hp=clamp(b->hp-damage,0,75);",
                            "if(b==&m->cpu) guarded=blocked; b->hp=clamp(b->hp-damage,0,75);")
        if legacy:
            fight=fight.replace("damage=special_damage(owner,a);","damage=18;")
            assert "damage=18;" in fight
        (stage/"fight.h").write_text(fight)
        (stage/"data").write_bytes(data[base:])
        exe=stage/"balance.exe"
        subprocess.run([os.environ.get("ZIG_EXE","zig"),"cc","-O2","-UNDEBUG","-Wno-int-to-pointer-cast",
                        "-I"+str(stage),"-I"+str(source),t.HERE/"test_balance.c","-o",exe],
                       check=True,env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(t.ROOT/"build/zig-cache")))
        return subprocess.check_output([exe,stage/"data",*([str(seeds)] if seeds else [])],
                       input="\n".join(keypad()).encode()).decode().splitlines()

    finally:
        shutil.rmtree(stage)

def compare(rom, seeds):
    def collect(legacy):
        rows = csv.DictReader(run(rom, seeds, legacy))
        result = {}
        for row in rows:
            key = tuple(int(row[k]) for k in ("fighter","policy","level","opponent","seed"))
            assert key not in result
            result[key] = {k:int(v) for k,v in row.items()}
        assert len(result)==13*13*7*2*seeds
        return result

    old, new = collect(True), collect(False)
    assert old.keys()==new.keys()
    writer=csv.writer(sys.stdout,lineterminator="\n")
    writer.writerow("fighter policy difficulty rule rounds win_pct dealt taken ticks hits blocks hp perfect timeout unanswered locked longest_chain".split())
    for fighter in range(13):
        for policy,name in enumerate(("29","28","punch","kick","jump","sweep","uppercut")):
            for level in (2,3):
                for rule,group in (("18",old),("port",new)):
                    rows=[group[fighter,policy,level,opponent,seed]
                          for opponent in range(13) for seed in range(1,seeds+1)]
                    def avg(field):
                        return round(mean(r[field] for r in rows),2)
                    writer.writerow([fighter,name,level,rule,len(rows),
                                     round(100*mean(r["win"] for r in rows),2),
                                     *map(avg,"dealt taken ticks hits blocks hp".split()),
                                     sum(r["perfect"] for r in rows),sum(r["timeout"] for r in rows),
                                     avg("unanswered"),sum(r["locked"] for r in rows),
                                     max(r["chain"] for r in rows)])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom",type=Path)
    parser.add_argument("--seeds",type=int,default=0,help="Matrix seeds per matchup, zero for move probes")
    parser.add_argument("--legacy",action="store_true",help="Restore the uniform 18 HP rule")
    parser.add_argument("--compare",action="store_true",help="Summarize paired matrices by fighter, tactic and difficulty")
    args=parser.parse_args()
    if args.seeds<0 or (args.compare and (not args.seeds or args.legacy)):
        parser.error("Use --compare with positive --seeds and without --legacy")
    if args.compare:
        compare(args.rom,args.seeds)
    else:
        for line in run(args.rom,args.seeds,args.legacy):
            print(line)
