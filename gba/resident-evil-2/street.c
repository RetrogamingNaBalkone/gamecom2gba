#include "street.h"
#include "video.h"
#include "audio.h"
#include "inventory.h"
#include "progress.h"
#include "campaign.h"
#include "special.h"
#include "encounter.h"
#include "combat.h"

#include "actor.h"

static struct Re2Actor player, foes[3];
static const uint8_t *data;
static unsigned camera, elapsed, fire_pressed, tile_slots, last_clock;
static unsigned enemy_delay[3];
static unsigned fresh_enemy_pose;
static unsigned armed, grabbed, pending_grab, player_delay, struck;
static unsigned escape_taps,escape_window,escape_pressed;
static unsigned random_calls;
static unsigned encounter_mask,encounter_byte;
static unsigned paint_id;
static const uint8_t *cache[48];
static unsigned last_used[48];
static const int lane_y[] = {155,123,97};
static struct {
    int x,sign;
    unsigned distance,error,span,remaining;
} walk_display;

static void snap_walk(void)
{
    walk_display.x=player.x;
    walk_display.remaining=0;
}

static void blend_walk(unsigned periods)
{
    int dx=player.x-walk_display.x;
    walk_display.sign=dx<0?-1:1;
    walk_display.distance=dx<0?-dx:dx;
    walk_display.span=walk_display.remaining=periods;
    walk_display.error=periods/2;
}

static int advance_walk_display(void)
{
    if (!walk_display.remaining) return 0;
    --walk_display.remaining;
    walk_display.error+=walk_display.distance;
    int before=walk_display.x;
    while (walk_display.error>=walk_display.span) {
        walk_display.error-=walk_display.span;
        walk_display.x+=walk_display.sign;
    }
    return before!=walk_display.x;
}

static uint32_t word(const void *address)
{
    return *(const uint32_t *)address;
}

static const uint8_t *sequence(const struct Re2Actor *actor)
{
    unsigned index=((actor->kind-1)*168+actor->action)*3+actor->depth;
    return data + word(data+word(data)+4*index);
}

#ifdef RE2_TRACE_WEAPON
/* Private diagnostic build only. A normal mGBA .ss0 retains this ring, so an
 * intermittent visual fault can be inspected together with its preceding input.
 * Packed fields avoid duplicating the actor/inventory signatures used by probes. */
static volatile struct {
    uint32_t magic[2],version,words,capacity,cursor,tick;
    uint32_t entries[128][16];
} weapon_trace __attribute__((section(".ewram"),aligned(4),used));
static unsigned trace_held,trace_pressed,trace_last_pose;

static void trace_weapon(unsigned event)
{
    unsigned id=re2_inventory_state.weapon;
    unsigned key=(player.action<<24)|(player.frame<<16)|(player.depth<<12)|
                 (player.facing<<8)|id;
    if (event==5 && trace_last_pose==key) return;
    trace_last_pose=key;
    const uint8_t *s=sequence(&player),*pose=0;
    if (s!=data && player.frame<word(s)) pose=data+word(s+8+8*player.frame);
    unsigned ready=(id==1?0x20:id==2?0x28:0x18)+player.facing;
    unsigned draw=(id==1?0x38:id==2?0x40:0x30)+player.facing;
    unsigned fire=(id==1?0x50:id==2?0x58:0x48)+player.facing;
    uint32_t fields[16]={
        weapon_trace.tick,event,trace_held|(trace_pressed<<16),
        re2_progress[0x268]|(id<<8)|(re2_inventory_state.magazine<<16)|
            (re2_inventory_state.reserve<<24),
        armed|(grabbed<<8)|(pending_grab<<16)|(struck<<24),
        player.kind|(player.depth<<8)|(player.facing<<16)|(player.health<<24),
        player.frame|(player.action<<16),(uint32_t)player.x,(uint32_t)player.y,
        (uint32_t)s,(uint32_t)pose,ready|(draw<<8)|(fire<<16),
        pose && pose[3] ? (uint32_t)(data+word(pose+8)) : 0,
        pose && pose[3]>1 ? (uint32_t)(data+word(pose+16)) : 0,
        re2_progress[0x208]|(re2_progress[0x209]<<8)|(re2_progress[0x239]<<16),
        *(volatile uint16_t *)0x04000108
    };
    unsigned slot=weapon_trace.cursor%128;
    for (unsigned i=0;i<16;++i) weapon_trace.entries[slot][i]=fields[i];
    ++weapon_trace.cursor;
}

static void trace_weapon_reset(void)
{
    weapon_trace.magic[0]=0x57324552; /* RE2WPN1\0 */
    weapon_trace.magic[1]=0x00314e50;
    weapon_trace.version=1;
    weapon_trace.words=16;
    weapon_trace.capacity=128;
    weapon_trace.cursor=weapon_trace.tick=0;
    trace_held=trace_pressed=0;
    trace_last_pose=~0u;
}
#define TRACE_WEAPON(event) trace_weapon(event)
#else
#define TRACE_WEAPON(event) ((void)0)
#endif

static const uint8_t *room_entry(void)
{
    unsigned area=re2_progress[0x208];
    if (area>=7) return 0;
    const uint8_t *directory=data+word(data+4+4*area);
    if (camera>=word(directory)) return 0;
    const uint8_t *planes=directory+4+12*camera;
    return word(planes)?planes:0;
}

static void load_room(void)
{
    const uint8_t *planes=room_entry();
    if (!planes) return;
    const uint8_t *atlas=data+word(data+32);
    re2_video_plane(atlas,data+word(planes),0);
    if (word(planes+4)) {
        re2_video_plane(atlas,data+word(planes+4),1);
    }
}

static void store_player(void);

static void load_foes(void)
{
    for (unsigned i=0;i<3;++i) {
        const uint8_t *p=re2_progress+0x217+9*i;
        foes[i]=(struct Re2Actor){p[0],p[1]>>4,p[1]&15,p[4],p[5],
                                 p[2],p[3],p[6],0,0};
        enemy_delay[i]=(p[0]==10 || p[0]==11)?p[8]+1:0;
    }
}

static void spawn(void)
{
    fresh_enemy_pose=0;
    struck=0;
    pending_grab=0;
    grabbed=escape_taps=escape_window=escape_pressed=0;
    re2_progress[0xc5]&=7;
    re2_progress[0xc6]=0;
    re2_progress[0xd2]=0;
    re2_progress[0xc3]&=0x1f;
    snap_walk();
    store_player();
    unsigned restored=re2_encounter_enter();
    const uint8_t *room=room_entry();
    const uint8_t *list=room?data+word(room+8):0;
    encounter_mask=0;
    if (list && list[0]!=255) {
        unsigned area=re2_progress[0x208],ordinal=0;
        /* 22:60C4 counts only nonempty encounter records. Area 5 is
         * the continuation of area 1's 76-camera catalogue. */
        for (unsigned pass=0;pass<(area==5?2u:1u);++pass) {
            unsigned previous=area==5 && !pass;
            const uint8_t *dir=data+word(data+4+4*(previous?1:area));
            unsigned limit=previous?word(dir):camera;
            for (unsigned c=0;c<limit;++c) {
                unsigned pos=word(dir+12+12*c);
                if (pos && data[pos]!=255) ++ordinal;
            }
        }
        if (ordinal<48) {
            encounter_mask=1u<<(ordinal&7);
            encounter_byte=0x253+ordinal/8;
            if (!(re2_progress[encounter_byte]&encounter_mask)) list=0;
        }
    }
    if (restored) {
        load_foes();
        return;
    }
    for (unsigned i=0;i<3;++i) {
        enemy_delay[i]=0;
        struct Re2Actor *e=&foes[i];
        if (!list || list[0]==255) {
            e->kind=e->health=0;
            continue;
        }
        unsigned kind=list[0],dir=list[1]>>4,lane=list[1]&15;
        /* Bank 36 lists supply the two packed position fields and HP;
         * the ordinary zombie idle sequence depends on starting facing. */
        static const unsigned idle[]={0x10,0x12,0x11,0x1a};
        *e=(struct Re2Actor){kind,dir,lane,(kind<=3?idle[dir/2]:0),0,
                          list[2],lane_y[lane],list[3],0,0};
        if (kind==10 || kind==11) enemy_delay[i]=5;
        /* 22:642A selects a side and initial pose for the larger actors
         * from Leon's entry position instead of the nominal table fields. */
        if (kind>=7) {
            int left=player.x>=100;
            e->facing=left?2:6;
            switch (kind) {
                case 7: e->depth=player.depth; e->x=left?10:190; e->action=left?6:7; break;
                case 8: e->depth=1; e->x=left?30:170; e->action=left?0:1; break;
                case 9: e->depth=player.depth; e->x=left?20:180; e->action=left?1:0; break;
                case 10: e->depth=1; e->facing=2; e->x=5; e->action=0; break;
                case 12: e->depth=1; e->x=left?5:195; e->action=left?0:1; break;
                case 13: e->depth=1; e->facing=6; e->x=220; e->action=2; break;
            }
            if ((kind==10 && (re2_progress[0xc2]&128)) ||
                (kind==13 && ((re2_progress[0xc2]&64) ||
                 (re2_progress[0x20a]==0x19 && !(re2_progress[0xc2]&32)))))
                e->kind=0;
            if (kind==13 && re2_progress[0x20a]==0x19) { e->x=160; e->action=6; }
            e->y=lane_y[e->depth];
        }
        list+=4;
    }
    unsigned count=0;
    for (unsigned i=0;i<3;++i) count+=foes[i].kind!=0;
    re2_progress[0x25d]=count;
}

static void follow_cached_enemy(void)
{
    store_player();
    unsigned slot=re2_encounter_follow();
    if (!slot) return;
    --slot;
    const uint8_t *p=re2_progress+0x217+9*slot;
    foes[slot]=(struct Re2Actor){p[0],p[1]>>4,p[1]&15,p[4],p[5],
                                p[2],p[3],p[6],0,0};
    enemy_delay[slot]=0;
}

static int cached_chunk(const uint8_t *image)
{
    unsigned oldest=0;
    for (unsigned i=0;i<48;++i) {
        if (cache[i]==image) {
            last_used[i]=paint_id;
            return (int)i;
        }
        if (last_used[i]<last_used[oldest]) oldest=i;
    }
    if (last_used[oldest]==paint_id || !re2_video_obj_tiles(16*oldest,image,16)) {
        TRACE_WEAPON(8);
        return -1;
    }
    cache[oldest]=image;
    last_used[oldest]=paint_id;
    return (int)oldest;
}

/* Each source body part is a set of native hardware objects. Mirrored
 * frame descriptors give separate body and part origins on the cartridge. */
static void draw_actor(const struct Re2Actor *a)
{
    if (!a->kind) return;
    const uint8_t *s=sequence(a);
    if (s==data || !word(s)) return;
    const uint8_t *frame=s+4+8*a->frame;
    const uint8_t *pose=data+word(frame+4);
    unsigned flip=frame[1]&64;
    int x=a==&player?walk_display.x:a->x;
    int top=a->y-pose[1];
    /* Bank 21 uses markers 81/82 to project the two intermediate poses.
     * The logical foot position changes only when frame 3 lands. */
    if ((frame[0]==0x81 || frame[0]==0x82) && (a->frame==1 || a->frame==2)) {
        int previous=(int)a->depth+(frame[0]==0x81?-1:1);
        if ((unsigned)previous<3) {
            int end_x=re2_project_x(re2_progress[0x208],camera,a->x,previous,a->depth);
            int dx=end_x-a->x;
            int step_x=(int)((unsigned)(dx<0?-dx:dx)/3);
            x+=(dx<0?-step_x:step_x)*(int)a->frame;
            int step_y=(a->depth==2 || previous==2)?8:10;
            top+=(previous<(int)a->depth?-step_y:step_y)*(int)a->frame;
        }
    }
    int left=x-(flip?pose[2]:pose[0]);
    for (int i=(int)pose[3]-1;i>=0;--i) {
        const uint8_t *part=pose+4+8*i, *g=data+word(part+4);
        int w=*(const uint16_t *)g,h=*(const uint16_t *)(g+2);
        int mirror=flip && part[2]!=255;
        /* 21:6525 adds the part origins in eight-bit registers.
         * 21:6095 clips a wrapped left edge only for actors on the left. */
        int part_x=left+(mirror?part[2]:part[0]);
        int y=(uint8_t)(top+part[1]);
        if (y>=160) continue;
        /* A signed offscreen zombie position must stay on its own side. */
        if ((a->kind!=1 && a->kind!=3) || (unsigned)x<256) {
            part_x=(uint8_t)part_x;
            if (part_x>=200) {
                int visible=(int8_t)(part_x+w);
                if ((uint8_t)x>=128 || visible<=0) continue;
                part_x-=256;
            }
        }
        const uint8_t *image=g+4;
        for (int v=0;v<h;v+=32) for (int u=0;u<w;u+=32,image+=512) {
            int dx=part_x+(mirror?w-u-32:u),dy=y+v;
            if (dx<=-32 || dy<=-32 || dx>=200 || dy>=160 || tile_slots>=128) continue;
            int location=cached_chunk(image);
            if (location>=0) re2_video_sprite(tile_slots++,dx,dy,16*location,0,2,mirror);
        }
    }
}

static void paint(void)
{
    TRACE_WEAPON(5);
    for (unsigned i=24;i<tile_slots;++i) re2_video_hide(i);
    tile_slots=24;
    ++paint_id;
    unsigned prop_count=0;
    int prop_x[4],prop_y[4];
    for (unsigned i=0;i<4;++i) {
        const uint8_t *image=re2_world_prop(i,&prop_x[i],&prop_y[i]);
        if (!image) image=re2_switch_picture(i,&prop_x[i],&prop_y[i]);
        if (!image) break;
        unsigned first=i*4;
        unsigned resident=0;
        while (resident<4 && cache[first+resident]==image+512*resident) ++resident;
        if (resident!=4) {
            if (!re2_video_obj_tiles(16*first,image,64)) break;
            for (unsigned n=0;n<4;++n) cache[first+n]=image+n*512;
        }
        for (unsigned n=0;n<4;++n) last_used[first+n]=paint_id;
        ++prop_count;
    }
    /* Enemies appear in front of Leon at equal depth, following bank 20's
     * actor order. OAM prioritizes lower-numbered objects. */
    const struct Re2Actor *order[4]={&foes[0],&foes[1],&foes[2],&player};
    for (unsigned i=1;i<4;++i) {
        const struct Re2Actor *actor=order[i];
        unsigned j=i;
        while (j && actor->y>order[j-1]->y) {order[j]=order[j-1];--j;}
        order[j]=actor;
    }
    for (unsigned i=0;i<4;++i) draw_actor(order[i]);
    for (unsigned i=0;i<2;++i) {
        int x,y;
        const uint8_t *item=re2_ground_item(i,&x,&y);
        if (!item || tile_slots>=128) continue;
        int location=cached_chunk(item);
        if (location>=0) re2_video_sprite(tile_slots++,x,y,16*location,0,2,0);
    }
    for (unsigned i=0;i<prop_count && tile_slots<128;++i)
        re2_video_sprite(tile_slots++,prop_x[i],prop_y[i],64*i,0,3,0);
}

void re2_actor_action(struct Re2Actor *a,unsigned action)
{
    if (a->action!=action) {
        a->action=action;
        a->frame=0;
    }
}

static void store_player(void)
{
    re2_progress[0x233]=(player.facing<<4)|player.depth;
    re2_progress[0x234]=player.x;
    re2_progress[0x235]=player.y;
    re2_progress[0x236]=player.action;
    re2_progress[0x237]=player.frame;
    re2_progress[0x238]=player.health;
    for (unsigned i=0;i<3;++i) {
        const struct Re2Actor *e=&foes[i];
        uint8_t *p=re2_progress+0x217+i*9;
        p[0]=e->kind; p[1]=(e->facing<<4)|e->depth; p[2]=e->x; p[3]=e->y;
        p[4]=e->action; p[5]=e->frame; p[6]=e->health;
        if (e->kind==10 || e->kind==11) p[8]=enemy_delay[i]?enemy_delay[i]-1:0;
    }
}

static void load_player(void)
{
    camera=re2_progress[0x209];
    player.facing=re2_progress[0x233]>>4;
    player.depth=re2_progress[0x233]&15;
    player.x=re2_progress[0x234];
    player.y=re2_progress[0x235];
    player.health=re2_progress[0x238];
    player.action=player.facing;
    player.frame=0;
}

static int campaign_step(unsigned direction,int dx,int dy)
{
    /* 23:63A4 marks backsteps; 24:6021 reverses travel and 24:63B7
     * reverses the destination facing. Keep this flag local to the step. */
    unsigned flags=re2_progress[0x28b];
    re2_progress[0x28b]=(flags&~8u)|(direction!=player.facing?8u:0u);
    int result=re2_campaign_move(player.facing,dx,dy);
    re2_progress[0x28b]=flags;
    return result;
}

static int move(unsigned direction,int dx,int dy)
{
    store_player();
    int result=campaign_step(direction,dx,dy);
    if (result==0) {
        player.x+=dx;
        player.y+=dy;
    } else if (result==2) {
        load_player();
        spawn();
        load_room();
    }
    return result;
}

int re2_actor_advance(struct Re2Actor *a)
{
    const uint8_t *s=sequence(a);
    if (s==data || !word(s)) return 0;
    if (++a->frame>=word(s)) a->frame=0;
    return (int8_t)s[4+8*a->frame];
}

int re2_actor_delta(const struct Re2Actor *a)
{
    const uint8_t *s=sequence(a);
    return s==data || !word(s)?0:(int8_t)s[4+8*a->frame];
}

/* The landing pose uses the destination coordinates on the same tick. */
static void advance_depth_step(struct Re2Actor *actor, int inward)
{
    re2_actor_advance(actor);
    if (actor->frame==3) {
        unsigned previous=inward?actor->depth-1:actor->depth+1;
        actor->x=re2_project_x(re2_progress[0x208],camera,actor->x,previous,actor->depth);
        actor->y=lane_y[actor->depth];
    }
}

static void player_stand(void)
{
    unsigned pose=player.health<=30?0x10:player.health<=60?8:0;
    re2_actor_action(&player,pose+player.facing);
    re2_actor_advance(&player);
}

static unsigned clock_now(void)
{
    return *(volatile uint16_t *)0x04000108;
}

unsigned re2_actor_random(unsigned limit)
{
    /* 21:6301 adds and subtracts the call sequence on alternating calls. */
    unsigned timer=(clock_now()>>8)&255;
    ++random_calls;
    unsigned value=(timer+((random_calls&1)?0-random_calls:random_calls))&255;
    while (value>=limit) value-=limit;
    return value;
}

static void actor_audio(void)
{
    int zombies=0;
    for (unsigned i=3;i>0;--i) {
        struct Re2Actor *e=&foes[i-1];
        if (!e->kind) continue;
        const uint8_t *s=sequence(e);
        if (s==data || !word(s)) continue;
        unsigned cue=s[4+8*e->frame+(e->health?2:3)];
        if (cue) re2_sound(cue);
        /* 20:490C enables the ambient roll by type, even at zero HP. */
        if (e->kind==1 || e->kind==3) zombies=1;
    }
    if (zombies && re2_actor_random(100)==84) re2_sound(10);
}

/* The action delay in 23:6E90 is counted in original scene updates. */
static unsigned player_hold(void)
{
    unsigned action=player.action, units=4;
    if ((action>=0x30 && action<0x50) || (action>=0x58 && action<=0x5f) ||
        (action>=0x72 && action<=0x75)) units=5;
    if (action>=0x50 && action<=0x57) units=6;
    if (action==0x68 || action==0x69) units=3;
    if ((action==0x60 || action==0x61) && player.health<=60) units=2;
    return units;
}

/* 23:6C8A tests the angular sector in screen coordinates. Firearms have a
 * near limit for horizontal shots; the knife uses a maximum reach. */
static int hit_distance(const struct Re2Actor *enemy)
{
    unsigned dir=player.facing,weapon_id=re2_inventory_state.weapon;
    int dx=enemy->x-player.x;
    if (dir==2 || dir==6) {
        if (enemy->depth!=player.depth) return -1;
        if (dir==6) dx=-dx;
        const uint8_t guns[]={35,22,15},knife[]={75,55,45};
        if (dx<0 || (weapon_id==1?dx>knife[player.depth]:dx<guns[player.depth])) return -1;
        return dx;
    }
    int lanes=(int)enemy->depth-(int)player.depth;
    if (dir>=3 && dir<=5) lanes=-lanes;
    if (lanes<=0 || (weapon_id==1 && lanes==2)) return -1;
    int radius=(weapon_id==2?20:10)+(lanes==2?5:0);
    if ((dir==0 || dir==1 || dir==7) && enemy->kind>3) radius+=5;
    if (dir==0 || dir==4)
        return dx>=-radius && dx<=radius?lanes:-1;
    if (dir==7 || dir==5) dx=-dx;
    return dx>=2*radius && dx<=6*radius?lanes:-1;
}

static void wound(struct Re2Actor *target)
{
    unsigned knife=re2_inventory_state.weapon==1;
    if (target->kind==12 || target->kind==13) {
        re2_final_hit(target,&player);
        return;
    }
    unsigned damage=knife?3:re2_inventory_state.weapon==2?20:6;
    if (target->kind>=7) {
        re2_large_hit(target,re2_inventory_state.weapon);
        if (target->kind==10 || target->kind==11) {
            unsigned slot=(unsigned)(target-foes);
            enemy_delay[slot]=4;
            fresh_enemy_pose|=1u<<slot;
        }
        return;
    }
    /* 22:68BC makes the next hit lethal at ten HP or below. */
    target->health=target->health>10 && target->health>damage?target->health-damage:0;
    static const uint8_t recoil[4][3]={
        {0x48,0x48,0x42},{0x17,0x17,0x3f},{0x47,0x47,0x41},{0x1f,0x1f,0x40}
    };
    target->facing=target->depth<player.depth?0:target->depth>player.depth?4:
                   target->facing<4?2:6;
    unsigned weapon=knife?2:re2_inventory_state.weapon==2?1:0;
    re2_actor_action(target,recoil[target->facing/2][weapon]);
    target->frame=0;
    if (!target->health || (target->health<=10 && re2_actor_random(3)==2))
        re2_progress[0xc3]|=0x20u<<(target-foes);
    target->stagger=3;
}

static void hit_enemy(void)
{
    struct Re2Actor *target=0;
    int nearest=256;
    for (unsigned i=0;i<3;++i) {
        struct Re2Actor *e=&foes[i];
        if (!e->kind || !e->health || (e->kind<=3 && (re2_progress[0xc3]&(0x20u<<i))) ||
            e->action==0xe || e->action==0xf ||
            (e->kind==10 && (e->action==0x1c || e->action==0x1d ||
             (e->action>=0x12 && e->action<=0x15)))) continue;
        int distance=hit_distance(e);
        if (distance<0) continue;
        if (re2_inventory_state.weapon==2) wound(e);
        else if (distance<nearest) {target=e;nearest=distance;}
    }
    if (target) wound(target);
}

static void weapon(void)
{
    TRACE_WEAPON(3);
    unsigned dir=player.facing;
    unsigned weapon_id=re2_inventory_state.weapon;
    unsigned knife=weapon_id==1;
    unsigned ready=(knife?0x20:weapon_id==2?0x28:0x18)+dir;
    unsigned equip=(knife?0x38:weapon_id==2?0x40:0x30)+dir;
    unsigned fire=(knife?0x50:weapon_id==2?0x58:0x48)+dir;
    if (player.action==fire) {
        re2_actor_advance(&player);
        if (player.frame==2) {
            re2_sound(knife?6:weapon_id==2?4:5);
            hit_enemy();
        }
        if (weapon_id==2 && player.frame==4) re2_sound(3);
        if (!player.frame) {
            unsigned next=ready;
            if (!knife) {
                if (re2_progress[0xd6]&4) re2_inventory_state.magazine=1;
                else if (re2_inventory_state.magazine && !--re2_inventory_state.magazine &&
                         re2_inventory_reload(weapon_id==2?2:1)) {
                    re2_sound(3);
                    next=equip;
                }
                re2_inventory_store();
            }
            re2_actor_action(&player,next);
        }
        return;
    }
    if (player.action==equip) {
        re2_actor_advance(&player);
        if (!player.frame) re2_actor_action(&player,ready);
        return;
    }
    if (!armed) {
        re2_actor_action(&player,dir);
        return;
    }
    if (player.action!=ready) {
        re2_actor_action(&player,equip);
        re2_actor_advance(&player);
        return;
    }
    if (fire_pressed && !knife && !re2_inventory_state.magazine) {
        re2_sound(3);
        if (re2_progress[0xd6]&4) re2_inventory_state.magazine=1;
        re2_inventory_store();
        fire_pressed=0;
    } else if (fire_pressed) {
        re2_actor_action(&player,fire);
        re2_actor_advance(&player);
        fire_pressed=0;
    }
}

static void grab_zombie(struct Re2Actor *enemy)
{
    TRACE_WEAPON(7);
    grabbed=(unsigned)(enemy-foes)+1;
    escape_taps=escape_window=0;
    /* A depth step selects its destination lane before its feet land.
     * If a grab interrupts frames 1/2, keep the occupied source plane;
     * using the destination's side grab makes Leon jump in size. */
    if (player.action>=0x6a && player.action<=0x6d && player.frame<3) {
        for (unsigned depth=0;depth<3;++depth)
            if (player.y==lane_y[depth]) player.depth=depth;
    }
    re2_zombie_grab_pose(&player,enemy);
    re2_actor_advance(&player);
    player_delay=player_hold();
}

static void update_player(unsigned held)
{
    unsigned direction=player.facing;
    if (pending_grab) {
        struct Re2Actor *enemy=&foes[pending_grab-1];
        pending_grab=0;
        if (!struck && player.health && enemy->health &&
            (!grabbed || (enemy->kind==10 && grabbed==2))) {
            if (enemy->kind<=3) grab_zombie(enemy);
            else if (!grabbed) {
                grabbed=(unsigned)(enemy-foes)+1;
                escape_taps=escape_window=0;
                re2_licker_grab_pose(&player,enemy);
                re2_actor_advance(&player);
                return;
            } else grabbed=(unsigned)(enemy-foes)+1;
            if (enemy->kind<=3) return;
        }
    }
    if (struck) {
        player.x+=re2_actor_advance(&player);
        if (player.action<0x80 && player.frame==3) {
            unsigned damage=re2_attack_damage(struck);
            player.health=player.health>damage?player.health-damage:0;
            if (!player.health) {
                struck=0;
                re2_actor_action(&player,0x80+direction);
                re2_actor_advance(&player);
            }
        } else if (!player.frame) {
            if (struck==13 && player.action<0x80) {
                re2_actor_action(&player,0x8a+(direction==6));
                player.x+=re2_actor_advance(&player);
            } else {
                struck=0;
                re2_actor_action(&player,direction);
            }
        }
        return;
    }
    if (player.action>=0x80) {
        if (player.action==0x89) {
            re2_progress[0xcc]=0x19;
            re2_progress[0x20b]|=2;
            return;
        }
        re2_actor_advance(&player);
        if (!player.frame) re2_actor_action(&player,0x89);
        return;
    }
    if (player.action>=0x76 && player.action<=0x79) {
        player.x+=re2_actor_advance(&player);
        if (!player.frame) {
            TRACE_WEAPON(4);
            re2_actor_action(&player,direction);
        }
        return;
    }
    if (grabbed) {
        struct Re2Actor *attacker=&foes[grabbed-1];
        if (!attacker->health) {
            grabbed=0;
            re2_actor_action(&player,direction);
            return;
        }
        int shift=re2_actor_advance(&player);
        player.x+=shift;
        if (player.action>=0x72 && player.action<=0x75 && player.frame==3) {
            unsigned damage=re2_attack_damage(attacker->kind);
            player.health=player.health>damage?player.health-damage:0;
            if (!player.health) {
                re2_actor_action(&player,0x80+direction);
                re2_actor_advance(&player);
                grabbed=0;
            }
        } else if (!player.frame && player.action<0x72) {
            static const uint8_t recoil[]={0x75,0x72,0x74,0x73};
            re2_actor_action(&player,recoil[direction/2]);
            re2_actor_advance(&player);
        }
        return;
    }
    if (player.action==0x7e || player.action==0x7f) {
        int dx=re2_actor_advance(&player);
        store_player();
        if (re2_push_step(player.frame)) {
            unsigned previous_camera=camera;
            load_player();
            if (previous_camera!=camera) { spawn(); load_room(); }
        } else {
            player.x+=dx;
            if (!player.frame && !(held&1)) re2_actor_action(&player,direction);
        }
        return;
    }
    if (player.action>=0x6a && player.action<=0x6d && player.frame) {
        advance_depth_step(&player,player.action==0x6a || player.action==0x6d);
        return;
    }
    if ((armed && !(held&(16|32|64|128))) || (player.action>=0x30 && player.action<0x60)) {
        weapon();
        return;
    }
    if (held&(16|32)) {
        player.facing=(direction+((held&16)?1:7))&7;
        player_stand();
        return;
    }
    if (!(held&(64|128))) {
        if (armed) weapon();
        else player_stand();
        return;
    }
    if (direction&1) {
        /* Finish the turn to a cardinal heading before walking. */
        player.facing=direction==1 || direction==7 ? 0 : 4;
        player_stand();
        return;
    }
    unsigned forward=(held&128)?(direction^4):direction;
    if (forward==0 || forward==4) {
        int next=(int)player.depth+(forward==0?1:-1);
        if (next<0 || next>2) {
            int edge=forward==0?94:157;
            if (move(forward,0,edge-player.y)==2 && !re2_audio_active()) re2_sound(13);
            return;
        }
        unsigned previous=player.depth;
        int x=re2_project_x(re2_progress[0x208],camera,player.x,previous,next);
        player.depth=(unsigned)next;
        store_player();
        if (campaign_step(forward,x-player.x,lane_y[next]-player.y)) {
            player.depth=previous;
            re2_actor_action(&player,direction);
            return;
        }
        re2_actor_action(&player,0x6a+(direction==4)+((held&128)?2:0));
        re2_actor_advance(&player);
        return;
    }
    unsigned action=(held&128)?0x62:0x60;
    if (player.health<=60) action+=4;
    else if ((held&2) && action==0x60) action=0x68;
    action+=(direction==6);
    re2_actor_action(&player,action);
    int delta=re2_actor_advance(&player);
    /* A camera transition replaces the pose before the general sound check. */
    if (!re2_audio_active() && (action<0x64 || action>=0x68 || (player.frame&1)))
        re2_sound(13);
    move(forward,delta,0);
}

static void strike(const struct Re2Actor *enemy)
{
    if (struck || grabbed || !player.health) return;
    struck=enemy->kind;
    if (enemy->kind==13 || (player.facing==0 && player.depth==2) ||
        (player.facing==4 && player.depth==0)) player.facing=enemy->facing==2?6:2;
    else if (player.facing!=0 && player.facing!=4) player.facing=player.facing>=5?6:2;
    static const uint8_t recoil[]={0x75,0x72,0x74,0x73};
    re2_actor_action(&player,recoil[player.facing/2]);
    re2_actor_advance(&player);
    player_delay=player_hold();
}

static void catch_player(struct Re2Actor *enemy)
{
    grabbed=(unsigned)(enemy-foes)+1;
    player.facing=enemy->x<player.x?6:2;
    re2_actor_action(&player,player.facing==6?0x6f:0x6e);
    re2_actor_advance(&player);
    player_delay=player_hold();
}

static void sense_zombies(void)
{
    if (grabbed || pending_grab || struck || !player.health ||
        (player.action>=0x76 && player.action<=0x79)) return;
    for (unsigned i=0;i<3;++i) {
        struct Re2Actor *enemy=&foes[i];
        if ((enemy->kind!=1 && enemy->kind!=3) || enemy->stagger ||
            (re2_progress[0xc3]&(0x20u<<i))) continue;
        if (!re2_zombie_contact(&player,enemy)) continue;
        re2_actor_action(enemy,enemy->facing==6?0x25:0x24);
        pending_grab=i+1;
        return;
    }
}

static void sense_licker(void)
{
    if (foes[0].kind!=10 || struck || !player.health || pending_grab ||
        (player.action>=0x76 && player.action<=0x79)) return;
    unsigned action=foes[0].action;
    if ((action>=18 && action<=21) || action==28 || action==29) return;
    if (grabbed!=1) {
        unsigned attack=re2_licker_contact(&player,&foes[0],&foes[1]);
        if (attack==1) {
            pending_grab=1;
            player_delay=1;
            if (!(re2_progress[0xc6]&4)) {
                re2_actor_action(&foes[0],(foes[0].depth==player.depth?6:10)+
                                 (foes[0].facing==6));
                re2_progress[0xc6]|=4;
                enemy_delay[0]=4;
                fresh_enemy_pose|=1;
            }
        }
        if (attack==2) {
            static const uint8_t tongue[]={27,25,23};
            re2_actor_action(&foes[0],tongue[player.depth]-(foes[0].facing==6));
            re2_progress[0xc5]&=127;
            re2_progress[0xc6]&=191;
            /* The body handler starts pose 0 with counter 3. The newborn
             * tip has counter 0 and advances immediately on this iteration. */
            enemy_delay[0]=4;
            fresh_enemy_pose|=1;
            enemy_delay[1]=0;
        }
    }
    if (!pending_grab && !grabbed && foes[1].kind==11 &&
        re2_tongue_contact(&player,&foes[1])) {
        pending_grab=2;
        player_delay=1;
        re2_actor_action(&foes[1],foes[1].facing==6?2:3);
        foes[1].x=player.x+(foes[1].facing==6?10:-10);
        enemy_delay[1]=4;
        fresh_enemy_pose|=2;
    }
}

static void escape_grab(void)
{
    if (!grabbed || !player.health) {
        escape_taps=escape_window=escape_pressed=0;
        return;
    }
    if (escape_window && ++escape_window>10) escape_taps=escape_window=0;
    unsigned pressed=escape_pressed;
    escape_pressed=0;
    struct Re2Actor *enemy=&foes[grabbed-1];
    unsigned kind=enemy->kind;
    if (!pressed || player.action<0x72 || player.action>0x75 ||
        (kind!=1 && kind!=3 && kind!=10 && kind!=11 &&
         !(kind==8 && (re2_progress[0xc6]&4)))) return;
    /* 23:624E-6329: two C edges during the damage poses, within ten
     * scene ticks. An early press in the initial grab is ignored. */
    if (!escape_taps) {escape_taps=escape_window=1;player_delay=1;return;}
    grabbed=0;armed=0;escape_taps=escape_window=0;
    re2_progress[0xc5]&=7;
    re2_progress[0xc6]&=~0x16;
    if (kind==11) {
        re2_actor_action(enemy,enemy->facing==6?4:5);
        enemy->health=0;
    } else {
        unsigned recoil=kind==8?17-(enemy->facing==6):
                        (kind==10?36:0x26)+(enemy->facing==6);
        re2_actor_action(enemy,recoil);
        enemy->stagger=word(sequence(enemy));
    }
    if (kind==10 || kind==11) {
        unsigned delay;
        do {delay=re2_actor_random(30);} while (delay<15);
        re2_progress[0xd2]=delay;
        unsigned slot=(unsigned)(enemy-foes);
        enemy_delay[slot]=4;
        fresh_enemy_pose|=1u<<slot;
    }
    static const uint8_t push[]={0x79,0x76,0x78,0x77};
    re2_actor_action(&player,push[player.facing/2]);
    player.x+=re2_actor_advance(&player);
    player_delay=player_hold();
}

static void update_tongue(struct Re2Actor *enemy)
{
    if (!enemy->health) {
        enemy->x+=re2_actor_advance(enemy);
        if (!enemy->frame) enemy->kind=0;
        return;
    }
    if (grabbed==2 || pending_grab==2) {
        re2_actor_action(enemy,enemy->facing==6?2:3);
        enemy->x=player.x+(enemy->facing==6?10:-10);
        re2_actor_advance(enemy);
        return;
    }
    enemy->x+=re2_actor_advance(enemy);
    if (!enemy->frame) {
        re2_actor_action(enemy,enemy->facing==6?5:4);
        enemy->health=0;
        enemy->x+=re2_actor_delta(enemy);
    }
}

static void update_large_enemy(struct Re2Actor *enemy)
{
    unsigned kind=enemy->kind,left=enemy->facing==6;
    unsigned action=enemy->action;
    unsigned licker_jump=kind==10 && ((action>=18 && action<=21) || action==28 || action==29);
    if (licker_jump) {
        advance_depth_step(enemy,action<=21);
    } else {
        int motion=re2_actor_advance(enemy);
        if (enemy->frame) enemy->x+=motion;
    }
    if (!enemy->health) {
        if (enemy->frame) return;
        unsigned end=kind==7?8+left:kind==8?12+left:kind==9?13-left:4+left;
        if (kind==10) re2_progress[0xc2]|=128;
        re2_actor_action(enemy,end);
        return;
    }
    if ((kind==8 || kind==10) && enemy->stagger) {--enemy->stagger;return;}
    int distance=player.x-enemy->x;
    unsigned range=(unsigned)(distance<0?-distance:distance);
    unsigned aligned=enemy->depth==player.depth;
    int towards=left?distance<=0:distance>=0;
    if (kind==7 && aligned && range<=30 &&
        (action<=1 || action==6 || action==7)) strike(enemy);
    if (!grabbed && !struck && player.health && kind==8 && aligned &&
        towards && range<=35 && action<=3) {
        re2_actor_action(enemy,4+left);
        re2_progress[0xc6]|=4;
        player.x=enemy->x+(left?-40:40);
        catch_player(enemy);
        return;
    }
    if (grabbed==(unsigned)(enemy-foes)+1 && kind==8) return;
    if (kind==10 && grabbed==(unsigned)(enemy-foes)+1) {
        unsigned first=aligned?6:10,sustained=aligned?32:34;
        if (!(re2_progress[0xc6]&4)) {
            re2_actor_action(enemy,first+left);
            re2_progress[0xc6]|=4;
        } else if (!enemy->frame) re2_actor_action(enemy,sustained+left);
        return;
    }
    if (enemy->frame) return;
    if (kind==10) {
        /* 22:7462/7482 wind up in the current plane, then launch toward
         * Leon. The 81/82 frames use the destination plane's pose list. */
        unsigned destination=player.depth==2?2:1;
        if (action>=14 && action<=17) {
            enemy->depth=action<=15?2:1;
            enemy->facing=distance<0?6:2;
            re2_actor_action(enemy,(action<=15?18:28)+(distance<0));
            return;
        }
        if (range<=20 && enemy->depth!=destination) {
            re2_actor_action(enemy,(destination==2?14:16)+left);
            return;
        }
        if (licker_jump) {
            unsigned turn=(distance<0)!=left && (aligned || range>20);
            if (turn) enemy->facing=left?2:6;
            re2_actor_action(enemy,turn?12+left:(aligned?8:0)+left);
            return;
        }
    }
    if (enemy->x<=0 || enemy->x>=200) {
        left=!left;
        if ((left?player.x>90:player.x<110) && re2_actor_random(22)!=17) return;
        enemy->facing=left?6:2;
        enemy->x=left?180:20;
        enemy->depth=kind==10 && !player.depth?1:player.depth;
        enemy->y=lane_y[enemy->depth];
        re2_actor_action(enemy,(kind==7?6:kind==8?2:0)+(kind==9?!left:left));
        return;
    }
    switch (kind) {
        case 7: re2_actor_action(enemy,left); break;
        case 8:
            re2_actor_action(enemy,(!aligned && re2_actor_random(17)==15?0:2)+left);
            break;
        case 9:
            if (aligned && !towards && range>=(unsigned[]){50,40,35}[player.depth]) {
                left=!left;
                enemy->facing=left?6:2;
                re2_actor_action(enemy,4+!left);
            } else re2_actor_action(enemy,!left);
            break;
        case 10:
            left=distance<0;
            enemy->facing=left?6:2;
            re2_actor_action(enemy,(aligned && range<=40?6:0)+left);
            break;
    }
    enemy->x+=re2_actor_delta(enemy);
}

static void move_zombie(struct Re2Actor *enemy,int motion)
{
    /* 21:67E2 checks the camera bounds before writing the new byte
     * coordinate. The left-edge check at 24:60FA rejects underflow. */
    int x=enemy->x+motion;
    if ((unsigned)x<200 && !re2_campaign_enemy_blocked(enemy->facing,
            enemy->x,enemy->y,enemy->depth,motion,0)) enemy->x=x;
}

static int zombie_depth_clear(const struct Re2Actor *enemy,unsigned next)
{
    if (next>=3) return 0;
    int x=re2_project_x(re2_progress[0x208],camera,enemy->x,enemy->depth,next);
    return !re2_campaign_enemy_blocked(next>enemy->depth?0:4,enemy->x,enemy->y,next,
                                       x-enemy->x,lane_y[next]-enemy->y);
}

static void update_enemy(struct Re2Actor *enemy)
{
    if (!enemy->kind) return;
    if (enemy->kind==11) {update_tongue(enemy);return;}
    if (enemy->kind==12 || enemy->kind==13) {
        re2_final_ai(enemy,&player);
        unsigned action=enemy->action;
        int reach=enemy->facing==6?enemy->x-player.x:player.x-enemy->x;
        if (enemy->kind==12 && action>=4 && action<=11 && enemy->frame>=2 &&
            reach>=25 && reach<=50) strike(enemy);
        if (enemy->kind==13 && (action==4 || action==5 || action==9) &&
            enemy->frame==2 && reach>=0 && reach<=(player.depth==1?85:80)) strike(enemy);
        return;
    }
    if (enemy->kind>=7) {
        update_large_enemy(enemy);
        return;
    }
    unsigned down_bit=0x20u<<(enemy-foes);
    if (re2_progress[0xc3]&down_bit) {
        /* 22:678E selects directional fall, prone and rise poses.
         * A live prone zombie rolls its recovery at the end of the pose. */
        static const uint8_t fall[]={0x45,0x18,0x43,0x20};
        static const uint8_t prone[]={0x46,0x19,0x44,0x21};
        static const uint8_t rise[]={0x3e,0x3b,0x3d,0x3c};
        move_zombie(enemy,re2_actor_advance(enemy));
        if (enemy->frame) return;
        unsigned dir=enemy->facing/2;
        if (enemy->action==prone[dir]) {
            if (enemy->health && re2_actor_random(5)==3) {
                re2_progress[0xc3]&=(uint8_t)~down_bit;
                re2_actor_action(enemy,rise[dir]);
                enemy->stagger=0;
            }
        } else if (enemy->action==fall[dir]) re2_actor_action(enemy,prone[dir]);
        else {
            if (enemy->x<0x55 || enemy->x>0x73) enemy->facing=enemy->depth==0?0:4;
            re2_actor_action(enemy,fall[enemy->facing/2]);
        }
        return;
    }
    ++enemy->age;
    /* Leave the last rise pose directly for the next action. The first
     * pose is still on the ground, so wrapping here repeats the fall. */
    unsigned rising=enemy->action>=0x3b && enemy->action<=0x3e;
    if (rising && enemy->frame+1<word(sequence(enemy))) {
        move_zombie(enemy,re2_actor_advance(enemy));
        return;
    }
    if (enemy->stagger) {
        move_zombie(enemy,re2_actor_advance(enemy));
        --enemy->stagger;
        return;
    }
    int dx=player.x-enemy->x;
    int range=dx<0?-dx:dx;
    if (enemy->action==0x10 || enemy->action==0x11 || enemy->action==0x12 ||
        enemy->action==0x1a) {
        re2_actor_advance(enemy);
        if (!enemy->frame) {
            unsigned next_depth=enemy->facing==0?enemy->depth+1:enemy->depth-1;
            if (((enemy->facing==0 && player.depth>enemy->depth) ||
                (enemy->facing==4 && player.depth<enemy->depth)) && zombie_depth_clear(enemy,next_depth)) {
                enemy->depth=enemy->facing==0?enemy->depth+1:enemy->depth-1;
                re2_actor_action(enemy,enemy->facing==0?0x0e:0x0f);
            } else {
                unsigned direction=dx>=0?2:6;
                unsigned next=enemy->facing==direction?(dx>=0?0x15:0):dx>=0?5:0;
                enemy->facing=direction;
                re2_actor_action(enemy,next);
            }
        }
        return;
    }
    if (grabbed==(unsigned)(enemy-foes)+1 || pending_grab==(unsigned)(enemy-foes)+1 || !player.health) {
        re2_actor_advance(enemy);
        if (!enemy->frame) re2_actor_action(enemy,dx>=0?0x22:0x23);
        return;
    }
    if (enemy->action==0x0e || enemy->action==0x0f) {
        advance_depth_step(enemy,enemy->action==0x0e);
        if (!enemy->frame) {
            /* The four side turns in bank 22 precede horizontal pursuit. */
            unsigned turn=enemy->facing==0?4:8;
            enemy->facing=dx>=0?2:6;
            re2_actor_action(enemy,turn+(dx>=0));
            move_zombie(enemy,re2_actor_delta(enemy));
        }
        return;
    }
    if ((enemy->action==4 || enemy->action==5 || enemy->action==8 || enemy->action==9) &&
        enemy->frame+1<word(sequence(enemy))) {
        move_zombie(enemy,re2_actor_advance(enemy));
        return;
    }
    {
        enemy->facing=dx>0?2:6;
        if (!rising) move_zombie(enemy,re2_actor_advance(enemy));
        if (rising || !enemy->frame) {
            unsigned next_depth=player.depth>enemy->depth?enemy->depth+1:enemy->depth-1;
            if (range<20 && player.depth!=enemy->depth && zombie_depth_clear(enemy,next_depth)) {
                int back=player.depth>enemy->depth;
                enemy->depth=back?enemy->depth+1:enemy->depth-1;
                enemy->facing=back?0:4;
                re2_actor_action(enemy,back?0x0e:0x0f);
                return;
            }
            unsigned next=dx>0?(player.x-enemy->x>50?0x15:0x16):0;
            if (enemy->action!=next) {
                re2_actor_action(enemy,next);
                move_zombie(enemy,re2_actor_delta(enemy));
            }
        }
    }
}

void re2_street_resume(void)
{
    TRACE_WEAPON(6);
    last_clock=re2_audio_game_clock();
    snap_walk();
    player.health=re2_progress[0x238];
    if (re2_inventory_state.weapon>=3) armed=0;
    for (unsigned i=0;i<48;++i) cache[i]=0;
    load_room();
    paint();
}

void re2_street_enter(const uint8_t *assets)
{
    data=assets;
#ifdef RE2_TRACE_WEAPON
    trace_weapon_reset();
#endif
    re2_encounter_init(assets);
    for (unsigned i=0;i<3;++i) foes[i].kind=foes[i].health=0;
    camera=re2_progress[0x209];
    elapsed=fire_pressed=armed=grabbed=0;
    player_delay=4;
    tile_slots=24;
    /* Initial records at 0232 and 0217 when the original enters area 0. */
    player=(struct Re2Actor){2,4,0,4,0,100,155,100,0,0};
    if (re2_progress[0x235]) load_player();
    spawn();
    store_player();
    re2_street_resume();
}

void re2_street_tick(unsigned held,unsigned pressed)
{
#ifdef RE2_TRACE_WEAPON
    ++weapon_trace.tick;
    trace_held=held;
    trace_pressed=pressed;
#endif
    if (pressed&256) TRACE_WEAPON(1);
    if ((pressed&256) && grabbed && player.health) {
        escape_pressed=1;
    } else if ((pressed&256) && !grabbed && !struck && re2_inventory_state.weapon<=2) {
        armed^=1;
        fire_pressed=0;
        if (player.action<0x30) player_delay=1;
    }
    if (pressed&256) TRACE_WEAPON(2);
    if ((pressed&1) && !armed && !grabbed && player.health) {
        store_player();
        re2_inventory_store();
        unsigned push=re2_push_start();
        if (push) {
            re2_actor_action(&player,push);
            paint();
            return;
        }
        if (re2_switch_press()) {
            paint();
            return;
        }
        if (re2_campaign_action()) {
            unsigned old_camera=camera;
            load_player();
            snap_walk();
            if (old_camera!=camera) spawn();
            load_room();
            paint();
            return;
        }
    }
    if (armed && (pressed&1) && player.action>=8 && player.action<0x30) {
        fire_pressed=1;
        player_delay=1;
    }
    if (!(held&1)) fire_pressed=0;
    unsigned now=re2_audio_game_clock();
    elapsed+=now-last_clock;
    last_clock=now;
    /* The original scene loop waits eleven BIOS units. During PCM those
     * units follow the decoder's actual sample cadence, including source
     * bank changes and starts/ends between display frames. */
    const unsigned hold=RE2_GAME_TICK;
    int moved=advance_walk_display();
    if (elapsed<hold) {
        if (moved) paint();
        return;
    }
    do {
        elapsed-=hold;
        fresh_enemy_pose=0;
        actor_audio();
        follow_cached_enemy();
        sense_zombies();
        sense_licker();
        if (foes[0].kind==9 && !grabbed && !pending_grab && !struck && player.health &&
            re2_dog_contact(&player,&foes[0])) strike(&foes[0]);
        escape_grab();
        if (--player_delay==0) {
            int old_x=player.x;
            unsigned old_camera=camera;
            update_player(held);
            player_delay=player_hold();
            /* 23:7181 checks the active PCM flag before requesting a
             * footstep. Samples retain their original duration and pitch. */
            if (!re2_audio_active() && player.action>=0x60 && player.action<=0x6d &&
                (player.action<=0x63 || player.action>=0x68 || (player.frame&1)))
                re2_sound(13);
            if (player.action>=0x80 && player.action<=0x87 && player.frame==1)
                re2_sound(1);
            if (camera==old_camera && old_x!=player.x &&
                (player.action>=0x60 && player.action<=0x69)) {
                unsigned span=player_delay*hold;
                unsigned remaining=elapsed<span?span-elapsed:0;
                unsigned periods=re2_audio_game_frames(remaining);
                /* Present the landed position before the next logical pose.
                 * The next tick may fall on this VBlank's phase boundary. */
                if (periods>1) --periods;
                else periods=1;
                blend_walk(periods);
            } else snap_walk();
        }
        /* 22:6C15 supplies each species' counter reload. */
        static const uint8_t delay[]={0,4,0,4,4,0,0,3,3,3,2,4,3,3};
        for (unsigned i=0;i<3;++i) {
            unsigned kind=foes[i].kind;
            if (kind>=12) re2_final_sense(&foes[i],&player);
            if (kind==10 || kind==11) {
                /* 21:6660 tests zero before decrementing. The handlers at
                 * 22:7538/78A4 start a pose with counter 3; subsequent frames
                 * reload 2 (body) or 4 (tip) through 22:6BDE. Do not advance
                 * a freshly selected body pose past its frame-zero PCM cue. */
                if (fresh_enemy_pose&(1u<<i)) continue;
                if (enemy_delay[i] && --enemy_delay[i]) continue;
                enemy_delay[i]=delay[kind]+1;
                update_enemy(&foes[i]);
                if (!foes[i].frame) enemy_delay[i]=4;
                continue;
            }
            if (kind && ++enemy_delay[i]>delay[kind]) {
                enemy_delay[i]=0;
                update_enemy(&foes[i]);
            }
        }
        /* 22:76CF checks the jumping enemy's approach independently of its
         * animation cue table. It is the first encounter actor only. */
        const struct Re2Actor *jumper=&foes[0];
        if (jumper->kind==9 && re2_dog_contact(&player,jumper)) re2_sound(12);
        if (grabbed || struck) snap_walk();
    } while (elapsed>=hold);
    store_player();
    if (encounter_mask && (!foes[0].kind || !foes[0].health) &&
        (!foes[1].kind || !foes[1].health) && (!foes[2].kind || !foes[2].health)) {
        re2_progress[encounter_byte]&=(uint8_t)~encounter_mask;
        encounter_mask=0;
    }
    paint();
}
