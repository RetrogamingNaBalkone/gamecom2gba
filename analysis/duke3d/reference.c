/* Headless reference capture. Link with the globally installed Tigerbyte sources.
 * Input rows on stdin: frames, active-low IN0, IN1, IN2 (hex), touch column/row.
 * Output: final LCD as PGM on stdout, machine state on stderr.
 */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <ctype.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
#include "sys/gcsystem.h"
#include "sys/ppu.h"

static gcsystem_t machine;
static int frame_number;

static void clear_visible_enemies(unsigned lane,unsigned depth) {
    const uint8_t *r=machine.bus.ram;
    for (unsigned f=0;f<1800;f++) {
        int target=-1,nearest=5;
        for (int a=0x224;a<0x2fc && r[a]!=255;a+=12) {
            int distance=(int)r[a+2]-(int)depth;
            if (r[a]!=r[0xd8] || r[a+1]!=lane || distance<=0 || distance>=nearest) continue;
            if (!(r[0xc8]&0x30) && distance!=1) continue;
            nearest=distance;
            target=a;
        }
        if (target<0) break;
        unsigned x=r[target+6],side=x<50 ? 0xfd : x>150 ? 0xfe : 0xff;
        gcbus_set_buttons(&machine.bus,side==0xff ? 0x7f : 0xff,side,0xff);
        gcsystem_run_frame(&machine);
        frame_number++;
    }
}

/* Replay one-cell inputs against the cartridge. Stop holding the direction
   as soon as its movement handler updates the player's coordinates. */
static int play_route(const char *route) {
    uint8_t *r=machine.bus.ram;
    for (const char *p=route; *p;) {
        int key=*p++;
        if (isspace(key)) continue;
        char *end;
        long count=strtol(p,&end,10);
        if (end==p) count=1;
        p=end;
        unsigned direction=key=='F' ? 0xfe : key=='D' ? 0xfd : key=='L' ? 0xfb :
                           key=='R' ? 0xf7 : key=='B' ? 0xfe : 0;
        if ((!direction && key!='W' && key!='A') || count<=0 || count>2000) return 0;
        if (key=='W' || key=='A') {
            gcbus_set_buttons(&machine.bus,key=='A' ? 0x7f : 0xff,0xff,0xff);
            for (long i=0;i<count;i++) { gcsystem_run_frame(&machine); frame_number++; }
        } else for (long i=0,misses=0;i<count;i++) {
            unsigned room=r[0xc2],lane=r[0xc4],depth=r[0xc6];
            clear_visible_enemies(lane,depth);
            gcbus_set_buttons(&machine.bus,direction,0xff,key=='B' ? 0xfd : 0xff);
            for (int f=0;f<(key=='B' ? 16 : 100);f++) {
                gcsystem_run_frame(&machine); frame_number++;
                if (room!=r[0xc2] || lane!=r[0xc4] || depth!=r[0xc6]) break;
            }
            gcbus_set_buttons(&machine.bus,0xff,0xff,0xff);
            int settle=key=='B' || room!=r[0xc2] ? 80 : 14;
            for (int f=0;f<settle;f++) { gcsystem_run_frame(&machine); frame_number++; }
            if (key!='B' && room==r[0xc2] && lane==r[0xc4] && depth==r[0xc6]) {
                for (unsigned a=0x224;a<0x2fc && r[a]!=0xff;a+=12) {
                    if (r[a]!=r[0xd8] || r[a+2]!=depth+1) continue;
                    unsigned x=r[a+6],side=x<75 ? 0xfd : x>125 ? 0xfe : 0xff;
                    gcbus_set_buttons(&machine.bus,side==0xff ? 0x7f : 0xff,side,0xff);
                    for (int f=0;f<350 && r[a]==r[0xd8];f++) {
                        gcsystem_run_frame(&machine); frame_number++;
                    }
                    break;
                }
                if (++misses<4) i--;
                else break;
            } else misses=0;
        }
        unsigned actors=0;
        for (int i=0x224;i<0x2fc && r[i]!=0xff;i+=12) actors+=r[i]==r[0xd8];
        fprintf(stderr,"route %c%ld stage=%02x room=%u lane=%u depth=%u actors=%u frags=%u\n",
                key,count,r[0xc0],r[0xc2],r[0xc4],r[0xc6],actors,r[0x21f]+10*r[0x220]);
        if (machine.cpu.trapped) return 0;
    }
    return 1;
}

static uint8_t trace_read(void *context, uint16_t address) {
    uint8_t value = gcbus_read(context, address);
    if (address >= 0x8000 && address < 0xa000)
        fprintf(stderr, "%d read pc=%04x bank=%02x addr=%04x value=%02x\n",
            frame_number, machine.cpu.pc, machine.bus.ram[0x28], address, value);
    return value;
}

static void combat_write(void *context, uint16_t address, uint8_t value) {
    const uint8_t *r = machine.bus.ram;
    if (address==0x34 && value==0x81 && r[0x38]==199 && r[0x37]==159)
        fprintf(stderr,"screen frame=%d pc=%04x pages=%02x pal=%02x\n",
                frame_number,machine.cpu.pc,r[0x3d],r[0x3b]);
    if (address==0x208 && r[0x27]==0x22 && machine.cpu.pc==0x6c04) {
        unsigned actor=(unsigned)r[0xe4]*256+r[0xe5];
        if (actor>=0x224 && actor<0x2fc)
            fprintf(stderr,"attack frame=%d actor=%04x type=%u x=%u depth=%u health=%u armor=%u\n",
                frame_number,actor,r[actor+3]>>5,r[actor+10]*256+r[actor+11],r[actor+2],
                100*r[0x20a]+10*r[0x209]+value,
                100*r[0x21e]+10*r[0x21d]+r[0x21c]);
    }
    gcbus_write(context,address,value);
}

static void trace_write(void *context, uint16_t address, uint8_t value) {
    const uint8_t *r = machine.bus.ram;
    if (machine.cpu.pc==0x70c2 && r[0x27]==0x22 && getenv("GAMECOM_TRACE_ACTORS"))
        fprintf(stderr,"spawn %d %04x room=%02x lane=%d depth=%d rng=%02x%02x last=%02x\n",
                frame_number,address,value,r[0xe2],r[0xe1],r[0xd2],r[0xd3],r[0xd1]);
    if (address == 0x34 && (value & 0x80)) {
        fprintf(stderr, "%d blit %02x bank=%02x src=%d,%d size=%d,%d dst=%d,%d pal=%02x\n",
            frame_number, value, r[0x3c], r[0x36], r[0x35], r[0x38]+1, r[0x37]+1,
            r[0x3a], r[0x39], r[0x3b]);
    }
    combat_write(context, address, value);
}

int main(int argc, char **argv) {
    if (argc != 4 || !(argv[1][0] && argv[2][0] && argv[3][0])) return 2;
    gcsystem_init(&machine);
    if (gcsystem_load_internal(&machine, argv[1]) ||
        gcsystem_load_external(&machine, argv[2]) ||
        gcsystem_load_cart(&machine, argv[3])) return 1;
    gcsystem_reset(&machine);
    const char *nvram=getenv("GAMECOM_LOAD_NVRAM");
    const char *restore=getenv("GAMECOM_LOAD_NVRAM_FRAME");
    int restore_frame=restore ? atoi(restore) : 0;
    const char *trace = getenv("GAMECOM_TRACE_FRAME");
    const char *walk = getenv("GAMECOM_TRACE_WALK");
    int walk_start = walk ? atoi(walk) : -1;
    const char *combat = getenv("GAMECOM_TRACE_COMBAT");
    int combat_start = combat ? atoi(combat) : -1;
    const char *motion = getenv("GAMECOM_TRACE_ACTOR_MOTION");
    int motion_start = motion ? atoi(motion) : -1;
    int frames, col, row, read;
    unsigned in0, in1, in2;
    while ((read = scanf("%d%x%x%x%d%d", &frames, &in0, &in1, &in2, &col, &row)) == 6) {
        if (frames < 0 || in0 > 255 || in1 > 255 || in2 > 255 ||
            col < -1 || col > 12 || row < 0 || row > 9) return 2;
        gcbus_set_buttons(&machine.bus, in0, in1, in2);
        for (int c = 0; c < 13; c++)
            gcbus_set_touch(&machine.bus, c, c == col ? 1u << row : 0);
        for (int f = 0; f < frames; f++) {
            if (nvram && frame_number==restore_frame) {
                FILE *file=fopen(nvram,"rb");
                if (!file) return 1;
                int valid=fread(machine.bus.ram+0xe000,1,8192,file)==8192 && fgetc(file)==EOF;
                fclose(file);
                if (!valid) return 2;
            }
            if (frame_number == combat_start && machine.cpu.wr != trace_write)
                machine.cpu.wr = combat_write;
            if (trace && frame_number == atoi(trace)) machine.cpu.wr = trace_write;
            if (trace && frame_number == atoi(trace) && getenv("GAMECOM_TRACE_READS"))
                machine.cpu.rd = trace_read;
            unsigned old_lane = machine.bus.ram[0xc4], old_depth = machine.bus.ram[0xc6];
            gcsystem_run_frame(&machine);
            if (motion_start>=0 && frame_number>=motion_start) {
                for (unsigned p=0x224;p<0x2fc && machine.bus.ram[p]!=0xff;p+=12) {
                    const uint8_t *actor=machine.bus.ram+p;
                    if (actor[0]!=machine.bus.ram[0xd8]) continue;
                    fprintf(stderr,"motion %d %u %u %u %u %u %u\n",frame_number,(p-0x224)/12,
                            actor[3]&31,actor[4],actor[10]*256+actor[11],actor[2],actor[8]);
                }
            }
            if (walk_start >= 0 && frame_number >= walk_start &&
                (old_lane != machine.bus.ram[0xc4] || old_depth != machine.bus.ram[0xc6]))
                fprintf(stderr, "walk %d %u %u\n", frame_number,
                    machine.bus.ram[0xc4], machine.bus.ram[0xc6]);
            frame_number++;
            if (machine.cpu.trapped) return 1;
        }
    }
    if (read != EOF) return 2;
    const char *route=getenv("GAMECOM_ROUTE");
    if (route && !play_route(route)) return 2;
    nvram=getenv("GAMECOM_SAVE_NVRAM");
    if (nvram) {
        FILE *file=fopen(nvram,"wb");
        if (!file) return 1;
        int valid=fwrite(machine.bus.ram+0xe000,1,8192,file)==8192;
        if (fclose(file)!=0 || !valid) return 1;
    }
    if (getenv("GAMECOM_TRACE_ACTORS")) {
        for (int p=0x224; p<0x2fc && machine.bus.ram[p]!=0xff; p+=12) {
            fprintf(stderr,"actor %d",(p-0x224)/12);
            for (int i=0; i<12; i++) fprintf(stderr," %02x",machine.bus.ram[p+i]);
            fputc('\n',stderr);
        }
    }
    if (getenv("GAMECOM_TRACE_ITEMS")) {
        fprintf(stderr,"inventory room=%u lane=%u depth=%u key=%u armor=%u items=",
            machine.bus.ram[0xc2],machine.bus.ram[0xc4],machine.bus.ram[0xc6],
            !!(machine.bus.ram[0xdb]&0x20),machine.bus.ram[0x21e]);
        for (int p=0x300; p<0x364 && machine.bus.ram[p]!=0xff; p+=5)
            fputc(machine.bus.ram[p]==0xfe ? '1' : '0',stderr);
        const uint8_t *r=machine.bus.ram;
        fprintf(stderr," weapon=%u bullets=%u shells=%u rockets=%u\n",
                (r[0xc8]>>4)&3,100*r[0x20d]+10*r[0x20c]+r[0x20b],
                10*r[0x20f]+r[0x20e],10*r[0x211]+r[0x210]);
    }
    if (getenv("GAMECOM_TRACE_STATE")) {
        for (int offset = 0xb0; offset < 0x100; offset += 16) {
            fprintf(stderr, "%02x:", offset);
            for (int i = 0; i < 16; i++) fprintf(stderr, " %02x", machine.bus.ram[offset+i]);
            fprintf(stderr, "\n");
        }
    }
    fprintf(stderr, "PC=%04x MMU=%02x.%02x.%02x.%02x LCD=%02x\n", machine.cpu.pc,
        machine.bus.ram[0x25], machine.bus.ram[0x26], machine.bus.ram[0x27],
        machine.bus.ram[0x28], machine.bus.ram[0x30]);
    uint8_t pixels[GC_W * GC_H];
    gc_render_shades(&machine.bus, pixels);
    for (unsigned i = 0; i < sizeof pixels; i++) pixels[i] = pixels[i] * 63;
#ifdef _WIN32
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    printf("P5\n%d %d\n255\n", GC_W, GC_H);
    return fwrite(pixels, 1, sizeof pixels, stdout) == sizeof pixels ? 0 : 1;
}
