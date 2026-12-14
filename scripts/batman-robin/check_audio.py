"""Compare Sound Test on the cartridge and the US BIOS GBA build, without playback."""
import argparse
import csv
import ctypes
from pathlib import Path
from struct import unpack_from
import sys
import shutil
from uuid import uuid4
import numpy as np

import replay_cart
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_palette_frames import mgba, batman_tape

MGBA_SAMPLES_PER_FRAME = 280896/256
SKIP = ["220 input", "5 input A", "75 input"]


def render(rom, steps, probe=None):
    data = bytearray()
    mgba.run(rom, steps, audio_probe=data.extend, probe=probe)
    mono = np.frombuffer(data, "<i2")[::2].astype(float)
    # mGBA starts with a short boot buffer. Later refreshes alternate
    # 1096 and 1100 stereo pairs. Averaging the first buffer into the
    # clock makes the measured onset depend on the length of the tape.
    return mono, MGBA_SAMPLES_PER_FRAME


def window(stream, a, b):
    data, rate = stream
    return data[round(a*rate):round(b*rate)]


def spectrum(stream, start):
    block = window(stream,start,start+20)
    block = block-block.mean()
    bins = abs(np.fft.rfft(block*np.hanning(len(block))))[:1250]
    return bins/max(np.linalg.norm(bins),1)


def check_street_effects(rom):
    name = "street-pickup"
    out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        # Keep the original inputs and suppress the 1848 image dumps.
        lines = (replay_cart.HERE / (name+".txt")).read_text().splitlines()
        steps = [" ".join([n, "input", *keys]) for n, _, *keys in map(str.split,lines)]
        replay_cart.replay(steps, out, effects=True)
        with (out/"effects.csv").open(newline="") as stream:
            reference = [(int(r["frame"]),int(r["value"],16)) for r in csv.DictReader(stream)
                         if int(r["frame"]) >= 2400 and r["value"] != "00"]
    finally:
        if out.exists():
            shutil.rmtree(out)

    events, confirmations = [], []
    samples, advances = {}, {}
    previous = previous_pos = 0

    def observe(frame, memory):
        nonlocal previous,previous_pos
        # Sound is first in EWRAM. Two 336-byte buffers, seven words,
        # two seven-word voices and a sample pointer precede effect.
        effect = ctypes.c_uint32.from_address(memory[0x02000000]+760).value
        if effect and effect != previous:
            if effect == 14:
                confirmations.append(None)
            if frame+1668 >= 2400:
                events.append((frame+1668,effect))
            ptr = ctypes.c_uint32.from_address(memory[0x02000000]+756).value-0x08000000
            length = ctypes.c_uint32.from_address(memory[0x02000000]+764).value
            assert 0 < ptr < ptr+length <= len(rom)
            samples[effect] = np.frombuffer(rom,np.uint8,length,ptr)^128
        pos = ctypes.c_uint32.from_address(memory[0x02000000]+768).value
        if effect and effect == previous:
            # Measure actual Q16 progress per rendered block, independently
            # of the frequency table. This route has no pause or delay.
            delta = pos-previous_pos
            assert delta > 0
            if effect == 14:
                assert confirmations[-1] in (None,delta)
                confirmations[-1] = delta
            else:
                assert delta == advances.setdefault(effect,delta)
        previous,previous_pos = effect,pos

    mgba.run(rom, SKIP+batman_tape(name), probe=observe)
    assert len(reference) == len(events) == 14, (reference,events)
    for (a,expected),(b,actual) in zip(reference,events):
        assert expected == actual and abs(a-b) <= (0 if expected in (7,9) else 1), (a,expected,b,actual)
    print("Street effect commands", events)

    # 20:5764 writes the previous accumulator before decoding a nibble.
    # Split complete runs on the intervening idle refreshes. The three
    # confirmation samples precede the street and share the same data.
    def timestamp(row):
        return int(row["frame"])+int(row["cycle"])/82287

    bursts, waves, spans = [], [], []
    last = -1
    try:
        replay_cart.replay(steps,out,dac=True)
        with (out/"dac.csv").open(newline="") as stream:
            for row in csv.DictReader(stream):
                # Paired wave RAM writes at 20:5E52..5E9D with DAC
                # changes before, midway through and after each refill.
                if "5e42" <= row["pc"] <= "5ed5" and int(row["frame"]) >= 2400:
                    if row["pc"] == "5e42":
                        waves.append((timestamp(row),bytearray()))
                    waves[-1][1].append(int(row["value"],16))
                if row["pc"] != "5767":
                    continue
                frame = int(row["frame"])
                if frame > last+1:
                    bursts.append(bytearray())
                    spans.append([timestamp(row),None])
                spans[-1][1] = timestamp(row)
                bursts[-1].append(int(row["value"],16))
                last = frame
    finally:
        if out.exists():
            shutil.rmtree(out)
    ids = [14]*3+[effect for _,effect in reference if effect != 19]
    assert len(bursts) == len(ids) == 13
    differences = {}
    assert len(confirmations) == 3
    for data,effect,(start,end) in zip(bursts,ids,spans):
        assert data == samples[effect].tobytes(), (effect,len(data))
        advance = confirmations.pop(0) if effect == 14 else advances[effect]
        duration = ((len(data)-1)<<16)/advance
        diff = abs(duration-(end-start))
        assert diff < {1:.04,7:.04,9:.25,14:.06}[effect], (effect,duration,end-start)
        differences[effect] = max(diff,differences.get(effect,0))
    print("Matched",sum(map(len,bursts)),"cartridge DAC writes for effects",sorted(set(ids)))

    # 20:4B61 programs 128 refills for effect 19. A new command
    # interrupts the second and fourth hits before the last refill.
    counts = []
    last = -1
    for frame,record in waves:
        if frame > last+1:
            counts.append(0)
            first = frame
        last = frame
        offset = 32*counts[-1]
        counts[-1] += 1
        if counts[-1] == 128:
            diff = abs((offset<<16)/advances[19]-(frame-first))
            assert diff < .02, diff
            differences[19] = max(diff,differences.get(19,0))
        check_wave(samples[19],offset,frame,record)
    assert counts == [128,123,128,102], counts
    print("Matched hit wave refills", counts)
    print("Maximum duration error in refreshes", {k:round(v,3) for k,v in differences.items()})


def check_wave(pcm,offset,frame,record):
    assert len(record) == 35 and record[-1] == 0x88
    for i in range(32):
        # R8 is inherited on the first write. The GBA converter
        # uses a neutral initial DAC to avoid a random click.
        dc = record[33] if i >= 16 else record[0] if offset else 128
        shift = 4*(i%2)
        a = (record[1+i//2] >> shift) & 15
        b = (record[17+i//2] >> shift) & 15
        mixed = (a-8)*7 + int((b-8+dc-128)/2)
        assert pcm[offset+i] == max(0,min(255,mixed+128)), (frame,i)


def check_throw_sound(rom,robin):
    """Compare the two wave RAM banks on every refill of effect 8."""
    prefix = (batman_tape("robin-street")[:-1]+["28 input"] if robin else
              batman_tape("jump")[:17])
    steps = [" ".join([n,"input",*keys]) for n,_,*keys in map(str.split,prefix)]
    out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    waves = []
    try:
        replay_cart.replay(steps+["6 input B","95 input"],out,dac=True)
        with (out/"dac.csv").open(newline="") as stream:
            for row in csv.DictReader(stream):
                if not "5e42" <= row["pc"] <= "5ed5" or int(row["frame"]) < 2400:
                    continue
                if row["pc"] == "5e42":
                    stamp = int(row["frame"])+int(row["cycle"])/82287
                    waves.append((stamp,bytearray()))
                waves[-1][1].append(int(row["value"],16))
    finally:
        if out.exists():
            shutil.rmtree(out)
    assert len(waves) == 156, len(waves)
    playback = []

    def observe(frame,memory):
        ptr,effect,length,pos = unpack_from("<4I",ctypes.string_at(memory[0x02000000]+756,16))
        if effect == 8:
            if not playback:
                assert length == 32*len(waves)
                pcm = np.frombuffer(rom,np.uint8,length,ptr-0x08000000)^128
                for index,(stamp,record) in enumerate(waves):
                    check_wave(pcm,32*index,stamp,record)
            playback.append((frame+1668,pos))

    mgba.run(rom,SKIP+steps+["6 input R","95 input"],probe=observe)
    delta, = {b-a for (_,a),(_,b) in zip(playback,playback[1:])}
    elapsed = (155*32 << 16)/delta
    error = abs(elapsed-(waves[-1][0]-waves[0][0]))
    print("Robin" if robin else "Batman","156 throw refills, onset",playback[0][0],
          "first cartridge refill",round(waves[0][0],3),"duration error",round(error,3))
    assert abs(playback[0][0]-waves[0][0]) < 3 and error < .5


def check_confirmation(rom):
    """Cold boot through Options, Nightmare loss and the first Continue."""
    out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    bursts = []
    try:
        tape = batman_tape("again")
        steps = [" ".join([n,"input",*keys]) for n,_,*keys in map(str.split,tape)]
        replay_cart.replay(steps,out,dac=True)
        last = -1
        with (out/"dac.csv").open(newline="") as stream:
            for row in csv.DictReader(stream):
                if row["pc"] != "5767":
                    continue
                stamp = int(row["frame"])+int(row["cycle"])/82287
                if stamp-last > 1:
                    bursts.append([stamp,None,bytearray()])
                bursts[-1][1] = last = stamp
                bursts[-1][2].append(int(row["value"],16))
    finally:
        if out.exists():
            shutil.rmtree(out)
    assert len(bursts) == 5
    assert all(len(data) == 5840 for _,_,data in bursts)
    playback = []
    previous = 0

    def observe(frame,memory):
        nonlocal previous
        base = memory[0x02000000]
        ptr,effect,length,pos = unpack_from("<4I",ctypes.string_at(base+756,16))
        if effect == 14:
            if previous != effect:
                data = np.frombuffer(rom,np.uint8,length,ptr-0x08000000)^128
                assert data.tobytes() == bursts[len(playback)][2]
                playback.append([])
            if pos:
                playback[-1].append((frame+1668,pos))
        previous = effect

    mgba.run(rom,SKIP+tape,probe=observe)
    for (first,last,data),positions in zip(bursts,playback,strict=True):
        delta, = {b-a for (_,a),(_,b) in zip(positions,positions[1:])}
        start = positions[0][0]+1-positions[0][1]/delta
        duration = ((len(data)-1)<<16)/delta
        assert abs(start-first) < 1.5, (first,start)
        assert abs(duration-(last-first)) < .1, (first,duration,last-first)
        print("Confirmation",round(first,2),"GBA",round(start,2),
              "duration error",round(duration-(last-first),3))


def music_bands(samples, rate):
    # Average one-second spectra. The two cores have different DAC gains.
    blocks = samples[:len(samples)//rate*rate].reshape(-1,rate)
    power = (abs(np.fft.rfft(blocks*np.hanning(rate)))**2).sum(axis=0)
    edges = (1200,3500,5500,8800,15000)
    return np.sqrt([power[a:b].sum()/power.sum() for a,b in zip(edges,edges[1:])])


def check_loops(rom):
    steps = ["5 input RIGHT","20 input","5 input A","100 input","5 input DOWN",
             "20 input","5 input DOWN","20 input"]
    starts = []
    for duration in (444,320,560,240,264,160):
        starts.append(sum(int(s.split()[0]) for s in steps))
        # Two passes at 40 duration units per second plus room for a restart.
        steps += ["5 input A",f"{duration*3+65} input","5 input UP","20 input",
                  "5 input RIGHT","20 input","5 input DOWN","20 input"]
    out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        replay_cart.replay(steps,out,audio=True,scores=True)
        reference = np.fromfile(out/"audio.pcm","<i2")[::2].astype(float),738
        with (out/"scores.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
    finally:
        if out.exists():
            shutil.rmtree(out)

    # Neither 20:5BB6 nor 5C46 reloads the wavetable on a score loop.
    # Trace the same tape a second time because the write watch is contiguous.
    out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        replay_cart.replay(steps,out,dac="music")
        periods = [{},{}]
        writes = []
        with (out/"dac.csv").open(newline="") as stream:
            for row in csv.DictReader(stream):
                addr = int(row["address"],16)
                if 0x60 <= addr <= 0x7f:
                    writes.append(row)
                # 20:5BF0 and 5C80 write the high byte first.
                if 0x46 <= addr <= 0x49:
                    reg = periods[(addr-0x46)//2]
                    f = int(row["frame"])
                    value = int(row["value"],16)
                    if addr & 1:
                        # The two instructions can straddle a refresh.
                        assert addr == high_addr+1 and f-high_frame in (0,1)
                        reg[high_frame] = high << 8 | value
                    else:
                        high_addr,high_frame,high = addr,f,value
        assert [int(r["address"],16) for r in writes] == list(range(0x60,0x80))
        assert all(int(r["frame"]) < 1968+starts[0] for r in writes)
    finally:
        if out.exists():
            shutil.rmtree(out)

    phases = [{},{}]
    voices = [[],[]]
    previous = [None,None]
    levels = [{},{}]

    def observe(frame, memory):
        for voice,offset in enumerate((700,728)):
            ptr = ctypes.c_uint32.from_address(memory[0x02000000]+offset).value
            base = memory[0x02000000]
            if ptr:
                step,left,gain,index,level = unpack_from("<5I",ctypes.string_at(base+offset+8,20))
                tick = ctypes.c_uint32.from_address(base+696).value
                phase = ctypes.c_uint32.from_address(base+offset+4).value
                clock = ctypes.c_uint32.from_address(base+692).value
                phases[voice][frame+1668] = phase,clock
                levels[voice][frame+1668] = (ptr,step,left,gain,index,level,tick)
            if ptr != previous[voice]:
                song = ctypes.c_uint32.from_address(memory[0x02000000]+684).value
                voices[voice].append((frame+1668,song,ptr))
                previous[voice] = ptr

    candidate = render(rom, SKIP+steps, observe)
    # 20:5EDC and 5F28 load the same shape into both voices. The GBA
    # stores one signed table just before the envelope and effect data.
    wave = bytes((((int(r["value"],16) >> shift) & 15)-8) & 255
                 for r in writes for shift in (0,4))
    assert wave[:32] == wave[32:]
    base = rom.index(wave[:32])-128
    offsets = unpack_from("<32I",rom,base)
    assert offsets[0] == 192
    for number,start in enumerate(starts,1):
        begin = 1968+start
        for voice,pc in enumerate(("5bba","5c4a")):
            # The cartridge writes a terminator and a new pointer on the
            # same refresh. Only the last pointer is audible on that frame.
            events = {}
            restarts = []
            envelopes = {}
            current = None
            for i,row in enumerate(rows):
                frame = int(row["frame"])
                addr = 0x16a+2*voice
                address = int(row["address"],16)
                if current is not None and address == 0x171+voice:
                    envelopes[current].append(int(row["value"],16))
                if frame < begin or address != addr:
                    continue
                if row["pc"] == pc:
                    restarts.append(frame)
                if not restarts:
                    continue
                low = rows[i+1]
                assert int(low["address"],16) == addr+1 and low["cycle"] == row["cycle"]
                current = frame
                envelopes[current] = []
                events[frame] = int(row["value"]+low["value"],16)
                if len(restarts) == 3:
                    break
            assert len(restarts) == 3 and restarts[0]-begin <= 2
            actual = [(f,p) for f,s,p in voices[voice] if s == number and begin <= f <= restarts[2]+1]
            assert len(events) == len(actual), (number,voice,len(events),len(actual))
            assert actual[0][1] == 0x08000000+base+offsets[19+number+6*voice]+8
            # Sound Test starts a new score at a block boundary. The
            # register trace above rules out a wavetable reload here.
            first_frame = actual[0][0]
            prior = phases[voice][first_frame-1][0]
            step = levels[voice][first_frame][1]
            assert prior != 0
            assert phases[voice][first_frame][0] == (prior + 304*step)%2**32, (
                number,voice,first_frame,prior,step,phases[voice][first_frame])
            for (f,p),(g,q) in zip(events.items(),actual):
                # The score pointer at 5BB6/5C46 is written before the
                # period. The key-on can finish on the following refresh.
                period = periods[voice].get(f,periods[voice].get(f+1))
                expected_step = round(4915200*924*256/(32*(period-1))) if period else 0
                assert levels[voice][g][1] == expected_step, (number,voice,f,g,period,levels[voice][g])
                # Three bytes per cartridge note, eight per converted note.
                delta = p-events[restarts[0]]
                assert delta%3 == 0 and delta//3*8 == q-actual[0][1] and abs(f-g) <= 1, (
                    number,voice,f,g,p,q)
                if f in restarts[1:]:
                    # Split this 304-sample block at the next key-on.
                    # Both phase increments apply to one continuous oscillator.
                    old,clock = phases[voice][g-1]
                    phase,after = phases[voice][g]
                    old_step = levels[voice][g-1][1]
                    tick = levels[voice][g-1][-1]
                    new_step = levels[voice][g][1]
                    rate = 924*200
                    first = (((-tick)%5+1)*2**24-clock+rate-1)//rate
                    assert 0 <= first < 304
                    expected = old + first*old_step + (304-first)*new_step
                    assert phase == expected%2**32, (number,voice,g,phase,expected%2**32)
                    assert after == (clock+304*rate-1)%2**24+1, (number,voice,g)
            # 0176 is free-running on the cartridge. The first note may
            # therefore have fewer envelope writes than the same note on
            # the next pass. Check both prefixes before combining them.
            by_note = {}
            for f,address in events.items():
                samples = envelopes[f]
                previous_samples = by_note.get(address,[])
                common = min(len(samples),len(previous_samples))
                assert previous_samples[:common] == samples[:common]
                if len(samples) > len(previous_samples):
                    by_note[address] = samples
            checked = 0
            for f,(g,q),(stop,_) in zip(events,actual,actual[1:]):
                # The GBA cursor points just past this note. Reconstruct
                # elapsed ticks from duration, independent of the envelope.
                duration = unpack_from("<I",rom,q-0x08000000-4)[0] >> 8
                for frame in range(g,stop):
                    ptr,step,left,gain,index,level,tick = levels[voice][frame]
                    elapsed = 4*(duration-left-1)+(tick-1)%5
                    assert ptr == q and index == min(31,elapsed), (number,voice,frame,index,elapsed)
                    raw = by_note[events[f]][index]
                    expected = min(31,raw*gain//255)//2 if step else 0
                    assert level == expected, (number,voice,frame,index,level,expected)
                    checked += 1
            assert checked == actual[-1][0]-actual[0][0]
            print("BGM",number,"voice",voice,checked,"envelope samples matched")
            if not voice:
                end = restarts[2]
        source = window(reference,begin+6,end)
        port = window(candidate,begin+6-1668,end-1668)
        dc = abs(port.mean())/port.std()
        delta = music_bands(port,65536)-music_bands(source,44100)
        print("BGM",number,"DC/RMS",round(dc,5),"band differences",delta.round(4))
        assert dc < .015 and max(abs(delta)) < .03, (number,dc,delta)
        scores = []
        for f in range(begin+5,end-19,20):
            g = f-1668
            if window(reference,f,f+20).std() >= 100:
                assert window(candidate,g,g+20).std() >= 100, (number,f)
                scores.append(spectrum(reference,f) @ spectrum(candidate,g))
            else:
                # The GBA envelope can have a louder tail. Check the
                # second half of a quiet window for sustained extra notes.
                assert window(candidate,g+10,g+20).std() < 100, (number,f)
        print("BGM",number,"two loops",end-begin,"refreshes, mean similarity",round(np.mean(scores),3))
        assert len(scores) == (66,47,65,31,37,18)[number-1] and np.mean(scores) > .92


def check_mix(rom):
    """The port keeps the score running through UI and combat effects."""
    def trace(steps):
        music, overlap = {}, []
        def observe(frame, memory):
            base = memory[0x02000000]
            bank = ctypes.c_uint32.from_address(base+672).value ^ 1
            effects = ctypes.string_at(base+336*bank,304)
            score = ctypes.string_at(base+784+336*bank,304)
            music[frame] = (ctypes.string_at(base+684,72),score)
            if any(effects) and any(score):
                overlap.append(frame)
        stream = render(rom,steps,observe)
        return music,overlap,stream

    menu,_,quiet = trace(SKIP+["230 input"])
    for steps in (["5 input A","100 input","5 input A","120 input"],
                  ["5 input RIGHT","20 input","5 input A","90 input","5 input A","105 input"]):
        music,overlap,mixed = trace(SKIP+steps)
        assert music == menu, next(f for f in menu if music[f] != menu[f])
        assert len(overlap) >= 5, overlap
        assert np.max(np.abs(window(quiet,300,500)-window(mixed,300,500))) > 500
        print("Menu music unchanged through",len(overlap),"overlapping refreshes")
    steps = batman_tape("throw")
    idle = [line.split()[0]+" input" if "throw" in line else line for line in steps]
    reference,_,_ = trace(SKIP+idle)
    music,overlap,_ = trace(SKIP+steps)
    flight = [f for f in overlap if 2443 <= f+1668 <= 2500]
    assert len(flight) >= 5, flight
    assert all(music[f] == reference[f] for f in flight)
    print("Street music unchanged through",len(flight),"throw refreshes")
    # Compare both voice cursors, envelopes and FIFO B data through the
    # two strikes, including the silent interval between samples.
    steps = batman_tape("fight")
    idle = [s.split()[0]+" input" if "action" in s else s for s in steps]
    reference,_,_ = trace(SKIP+idle)
    music,overlap,_ = trace(SKIP+steps)
    for n in range(2500,2571):
        assert music[n-1668] == reference[n-1668], n
    for n in (2519,2542):
        assert any(n <= f+1668 < n+20 for f in overlap), n
    print("Both music voices and FIFO B matched through the two-hit fight")


def check_signal(rom):
    # Skip only the BIOS. Wait through both passes of the signal without
    # sending the usual title-skip key. 24:7DB4 cuts the second sample.
    out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    bursts = []
    last = -1
    try:
        replay_cart.replay(["1200 input"],out,opening=True,dac=True)
        with (out/"dac.csv").open(newline="") as stream:
            for row in csv.DictReader(stream):
                if row["pc"] != "5767":
                    continue
                frame = int(row["frame"])
                if frame > last+1:
                    bursts.append((frame-1513,bytearray()))
                bursts[-1][1].append(int(row["value"],16))
                last = frame
    finally:
        if out.exists():
            shutil.rmtree(out)
    assert [len(data) for _,data in bursts] == [56246,55787]
    edges = []
    previous = False
    def observe(frame,memory):
        nonlocal previous
        ptr,effect,length = unpack_from("<3I",ctypes.string_at(memory[0x02000000]+756,12))
        active = effect == 18
        if active != previous:
            if active:
                start,data = bursts[len(edges)//2]
                assert abs(frame-start) <= 1
                pcm = np.frombuffer(rom,np.uint8,length,ptr-0x08000000)^128
                assert data == pcm[:len(data)].tobytes()
            edges.append(frame)
            previous = active
    intro = render(rom,["1510 idle"],observe)
    assert len(edges) == 4 and abs(edges[-1]-(last-1513)) <= 1, edges
    print("Signal sample boundaries",edges,"second pass stopped at",last-1513,"on cartridge")
    return intro


def check(rom):
    check_mix(rom)
    check_street_effects(rom)
    check_confirmation(rom)
    for robin in (False,True):
        check_throw_sound(rom,robin)
    intro = check_signal(rom)
    for a,b in [(10,373),(895,900),(1423,1446)]:
        assert window(intro,a,b).std() < 10, (a,b)
    for a,b in [(378,398),(904,924),(1452,1466)]:
        assert window(intro,a,b).std() > 100, (a,b)
    pause = render(rom, SKIP+batman_tape("pause"))
    assert window(pause,782,808).std() < 10
    assert window(pause,830,845).std() > 100
    fight = render(rom, SKIP+batman_tape("fight"))
    for a in [852,876]:
        assert window(fight,a,a+6).std() > 2500
    steps = ["5 input RIGHT","20 input","5 input A","100 input","5 input DOWN",
             "20 input","5 input DOWN","20 input"]
    starts = []
    for track in range(6):
        starts.append(sum(int(s.split()[0]) for s in steps))
        steps += ["5 input A","155 input","5 input UP","20 input","5 input RIGHT",
                  "20 input","5 input DOWN","20 input"]
    out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
    try:
        replay_cart.replay(steps,out,audio=True)
        reference = np.fromfile(out/"audio.pcm","<i2")[::2].astype(float),738
    finally:
        if out.exists():
            shutil.rmtree(out)
    candidate = render(rom, SKIP+steps)
    for number,start in enumerate(starts,1):
        scores = []
        for i in range(5,145,20):
            a, b = 1968+start+i, 300+start+i
            # The sixth score rests here. The next attack starts one
            # refresh earlier on the cartridge, just inside the window.
            if number == 6 and i == 85:
                assert window(reference,a,a+18).std() < 10
                assert window(candidate,b,b+18).std() < 10
                continue
            scores.append(spectrum(reference,a) @ spectrum(candidate,b))
        print("BGM",number,"minimum spectral similarity",round(min(scores),3))
        assert min(scores) > 0.85, (number,scores)
    check_loops(rom)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    check(parser.parse_args().image.read_bytes())
