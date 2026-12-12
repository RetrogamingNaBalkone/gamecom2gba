"""Check action deadlines against completed USA cartridge trials, including recovery."""
import argparse
import csv
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from audit_timing import routes, gba_trace
from summarize_timing import NAMES, measure

BASELINE=Path(__file__).resolve().parents[2]/"docs/mortal-kombat-trilogy/attack-timing.csv"


def test(rom,f,live):
    with BASELINE.open() as fp:
        rows=[r for r in csv.DictReader(fp) if r["fighter"]==NAMES[f]]
    out=[]
    for name,move,motion,gaps in routes(f):
        label=name.replace("D","R")
        limits=[int(r[k]) for r in rows if r["input"]==label
                for k in ("cart_duration","cart_guard_duration") if r[k]]
        assert limits,(f,name)
        for gap in gaps:
            if live and gap!=120:
                continue
            x=-1 if live else (40 if gap==120 else 75)
            tail=190 if move in (28,29) else 112
            results=[]
            for key in ("","C"):
                trace=gba_trace(rom,f,motion+[(tail,key)],x,gap)
                data=measure({"move":move,"gba":trace},"gba")
                if live:
                    ref=next(r for r in rows if r["trial"]=="live" and r["input"]==label)
                    original=ref["cart_guard_duration" if key else "cart_duration"]
                    out.append((NAMES[f],label,int(bool(key)),original,data[0] if data else "",min(limits)))
                    continue
                assert data and (not key or data[3] is not None),(f,name,gap,key)
                results.append(data)
            if live:
                continue
            a,b=results
            previous=next(r for r in rows if r["input"]==label and int(r["gap"])==gap and r["trial"]=="staged")
            out.append((NAMES[f],label,gap,min(limits),previous["gba_duration"],a[0],b[0],b[3],a[1],a[2]))
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rom",type=Path)
    p.add_argument("--csv",type=Path)
    p.add_argument("--fighter",type=int)
    p.add_argument("--live",action="store_true",help="Keep CPU decisions and opening positions")
    args=p.parse_args()
    if args.fighter is not None:
        csv.writer(sys.stdout,lineterminator="\n").writerows(test(args.rom.read_bytes(),args.fighter,args.live))
    else:
        def worker(f):
            result=subprocess.check_output([sys.executable,__file__,args.rom,"--fighter",str(f)]+(["--live"] if args.live else []),text=True)
            return list(csv.reader(result.splitlines()))
        with ThreadPoolExecutor(4) as pool:
            rows=[r for group in pool.map(worker,range(13)) for r in group]
        if args.live:
            assert len(rows)==438 and sum(bool(r[4]) for r in rows)>=426
            header="fighter input guard cartridge duration cartridge_min"
            errors=[r for r in rows if r[4] and int(r[4])>int(r[5])]
        else:
            assert len(rows)==477
            header="fighter input gap cartridge_min before duration guard_run_duration guard marker hit"
            errors=[r for r in rows if max(int(r[5]),int(r[6]))>int(r[3])]
        if args.csv:
            with args.csv.open("w",newline="") as fp:
                w=csv.writer(fp,lineterminator="\n")
                w.writerow(header.split())
                w.writerows(rows)
        print(len(rows),"rows,",len(errors),"exceeded cartridge minimum")
        assert not errors,errors
