"""Build the two-console test against the configured mGBA 0.10 library."""
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

build = Path(os.environ["MGBA_BUILD"]).resolve()
flags = []
for line in (build / "CMakeFiles/mgba.dir/flags.make").read_text().splitlines():
    if line.startswith(("C_DEFINES =", "C_INCLUDES =")):
        flags.extend(shlex.split(line.split("=", 1)[1]))
    if line.startswith("C_FLAGS ="):
        flags.extend(f for f in shlex.split(line.split("=", 1)[1]) if f.startswith("-D"))
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / "link-test"
    subprocess.run(["cc", *flags, "-UNDEBUG", str(Path(__file__).with_name("test-link.c")),
                    "-L"+str(build), "-Wl,-rpath,"+str(build), "-lmgba", "-o", exe], check=True)
    for mode in ([],["effects"],["p1"],["p2"]):
        subprocess.run([exe, Path(sys.argv[1]).resolve(), *mode], cwd=tmp, check=True, timeout=90)
    if "--roster" in sys.argv:
        # Relative directions, game.com action buttons. Each pair is 29, 28.
        commands = [
            ("b f D","f - f AC"), ("hold - A","f - f D"),
            ("d db C","d df A"), ("f - f AC","d db b A"),
            ("d df C -","b - b f"), ("d df D -","b f A"),
            ("d db b C","b d b B"), ("f - f A","d df f C"),
            ("b f - f A","d f A"), ("f - f D","f - d b A"),
            ("d df f C","d df f A"), ("b d D","f - f A"),
            ("b - b BD","f - f BD")]
        routes = ["","R","RR","RRR","RRRR","D","RRD","RRRD","RRRRD","DD","RRDD","RRRDD","RRRRDD"]
        rom = Path(sys.argv[1]).resolve()
        base = rom.read_bytes().index((2876).to_bytes(4,"little"),320000)-4
        def keys(token,side):
            bits = {"d":128,"f":32 if side else 16,"b":16 if side else 32,
                    "A":1,"B":2,"C":512,"D":256,"-":0}
            return sum(bits[c] for c in token)
        for slot,pair in enumerate(commands):
            for move,seq in zip((29,28),pair):
                tape = "".join("22 1 1\n" if token=="hold" else
                               f"5 {keys(token,0)} {keys(token,1)}\n" for token in seq.split())
                subprocess.run([exe,rom,routes[slot],str(base),str(slot),str(move)],
                               input=tape+"115 0 0\n",text=True,cwd=tmp,check=True,timeout=90)
