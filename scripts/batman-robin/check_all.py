"""Verify the Batman & Robin BIOS build against the supplied cartridge."""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ROM = "batman-robin.gba"


def cases(folder, matrix):
    exe, image = folder/"gamecom2gba.exe", folder/ROM
    colors = ["--matrix",matrix]
    yield ["../check_palette_frames",exe,matrix,"--game","batman-robin"]
    yield ["check_pickup",exe,image,*colors]
    yield ["check_guards",exe,image]
    yield ["check_blink",image]
    yield ["check_upper",folder,*colors]
    yield ["check_opening",exe,image]
    yield ["check_audio",image]
    yield ["check_kick_sweep",image]
    yield ["check_tunnel","--candidate",folder,*colors]
    for name in ("ending","spawn","equipment","codes","fonts","difficulty"):
        yield ["check_"+name,folder,*colors]
    for option in ("","--room","--blink"):
        yield ["check_continue",folder,*colors,*option.split()]
    for option in ("","--lift","--vines","--boss","--aim","--yard","--ledge","--cover",
                   "--cliff","--finale","--duo","--timeout","--ray","--ray-right","--shards","--grille 20",
                   "--grille 40","--token 5","--token 7","--reward 1","--reward 2",
                   "--wall-loss","--vine-return","--vine-mouth"):
        yield ["check_vault",folder,*colors,*option.split()]
    route = ["check_exit","--candidate",folder,*colors]
    for option in ("","--stairs","--stage2","--street","--throws","--gallery",
                   "--boss-edge","--reward health","--reward life"):
        yield [*route,*option.split()]
    for difficulty in ("--campaign","--normal","--hard","--nightmare"):
        yield [*route,difficulty]
        yield [*route,difficulty,"--robin"]
    from check_vault import PROP_ROUTES, VEHICLES
    for item in ("10-health","10-auto","11-health","11-auto","10-truck",*PROP_ROUTES):
        yield ["check_vault",folder,*colors,"--yard-item",item]
    yield ["check_yard_clear"]
    for item in VEHICLES:
        yield ["check_vault",folder,*colors,"--yard-item",item]
    yield ["check_equipment",folder,*colors,"--single"]
    yield ["check_equipment",folder,*colors,"--combat"]
    yield ["check_equipment",folder,*colors,"--stance"]
    yield ["check_equipment",folder,*colors,"--walk"]
    yield ["check_equipment",folder,*colors,"--stride"]


def run(name,*args):
    subprocess.run([sys.executable,"-u",HERE/(name+".py"),*args],check=True,cwd=ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path,help="Folder with gamecom2gba.exe and the BIOS build")
    parser.add_argument("--list",action="store_true",help="Show the commands without running them")
    args = parser.parse_args()
    folder = args.candidate.resolve()
    matrix = ROOT/"build/batman-robin"/uuid4().hex
    checks = list(cases(folder,matrix))
    if args.list:
        for i,case in enumerate(checks,1):
            print(i,*case)
        return
    if not __debug__:
        parser.error("Verification requires Python assertions")
    try:
        run("../test_palettes",folder/"gamecom2gba.exe","--keep",matrix,"--game","batman-robin")
        image = (folder/ROM).read_bytes()
        if image != (matrix/"original"/ROM).read_bytes():
            raise ValueError("The converter did not reproduce the candidate with the US external BIOS")
        print(ROM,len(image),sha256(image).hexdigest(),flush=True)
        for i,case in enumerate(checks,1):
            print(f"[{i}/{len(checks)}]",*case,flush=True)
            run(*case)
    finally:
        if matrix.exists():
            shutil.rmtree(matrix)


if __name__ == "__main__":
    main()
