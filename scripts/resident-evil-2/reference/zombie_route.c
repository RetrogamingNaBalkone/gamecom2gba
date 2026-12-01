/* Ordinary-input cartridge host. A checkpoint avoids repeating the BIOS boot;
 * restores copy only a state reached by the cartridge itself. No RAM edits. */
#include "sys/gcsystem.h"
#include "sys/ppu.h"
#include <string.h>
static gcsystem_t machine,checkpoint;
static uint8_t shades[GC_W*GC_H];
static uint16_t watch[64][10];
static unsigned watch_count,period;
static uint32_t timing[1024][12];
static unsigned timing_count,timing_on,timing_base;
static uint32_t sound_timing[256][7];
static unsigned sound_count;
void zombie_timing_start(void){timing_count=sound_count=0;timing_on=1;timing_base=period;}
unsigned zombie_timing_count(void){return timing_count;}
const uint32_t *zombie_timing(void){return timing[0];}
unsigned zombie_sound_count(void){return sound_count;}
const uint32_t *zombie_sound_timing(void){return sound_timing[0];}
static void watch_write(void *ctx,uint16_t a,uint8_t v) {
    uint8_t *r=machine.bus.ram;
    if(timing_on && a==0xca && machine.cpu.pc==0x7136 && r[0x27]==0x21 && sound_count<256){
        uint32_t *t=sound_timing[sound_count++];
        t[0]=period-timing_base;t[1]=machine.bus.cur_cycle;t[2]=v+1;
        t[3]=r[0x21b];t[4]=r[0x21c];t[5]=r[0x224];t[6]=r[0x225];
    }
    if(timing_on && a==0xd7 && v==(unsigned)r[a]+1 && timing_count<1024){
        uint32_t *t=timing[timing_count++];
        t[0]=period-timing_base;t[1]=machine.bus.cur_cycle;t[2]=v;
        t[3]=r[0x112];t[4]=r[0x215];t[5]=r[0xa8]&1;t[6]=r[0xc0];
        t[7]=r[0x21c];t[8]=r[0x225];t[9]=r[0x21f];t[10]=r[0x228];t[11]=machine.bus.snd_dac_writes;
    }
    if(a==0xc5 && (v&8) && !(r[a]&8) && watch_count<64) {
        uint16_t *p=watch[watch_count++];
        p[0]=period;p[1]=machine.cpu.pc;p[2]=r[a];p[3]=v;
        p[4]=r[0x234];p[5]=r[0x219];p[6]=r[0x236];p[7]=r[0x21b];
        p[8]=r[0x27];p[9]=r[0x238];
    }
    gcbus_write(ctx,a,v);
}
unsigned zombie_watch_count(void){return watch_count;}
const uint16_t *zombie_watch(void){return watch[0];}
void zombie_nvram(const uint8_t *nv) {
    memcpy(machine.bus.ram+0xe000,nv,8192);
    gcsystem_reset(&machine);machine.cpu.wr=watch_write;
}
int zombie_boot(const char *inner,const char *outer,const char *cart) {
    gcsystem_init(&machine);
    if(gcsystem_load_internal(&machine,inner)||gcsystem_load_external(&machine,outer)||
       gcsystem_load_cart(&machine,cart))return 0;
    gcsystem_reset(&machine);machine.cpu.wr=watch_write;return 1;
}
const uint8_t *zombie_input(unsigned n,unsigned a,unsigned b,unsigned c,int column,int row) {
    gcbus_set_buttons(&machine.bus,a,b,c);
    for(int i=0;i<13;++i)gcbus_set_touch(&machine.bus,i,i==column?1u<<row:0);
    for(unsigned i=0;i<n;++i){gcsystem_run_frame(&machine);++period;if(machine.cpu.trapped)return 0;}
    return machine.bus.ram;
}
void zombie_checkpoint(void){checkpoint=machine;}
const uint8_t *zombie_restore(void){machine=checkpoint;watch_count=period=0;return machine.bus.ram;}
const uint8_t *zombie_picture(void){gc_render_shades(&machine.bus,shades);return shades;}
