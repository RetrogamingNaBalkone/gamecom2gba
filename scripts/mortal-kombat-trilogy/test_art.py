"""Independently compare every converted action against cartridge DMA source pixels."""
from pathlib import Path
import sys
import test_port as t
from test_animations import ORDER, records


def verify(rom, cart):
    # Verified light-pixel additions to the empty mask on page 69.
    highlights = {(1,3):148,(1,4):195,(1,5):230,(11,0):206,(11,1):230,
                  (11,2):195,(11,3):148,(12,0):191,(22,0):191,(25,0):213,
                  (26,0):165,(27,0):277,(28,0):160,(29,5):193,(37,0):77,(37,1):113}
    assert not any(cart[0x69*16384:0x6a*16384])
    def pixel(page,x,y):
        byte = cart[page*16384+(x%256)*64+(y%256)//4]
        return (byte>>(6-2*(y%4)))&3

    def pointer(p):
        addr = int.from_bytes(cart[p:p+2],"big")
        return bank+addr-32768 if addr else 0

    def image(shape, alignment, bottom):
        w,h,u,v,page = cart[shape:shape+5]
        offset = alignment&63
        left = ( -offset, -offset-w, offset, -offset-w )[alignment>>6]
        for y in range(h):
            for x in range(w):
                if fighter==9 and page&127==0x68:
                    repairable.add((left+x,bottom-h+y))
                ink = pixel(page&127,u+x,v+y)
                mask = pixel((page&127)+1,u+x,v+y)
                if ink or mask:
                    shade = (0xe9>>(2*(mask or ink)))&3 if fighter==12 else (0 if mask else ink)
                    expected[left+x,bottom-h+y] = shade+1

    total = actions = 0
    for fighter in ORDER:
        entry = 0x41a39+fighter*3
        bank = cart[entry]*8192
        directory = pointer(entry+1)
        for move in range(46 if fighter in (9,10) else 55):
            addr = directory+2*move if move<42 else (0x41a60+4*fighter+2*(move-42)
                    if move<44 else (0x41a94 if move==44 else 0x41aae)+2*fighter)
            if move>=46:
                addr = directory+2*(move-4)
            action = pointer(addr)
            if not action or not cart[action]:
                continue
            p = action+2
            actions += 1
            for index, parts in enumerate(records(rom,fighter,move)):
                expected = {}
                repairable = set()
                upper,lower = pointer(p),pointer(p+2)
                bottom = 0
                if lower:
                    image(lower+1,cart[lower],0)
                    bottom = -cart[lower+2]
                if upper:
                    image(upper+1,cart[upper],bottom)
                    tag = cart[0x410d7+fighter]
                    slot = upper+(9 if fighter in (5,11) else 6)
                    if tag!=255 and cart[slot]==tag and pointer(slot+1):
                        item = pointer(slot+1)
                        if pointer(item+2):
                            image(pointer(item+2),cart[item+1],-cart[item])
                actual = {}
                assert len(parts)<=12
                for left,top,tiles in parts:
                    for k,byte in enumerate(tiles):
                        if byte:
                            x = left+(k//32%4)*8+2*(k%4)
                            y = top+k//128*8+k//4%8
                            if byte&15:
                                actual[x,y] = byte&15
                            if byte>>4:
                                actual[x+1,y] = byte>>4
                if fighter==9 and (move,index) in highlights:
                    added = actual.keys()-expected.keys()
                    count = highlights.pop((move,index))
                    assert added <= repairable and len(added)==count, (move,index,len(added))
                    for pos in added:
                        shade = actual.pop(pos)
                        assert shade==1, (move,index,pos,shade)
                assert actual==expected,(fighter,move,index,len(actual),len(expected))
                p += 7+bool(cart[p+4]&64)+bool(cart[p+5]&64)+(action==0x42e74 and index>=2)
                total += 1
    assert not highlights, highlights
    print(f"{actions} action entries, {total} poses matched including Motaro mask repairs")


if __name__=="__main__":
    archive = t.ROOT/"originals/mortal-kombat-trilogy/Mortal Kombat Trilogy (USA).zip"
    verify(Path(sys.argv[1]).read_bytes(),t.reference.read_verified_archive(archive,"sha256",t.DIGEST,2097152))
