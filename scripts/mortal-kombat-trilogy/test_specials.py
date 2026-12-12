"""Confirm CB=28/29 on the cartridge. Optionally isolate Tigerbyte's B+D scan."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4

import test_port as t
from test_animations import ORDER, KEYS

# Cartridge order. Each pair selects 29 then 28. Lowercase letters are directions.
COMMANDS = [
    ("f - f AC","d db b A"), ("b f - f A","d f A"), ("d df C -","b - b f"),
    ("b f D","f - f AC"), ("hold - A","f - f D"), ("d df D -","b f A"),
    ("b - b BD","f - f BD"), ("f - f D","f - d b A"), ("d db C","d df A"),
    ("b d D","f - f A"), ("d df f C","d df f A"),
    ("d db b C","b d b B"), ("f - f A","d df f C")]


def diagnostic_host(stage, host):
    # The low two bits read back B/C. With B down, the next D strobe
    # reaches the bus as FFFE. Change only this case in a private host.
    home = Path(os.environ.get("TIGERBYTE_HOME") or Path(os.environ["LOCALAPPDATA"])/"Programs/Tigerbyte")
    src = home/"src"
    bus = src/"sys/gcbus.c"
    code = bus.read_text(encoding="utf-8")
    assert code.count("case 0xFFFF:")==1
    shim = stage/"gcbus.c"
    shim.write_text(code.replace("case 0xFFFF:", "case 0xFFFE: case 0xFFFF:"), encoding="utf-8")
    sources = [p for folder in ("cpu","sys") for p in (src/folder).glob("*.c") if p!=bus]
    exe = stage/"scan.exe"
    subprocess.run([os.environ.get("ZIG_EXE","zig"),"cc","-O2",f"-I{src}",f"-I{src/'sys'}",
                    t.reference.HERE/"capture.c",*sources,shim,"-o",exe],check=True,
                   env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(t.ROOT/"build/zig-cache")))
    return [exe,*host[1:]]


def opening(fighter):
    if fighter==12:
        lines = (t.HERE/"original-noob.txt").read_text().split("18 noob")[0].splitlines()
    else:
        lines = (t.HERE/"original-ermac.txt").read_text().split("5 input LEFT")[0].splitlines()
        for key in KEYS[:ORDER.index(fighter)]:
            lines += ["5 input "+key,"18 input"]
    lines += ["18 input","8 input A","220 input","8 input A","278 input"]
    return lines


def check(host, fighter, move):
    lines = opening(fighter)
    for token in COMMANDS[fighter][29-move].split():
        if token=="hold":
            lines.append("22 input A")
        else:
            keys = " ".join(dict(f="RIGHT",b="LEFT",d="DOWN").get(c,c) for c in token if c!="-")
            lines += ["1 watch "+keys]*5
    tape, shots = t.reference.decode_tape(lines+["1 watch"]*8)
    data = subprocess.check_output(host,input=tape)
    states = [data[i*t.reference.SNAPSHOT+32000:][:4096] for i in range(len(shots))]
    assert any(r[0xca]==fighter for r in states), (fighter,move,states[0][0xca])
    return fighter,move,any(r[0xca]==fighter and r[0xcb]==move for r in states),max(r[0xef] for r in states)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnose-bd",action="store_true")
    args = parser.parse_args()
    stage = t.ROOT/"build/mortal-kombat-trilogy"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        host = t.cartridge_host(stage)
        with ThreadPoolExecutor(4) as pool:
            jobs = [pool.submit(check,host,f,m) for f in ORDER for m in (29,28)]
            results = [job.result() for job in jobs]
        missing = [row for row in results if not row[2]]
        print("Unconfirmed on stock host",missing)
        assert all(row[0]==6 for row in missing)
        if args.diagnose_bd:
            diagnostic = diagnostic_host(stage,host)
            for m in (29,28):
                row = check(diagnostic,6,m)
                print("Cyrax with diagnostic D scan",row)
                assert row[2] and row[3]==9
    finally:
        shutil.rmtree(stage)
