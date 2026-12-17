"""Compare Sound Test on the cartridge and the US BIOS GBA build, without playback."""
from batman_boot import skip_intro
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
SKIP = skip_intro()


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


def check_menu_pcm(data,pcm):
    # 060E4F ends at 0619B7. Keep the extra DAC ticks silent.
    assert len(data) == len(pcm) == 5840 and np.all(pcm[-6:] == 128)
    assert abs(pcm.mean()-128) < .2 and 0 < pcm.min() < pcm.max() < 255
    source = np.frombuffer(data,"u1").astype(int)
    # Once the old decoder stops saturating only the DC offset differs.
    assert np.array_equal(source[80:-6]+15,pcm[80:-6])
    assert np.max(abs(pcm[:10].astype(int)-128)) <= 24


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
        if effect == 14:
            check_menu_pcm(data,samples[effect])
        else:
            assert data == samples[effect].tobytes(), (effect,len(data))
        advance = confirmations.pop(0) if effect == 14 else advances[effect]
        duration = ((len(data)-1)<<16)/advance
        diff = abs(duration-(end-start))
        assert diff < {1:.04,7:.04,9:.25,14:.06}[effect], (effect,duration,end-start)
        differences[effect] = max(diff,differences.get(effect,0))
    print("Checked",sum(map(len,bursts)),"cartridge DAC writes for effects",sorted(set(ids)))

    # 20:4B61 programs 128 refills for effect 19. A new command
    # interrupts the second and fourth hits before the last refill.
    counts = []
    last = -1
    for j,(frame,record) in enumerate(waves):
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
        check_wave(samples[19],offset,waves,j)
    assert counts == [128,123,128,102], counts
    print("Matched hit wave refills", counts)
    print("Maximum duration error in refreshes", {k:round(v,3) for k,v in differences.items()})


def check_wave(pcm,offset,waves,j):
    frame,record = waves[j]
    assert len(record) == 35 and record[-1] == 0x88
    # R8 holds the previous pair's final byte. After interruption or
    # completion there is no next R8 write to use for interpolation.
    if j+1<len(waves) and waves[j+1][0]-frame<1:
        following = waves[j+1][1][0]
    elif offset+32 == len(pcm):
        following = 136  # final byte of all three paired-wave streams
    else:
        # Truncated damage sounds. Read the expected R8 values from
        # ROM 06A2A8 + 34*refills - 1 when no subsequent write occurs.
        assert len(pcm) == 128*32
        following = {123:130,102:125}[offset//32+1]
    values = [record[0] if offset else 128,record[33],record[34],following]
    dc = np.interp((np.arange(32)+.5)*631,[0,680,1306,21503],values)
    packed = np.frombuffer(record,"u1",32,1).astype(int)
    a,b = (((packed[:,None]>>[0,4])&15)-8).reshape(2,32)
    divisor = 10.5 if len(pcm) in (156*32,128*32) else 5.25
    expected = np.rint((31*a+2*b+4*(dc-128))/divisor)
    assert np.array_equal(pcm[offset:offset+32],expected+128), (frame,offset)


def check_wave_output(rom,base,offsets):
    """Compare converted effects with recorded audio, independently of check_wave."""
    steps = [" ".join([n,"input",*keys]) for n,_,*keys in map(str.split,batman_tape("jump")[:17])]
    for effect,count,minimum in ((2,54,.93),(8,156,.97),(19,128,.96)):
        out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
        try:
            replay_cart.replay(steps+["6 input B","95 input"],out,audio=True,dac="wave",
                               wave_effect=None if effect==8 else effect,watch_frames=(2470,2544))
            pcm = np.fromfile(out/"audio.pcm","<i2")[::2].astype(float)
            with (out/"dac.csv").open(newline="") as stream:
                rows = list(csv.DictReader(stream))
        finally:
            if out.exists():
                shutil.rmtree(out)
        levels = [(r["address"],r["value"]) for r in rows if r["pc"] in ("5da5","5da8")]
        assert levels == [("0042","1f"),("0044","02")]
        writes = [r for r in rows if "5e42" <= r["pc"] <= "5ed5"]
        assert [int(r["address"],16) for r in writes] == [0x4e,*range(0x60,0x80),0x4e,0x4e]*count
        clocks = np.array([(int(r["frame"])-1)*82287+int(r["cycle"]) for r in writes])
        dac = clocks.reshape(count,35)[:,[0,33,34]]
        assert np.median(np.diff(dac[:,0])) == 21503
        assert np.array_equal(np.median(np.diff(dac),axis=0),[680,626])
        start = base+offsets[effect-1]
        assert unpack_from("<I",rom,start)[0] == 32*count
        converted = np.frombuffer(rom,"i1",32*count,start+4).reshape(count,32)
        assert converted.min()>-128 and converted.max()<127
        waves = [(stamp/82287,bytes(int(r["value"],16) for r in writes[i*35:i*35+35]))
                 for i,stamp in enumerate(dac[:,0])]
        unsigned = converted.ravel().view("u1")^128
        for i in range(count):
            check_wave(unsigned,32*i,waves,i)
        # Compare the interior refills. The first inherits the CPU's R8
        # and the last stops the channel. Both wavetable periods are 0278h.
        # Five PCM samples cover the initial wave write and output latency.
        times = dac[1:-1,:1]*738/82287+np.arange(32)*44100*631/4915200+5
        observed = pcm[np.rint(times).astype(int)]
        score = np.corrcoef(converted[1:-1].ravel(),observed.ravel())[0,1]
        # Both recordings use the same interior refill indices. Report
        # levels relative to digital full scale in each format.
        level = np.sqrt(np.mean((converted[1:-1].astype(float)/128)**2))
        source = np.sqrt(np.mean((observed/32768)**2))
        print("Wave effect",effect,count,"refills, PCM correlation",round(score,4),
              "RMS cartridge / GBA",round(source,5),round(level,5),
              "GBA peak",int(np.max(np.abs(converted.astype(int)))))
        if effect in (8,19):
            assert .15 < level < .17
        assert score > minimum, (effect,score)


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
                for index in range(len(waves)):
                    check_wave(pcm,32*index,waves,index)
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
                check_menu_pcm(bursts[len(playback)][2],data)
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


def check_music_fifo(rom,base,number,phases,blocks,start,end):
    """Reconstruct two loops on the sample clock, before mGBA resampling."""
    # main.c renders before VBlank. The DMA bank follows the voice
    # cursors by one refresh in the libretro probe.
    fifo = np.frombuffer(b"".join(blocks[f+1] for f in range(start,end)),"i1")
    ticks = np.arange(len(fifo),dtype=np.int64)*924*200//2**24
    wave = np.frombuffer(rom,"i1",32,base+128)
    env = np.frombuffer(rom,"u1",32,base+160).astype(np.int64)
    mix = np.zeros(len(fifo),dtype=np.int64)
    for voice in range(2):
        offset = unpack_from("<I",rom,base+4*(19+number+6*voice))[0]
        notes = []
        while True:
            step,packed = unpack_from("<II",rom,base+offset)
            if not packed:
                break
            notes.append((step,packed&255,packed>>8))
            offset += 8
        steps,gains,durations = np.array(notes).T
        boundaries = np.r_[0,np.cumsum(durations)*5]
        if not voice:
            loop = boundaries[-1]
        local = ticks%loop
        note = np.searchsorted(boundaries,local,side="right")-1
        elapsed = local-boundaries[note]
        # A note starts muted. Only four of every five timer events
        # advance the envelope. A rest also freezes the oscillator.
        index = elapsed-elapsed//5
        step = np.r_[steps,0][note]
        gain = np.r_[gains,0][note]
        level = np.where((index>0)&(step!=0),env[np.clip(index-1,0,31)]*gain//510,0)
        phase = phases[voice][start-1][0]+np.cumsum(step)-step
        mix += wave[(phase>>27)&31]*level
    total = 3*mix+np.r_[0,mix[:-1]]
    expected = np.sign(total)*((abs(total)+8)//16)
    diff = np.flatnonzero(fifo!=expected)
    assert not len(diff), (number,len(diff),diff[:10],fifo[diff[:10]],expected[diff[:10]])
    first = np.flatnonzero(fifo)[0]
    assert first == (92 if number==1 else 91), (number,first)
    rate = round(2**24/924)
    high = [music_bands(samples[6*304:],rate)[2] for samples in (mix,fifo)]
    print("BGM",number,"FIFO B",len(fifo),"samples matched, first nonzero",first,
          "5500-8800 Hz raw and filtered",np.round(high,4))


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
    blocks = {}
    voices = [[],[]]
    previous = [None,None]
    levels = [{},{}]

    def observe(frame, memory):
        base = memory[0x02000000]
        bank = ctypes.c_uint32.from_address(base+672).value ^ 1
        blocks[frame+1668] = ctypes.string_at(base+784+336*bank,304)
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
                span = first_frame,actual[-1][0]
            else:
                assert span == (first_frame,actual[-1][0])
        check_music_fifo(rom,base,number,phases,blocks,*span)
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
    check_scene_scores(rom,base,offsets)
    check_wave_output(rom,base,offsets)


def check_ending_loops(rows,notes):
    """Compare four complete repeats separately from the title transition."""
    for voice,(start,count) in enumerate(((0x5635,48),(0x56c8,38))):
        address = 0x16a + 2*voice
        writes = []
        for i,row in enumerate(rows):
            if int(row["address"],16) != address:
                continue
            ptr = int(row["value"]+rows[i+1]["value"],16)
            if start <= ptr <= start+3*count:
                writes.append((int(row["frame"])-1668,ptr-start))
        # The cartridge writes the terminator before resetting each part.
        # The GBA cursor advances directly to the first audible note.
        first = [f for f,d in writes if d == 0]
        actual = [f for f,d in notes[voice] if d == 0]
        assert len(first) == len(actual) == 5, (voice,first,actual)
        assert np.array_equal(np.diff(first),[404,408,407,409]), first
        assert np.array_equal(np.diff(actual),[394,394,395,394]), actual
        for cycle in range(4):
            ref = writes[cycle*(count+1):(cycle+1)*(count+1)]
            port = notes[voice][cycle*count:(cycle+1)*count]
            assert [d for _,d in ref] == list(range(0,3*(count+1),3))
            assert [d for _,d in port] == list(range(0,8*count,8))
            gaps = [(f-first[cycle])-(g-actual[cycle]) for (f,_),(g,_) in zip(ref[:-1],port,strict=True)]
            assert max(map(abs,gaps)) <= 16, (voice,cycle,gaps)
            if not cycle:
                i = next(i for i,d in enumerate(gaps) if d)
                print("Ending part",voice,"first different note",i+1,ref[i][0],port[i][0])
        print("Ending part",voice,"repeat intervals",np.diff(first),np.diff(actual))


def check_scene_scores(rom,base,offsets):
    """Compare both score starts outside Sound Test, including delayed starts."""
    code = ["5 input B","25 input","5 input D","25 input"]*3+["1820 input"]
    ending = ["5 input R","25 input","5 input B","25 input"]*3+["1820 input"]
    over = (replay_cart.HERE/"game-over.txt").read_text().splitlines()
    intro = ["1650 input"]
    for name,cart,gba,order in (
            ("intro",intro,intro,[1]),
            ("ending",code,SKIP+ending,[1,5,1]),
            ("game-over",over,SKIP+batman_tape("game-over"),[1,2,6])):
        out = replay_cart.ROOT/"build/batman-robin"/uuid4().hex
        try:
            tape = [" ".join([n,"input",*k]) for n,_,*k in map(str.split,cart)]
            replay_cart.replay(tape,out,scores=True,license_card=name=="intro")
            with (out/"scores.csv").open(newline="") as stream:
                rows = list(csv.DictReader(stream))
        finally:
            if out.exists():
                shutil.rmtree(out)
        # 20:5BBA and 5C4A store the initial pointers for each part.
        starts = {(0x5245,0x52bd):1,(0x5374,0x53d7):2,
                  (0x5635,0x56c8):5,(0x5452,0x5476):6}
        parts = [[],[]]
        for i,row in enumerate(rows):
            if row["pc"] not in ("5bba","5c4a") or row["address"] not in ("016a","016c"):
                continue
            voice = int(row["pc"]=="5c4a")
            parts[voice].append((int(row["frame"])-(1513 if name=="intro" else 1668),
                                 int(row["value"]+rows[i+1]["value"],16)))
        source = []
        for (f,a),(g,b) in zip(*parts,strict=True):
            assert abs(f-g)<=1
            source.append((f,starts[a,b]))
        actual = []
        notes = [[],[]]
        previous = None
        def observe(frame,memory):
            nonlocal previous
            addr = memory[0x02000000]
            song,delay = unpack_from("<II",ctypes.string_at(addr+684,8))
            ptr = tuple(ctypes.c_uint32.from_address(addr+p).value for p in (700,728))
            if song and not delay and ptr != previous:
                first = tuple(0x08000000+base+offsets[19+song+6*v]+8 for v in range(2))
                if name == "ending" and song == 5:
                    for v in range(2):
                        if previous is None or ptr[v] != previous[v]:
                            notes[v].append((frame,ptr[v]-first[v]))
                if ptr == first:
                    actual.append((frame,song))
            previous = ptr
        mgba.run(rom,gba,probe=observe)
        if name == "ending":
            check_ending_loops(rows,notes)
        def changes(seq):
            return [(f,s) for i,(f,s) in enumerate(seq) if not i or s!=seq[i-1][1]]
        assert [s for _,s in changes(source)] == order
        for (f,s),(g,t) in zip(changes(source),changes(actual),strict=True):
            assert s==t and abs(f-g)<=1, (name,source,actual)
        print(name,"score starts, cartridge",source,"GBA",actual)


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

    # Pause after both FIFOs become audible on the first throw. The DMA
    # bank already queued when Start is sampled takes one refresh to drain.
    prefix = SKIP+batman_tape("jump")[:17]+["6 input R","44 input"]
    def pause_trace(tail):
        state = {}
        def observe(frame,memory):
            if frame < 825:
                return
            base = memory[0x02000000]
            bank = ctypes.c_uint32.from_address(base+672).value ^ 1
            state[frame] = (ctypes.string_at(base+684,92),
                            ctypes.string_at(base+336*bank,304),
                            ctypes.string_at(base+784+336*bank,304))
        mgba.run(rom,prefix+tail,probe=observe)
        return state
    control = pause_trace(["46 input"])
    paused = pause_trace(["6 input START","30 input","6 input START","40 input"])
    assert paused[825] == control[825] and all(map(any,control[825][1:]))
    for f in range(827,862):
        assert paused[f] == (control[825][0],bytes(304),bytes(304)), f
    assert paused[862][1:] == (bytes(304),bytes(304))
    for f in range(863,908):
        assert paused[f] == control[f-36], f
    print("Both FIFOs silent for 36 refreshes and matched uninterrupted playback on resume")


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
                assert length == 56246 and np.all(pcm[-6:] == 128)
                assert abs(pcm.mean()-128) < .2
                assert np.count_nonzero((pcm == 0) | (pcm == 255)) == 2
                # After the cartridge accumulator recovers, the two
                # decoders agree until the next asset at 06A2A8.
                source = np.frombuffer(data,"u1").astype(int)
                assert np.array_equal(source[16978:56240],pcm[16978:min(len(data),56240)])
                assert np.count_nonzero(np.diff(source[:16978]) !=
                                        np.diff(pcm[:16978].astype(int))) == 23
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
