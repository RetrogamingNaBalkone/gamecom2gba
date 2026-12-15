"""Compare the native timer to each delivered cartridge IRQ, without editing ROM or RAM."""
import os
import subprocess
from shutil import rmtree
from uuid import uuid4

import replay_cart as cart
from arm_probe import run_probe
from check_exit import route

HEADER = cart.ROOT/"gba/batman-robin/cart_timer.h"

# In the disposable Tigerbyte build run a second, independent state machine.
# 2142 is the BIOS return shared by all three cartridge timer vectors.
HOOK = r"""
    static CartTimer model;
    static unsigned active, pending, irqs, ticks, updates, dac, wraps, masked, wave;
    static unsigned due, table, pcm, previous_room, samples, ready;
    if (at == 0x44b6 && rb(c,0x26)==0x20 && !active) {
        model = cart_timer_init(rb(c,0x112), rb(c,0xb4));
        active = 1;
        fprintf(stderr,"init %u %u\n",model.value,model.b4);
    }
    if (active) {
        if (at==0x60aa && rb(c,0x27)==0x2a)
            fprintf(stderr,"continue %u %u\n",model.value,model.b4);
        if (at==0x56c8 && rb(c,0x26)==5) {
            cart_timer_bios_pcm(&model);
            samples = 0;
        }
        if (at==0x58d1 && rb(c,0x26)==0x20) {
            cart_timer_mode(&model,CART_PCM);
            samples = 0;
        }
        if (at==0x5da2 && rb(c,0x26)==0x20) cart_timer_mode(&model,CART_WAVE);
        if (at==0x2118) cart_timer_bios_restore(&model);
        if ((at==0x5917 || at==0x5dcd) && rb(c,0x26)==0x20)
            cart_timer_mode(&model,CART_NORMAL);
        if (at==0x213e) {
            unsigned vector = rw(c,0x102);
            pcm = vector==0x5755 || vector==0x357f;
            unsigned period = pcm ? CART_PCM : vector==0x5e33 ? CART_WAVE : CART_NORMAL;
            if (model.period!=period || ready) {
                fprintf(stderr,"mode %04x %u ready %u\n",vector,model.period,ready); exit(2);
            }
            ++pending;
            wave += vector==0x5e33;
            model.flags = rb(c,0xa8);
            ready = pcm && cart_timer_dac_ready(&model);
            due += pcm ? 0 : cart_timer_irq(&model);
            ++irqs;
        }
        if (pending && (at==0x57a1 || at==0x35cb)) {
            if (!ready) exit(4);
            ready = 0;
            due += cart_timer_sample(&model);
            ++dac;
            if (++samples==5840) fprintf(stderr,"cue %u %u\n",model.value,model.b4);
        }
        if (pending && (at==0x580a || at==0x3632) && (rb(c,0xa8)&0x90)) ++masked;
        if (pending && (at==0x5819 || at==0x3641)) { ++ticks; wraps += !rb(c,0x112); }
        if (pending && (at==0x5820 || at==0x3648)) ++table;
        // 57D6 enables nested interrupts. Compare on the outer return.
        if (pending && at==0x2142 && !--pending) {
            if (model.value!=rb(c,0x112) || model.b4!=rb(c,0xb4) || table!=due ||
                (pcm && (model.ac!=rb(c,0xac) || model.ad!=rb(c,0xad)))) {
                fprintf(stderr,"IRQ %u expected %u/%u %u/%u table %u, got %u/%u %u/%u table %u\n",
                    irqs,model.value,model.b4,model.ac,model.ad,due,
                    rb(c,0x112),rb(c,0xb4),rb(c,0xac),rb(c,0xad),table); exit(3);
            }

            updates += table;
            table = due = 0;
            if (previous_room!=rb(c,0xc8)) {
                previous_room=rb(c,0xc8);
                fprintf(stderr,"room %u %u %u\n",previous_room,model.value,model.b4);
            }
            if (!(irqs%10000))
                fprintf(stderr,"checked %u %u %u %u %u %u %u\n",irqs,ticks,updates,dac,wraps,masked,wave);
        }
    }
"""


def instrument(code):
    anchor = "uint16_t at = c->pc;"
    assert code.count(anchor)==1
    return f'#include <stdio.h>\n#include <stdlib.h>\n#include "{HEADER.as_posix()}"\n'+code.replace(anchor,anchor+HOOK)


def compare(stage):
    exe,bios,game = cart.prepare_capture(stage,False,instrument)
    env = {k:v for k,v in os.environ.items() if not k.startswith("INDY_")}
    def run(label,steps):
        lines = [" ".join([n,"input",*keys]) for n,_,*keys in (line.split() for line in steps)]
        tape,_ = cart.decode_tape(cart.BOOT+lines+["1 view"])
        result = subprocess.run([exe,*bios,game,"-","-","-"],input=tape,env=env,capture_output=True)
        log = result.stderr.decode().splitlines()
        assert result.returncode==0, log[-5:]
        checks = [line for line in log if line.startswith("checked ")]
        marks = [line for line in log if line.startswith(("init ","room ","continue "))]
        print(label,marks,checks[-1],"full cues",sum(l.startswith("cue ") for l in log),flush=True)
        assert marks[0]=="init 183 10"
        assert any(l.startswith("cue ") for l in log)
        _,ticks,updates,dac,wraps,masked,wave = map(int,checks[-1].split()[1:])
        assert ticks and updates and dac and wraps
        if label=="pause":
            assert masked
        if label=="again":
            assert wave
        return marks

    pause = (cart.HERE/"pause.txt").read_text().splitlines()
    run("pause",pause+["500 input"])
    again = (cart.HERE/"again.txt").read_text().splitlines()
    marks = run("again",again)
    assert any(l.startswith("continue ") for l in marks)
    marks = run("tunnel",route(False))
    assert any(l.startswith("room 1 ") for l in marks)


if __name__=="__main__":
    stage = cart.ROOT/"build/batman-robin"/uuid4().hex
    stage.mkdir(parents=True)
    try:
        run_probe(stage,(cart.HERE/"timer_probe.c").read_text())
        compare(stage)
    finally:
        rmtree(stage)
