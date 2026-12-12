"""Win two rounds by keypad, then branch from the same mGBA state for each finish."""
import argparse
import hashlib
from itertools import groupby
import ctypes
import json
import os
from pathlib import Path
from test_voices import correlation
from test_animations import ORDER, KEYS, SLOTS, records, t

WAITS = {3:28,8:12,2:24,12:24,9:12}
COMMANDS = {30:"F - F DOWN DOWN+A",31:"DOWN F - F - F L",32:"F - BACK - BACK A",33:"A - A L R B L R B L A L"}


def align_fixture(mem, fighter, opponent):
    # Diagnostic branch only. Match x positions, facing and the onset of the
    # dizzy pose in diagnostic_finish.py. Do not select or trigger a move.
    # Validate the layout before touching mGBA's throwaway IWRAM.
    import struct
    bank=mem[0x03000000]
    data=ctypes.string_at(bank,32768)
    hits=[]
    for p in range(0,len(data)-216,4):
        if struct.unpack_from("<i",data,p+36)[0]!=fighter:
            continue
        actor=struct.unpack_from("<27i",data,p)
        victim=struct.unpack_from("<27i",data,p+108)
        if (actor[9],victim[9],actor[16],victim[16],victim[20],victim[23])==(
                fighter,opponent,SLOTS.index(fighter),SLOTS.index(opponent),25,0):
            assert actor[20]==0 and actor[18]==victim[18]==155*16
            assert actor[23]>0 and victim[21]<6
            hits.append(p)
    assert len(hits)==1,(fighter,opponent,hits)
    p=hits[0]
    for side in range(2):
        a=(ctypes.c_int32*27).from_address(bank+p+108*side)
        a[17]=(22 if not side else 88)*16
        a[19]=1 if not side else -1
        if side:
            assert 0x08000000<a[1]<0x0A000000
            a[0]=a[1]+1
            a[21]=0
            a[22]=26 if opponent==6 else 32
    return bank+p+108


def fight(rom, core, fighter, reference=None, fixture=False, lead_in=0):
    # The 24-refresh Noob route also exercises DANGER at 5 HP.
    wait = WAITS.get(fighter,20)
    lines = ["30 legal","1 input START","4 menu","1 input A","20 select"]
    for key in KEYS[:ORDER.index(fighter)]:
        lines += ["1 input "+key,"8 settle"]
    lines += ["1 input A",f"{wait} destiny","1 input A","20 tower","1 input A","160 idle"]
    start = sum(int(l.split()[0]) for l in lines)
    hp = (75,75)
    wins = losses = 0
    direction,distance = "RIGHT",120
    attack = "B" if fighter==8 else "A"
    # Approach the first Novice opponent with the new recovery timings.
    # Noob finishes at 5 HP, preserving the DANGER regression route.
    reach = {2:35,4:33,8:34,9:33,12:33}.get(fighter,32)
    trace = None
    fx = []
    audio = []
    banners = []
    clean = blank = None
    warning = []
    def hud_regions(mem):
        overlay=mem[0x06000000]+0x8c00
        # Interior of DANGER at y=24..31 and the winner line at y=40..47.
        return (ctypes.string_at(overlay+3*960+7*32,5*32),
                ctypes.string_at(overlay+5*960+10*32,12*32))
    # SHA-256 prefixes of the four masked cartridge rectangles in BG tile order.
    labels = ["56ae71d3ee51c4d0","daa5964b93d722ca","c9571ef022921ac7","6f0e0eef51d574e9"]
    victims = []
    opponent = None
    memory = None
    victim_address = None
    reactions = []
    def art(move, who=fighter):
        return [b"".join(tile for x,y,tile in pose) for pose in records(rom,who,move)]
    victory = art(27)
    first_result = []
    climb = []
    def player_tiles(mem):
        oam = ctypes.string_at(mem[0x07000000],22*8)
        count = sum(not oam[i*8+1]&2 for i in range(22))
        return ctypes.string_at(mem[0x06000000]+0x10000,512*count)
    def tape():
        nonlocal trace,victim_address
        yield from lines
        for i in range(2600):
            if wins==2 or losses==2:
                break
            key = direction if distance>reach else (attack if i%2 else "")
            yield "4 input "+key
        assert wins==2,(fighter,wins,losses)
        yield "100 release" if fixture and fighter not in (9,10) else "24 release"
        if fighter in (9,10):
            trace = []
            yield "80 result"
            assert any(x in victory for x in trace)
            print(fighter,"boss victory, no finisher records",flush=True)
            return
        if fighter==12 and not fixture:
            assert 0<hp[0]<15, ("Noob must win in DANGER",hp)
        if fixture:
            victim_address=align_fixture(memory,fighter,opponent)
            if lead_in:
                yield f"{lead_in} release"
        # A torso tile can lie beyond the opponent's origin at close range.
        # Read the winner's displayed flip after the KO for the finishing commands.
        attr1=ctypes.c_ushort.from_address(memory[0x07000000]+21*8+2).value
        forward="RIGHT" if fixture or not (attr1&0x1000) else "LEFT"
        size = core.retro_serialize_size()
        state = ctypes.create_string_buffer(size)
        assert core.retro_serialize(state,size)
        if fighter==4 and not fixture:
            # The health probe samples every four refreshes and can include
            # the first few images of the next round.
            assert len(first_result)>=120 and first_result[100:120]==[victory[-1]]*20
            trace = []
            yield "20 input "+forward
            for _ in range(14):
                yield "4 input A"
                yield "4 release"
            yield "300 result"
            hit=art(35,opponent)
            dizzy=art(25,opponent)
            states=[key for key,_ in groupby(
                "hit" if a in hit else "dizzy" if a in dizzy else "other" for a in victims)]
            assert states==["dizzy","hit","dizzy","hit","other"], states
            collapse = art(26,opponent)
            start_fall = victims.index(collapse[0])
            assert [a for a,_ in groupby(victims[start_fall:]) if a in collapse] == collapse
            assert victims.count(collapse[-1]) >= 60
            assert trace.index(victory[0])<200
            assert [y for y,_ in groupby(climb)]==list(range(124,83,-4)), climb
            print("Held victory pose, two ordinary hits and ten ladder steps")
        for move,sequence in [*COMMANDS.items(),(0,"")]:
            assert core.retro_unserialize(state,size)
            trace = []
            audio.clear()
            banners.clear()
            warning.clear()
            fx.clear()
            victims.clear()
            reactions.clear()
            for token in sequence.split():
                key = token.replace("F",forward).replace("BACK","LEFT" if forward=="RIGHT" else "RIGHT").replace("-","").replace("+"," ")
                yield ("3 input " if fixture else "4 input ")+key
            yield "950 result"
            if fighter==12 and not fixture:
                # The warning must survive FINISH HIM, then clear for WINS
                # and stay clear throughout any subsequent banner.
                assert warning[0][0]!=clean, (fighter,move,"missing DANGER")
                result=[i for i,(_,line) in enumerate(warning) if line!=blank or banners[i] in labels]
                assert result and any(trace[i] in victory for i in result)
                assert all(warning[i][0]==clean for i in result), (fighter,move,"DANGER on result")
            peaks = [correlation(rom,audio,i) for i in (16,17)]
            if not move:
                assert not set(labels).intersection(banners) and max(peaks)<.85
                assert any(p in victory for p in trace)
                trace=None
                continue
            found = [i for i,b in enumerate(banners) if b==labels[move-30]]
            print("result",fighter,move,len(found),*peaks,flush=True)
            assert len(found)>=65 and not set(banners).intersection(set(labels)-{labels[move-30]})
            assert [v>.85 for v in peaks]==[move==30,move==33],(fighter,move,peaks)
            if move==32:
                baby=art(32,opponent)[0]
                assert all(victims[i]==baby for i in found)
                assert any(trace[i] in victory for i in found)
                trace=None
                continue
            poses = art(move)
            if move==33:
                # The command marker is replaced by the script at 23:6593.
                poses = [p for a in (22,22,23,23,22,23,24,22,12,15,14,24,22,23,15,18)
                         for p in (art(a) if a!=18 else art(a)[:3])]
                assert sum(a in art(35,opponent) for a,_ in groupby(victims))>=3, (fighter,"hit reactions")
                assert any(a in art(38,opponent) for a in victims), (fighter,"final launch")
            elif move==30 and fighter in (0,1,2,3,11):
                reaction=46+(5 if fighter==11 else fighter)
                frames=art(reaction,opponent)
                if frames:
                    assert any(a in frames for a in victims), (fighter,opponent,reaction)
            elif move==31 and fighter==11:
                for reaction in (53,54):
                    assert any(a in art(reaction,opponent) for a in victims), (fighter,opponent,reaction)
            end = max(i for i,p in enumerate(trace) if p in victory)
            assert not fx[end], (fighter,move,"effect frozen at victory")
            effects = art(move+14) if move!=33 else []
            if effects and (fighter,move)!=(12,30):
                assert effects[-1] in fx[:end], (fighter,move,"missing last effect pose")
            assert len(set(victims[:end]))>1, (fighter,move,"frozen victim")
            # Use the first uninterrupted sequence after the command, excluding
            # ordinary punches during input and idle poses after victory.
            runs = [p for p,_ in groupby(trace)]
            groups = [p for p,_ in groupby(poses)]
            offsets = [i for i in range(len(runs)) if runs[i:i+len(groups)]==groups]
            assert offsets, (fighter,move,"interrupted sequence")
            offset = offsets[0]
            first = sum(len(list(g)) for i,(_,g) in enumerate(groupby(trace)) if i<offset)
            last = next(i for i in range(first+1,end+1) if trace[i] in victory and trace[i] not in poses)
            if fixture and move==33:
                # Several actions use the same tiles. Check the actual
                # reaction IDs too, including consecutive hit restarts.
                hits=[a for (a,n),_ in groupby(reactions[first:last]) if a in (35,36) and n==0]
                print("reactions",fighter,hits,flush=True)
                if fighter in (0,2,5):
                    assert 36 in hits,(fighter,"no high kick reaction")
                if fighter==7:
                    assert hits==[35]*8,(fighter,"lost contact",hits)
            if reference:
                # Align to the first visible attack. Compare local tile payloads
                # for each actor separately. Positions and palettes are excluded.
                source=reference[fighter,move]
                assert source[0][-1]==opponent
                start_frame=next(row[0] for row in source if row[1]==(22 if move==33 else move))
                stop=source[-1][0]
                if fixture and move==33:
                    track=((r[3],r[4]) for r in source if r[0]>=start_frame)
                    expected_hits=[a for (a,n),_ in groupby(track) if a in (35,36) and n==2]
                    if hits!=expected_hits:
                        print("contact difference",fighter,"reference",expected_hits,"port",hits,flush=True)
                        # Reptile can land a high kick at the recovery boundary.
                        # The second diagnostic run omits that contact as well.
                        assert (fighter==3 and expected_hits==[35]*6+[36,35,35]
                                and hits==[35]*8), (fighter,expected_hits,hits)
                counts=[0,0]
                totals=[0,0]
                near=[0,0]
                dizzy=[0,0]
                row=0
                cache={}
                for frame in range(start_frame,stop):
                    while row+1<len(source) and source[row+1][0]<=frame:
                        row+=1
                    for side,(images,who) in enumerate(((trace,fighter),(victims,opponent))):
                        action,index=source[row][1+2*side:3+2*side]
                        if action>=42:
                            action+=4
                        key=who,action
                        if key not in cache:
                            cache[key]=art(action,who)
                        if 2<=index<len(cache[key])+2:
                            totals[side]+=1
                            pos=first+frame-start_frame
                            expected=cache[key][index-2]
                            exact=images[pos]==expected
                            counts[side]+=exact
                            if not exact:
                                if action==25:
                                    dizzy[side]+=1
                                elif expected in images[max(first,pos-2):pos+3]:
                                    near[side]+=1
                for side,(images,who) in enumerate(((trace,fighter),(victims,opponent))):
                    required={}
                    for row in source:
                        if row[0]<start_frame or row[0]>=stop:continue
                        a,n=row[1+2*side:3+2*side]
                        if a>=42:a+=4
                        if a in (0,25):continue
                        p=cache.get((who,a),[])
                        if 2<=n<len(p)+2:required[a,n-2]=p[n-2]
                    missing=[key for key,p in required.items() if p not in images[first:last+(45 if move==33 else 3)]]
                    assert not missing, (fighter,move,side,"missing reference poses",missing)
                    print("coverage",fighter,move,side,len(required),flush=True)
                print("misses",fighter,move,"dizzy",*dizzy,"within_two",*near,
                      "other",*(totals[i]-counts[i]-near[i]-dizzy[i] for i in range(2)),flush=True)
                print("aligned",fighter,move,stop-start_frame,*counts,*totals,flush=True)
            print(fighter,move,"opponent",opponent,"duration",last-first,"victory, effect cleared",flush=True)
            trace = None
    def observe(f,m):
        nonlocal clean,blank,wins,losses,hp,direction,distance,opponent,memory
        memory=m
        if fighter==4 and not fixture:
            if wins==1 and hp[1]==0:
                first_result.append(player_tiles(m))
            if trace is not None:
                obj=ctypes.string_at(m[0x07000000]+32,8)
                if not obj[1]&2 and int.from_bytes(obj[2:4],"little")&511==89 and int.from_bytes(obj[4:6],"little")&1023==128:
                    climb.append(obj[0])
        if trace is not None:
            if fighter==12 and not fixture:
                warning.append(hud_regions(m))
            row=ctypes.string_at(m[0x06000000]+0x8c00+6*960,4*960)
            # Exclude the two 20-pixel case strips, including the half tiles.
            row=bytearray(row)
            for base in range(0,len(row),960):
                row[base:base+64]=row[base+896:base+960]=bytes(64)
                for line in range(0,32,4):
                    i=base+line
                    row[i+64:i+66]=row[i+866:i+868]=bytes(2)
            banners.append(hashlib.sha256(row).hexdigest()[:16])
            if victim_address is not None:
                state=(ctypes.c_int32*2).from_address(victim_address+20*4)
                reactions.append(tuple(state))
            for first,arr in ((22,victims),(50,fx)):
                data=ctypes.string_at(m[0x07000000]+first*8,12*8 if first==50 else 22*8)
                active=sum(not data[i+1]&2 for i in range(0,len(data),8))
                arr.append(ctypes.string_at(m[0x06000000]+(0x13000 if first==50 else 0x11800),512*active))
            trace.append(player_tiles(m))
            return
        if f<start or (f-start)%4:
            return
        if opponent is None:
            clean,blank=hud_regions(m)
            sprites=rom.index((2876).to_bytes(4,"little"),320000)-4-16-26*64-13*1024-10*128-1024-13*256
            name=ctypes.string_at(m[0x06000000]+0x16100,256)
            opponent=next(i for j,i in enumerate(SLOTS) if name==rom[sprites+256*j:sprites+256*(j+1)])
        row = ctypes.string_at(m[0x06000000]+0x8c00+2*30*32,30*32)
        now = tuple(sum((row[x//8*32+(x%8)//2]>>((x&1)*4)&15)==3 for x in range(z,z+75)) for z in [28,141])
        if now[0]==0 and hp[0]: losses+=1
        if now[1]==0 and hp[1]: wins+=1
        hp = now
        x,y = [ctypes.c_ushort.from_address(m[0x07000000]+i*8+2).value&511 for i in (21,43)]
        direction = "RIGHT" if x<y else "LEFT"
        distance = abs(x-y)-(1 if x<y else -1)*20
        if x>400:
            direction,distance = "RIGHT",y
    t.mgba.run(rom,tape(),probe=observe,audio_probe=audio.append)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom",type=Path)
    parser.add_argument("fighters",type=int,nargs="*")
    parser.add_argument("--reference",type=Path,help="JSONL from diagnostic_finish.py")
    parser.add_argument("--fixture",action="store_true",help="Match diagnostic positions and dizzy phase in temporary mGBA RAM")
    parser.add_argument("--lead-in",type=int,default=0,help="Extra neutral refreshes matching diagnostic_finish.py")
    args = parser.parse_args()
    if args.lead_in<0:
        parser.error("--lead-in cannot be negative")
    if args.lead_in and not args.fixture:
        parser.error("--lead-in requires --fixture")
    path = os.environ.get("MGBA_LIBRETRO") or next((Path(os.environ["LOCALAPPDATA"])/"Programs/mGBA").glob("libretro-*/mgba_libretro.dll"))
    core = ctypes.CDLL(str(path))
    core.retro_serialize.restype = core.retro_unserialize.restype = ctypes.c_bool
    reference=None
    if args.reference:
        rows=args.reference.read_text(encoding="utf-8-sig").splitlines()
        reference={(f,m):trace for f,m,trace in map(json.loads,rows)}
        assert len(reference)==33
    for fighter in args.fighters or ORDER:
        fight(args.rom.read_bytes(),core,fighter,reference,args.fixture,args.lead_in)
