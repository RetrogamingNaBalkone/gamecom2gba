#include "street.h"
#include "video.h"
#include "audio.h"
#include "inventory.h"
#include "progress.h"
#include "campaign.h"
#include "special.h"
#include "encounter.h"

#include "actor.h"

static struct Re2Actor player, foes[3];
static const uint8_t *data;
static unsigned camera, elapsed, fire_pressed, tile_slots, last_clock;
static unsigned enemy_delay[3];
static unsigned armed, grabbed, pending_grab, player_delay, struck;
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

