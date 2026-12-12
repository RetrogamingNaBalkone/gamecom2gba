"""Build the timing tables from neutral, guard, normal and block audit_timing runs."""
import csv
import json
from pathlib import Path
from statistics import median
import sys

NAMES = ("Kitana","Rain","Rayden","Reptile","Mileena","Jade","Cyrax","Sektor",
         "Night Wolf","Motaro","Shao Khan","Ermac","Noob Saibot")


def measure(row,platform):
    a=row[platform]
    move=row["move"]
    if platform=="gba" and move==252:
        move=6
    start=next((i for i,v in enumerate(a) if v[0]==move),None)
    if start is None:
        return None
    end=next((i for i in range(start,len(a)) if a[i][0]!=move),len(a))
    if end==len(a) or a[end][0] not in (0,13):
        return None
    active=next((i-start for i in range(start,end) if a[i][2] or a[i][3]),None)
    hp=a[start-1][4] if start else 75
    hit=next((i-start for i in range(start,len(a)) if a[i][4]<hp),None)
    guard=next((i-start for i in range(end,len(a)) if a[i][0]==13),None)
    return end-start,active,hit,guard,start


def read(folder,name):
    return {(r["fighter"],r["name"],r["gap"]):r for r in json.loads((folder/(name+".json")).read_text())}


def report(folder,out):
    base,guard,live,block=[read(folder,n) for n in ("neutral","guard","normal","block")]
    assert len(base)==len(guard)==477
    assert {k for k in base if k[2]==120} <= live.keys() & block.keys()
    summary=[]
    detail=[]
    for key,r in base.items():
        f,name,gap=key
        label=name.replace("D","R") if not name.startswith("special") else name
        pairs={}
        for mode,trial,defence in (("live",live,block),("staged",base,guard)):
            if mode=="live" and gap!=120:
                continue
            values=[measure(trial[key],p) for p in ("cart","gba")]
            guards=[measure(defence[key],p) for p in ("cart","gba")]
            fields=[]
            for platform,v,g in zip(("cart","gba"),values,guards):
                moves=[a[0] for a in trial[key][platform]]
                move=6 if platform=="gba" and r["move"]==252 else r["move"]
                fields.append("complete" if v else "interrupted" if move in moves else "not started")
                fields.extend([v[4],v[0],v[1],v[2]] if v else [None]*4)
                fields.append(g[3] if g else None)
            delta=values[1][0]-values[0][0] if all(values) else None
            detail.append([NAMES[f],label,r["move"],gap,mode,*fields,delta,*[g[0] if g else None for g in guards]])
            pairs[mode]=(values,guards)
        if gap!=120 and not name.startswith("close"):
            continue
        if gap==120 and all(pairs["live"][0]):
            mode="live"
        elif all(pairs["staged"][0]):
            mode="staged"
        else:
            mode="mixed"
        a,b=pairs["live" if mode!="staged" else "staged"][0]
        if mode=="mixed":
            b=pairs["staged"][0][1]
        assert a and b,(key,pairs)
        summary.append((NAMES[f],label,mode,a[0],b[0],b[0]-a[0],a[2],b[2]))
    assert len(summary)==258
    with (out/"attack-timing.csv").open("w",newline="") as fp:
        w=csv.writer(fp,lineterminator="\n")
        w.writerow(["fighter","input","cart_action","gap","trial"]+
                   [p+"_"+v for p in ("cart","gba") for v in ("status","start","duration","marker","hit","guard")]+["delta","cart_guard_duration","gba_guard_duration"])
        w.writerows(detail)
    columns=list(dict.fromkeys(r[1] for r in summary))
    tables=[]
    for title,cols in (("Ground attacks",["A","B","R","close A","close B","close R"]),
                       ("Directional attacks",["back B","back R","down A","down B","down R"]),
                       ("Air attacks", [n for n in columns if n.startswith("UP")]),
                       ("Special moves",["special 28","special 29"])):
        tables.extend(["## "+title,"","| Fighter | "+" | ".join(cols)+" |","|---|"+"---:|"*len(cols)])
        for fighter in NAMES:
            moves={r[1]:r for r in summary if r[0]==fighter}
            cells=[]
            for col in cols:
                if col not in moves:
                    cells.append("-")
                    continue
                _,_,mode,a,b,d,h1,h2=moves[col]
                mark={"staged":"s","mixed":"m","live":""}[mode]
                if (h1 is None)!=(h2 is None):
                    mark+="!"
                cells.append(f"{a}/{b} ({d:+d})"+mark)
            tables.append("| "+fighter+" | "+" | ".join(cells)+" |")
        tables.append("")
    return summary,tables


if __name__=="__main__":
    folder,out=map(Path,sys.argv[1:])
    summary,tables=report(folder,out)
    for col in dict.fromkeys(r[1] for r in summary):
        delta=[r[5] for r in summary if r[1]==col]
        print(col,len(delta),min(delta),median(delta),max(delta))
    print("mixed",[(r[0],r[1]) for r in summary if r[2]=="mixed"])
    print("largest",sorted(summary,key=lambda r:-abs(r[5]))[:8])
    doc=out/"attack-timing.md"
    intro=doc.read_text(encoding="utf-8").split("## Ground attacks")[0] if doc.exists() else ""
    doc.write_text(intro+"\n".join(tables),encoding="utf-8")
