#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include "cpu/sm8521.h"
#include "sys/gcbus.h"
#include "sys/ppu.h"
#include "draw.h"
static gcbus_t bus;
static sm8521_t cpu;
static uint8_t lcd[32000], objects[48][512];
static int projection;
static unsigned written[128];
static int xs[128],ys[128],tiles[128],flips[128];
uint8_t re2_progress[0x29c];
int re2_project_x(unsigned area,unsigned cam,int x,unsigned from,unsigned to) {
    return projection;
}
int re2_video_obj_tiles(unsigned first,const uint8_t *source,unsigned count) {
    memcpy(objects[first/16],source,count*32);
    return 1;
}
void re2_video_sprite(unsigned slot,int x,int y,unsigned first,unsigned shape,unsigned size,unsigned flip) {
    written[slot]=1; xs[slot]=x; ys[slot]=y; tiles[slot]=first/16; flips[slot]=flip;
}
__declspec(dllexport) int boot(const uint8_t *rom,const uint8_t *internal,const uint8_t *external) {
    gcbus_init(&bus);
    gcbus_load_cart_mem(&bus,rom,GC_CART_SIZE);
    memcpy(bus.irom,internal,GC_IROM_SIZE);
    memcpy(bus.krom,external,GC_KROM_SIZE);
    return 1;
}
static void setup(unsigned shade,unsigned area,unsigned cam) {
    memset(bus.ram,0,sizeof bus.ram);
    memset(bus.ram+0xa000,shade?0:255,0x4000);
    sm8521_init(&cpu,gcbus_read,gcbus_write,&bus);
    bus.ram[0x17]=0x40; bus.ram[0x19]=0x40;
    bus.ram[0x1c]=0x0f;
    bus.ram[0x1d]=0xee;
    bus.ram[0x0fee]=0x02;
    bus.ram[0x0fef]=0x00;
    bus.ram[0x25]=2; bus.ram[0x26]=0x20; bus.ram[0x27]=0x21; bus.ram[0x28]=0x25;
    bus.ram[0x30]=0xb0;
    bus.ram[0x208]=area; bus.ram[0x209]=cam;
    bus.ram[0xc0]=0;
}
static int run(uint8_t *out) {
    for (int i=0;i<12000;++i) {
        if (cpu.pc==0x0200) {
            bus.ram[0x30]|=0x40; gc_render_shades(&bus,lcd);
            memcpy(out,lcd,sizeof lcd);
            return 0;
        }
        sm8521_step(&cpu);
        if(cpu.trapped) return -(int)cpu.trap_pc;
        cpu.halted=0;
    }
    return -(int)cpu.pc;
}
__declspec(dllexport) int original(unsigned kind,unsigned lane,unsigned action,unsigned frame,unsigned x,unsigned y,unsigned shade,uint8_t *out) {
    setup(shade,0,13);
    cpu.pc=0x6698;
    bus.ram[0x217]=kind; bus.ram[0x218]=0x20|lane;
    bus.ram[0x219]=x; bus.ram[0x21a]=y;
    bus.ram[0x21b]=action; bus.ram[0x21c]=frame; bus.ram[0x21d]=100;
    return run(out);
}
__declspec(dllexport) void native(const uint8_t *assets,unsigned kind,unsigned lane,unsigned action,unsigned frame,unsigned x,unsigned y,unsigned shade,uint8_t *out) {
    static const uint8_t shades[]={0,4,2,1,0};
    data=assets;
    struct Re2Actor a={kind,2,lane,action,frame,(int)x,(int)y,100,0,0};
    memset(out,shade,32000);
    memset(written,0,sizeof written);
    memset(cache,0,sizeof cache);
    tile_slots=0;
    ++paint_id;
    draw_actor(&a);
    for(int i=tile_slots-1;i>=0;--i) for(int v=0;v<32;++v) for(int u=0;u<32;++u) {
        int dx=u+xs[i],dy=v+ys[i];
        if((unsigned)dx>=200 || (unsigned)dy>=160) continue;
        int sx=flips[i]?31-u:u;
        unsigned pixel=(objects[tiles[i]][32*(4*(v/8)+sx/8)+4*(v%8)+sx%8/2]>>(4*(sx&1)))&15;
        if (pixel) out[dy*200+dx]=shades[pixel];
    }
}
