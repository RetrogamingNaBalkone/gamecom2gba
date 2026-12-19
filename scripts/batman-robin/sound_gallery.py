"""Build a standalone listening gallery from the verified USA cartridge."""
import base64
import hashlib
import io
import os
from pathlib import Path
import struct
import subprocess
import uuid
import wave
import zipfile

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "dist/batman-robin"
IDS = (3, 4, 5, 6, 10, 12, 13, 15, 16)
RATE = 5650
BRIDGE = """
using System;
using System.IO;
internal sealed partial class BatmanConversion {
    readonly byte[] cart;
    BatmanConversion(byte[] data) { cart = data; }
    int Word(int p) { return cart[p]*256 + cart[p+1]; }
    static void Main() {
        var data = new MemoryStream();
        Console.OpenStandardInput().CopyTo(data);
        var buffer = new MemoryStream();
        using (var output = new BinaryWriter(buffer)) {
            new BatmanConversion(data.ToArray()).Audio(output);
            buffer.WriteTo(Console.OpenStandardOutput());
        }
    }
}
"""


def decode(cart):
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    tmp = ROOT / "build/batman-robin"
    tmp.mkdir(parents=True, exist_ok=True)
    bridge = tmp / f"Gallery{uuid.uuid4().hex}.cs"
    exe = bridge.with_suffix(".exe")
    try:
        bridge.write_text(BRIDGE, encoding="ascii")
        subprocess.run([compiler, "/nologo", f"/out:{exe}", bridge,
                        ROOT / "converter/GameComAudio.cs",
                        ROOT / "converter/batman-robin/Audio.cs"], check=True)
        return subprocess.check_output([exe], input=cart)
    finally:
        exe.unlink(missing_ok=True)
        bridge.unlink(missing_ok=True)


def cartridge():
    with zipfile.ZipFile(ROOT / "originals/batman-robin/Batman & Robin (USA).zip") as z:
        cart = z.read("Batman & Robin (USA).tgc")
    if hashlib.sha256(cart).hexdigest() != "30b889c30ede7f5994d96cf6a4cccbb5bc2b78864758f0a3ed5147555c768c47":
        raise ValueError("Unsupported cartridge")
    return cart


def build():
    cart = cartridge()
    audio = decode(cart)
    cards, files = [], {}
    for i in IDS:
        ptr = 0x47e80 + 3*(i-1)
        addr = int.from_bytes(cart[ptr:ptr+3], "big")
        pos = struct.unpack_from("<I", audio, 4*(i-1))[0]
        size = struct.unpack_from("<I", audio, pos)[0]
        pcm = bytes(v ^ 128 for v in audio[pos+4:pos+4+size])
        if len(pcm) != 2*int.from_bytes(cart[addr:addr+3], "big") or len(set(pcm)) < 2:
            raise ValueError(f"Bad sample {i:02X}")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setparams((1, 1, RATE, 0, "NONE", "NONE"))
            w.writeframes(pcm)
        name = f"batman-robin-{i:02X}.wav"
        files[name] = buf.getvalue()
        url = "data:audio/wav;base64," + base64.b64encode(files[name]).decode()
        bars = []
        for x in range(96):
            part = pcm[x*size//96:(x+1)*size//96]
            bars.append(f"M{x*3+1} {255-max(part)}V{257-min(part)}")
        duration = f"{size/RATE:.2f}".replace(".", ",")
        print(name, hex(addr), size, duration)
        cards.append(f"""<article>
<header><strong>ID {i:02X}</strong><time>{duration} с</time></header>
<svg viewBox="0 0 288 258" preserveAspectRatio="none" aria-hidden="true"><path d="{' '.join(bars)}"/></svg>
<footer><button aria-label="Слушать {i:02X}">▶</button><code>0x{addr:06X}</code>
<a href="{url}" download="{name}" aria-label="Скачать {i:02X} в WAV">↓ WAV</a></footer></article>""")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "sounds.html").write_text(PAGE.replace("<!--cards-->", "".join(cards)), encoding="utf-8")
    with zipfile.ZipFile(OUT / "sounds.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)


PAGE = """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Batman &amp; Robin · Звуки game.com</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:38px 5%;max-width:1180;background:#10131a;color:#f5f6fa;font:16px/1.5 system-ui}
small,code,time,a,strong{font-family:monospace;font-size:15px}small{color:#ffd55d;letter-spacing:2px}
h1{font-size:clamp(32px,6vw,64px);letter-spacing:-.05em;line-height:1.05;margin:14px 0}
p,time,code{color:#b4bfd1}header,footer,nav{display:flex;align-items:center;justify-content:space-between;gap:12px}
nav{flex-wrap:wrap;margin:26px 0 16px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,274px),1fr));gap:14px}
article{background:#1b202c;border:1px solid #333c4d;padding:18px;border-radius:14px}
strong{font-size:21px}svg{display:block;width:100%;height:68px;stroke:#84d6ed;stroke-width:2;fill:none;margin:12px 0 18px}
button{background:#ffd55d;color:#10131a;font:bold 15px system-ui;border:none;border-radius:24px;padding:0 20px;height:42px;cursor:pointer}
footer button{width:42px;padding:0}a{color:#fff;text-underline-offset:4px}button:hover,a:hover{filter:brightness(1.25)}
.active{border-color:#ffd55d}.active svg{stroke:#ffd55d}output{color:#ffd55d}
</style>
<small>TIGER GAME.COM / USA</small><h1>Batman &amp; Robin</h1>
<p>Девять звуковых эффектов из картриджа. В коде игры пока не нашли команд для их воспроизведения.</p>
<nav><button id="all">▶ Слушать все</button><output aria-live="polite"></output>
<label>Громкость <input type="range" min="0" max="100" value="45"></label></nav>
<main><!--cards--></main>
<p>ID и адреса в ROM указаны в шестнадцатеричной системе. WAV · моно · 8 бит · 5650 Гц.
Частота взята из порта для GBA. Точная скорость на картридже неизвестна.</p>
<script>
const cards=Array.from(document.querySelectorAll('article')), all=document.querySelector('#all'),
volume=document.querySelector('input'), statusLine=document.querySelector('output')
let current=null, player=null, timer
function stop(){
  clearTimeout(timer)
  if(player){player.onended=null;player.pause();player=null}
  if(current){
    current.classList.remove('active')
    const b=current.querySelector('button')
    b.textContent='▶'
    b.setAttribute('aria-label','Слушать '+current.querySelector('strong').textContent)
  }
  current=null
  all.textContent='▶ Слушать все'
  statusLine.textContent=''
}
function play(i,sequence){
  stop()
  current=cards[i]
  current.classList.add('active')
  const b=current.querySelector('button'), a=new Audio(current.querySelector('a').href)
  player=a
  a.volume=volume.value/100
  b.textContent='■'
  b.setAttribute('aria-label','Остановить')
  all.textContent='■ Остановить'
  statusLine.textContent=current.querySelector('strong').textContent+(sequence?' · '+(i+1)+' из '+cards.length:'')
  a.onended=()=>{
    if(sequence && i+1<cards.length)timer=setTimeout(()=>play(i+1,true),450)
    else stop()
  }
  a.play().catch(()=>{if(player===a){stop();statusLine.textContent='Ошибка воспроизведения'}})
}
volume.oninput=()=>{if(player)player.volume=volume.value/100}
cards.forEach((card,i)=>card.querySelector('button').onclick=()=>current===card?stop():play(i,false))
all.onclick=()=>current?stop():play(0,true)
</script></html>"""


if __name__ == "__main__":
    build()
