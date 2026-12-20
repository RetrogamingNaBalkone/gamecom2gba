#include "../palette.h"
#include <stdint.h>

extern const uint8_t assets[];
#define MMIO16(address) (*(volatile uint16_t *)(address))
#define DISPLAY MMIO16(0x04000000)
#define VCOUNT MMIO16(0x04000006)
#define KEYS MMIO16(0x04000130)

enum { A=1, B=2, START=8, RIGHT=16, LEFT=32, UP=64, DOWN=128 };
enum { NOTICE, TITLE, STORY, STORY2, MENU, SELECT_FIGHTER, NOVICE, WARRIOR, MASTER, CHAMPION, ARENA, OPTIONS, PANEL, TOWER, KONTINUE, GAME_OVER, SCENES, VICTORY };
enum { SCREEN_BYTES=19200, FIGHTER_BYTES=256 };

static void upload(const void *src, unsigned address, unsigned bytes)
{
    volatile uint32_t *dma=(volatile uint32_t *)0x040000d4;
    dma[0]=(uintptr_t)src;
    dma[1]=address;
    dma[2]=0x84000000 | (bytes>>2);
}

static void vblank(void)
{
    while (VCOUNT>=160) {}
    while (VCOUNT<160) {}
}

static uint16_t shadow_oam[128][4] __attribute__((section(".ewram"),aligned(4)));
// Do not overwrite the tiles referenced by live OAM while building a new pose.
// Two fighters, two effects and blood each have at most twelve 32x32 blocks.
struct TileCopy { const uint8_t *source; unsigned address; };
static struct TileCopy copies[5*12] __attribute__((section(".ewram")));
static unsigned copy_count __attribute__((section(".ewram")));
static void publish_objects(void)
{
    for(unsigned i=0;i<copy_count;i++) upload(copies[i].source,copies[i].address,512);
    copy_count=0;
    upload(shadow_oam,0x07000000,sizeof shadow_oam);
}
static void object(int slot, int x, int y, int shape, int size, int tile)
{
    uint16_t *oam=shadow_oam[slot];
    oam[0]=(y&255)|(shape<<14);
    oam[1]=(x&511)|(size<<14);
    oam[2]=tile;
}

static void hide(int slot)
{
    shadow_oam[slot][0]=0x0200;
}

static int navigate(int fighter, int pressed)
{
    int first=fighter<5?0:fighter<9?5:9;
    int last=first==0?4:first==5?8:12;
    if ((pressed&LEFT) && fighter>first) return fighter-1;
    if ((pressed&RIGHT) && fighter<last) return fighter+1;
    if ((pressed&DOWN) && fighter<9) return fighter==0?5:fighter+4;
    if ((pressed&UP) && fighter>=5) return fighter>=9?fighter-4:fighter-5;
    return fighter;
}

// Compose BG1 off-screen. A hit can change both bars and the messages together.
static uint16_t fight_overlay[SCREEN_BYTES/2] __attribute__((section(".ewram"),aligned(4)));
static volatile uint16_t *overlay_pixels __attribute__((section(".ewram")));
#include "fight.h"
#include "menu.h"
#include "arena.h"
#include "cable.h"

// BG0 is rewritten while entering the arena, before the HUD reaches BG1.
// Keep the two case strips on BG3 throughout. Block 27 holds 13 rows of
// logo tiles and two edge tiles. Block 28 is the map, visible only outside WIN0.
static void setup_bezel(const uint8_t *picture)
{
    volatile uint16_t *map=(volatile uint16_t *)0x0600e000;
    unsigned base=0x0600d800;
    for(unsigned y=0;y<20;y++) {
        unsigned row=(y>=4 && y<16)?y-3:0;
        const uint8_t *source=picture+y*30*32;
        if(row || !y) {
            upload(source,base+row*128,64);
            upload(source+28*32,base+row*128+64,64);
        }
        for(unsigned x=0;x<2;x++) {
            map[y*32+x]=704+row*4+x;
            map[y*32+28+x]=704+row*4+2+x;
        }
        map[y*32+2]=704+52;
        map[y*32+27]=704+53;
    }
    upload(picture+2*32,base+52*32,32);
    upload(picture+27*32,base+53*32,32);
    MMIO16(0x0400000e)=(28<<8)|(2<<2);
    MMIO16(0x0400004a)=8;
}

void play(void)
{
    palette_start();
    palette_copy();
    MMIO16(0x05000000)=picker.color[4];
    MMIO16(0x04000008)=31<<8;
    const uint8_t *pictures=assets+32;
    MMIO16(0x04000084)=0x80;
    silence();
    struct Menu menu={0};
    menu.value[0]=2;
    menu.value[1]=menu.value[2]=menu.value[3]=1;
    // Give the paragraph twelve seconds at full contrast after the fade.
    enum { STORY_FADE=58, STORY_HOLD=12*60 };
    int scene=NOTICE, shown=-1, fighter=0, previous=0, age=0;
    struct Match match={0};
    struct Cable cable={0};
    struct Arena arena;
    struct Fighter model;
    int shown_fighter=-1;
    setup_overlay();
    setup_bezel(pictures);
    unsigned clock=0, phase=2194;
    MMIO16(0x04000108)=0;
    MMIO16(0x0400010a)=0x83;
    unsigned previous_time=MMIO16(0x04000108);
    int pending_oam=0, queued_keys=0, pending_overlay=0;
    copy_count=0;
    for(int i=0;i<128;i++) hide(i);
    for (;;) {
        vblank();
        if(pending_overlay) {
            upload(fight_overlay,0x06008c00,pending_overlay);
            pending_overlay=0;
        }
        if(pending_oam) publish_objects();
        unsigned time=MMIO16(0x04000108);
        phase+=((time-previous_time)&65535)*16;
        previous_time=time;
        // Timer 2 runs at 1/1024 CPU clock. One display period is 4389/16 ticks.
        unsigned ticks=phase/4389;
        phase-=ticks*4389;
        clock+=ticks;
        if(sample_end && MMIO16(0x04000104)>=sample_end) silence();
        unsigned before=picker.index;
        int keys=palette_keys((~KEYS)&1023,PICK_NORMAL), pressed=keys&~previous;
        if (before!=picker.index) {
            palette_copy();
            MMIO16(0x05000000)=picker.color[4];
            MMIO16(0x05000228)=picker.color[1];
        }
        previous=keys;
        if (scene<MENU) {
            int duration=scene==NOTICE?230:scene==TITLE?312:scene==STORY?60:STORY_FADE+STORY_HOLD;
            if ((pressed&(A|START)) || age>=duration)
                scene=(pressed&(A|START))?MENU:scene+1;
        } else if (scene==MENU) {
            if (menu.search) {
                int connected=cable_exchange(&cable,LINK_HELLO);
                if(connected && (cable.received[1-cable.role]==LINK_HELLO ||
                   (cable.received[1-cable.role]&0xf000)==LINK_PICK)) {
                    scene=SELECT_FIGHTER; fighter=0; menu.search=0;
                } else if((pressed&B) || ++menu.search>=600) {
                    cable_close(&cable); menu.search=0;
                }
            } else {
                if ((pressed&LEFT) && menu.main>0) menu.main--;
                if ((pressed&RIGHT) && menu.main<2) menu.main++;
                if (pressed&(A|START)) {
                    if(menu.main==0) { scene=SELECT_FIGHTER; fighter=0; }
                    else if(menu.main==1) { cable_open(&cable); menu.search=1; }
                    else { scene=OPTIONS; menu.option=0; }
                }
            }
        } else if (scene==OPTIONS || scene==PANEL) {
            scene=options_input(&menu,scene,pressed);
        } else if (scene==SELECT_FIGHTER) {
            if(!cable.active || !cable.locked) fighter=navigate(fighter,pressed);
            if(cable.active) {
                if(pressed&A) cable.locked=1;
                unsigned pick=LINK_PICK|fighter|(cable.locked?16:0);
                if(cable_exchange(&cable,pick) && (cable.received[0]&0xf010)==(LINK_PICK|16) &&
                   (cable.received[1]&0xf010)==(LINK_PICK|16)) {
                    int p1=cable.received[0]&15,p2=cable.received[1]&15;
                    if(p1<13 && p2<13) {
                        match.wins=match.losses=match.round=match.floor=0;
                        match.timer=match.aggressor=match.blood=match.linked=1;
                        match.instant=match.low_damage=match.one_button=0;
                        cable.sequence=cable.previous[0]=cable.previous[1]=0;
                        init_round(&match,p1,p2);
                        scene=ARENA;
                    }
                }
            } else if(pressed&A) { scene=NOVICE; sound(13); }
            if(pressed&B) { if(cable.active) cable_close(&cable); scene=MENU; }
        } else if (scene==ARENA) {
            int second=0, edges=0;
            if(cable.active) {
                ticks=cable_inputs(&cable,keys,&keys,&pressed,&second,&edges);
                if(!ticks) pressed=0;
            }
            if(!cable.active) {
                queued_keys|=pressed;
                if(ticks) { pressed=queued_keys; queued_keys=0; }
            }
            for(unsigned step=0;step<ticks;step++) {
                match_tick(&match,keys,step?0:pressed,second,step?0:edges);
                if(match.frames==0) arena_init(&arena,(1+match.floor)%10);
                if(!match.paused) {
                    if(match.over) frame_defeat(&arena,&match);
                    else if(!match.impact) arena_follow(&arena,&match);
                }
            }
            arena_draw(&arena);
            draw_fighter(&match.player,0);
            draw_fighter(&match.cpu,ACTOR_SLOTS);
            draw_effects(&match);

            if(result_age(&match)>=132 && (match.wins>=2 || match.losses>=2) && ((pressed&A) || result_age(&match)>=200)) {
                if(cable.active) { cable.locked=0; scene=SELECT_FIGHTER; }
                else if(match.losses>=2) scene=KONTINUE;
                else if(++match.floor<match.floors) scene=TOWER;
                else scene=VICTORY;
            }
        } else if(scene==KONTINUE) {
            menu.countdown=clamp(9-age/66,0,9);
            if(pressed&(A|B|256|512|START)) scene=SELECT_FIGHTER;
            else if(age>=660) scene=GAME_OVER;
        } else if(scene==VICTORY) {
            if(age>=264) scene=TITLE;
        } else if(scene==GAME_OVER) {
            if(age>=140 || (pressed&(A|START))) scene=TITLE;
        } else if (scene==TOWER) {
            if(age>=145 || (pressed&A)) {
                match.wins=match.losses=match.round=0;
                init_round(&match,fighter,match.opponents[match.floor]);
                scene=ARENA;
            }
        } else {
            if (pressed&A) {
                match.wins=match.losses=match.round=0;
                match.linked=0;
                match.blood=menu.value[1];
                match.timer=menu.value[2];
                match.aggressor=menu.value[3];
                match.difficulty=menu.value[0];
                match.low_damage=menu.value[7];
                match.instant=menu.value[6];
                match.one_button=menu.value[5];
                tournament(&match,fighter,scene-NOVICE,clock);
                scene=TOWER;
            }
            if (scene!=TOWER && (pressed&LEFT) && scene>NOVICE) scene--;
            if ((pressed&RIGHT) && scene<CHAMPION) scene++;
            if (pressed&B) scene=SELECT_FIGHTER;
        }
        if(cable.active && cable.missing>180) { cable_close(&cable); menu.search=0; scene=MENU; }
        int changed=shown!=scene;
        if (changed) {
            copy_count=0;
            if(scene==TITLE) sound(24);
            if(scene==MENU) sound(0);
            if(scene==ARENA) {
                arena_init(&arena,(1+match.floor)%10);
                arena_draw(&arena);
            } else {
                if(shown==ARENA) menu_background();
                upload(pictures+(scene==VICTORY?GAME_OVER:scene)*SCREEN_BYTES,0x06000000,SCREEN_BYTES);
            }
            for (int i=0;i<128;i++) hide(i);
            if(scene==TOWER) tower(&match,fighter);
            if(scene==SELECT_FIGHTER) upload(pictures+SCENES*SCREEN_BYTES+13*FIGHTER_BYTES,0x06015c00,1024);
            MMIO16(0x04000040)=(20<<8)|220;
            MMIO16(0x04000044)=160;
            MMIO16(0x04000048)=scene==ARENA?0x17:0x13;
            MMIO16(0x05000228)=MMIO16(0x05000202);
            DISPLAY=scene==ARENA?0x3f40:0x3b40;
            shown=scene;
            shown_fighter=-1;
            age=0;
        }
        if(scene==TOWER) tower_player(&match,age);
        int stamp=overlay_stamp(&menu,scene,&match);
        if(changed || menu.stamp!=stamp) {
            overlay_pixels=scene==ARENA?fight_overlay:(volatile uint16_t *)0x06008c00;
            int bytes=scene==ARENA && !changed?overlay_bytes(menu.stamp,stamp):SCREEN_BYTES;
            paint_overlay(&menu,scene,&match,bytes);
            menu.stamp=stamp;
            if(scene==ARENA) {
                pending_overlay=bytes;
            }
        }
        if(scene==VICTORY) {
            int frame=clamp(age/18,0,7);
            if(frame!=shown_fighter) {
                const uint8_t *base=directories()+word(directories()+12);
                const uint8_t *record=base+frame*8;
                int cols=record[2],rows=record[3];
                upload(base+word(record+4),0x06010000,512*rows*cols);
                for(int i=0;i<rows*cols;i++)
                    object(i,20+record[0]+32*(i%cols),record[1]+32*(i/cols),0,2,i*16);
                for(int i=rows*cols;i<24;i++) hide(i);
                shown_fighter=frame;
            }
        }
        if(scene==ARENA) {
            if(!pending_overlay && (match.last_hp[0]!=match.player.hp || match.last_hp[1]!=match.cpu.hp))
                pending_overlay=4*30*32;
            hud(&match,pending_overlay!=0);
        }
        if(scene==STORY2) MMIO16(0x0500000e)=MMIO16(age<STORY_FADE?0x05000004:0x05000002);
        if(scene==TITLE && age>=184 && age-ticks<184) sound(25);
        if(scene==NOVICE && age==80) sound(23);
        if (scene==SELECT_FIGHTER) {
            if (shown_fighter!=fighter) {
                init_fighter(&model,fighter,20,1);
                model.y=136*16;
                upload(pictures+SCENES*SCREEN_BYTES+fighter*FIGHTER_BYTES,0x06015a00,256);
                object(44,65,118,1,1,720);
                object(45,97,118,1,1,724);
                int row=fighter<5?0:fighter<9?1:2;
                int col=row==0?fighter:row==1?fighter-5:fighter-9;
                object(46,20+(row==0?29:44)+28*col,row==0?4:row==1?38:71,2,3,736);
                shown_fighter=fighter;
            }
            for(unsigned step=0;step<ticks;step++) advance(&model);
            draw_fighter(&model,0);
        }
        unsigned line=VCOUNT;
        pending_oam=line<160 || line+2*copy_count>=225;
        if(!pending_oam) publish_objects();
        age+=(int)ticks;
    }
}
