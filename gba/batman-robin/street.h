// First street. Two 26 by 21 tile caches cover the LCD and partial edge tiles.
// Character slots 0..545 and 576..1121 leave room for HUD tiles at 1152.
typedef struct {
    int x, y, dir, frame, timer, half, left, right, lives;
} Patrol;

typedef struct {
    int x, y, facing_left, camera, action, run, ticks;
    int view_y, floor_y;
    unsigned falling, attack_live, recovering;
    Patrol patrol[18];
    int guard, guard_frame, guard_timer, variant;
    unsigned hero, difficulty, item, items, health, freeze, timer_divider, phase;
    int half_step, leaving_intro;
    unsigned duration, rise, ammo[2];
    unsigned chain, travel, drop;
    unsigned guard_lives, bar_timer, bar_left, bar_width, impact;
    int shot_x, shot_y, shot_dir, shot_age, shot_kind;
    unsigned score, remaining, actor_sample, collected;
    int last_spawn, lob_x, lob_y, lob_frame, lob_timer;
    Patrol rear;
    int rear_type, rear_spawn;
    unsigned object_timer, object_phase, layer, queued_effect, broken, spark, target;
    unsigned lives, protection, second_remaining, go, exit_open, section;
    Patrol snake;
    int aim_tick, hand, hand_tick, fire, next_throw;
    int flash, aim_keys;
    Patrol aim_enemy[4];
    struct { int age, x, y, camera, tick; } throws[2];
    int ice_clock, ledge;
    Patrol ice_guard[27];
    int cover[3], cover_timer[3], bonuses;
    unsigned ice_lock, ice_mode, ice_release;
    unsigned panel_hp[4], countdown, panel_tick;
    unsigned aim_polls, panel_phase;
    int ray_x, ray_y, ray_dir, ray_count, ray_timer, ray_hits;
    int shard_left, shard_top;
    unsigned shards;
    int kick_x, kick_y;
    uint8_t grille_y[8], grille_ready, grille_falling, rewards, kick_stride;
    int ice_repeat;
    int lcd_action, lcd_y;
    unsigned buffered_key, buffer_ticks, opening_throw;
    unsigned blades, slide;
    unsigned gunner, gun_timer, gun_lives, gun_attack, gun_right, gun_stun;
    unsigned pickup_delay;
    uint8_t queued_stride, hit_clock, held_direction, evade_sample;
    unsigned ray_right, draw_sample, guard_right;
    int moving_hp[3], moving_timer[3], moving_phase[2];
    unsigned crouch_anchor;
    int lcd_jump_x;
    unsigned hook_recoil;
    int blast_x, blast_y, blast_dir, blast_age, blast_kind;
    unsigned hide_ammo; // D0.1 can survive a new loadout at 28:7BDE.
    int shaft_y, shaft_delay;
    int screen_x, screen_y, subframes;
} StreetState;

typedef struct {
    uint16_t x, y;
    uint8_t frames[13], transform, id, flags;
} StreetObject;

enum { BROKEN_TARGET = 237, AMMO_PICKUP, HIT_PROP, BROKEN_PROP, DECORATION, SPARK,
       GO_SIGN = SPARK+4, TUNNEL_PATROL, MAP_INDEX = TUNNEL_PATROL+2,
       OBJECTS = MAP_INDEX+1, DECOR_GROUP = OBJECTS+17*5,
       LIMITS = DECOR_GROUP+4, POSE_DATA = LIMITS+2 };

static const uint32_t *scene(void) {
    const uint32_t *table = assets + 8;
    return table + (table[76] >> 2);
}

static const uint32_t *tunnel_data(void) {
    const uint32_t *table = assets+8;
    return table+(table[105]>>2);
}

static const uint32_t *lift_data(void) {
    const uint32_t *table = assets+8;
    return table+(table[114]>>2);
}

static const uint32_t *vault_data(void) {
    const uint32_t *table = assets+8;
    return table+(table[111]>>2);
}

static const uint32_t *second_street(unsigned section) {
    const uint32_t *table = assets+8;
    return table+(table[section == 7 ? 115 : 113]>>2);
}

static const uint32_t *boss_room(void) {
    const uint32_t *table = assets+8;
    return table+(table[117]>>2);
}

static const uint32_t *ice_wall(void) {
    const uint32_t *table = assets+8;
    return table+(table[124]>>2);
}

static const uint32_t *ice_holds(void) {
    return ice_wall()+11876+ice_wall()[0];
}

static const uint32_t *ice_stops(void) {
    return ice_holds()+1+2*ice_holds()[0];
}

static const uint32_t *ice_objects(void) {
    return ice_stops()+1+(ice_stops()[0]*3+1)/2;
}

static const uint32_t *aim_room(void) {
    const uint32_t *table = assets+8;
    return table+(table[119]>>2);
}

static const uint32_t *aim_objects(void) {
    const uint32_t *world = aim_room();
    const uint32_t *sky = world+world[0];
    return sky+251+sky[0];
}

static const uint32_t *boss_objects(void) {
    return boss_room()+321+boss_room()[0];
}

static const uint32_t *upper_objects(void) {
    return second_street(7)+12558+second_street(7)[57];
}

static const uint16_t *second_gates(const StreetState *st) {
    return (const uint16_t *)(second_street(st->section)+56);
}

static const uint32_t *plant_data(void) {
    const uint32_t *table = assets+8;
    return table+(table[107]>>2);
}

static const uint32_t *factory_data(void) {
    const uint32_t *table = assets+8;
    return table+(table[110]>>2);
}

static const uint16_t *factory_actors(void) {
    const uint32_t *data = factory_data();
    return (const uint16_t *)(data+10009+data[8]);
}

static const StreetObject *gallery_objects(void) {
    return (const StreetObject *)(factory_actors()+86);
}

static const uint16_t *gallery_switch(void) {
    return (const uint16_t *)(gallery_objects()+23);
}

static int patrol_count(const StreetState *st) {
    return st->section == 3 ? 18 : st->section == 7 ? 16 : 15;
}

static const uint16_t *street_limits(void) {
    return (const uint16_t *)(scene()+LIMITS);
}

static const uint8_t *actions(void) {
    return (const uint8_t *)(scene()+POSE_DATA)+200+584+4+4*42+4+4*38;
}

static const uint8_t *item_poses(void) {
    return actions()+64*(3*3+5);
}

static const uint8_t *crouch_moves(void) {
    return item_poses()+64;
}

static const uint8_t *trajectories(void) {
    return crouch_moves()+12;
}

// Keep each world tile in a fixed cache slot until it leaves the
// 26x21 window. Entering rows and columns reuse those slots.
static void stream_tile(unsigned far, unsigned col, unsigned slot, unsigned y) {
    const uint32_t *s = scene();
    const uint16_t *ids = (const uint16_t *)(s + (s[MAP_INDEX] >> 2));
    const uint32_t *tiles = (const uint32_t *)(ids + 100*40 + 300*50 + 13*23+1);
    volatile uint16_t *map = (volatile uint16_t *)(0x06000000u + maps[far ? 2 : 1]*2048u);
    unsigned source = col;
    if (far) while (source >= 100) source -= 100;
    unsigned id = far ? (y < 40 ? ids[y*100+source] : 0) :
                        (source < 300 && y < 50 ? ids[4000+y*300+source] : 0);
    unsigned row = y;
    while (row >= 21) row -= 21;
    unsigned tile = (far ? 0 : 64) + slot*21 + row;
    copy(tiles+8*id, 0x06000000 + (far ? 0 : 16384) + tile*32, 8);
    map[(col&31) + (y&31)*32] = tile;
}

static void column(unsigned far, unsigned col, unsigned slot, unsigned top) {
    for (unsigned row = 0; row < 21; row++)
        stream_tile(far,col,slot,top+row);
}

static void scroll(unsigned camera, unsigned old, unsigned y, unsigned old_y) {
    // Both planes must latch their scroll before scanline zero. Incoming
    // bottom rows can finish streaming later in a downward pan.
    REG(0x14) = camera-20;
    REG(0x16) = y;
    REG(0x18) = (camera>>1)-20;
    REG(0x1a) = y;
    for (unsigned far = 0; far <= 1; far++) {
        unsigned x = camera >> far, prev = old >> far;
        if ((x>>3) != (prev>>3)) {
            unsigned next = (x>>3) + (x > prev ? 25 : 0);
            unsigned slot = next;
            while (slot >= 26) slot -= 26;
            column(far,next,slot,y>>3);
        }
        unsigned top = (y < old_y ? y : old_y)>>3;
        unsigned end = (y < old_y ? old_y : y)>>3;
        while (top < end) {
            unsigned row = top++ + (y < old_y ? 0 : 21);
            // Hoist the atlas and map row lookups out of the DMA loop.
            // An upward pan needs the entire new row by scanline zero.
            const uint32_t *s = scene();
            const uint16_t *ids = (const uint16_t *)(s+(s[MAP_INDEX]>>2));
            const uint32_t *tiles = (const uint32_t *)(ids+19300);
            const uint16_t *line = ids+(far ? (row < 40 ? row*100 : 0) : 4000+row*300);
            volatile uint16_t *map = (volatile uint16_t *)(far ? 0x0600f000 : 0x0600d800);
            map += (row&31)*32;
            unsigned col = x>>3, source = col, tile_row = row;
            if (far) while (source >= 100) source -= 100;
            while (tile_row >= 21) tile_row -= 21;
            if (!far) tile_row += 64;
            unsigned slot = x>>3;
            while (slot >= 26) slot -= 26;
            // The common case has no source wrap. Split at the cache
            // boundary so each DMA advances by a constant tile stride.
            if (row < 40 && source+26 <= (far ? 100u : 300u)) {
                unsigned base = far ? 0x06000000 : 0x06004000;
                unsigned split = 26-slot;
                unsigned tile = slot*21+tile_row;
                for (unsigned i = 0; i < split; ++i, tile += 21) {
                    copy(tiles+8*line[source+i],base+tile*32,8);
                    map[(col+i)&31] = tile;
                }
                tile = tile_row;
                for (unsigned i = split; i < 26; ++i, tile += 21) {
                    copy(tiles+8*line[source+i],base+tile*32,8);
                    map[(col+i)&31] = tile;
                }
                continue;
            }
            for (unsigned i = 0; i < 26; i++) {
                unsigned tile = slot*21+tile_row;
                unsigned id = (far ? row < 40 : row < 50 && source < 300) ? line[source] : 0;
                copy(tiles+8*id,(far ? 0x06000000 : 0x06004000)+tile*32,8);
                map[(col+i)&31] = tile;
                if (++source == 100 && far) source = 0;
                if (++slot == 26) slot = 0;
            }
        }
    }
}

static unsigned active_sprites __attribute__((section(".ewram")));
static const uint32_t *resident[57] __attribute__((section(".iwram.cache")));

__attribute__((section(".iwram.draw"),noinline))
static unsigned actor(unsigned first, unsigned index, int x, int y, int flip, int ox, int oy) {
    const uint32_t *s = index < 256 ? scene() : index < 512 ? (const uint32_t *)(gallery_switch()+4) :
                        index < 768 ? vault_data()+664+vault_data()[3] :
                                      index < 1024 ? second_street(5)+5058+second_street(5)[57] :
                                      index < 1280 ? upper_objects() : index < 1536 ? boss_objects() :
                                      index < 1792 ? aim_objects() : ice_objects();
    const uint32_t *src = s + (s[index&255] >> 2);
    const uint8_t *info = (const uint8_t *)src++;
    int w = info[0], h = info[1];
    if (ox < 0) {
        ox = flip ? w-info[2] : info[2];
        oy = info[3];
    }
    x -= ox;
    y -= oy;
    volatile uint16_t *oam = (volatile uint16_t *)0x07000000;
    for (int j = 0; j < h; j += 32)
        for (int i = 0; i < w; i += 32, src += 128) {
            int dx = x + (flip ? w-32-i : i), dy = y+j;
            if (dx <= -32 || dy <= -32 || dx >= 200 || dy >= 160 || first >= 57) continue;
            unsigned tile = first*16;
            if (index == 227) tile = 57*16+(j/32*3+i/32)*16;
            else if (resident[first] != src) {
                copy(src, 0x06010000 + first*512, 128);
                resident[first] = src;
            }
            oam[first*4] = dy & 255;
            oam[first*4+1] = 0x8000 | (flip ? 0x1000 : 0) | ((dx+20)&511);
            oam[first*4+2] = 0x400 | tile;
            first++;
        }
    return first;
}

static unsigned guard_stagger(int type, unsigned reverse) {
    return trajectories()[884 + 2*(type-1) + reverse];
}

// 26:74A4 lifts the anchor for the entire evasion. 696C and 6C5B
// restore it on expiry. Keep the floor coordinate for the patrol logic.
static int evade_offset(int type, int frame) {
    return ((type == 1 && frame == 34) || (type == 3 && frame == 8)) ? 15 : 0;
}

static int guard_reacting(const StreetState *st) {
    int frame = st->guard_frame;
    int first = guard_stagger(st->variant,0), second = guard_stagger(st->variant,1);
    return (frame >= first && frame < first+3) || (frame >= second && frame < second+3);
}

// Both edge slots reconstruct Y from the floor on each update. Restore
// the final pose adjustment from 26:694A/6963, 6B38/6B4C and 6C23/6C3B.
static int edge_guard_offset(int type, int frame) {
    if (frame == (int)guard_stagger(type,0)+2 || frame == (int)guard_stagger(type,1)+2)
        return type == 1 ? 20 : type == 3 ? 26 : 21;
    return -evade_offset(type,frame);
}

// 28:7101 draws a two-pixel line to the top of the current pose.
static unsigned tether(unsigned n, int x, int length) {
    volatile uint16_t *oam = (volatile uint16_t *)0x07000000;
    volatile uint32_t *tile = (volatile uint32_t *)0x06017f80;
    for (int i = 0; i < 32; ++i) tile[i] = 0x44;
    for (int y = length-32; y > -32 && n < 64; y -= 32, ++n) {
        oam[n*4] = 0x8000 | (y&255);
        oam[n*4+1] = 0x4000 | ((x+20)&511);
        oam[n*4+2] = 1020;
    }
    return n;
}

static void balcony_wall(const StreetState *st, int bare) {
    const uint32_t *s = scene();
    const uint16_t *ids = (const uint16_t *)(s+(s[MAP_INDEX]>>2));
    const uint32_t *tiles = (const uint32_t *)(ids+19000+13*23+1);
    int top = st->view_y < 0 ? 0 : st->view_y>>3;
    int left = st->camera>>3;
    for (int y = 16; y < 39; ++y) {
        if (y < top || y >= top+21) continue;
        for (int x = 23; x < 36; ++x) {
            if (x < left || x >= left+26) continue;
            unsigned tile = 64+(x >= 26 ? x-26 : x)*21+(y >= 21 ? y-21 : y);
            unsigned id = ids[bare ? 19000+(y-16)*13+x-23 : 4000+y*300+x];
            copy(tiles+8*id,0x06004000+tile*32,8);
        }
    }
}

static int guard_height(const StreetState *st) {
    // 26:7624 places both moving slots at the upper landing.
    return st->section == 7 ? (st->floor_y == 161 ? 130 : st->floor_y == 271 ? 240 : 358) : st->section == 6 ? 104 : st->section == 4 ? 120 : st->section == 2 ? 231 : st->section == 3 && st->floor_y == 269 ? 239 : 358;
}

// 21:748E returns early when a turn keeps the same pose. The
// sprite flips, but the crouching anchor stays at its previous side.
static unsigned anchor_side(const StreetState *st, unsigned action) {
    return action == 23 ? st->crouch_anchor : (unsigned)st->facing_left;
}

static void street_frame(const StreetState *st) {
    // Keep the signed logic origin for 26:6748. For display, pin
    // scenery and sprites to map row zero instead of wrapping to FFFB.
    int first_row = st->section == 1 ? 239 : 0;
    int origin = st->view_y < first_row ? first_row : st->view_y;
    int shift = st->view_y-origin;
    const uint8_t *data = (const uint8_t *)(scene()+POSE_DATA);
    unsigned action = st->lcd_action ? st->lcd_action : st->action;
    unsigned pose = data[2*(action-1)+1];
    const uint8_t *offset = data+200+146*(st->hero*2+anchor_side(st,action))+2*pose;
    unsigned n = 0;
    const StreetObject *objects = (const StreetObject *)(scene()+OBJECTS);
    // 28:6F69 draws GO on odd values of D1 (phase is one-based).
    if (st->go && st->object_phase && !(st->object_phase&1))
        n = actor(n,GO_SIGN,160,80,0,0,0);
    if (st->spark) {
        const StreetObject *target = st->section == 3 ? gallery_objects()+4 : objects+st->target;
        n = actor(n,SPARK+st->spark-1,target->x-st->camera,target->y-origin,0,0,0);
    }
    if (st->action >= 28 && st->action <= 30) n = tether(n,st->x,st->y+shift-offset[1]);
    // Bank 28 draws the flying item last. Lower OAM indices win on GBA.
    if (st->shot_age && (unsigned)st->shot_x < 200 &&
        (st->shot_kind != 2 || (unsigned)st->shot_y < 160))
        n = actor(n,184+st->shot_kind,st->shot_x,st->shot_y+shift,0,0,0);
    if (st->lob_frame) {
        int pose = st->lob_frame > 5 ? st->lob_frame-5 : st->lob_frame;
        n = actor(n,220+pose,st->lob_x-st->camera,st->lob_y+shift,0,-1,0);
    }
    // 20:4E3D selects the insertion point in 28:6103 on landing.
    // Redraw the rail over the hero only on the balcony side of the wall.
    if (!st->section && st->layer && st->layer < 4 && st->camera < 282) {
        static const int rails[] = {130,200,274};
        int first = st->layer-1;
        for (int i = first; i < 3; i++) {
            int y = rails[i]-origin;
            if (y > -34 && y < 160) n = actor(n,227,190-st->camera,y,0,0,0);
        }
    }
    // Bank 28:6120 flashes the recovering hero using bits 3 and 4 of 0112.
    if (!st->protection || blink_visible(st->draw_sample))
    {
        int x = st->lcd_action == 52 ? st->lcd_jump_x-st->camera : st->x;
        if (st->action == 24 && st->lcd_action >= 15 && st->lcd_action <= 22)
            x += st->facing_left ? 2 : -2;
        n = actor(n, pose+st->hero*73, x, (st->lcd_action ? st->lcd_y : st->y)+shift, st->facing_left, offset[0], offset[1]);
    }
    // 29:914C draws this railing after the upper patrols.
    if (st->section == 5 && st->camera < 192 && origin > 104) {
        n = actor(n,770,100-st->camera,264-origin,0,0,0);
        n = actor(n,770,65-st->camera,264-origin,0,0,0);
    }
    // 24:6272 draws the low tunnel patrols over both edge guards.
    // Emit them first on GBA, where lower OAM indices take priority.
    if (st->section == 1 && st->ticks) {
        for (int i = 2; i >= 0; --i) {
            const Patrol *p = &st->patrol[i];
            if (p->frame && p->x-st->camera >= -40 && p->x-st->camera <= 240)
                n = actor(n,TUNNEL_PATROL+p->frame-1,p->x-st->camera,p->y+shift,p->dir<0,-1,0);
        }
    }
    if (st->guard_frame) {
        int base = st->variant == 1 ? 187 : st->variant == 3 ? 166 : 146;
        n = actor(n,base+st->guard_frame-1,st->guard-st->camera,
                  guard_height(st)-st->view_y+edge_guard_offset(st->variant,st->guard_frame),st->guard_right,-1,0);
    }
    if (st->rear.frame) {
        int base = st->rear_type == 1 ? 187 : st->rear_type == 3 ? 166 : 146;
        n = actor(n,base+st->rear.frame-1,st->rear.x-st->camera,
                  guard_height(st)-st->view_y+edge_guard_offset(st->rear_type,st->rear.frame),st->rear.dir>0,-1,0);
    }
    for (unsigned i = 0; st->section != 1 && (st->ticks || st->guard_frame) && st->view_y >= 0 && i < (unsigned)patrol_count(st); i++) {
        const Patrol *p = &st->patrol[i];
        if (p->frame && p->x-st->camera >= -40 && p->x-st->camera <= 240 &&
            p->y >= -80 && p->y <= 200)
            n = actor(n,(i < 8 ? 166 : 187)+p->frame-1,
                      p->x-st->camera,p->y-evade_offset(i < 8 ? 3 : 1,p->frame),p->dir>0,-1,0);
    }
    if (st->section == 4) {
        if (st->go && st->object_phase && (st->object_phase&1))
            n = actor(n,519,113-st->camera,87,0,0,0);
        if (st->exit_open)
            n = actor(n,512+st->broken,118-st->camera,82,0,0,0);
    }
    if (st->section == 8) {
        const Patrol *p = st->patrol+16+st->target;
        if (st->target && st->snake.frame)
            n = actor(n,1342,st->snake.x-st->camera,st->snake.y,st->snake.dir > 0,-1,0);
        if (p->frame && !(st->target && p->frame == 32 && p->timer == 2))
            n = actor(n,1280+28*st->target+p->frame,p->x-st->camera,p->y,p->dir>0,-1,0);
    }
    if (st->section == 7) {
        if (st->snake.frame) {
            const Patrol *p = &st->snake;
            n = actor(n,1055+(p->frame == 6),p->x-st->camera,p->y-origin,p->dir>0,-1,0);
            n = actor(n,1048+p->frame,p->x-st->camera,p->y-origin,p->dir>0,-1,0);
        }
        for (int i = 17; i >= 16; --i) {
            const Patrol *p = st->patrol+i;
            if (!p->frame) continue;
            int x = p->x-st->camera, y = p->y-origin;
            unsigned sprite = 1025+p->frame;
            if (p->frame <= 3) n = actor(n,sprite+20,x,y,p->dir>0,-1,0);
            else {
                n = actor(n,sprite+10,x,y,p->dir>0,-1,0);
                n = actor(n,sprite,x,y,p->dir>0,-1,0);
            }
        }
        const uint16_t *grilles = (const uint16_t *)(upper_objects()+38);
        for (int i = 7; i >= 0; --i) {
            int y = st->grille_y[i], x = grilles[2*i]-st->camera;
            if (y && x >= -40 && x <= 240 && y+40 >= origin)
                n = actor(n,1061,x,y-origin,0,-1,0);
        }
        const uint16_t *pos = (const uint16_t *)(second_street(7)+2)+75;
        for (int i = 14; i >= 0; --i) {
            if (i >= 12 && !(st->rewards & (1u<<(i-12)))) continue;
            if (st->collected & (1u<<i)) continue;
            int x = pos[2*i]-st->camera, y = pos[2*i+1]-origin;
            if (x >= 200 || x < -20 || y >= 160 || y < -18) continue;
            static const uint8_t icons[15] = {0,48,1,1,1,1,49,50,51,1,1,52,0,46,47};
            n = actor(n,1024+icons[i],x,y,0,0,0);
        }
    }
    if (st->section == 5) {
        const uint16_t *pos = (const uint16_t *)(second_street(st->section)+37);
        for (int i = 18; i > 0; --i) {
            if ((st->broken | st->collected) & (1u<<i)) continue;
            int x = pos[2*i]-st->camera, y = pos[2*i+1]-origin;
            if (x >= 200 || x < -42 || y >= 160 || y < -62) continue;
            n = actor(n,i < 4 ? 768 : 769,x,y,0,0,0);
        }
    }
    if (st->section == 3) {
        // 24:620B draws FA31 using the shared 25:806A sprite list.
        if (st->gunner && st->camera >= 856 && st->camera <= 1136 && origin <= 180)
            n = actor(n,186+st->gunner,1096-st->camera,140-origin,st->gun_right,-1,0);
        const StreetObject *items = gallery_objects();
        for (int i = 22; i >= 0; --i) {
            const StreetObject *obj = items+i;
            int x = obj->x-st->camera, y = obj->y-origin;
            if (x >= 200 || x < -48 || y >= 160 || y < -92) continue;
            // 23:9685 replaces target 0 in slot 4 and enables ID 3
            // in slot 7. The two ambush slots have different indices.
            if (i == 7) {
                if (!(st->broken & (1u<<4)) || (st->collected & (1u<<3))) continue;
            } else if (!(obj->flags&1) && !(st->exit_open && (obj->flags&6) == 6)) continue;
            if (st->exit_open && (i == 18 || i == 22)) continue;
            if (st->broken & (1u<<i)) continue;
            unsigned sprite = obj->frames[st->object_phase];
            if (sprite) n = actor(n,255+sprite,x,y,!!(obj->transform&4),0,0);
        }
    }
    for (int i = st->section ? -1 : 16; i >= 0; --i) {
        const StreetObject *obj = objects+i;
        int x = obj->x-st->camera, y = obj->y-origin;
        if (x >= 200 || x <= -49 || y >= 160 || y <= -52) continue;
        unsigned sprite = obj->frames[st->object_phase];
        if (st->exit_open && obj->id == 15) continue;
        if (st->exit_open && obj->id == 16) sprite = objects[14].frames[0];
        if (obj->id < 3 && (st->broken & (1u<<obj->id))) sprite = BROKEN_TARGET;
        if ((obj->id == 5 || obj->id == 6) && (st->broken & (1u<<obj->id)))
            sprite = (st->broken & (1u<<(16+obj->id))) ? BROKEN_PROP : HIT_PROP;
        if (obj->id == 7 && (st->broken & 1)) sprite = AMMO_PICKUP;
        if (sprite && !(st->collected & (1u<<obj->id)))
            n = actor(n,sprite,x,y,0,0,0);
    }

    // This group ends at Y 204 even though the artwork extends to 212.
    const uint16_t *group = (const uint16_t *)(scene()+DECOR_GROUP);
    if (!st->section && st->camera+200 > group[0] && st->camera < group[1] &&
        origin+160 > group[2] && origin < group[3]) {
        for (unsigned i = 4; i < 8; i += 2)
            n = actor(n,DECORATION,group[i]-st->camera,group[i+1]-origin,0,0,0);
    }
    unsigned old_count = active_sprites;
    active_sprites = n;
    for (; n < old_count; n++) ((volatile uint16_t *)0x07000000)[n*4] = 0x200;
}


// 26:60D3 and 760E. The right edge slot starts at camera + 220.
// The previous insertion point leaves a 100 pixel exclusion interval.
// 26:7679. The front and rear slots share floor-specific patrol limits.
static int bridge_spawn(const StreetState *st, int rear) {
    static const uint16_t windows[][5] = {
        {161,0,3600,50,3380}, {389,0,600,50,430},
        {389,800,1800,800,1580}, {389,2550,3200,2550,2980},
        {389,3450,3800,3400,3580}, {271,0,1650,200,1480},
        {271,2300,3000,2300,2780}, {271,3200,3600,3200,3380}
    };
    int x = st->camera+st->x;
    for (unsigned i = 0; i < sizeof windows/sizeof *windows; ++i) {
        const uint16_t *w = windows[i];
        if (st->floor_y == w[0] && x >= w[1] && x <= w[2])
            return rear ? st->camera >= w[3] : x >= w[3] && st->camera <= w[4];
    }
    return 0;
}

// 26:7F62 and 24:675F select 25:90A8 from Level 2 onward.
// Hard and Nightmare both use 3. Only the low two bits hold resistance.
static unsigned guard_resistance(const StreetState *st) {
    const uint8_t *table = st->section > 4 ?
        (const uint8_t *)(upper_objects()+36) : trajectories()+504;
    return table[st->difficulty];
}

static void spawn_guard(StreetState *st) {
    int x = st->camera + st->x;
    // Bank 26:760E, 7619 and 7624 use different insertion windows.
    if (st->section == 7) {
        if (!bridge_spawn(st,0)) return;
    } else if (st->section == 5) {
        if (x < 60 || st->camera > 1450 || x > second_gates(st)[1]) return;
    } else if (st->section == 3) {
        // 26:762F chooses a spawn interval by the current floor.
        if (st->floor_y == 389) {
            if (x < 50 || (x <= 330 ? st->camera > 126 : x < 1600 || st->camera > 2880)) return;
        } else if (st->floor_y != 269 || x < 560 || x > 1470 || st->camera > 1250) return;
    } else if (x < (st->section == 2 ? 340 : 50) || x > (st->section ? 750 : street_limits()[1]) ||
        st->camera > (st->section == 2 ? 480 : st->section ? 580 : 2100) ||
        (x >= st->rear_spawn && x > st->last_spawn-150 && x <= st->last_spawn-50)) return;
    // 26:6128 records the insertion point before the vertical culling test.
    st->last_spawn = st->camera+220;
    if (st->view_y+220 < guard_height(st) || (st->section == 1 && st->view_y < 239)) return;
    st->variant = guard_kind(st->actor_sample,st->section,st->rear_type,0);
    st->guard_lives = guard_resistance(st);
    st->guard_right = 0;
    st->guard = st->last_spawn;
    st->guard_frame = 1;
    st->guard_timer = 1;
    st->half_step = 0;
}

enum { ALL_ITEMS = 0x3e };

static unsigned item_icon(const StreetState *st) {
    if (st->hide_ammo && st->item < 2) return st->item ? 137 : 120;
    return 71+st->item;
}

static void street_hud(StreetState *st) {
    REG(8) = (26<<8) | (2<<2);
    REG(10) = (27<<8) | (1<<2) | 2;
    REG(12) = (30<<8) | 3;
    clear_map(0);
    unsigned base = patch(0,65+st->hero,128);
    base = patch(0,67+st->difficulty,base);
    patch(0,item_icon(st),base);
    // BG0 index 0 shares the scenery block. Reserve a transparent tile
    // above the scroll caches for the blank portions of the HUD.
    volatile uint16_t *map = (volatile uint16_t *)0x0600d000;
    for (unsigned i = 0; i < 640; i++) if (!map[i]) map[i] = 128;
}

// Only snapshots live in StreetState. They also let the emulator probe
// distinguish the actor decision from the subsequent display sample.
static void sample_timer(StreetState *st) {
    const CartTimer *t = &snd.timer;
    st->timer_divider = t->b4;
    // The LCD scheduler quantises actor steps to a GBA refresh. Sample
    // the nearest B4 release so a slightly early step does not read the
    // previous decision. This never advances the physical IRQ counter.
    st->actor_sample = (uint8_t)(t->value + t->b4 - (t->b4 <= 5 ? 0 : 10));
    st->draw_sample = t->value;
    st->evade_sample = st->actor_sample;
}

static void street_start(StreetState *st, unsigned keys, int restarting) {
    sample_timer(st);
    st->lcd_action = 0;
    st->buffer_ticks = st->opening_throw = 0;
    st->blades = st->slide = 0;
    active_sprites = 64;
    // Reserve six OBJ chunks below the tether for the shared balcony rail.
    const uint32_t *s = scene();
    copy(s+(s[227]>>2)+1,0x06010000+57*512,6*128);
    for (unsigned i = 0; i < 57; ++i) resident[i] = 0;
    st->falling = st->attack_live = st->recovering = st->queued_stride = st->hit_clock = st->held_direction = 0;
    st->view_y = 239;
    st->floor_y = 389;
    // 0288 starts at zero and wraps on the first timer event. The
    // opening has consumed 59 events when the street loop takes over.
    st->object_timer = 256-59;
    st->layer = 4;
    st->object_phase = st->queued_effect = st->broken = st->pickup_delay = 0;
    st->spark = st->target = 0;
    st->shot_age = st->score = st->collected = 0;
    st->duration = st->rise = 0;
    st->chain = st->travel = st->drop = 0;
    st->remaining = trajectories()[890+2*st->difficulty];
    st->second_remaining = trajectories()[891+2*st->difficulty];
    st->go = st->exit_open = st->section = 0;
    st->bar_timer = st->impact = 0;
    if (!restarting) st->ammo[0] = st->ammo[1] = 10;
    const uint16_t *spawn = (const uint16_t *)(trajectories()+524);
    st->x = 70;
    st->y = 109 + 7*st->hero;
    st->leaving_intro = 0;
    st->action = 53;
    st->ticks = st->run = st->camera = st->facing_left = 0;
    for (unsigned i = 0; i < 15; i++, spawn += 5) {
        if (i == 8) spawn = (const uint16_t *)(trajectories()+900);
        Patrol *p = &st->patrol[i];
        p->x = spawn[0];
        p->y = spawn[1]-239;
        p->left = spawn[2];
        p->right = spawn[3];
        p->dir = spawn[4]&64 ? 1 : -1;
        p->frame = i == 10 || i == 13 || i == 14 ? 14 : 1;
        p->timer = i || restarting ? 2 : 1;
        p->lives = guard_resistance(st);
        p->half = 0;
    }
    st->lob_frame = 0;
    st->last_spawn = 0;
    st->rear.frame = st->rear_type = st->rear_spawn = 0;
    st->rear.x = st->rear.y = st->rear.timer = st->rear.half = st->rear.lives = 0;
    st->rear.left = st->rear.right = 0;
    st->rear.dir = 1;
    if (restarting) {
        st->guard_frame = 0;
        st->variant = 1;
    } else spawn_guard(st);
    st->health = 20;
    static const uint8_t lives[] = {5,3,3,1};
    st->lives = lives[st->difficulty];
    st->protection = 0;
    st->half_step = st->freeze = st->phase = 0;
    // At spawn the first two half-steps are unobstructed. Turning left
    // consumes the first one (21:60AE, 22:815C). Avoid a full terrain
    // scan while the HUD and first set of objects share one VBlank.
    if (keys == LEFT || keys == RIGHT) {
        st->facing_left = keys == LEFT;
        st->x = st->facing_left ? 68 : 74;
        st->run = st->facing_left ? 1 : 2;
        st->action = 15;
    }
    street_hud(st);
    st->screen_x = st->subframes = 0;
    st->screen_y = 239;
    scroll(0,0,239,239);
    street_frame(st);
    REG(0x40) = (20<<8) | 220;
    REG(0x44) = 160;
    REG(0x48) = 0x17;
    REG(0x4a) = 1;
    REG(0) = 0x3740;
}

// The screen-relative 2x2 checker starts at world (0,239). Swap its
// two BG colors when the scroll changes parity. Art above it keeps 1..4.
static void interior_fill(int camera, int y) {
    volatile uint16_t *palette = (volatile uint16_t *)0x05000000;
    unsigned odd = (camera ^ y) & 1;
    tint.odd = odd;
    // Slots 5 and 6 belong to the bezel in every scene.
    palette[7] = palette[2-odd];
    palette[8] = palette[1+odd];
}

static void street_colors(unsigned paused) {
    tint.dim = paused;
    tint.flash = 0;
    volatile uint16_t *palette = (volatile uint16_t *)0x05000000;
    const uint16_t *colors = picker.color;
    for (unsigned i = 1; i <= 4; i++) {
        palette[16+i] = colors[i];
        palette[256+i] = palette[i] = colors[paused && i < 4 ? i+1 : i];
    }
}

static void pause_street(unsigned paused) {
    volatile uint16_t *map = (volatile uint16_t *)0x0600d000;
    street_colors(paused);
    if (paused) patch(0,77,320);
    for (unsigned y = 5; y <= 15; y++)
        for (unsigned x = 3; x <= 25; x++) {
            unsigned index = 32*y+x;
            map[index] = paused ? map[index] | 0x1000 : 128;
        }
}

static void health_bar(unsigned health) {
    // At LCD x=40 the border begins halfway through the tile. Use private
    // tiles for the mutable bar so that blank HUD tiles remain shared.
    volatile uint16_t *map = (volatile uint16_t *)0x0600d000;
    volatile uint32_t *tiles = (volatile uint32_t *)0x06008000;
    for (unsigned ty = 1; ty <= 2; ty++) {
        for (unsigned tx = 7; tx <= 12; tx++) {
            unsigned next = 224 + (ty-1)*6 + tx-7;
            unsigned old = map[ty*32+tx];
            for (unsigned sy = 0; sy < 8; sy++) {
                unsigned row = tiles[old*8 + sy];
                if (ty*8+sy >= 15 && ty*8+sy < 23) {
                    for (unsigned sx = 0; sx < 8; sx++) {
                        unsigned x = tx*8 + sx;
                        if (x >= 61 && x < 101) {
                            unsigned ink = x < 101-2*health ? 1 : 4;
                            row = (row & ~(15u << (4*sx))) | (ink << (4*sx));
                        }
                    }
                }
                tiles[next*8+sy] = row;
            }
            map[ty*32+tx] = next;
        }
    }
}

// Digits cross tile boundaries. Preserve the icon and the adjacent HUD pixels.
static void hud_number(unsigned value, unsigned right, unsigned top, unsigned count, unsigned base) {
    volatile uint16_t *map = (volatile uint16_t *)0x0600d000;
    volatile uint32_t *tiles = (volatile uint32_t *)0x06008000;
    const uint32_t *glyphs = (const uint32_t *)(trajectories()+32);
    unsigned first = (right-8*(count-1))/8;
    for (unsigned i = 0; i < count; i++, value /= 10, right -= 8) {
        const uint32_t *glyph = glyphs + 8*(value%10);
        for (unsigned y = 0; y < 7; y++) {
            for (unsigned x = 0; x < 6;) {
                unsigned col = (right+x)/8, row = (top+y)/8;
                unsigned id = base+(row-top/8)*(count+1)+col-first;
                unsigned index = row*32+col;
                if (map[index] != id) {
                    for (unsigned j = 0; j < 8; j++) tiles[id*8+j] = tiles[map[index]*8+j];
                    map[index] = id;
                }
                unsigned shift = 4*((right+x)&7);
                unsigned width = 8-shift/4;
                if (width > 6-x) width = 6-x;
                unsigned mask = (1u<<(4*width))-1;
                unsigned ink = (glyph[y]>>(4*x))&mask;
                unsigned slot = id*8+((top+y)&7);
                tiles[slot] = (tiles[slot]&~(mask<<shift)) | (ink<<shift);
                x += width;
            }
        }
    }
}

// 28:6F0C places the digits six pixels apart, unlike score and ammo.
// Both writes touch tile 243. Keep its left two pixels for the tens.
static void hud_lives(unsigned lives) {
    hud_number(lives/10,44,16,1,242);
    hud_number(lives,50,16,1,243);
}

// 21:782A advances the projectile every other update. Test the swept area
// on the next actor update (26:74AF), including the seven-pixel margin.
static void projectile_step(StreetState *st) {
    if (!st->shot_age || ++st->shot_age % 2 == 0) return;
    unsigned step = st->shot_age/2;
    const int8_t *v = (const int8_t *)trajectories()+12*(st->shot_kind==2);
    if (step >= (st->shot_kind==2 ? 8 : 6) || (unsigned)st->shot_x >= 200 ||
        (st->shot_kind == 2 && (unsigned)st->shot_y >= 160) ||
        (!v[2*step] && !v[2*step+1])) {
        st->shot_age = 0;
        return;
    }
    st->shot_x += st->shot_dir*v[2*step];
    st->shot_y += v[2*step+1];
}

static unsigned boss_bar_width(const StreetState *st, unsigned lives) {
    return ((const uint8_t *)(boss_objects()+63))[160+16*st->difficulty+lives];
}

static void enemy_bar(int left, int visible, unsigned width) {
    volatile uint16_t *map = (volatile uint16_t *)0x0600d000;
    volatile uint32_t *tiles = (volatile uint32_t *)0x06008000;
    unsigned x = left ? 30 : 130;
    for (unsigned col = x/8; col <= (x+73)/8; ++col) {
        // A defeat can redraw the score and start another reaction on
        // the same VBlank. Unmapping the bar needs no tile uploads.
        if (!visible) {
            map[18*32+col] = map[19*32+col] = 128;
            continue;
        }
        unsigned id = 256+col;
        uint32_t mask = 0, fill = 0;
        for (unsigned i = 0; i < 8; i++) {
            unsigned px = col*8+i;
            if (px >= x && px < x+74) {
                mask |= 1u<<(4*i);
                fill |= 1u<<(4*i);
            }
            // 28:701B subtracts the table width directly. The first
            // Hard and Nightmare hits extend 1/2 px past the border.
            if (px >= x+73-width && px < x+73)
                fill = (fill & ~(15u<<(4*i))) | (4u<<(4*i));
        }
        // The six rows span two tiles at LCD y=150.
        for (unsigned j = 0; j < 8; j++) {
            tiles[id*8+j] = j == 6 ? mask : j == 7 ? fill : 0;
            tiles[(id+32)*8+j] = j < 3 ? fill : j == 3 ? mask : 0;
        }
        map[18*32+col] = id;
        map[19*32+col] = id+32;
    }
}

// 21:76EF accumulates signed deltas. The last two bytes are the
// vertical offset from the anchor and the height from that top edge.
typedef struct { int left, right, top, bottom; } StrikeBounds;

// 21:727A writes 0289..0291 once, before the next displacement.
// Both actors and scenery read the same world-space strike.
static void begin_kick(StreetState *st) {
    st->kick_x = st->camera + st->x;
    st->kick_y = st->view_y + st->y;
    st->kick_stride = st->action == 52;
    st->action = trajectories()[464+29];
}

static int strike_bounds(const StreetState *st, StrikeBounds *box) {
    if (st->action == 12) return 0;
    unsigned action = st->action == 48 ? 12 : st->action;
    if (action < 4 || action > 14) return 0;
    const int8_t *r = (const int8_t *)trajectories()+352+55*st->hero+5*(action-4);
    if (!(r[0]&1)) return 0;
    int x = action == 10 ? st->kick_x-st->camera : st->x;
    int y = action == 10 ? st->kick_y-st->view_y : st->y;
    box->left = x + (st->facing_left ? -r[1]-r[2] : r[1]);
    box->right = box->left+r[2];
    box->top = y+r[3];
    box->bottom = box->top+r[4];
    return 1;
}

// 21:786F..7909 writes the sweep once. Both 26:74AF and
// 24:6D5B compare it to the target, including both endpoints.
static int shot_hits(const StreetState *st, int left, int right, int top, int bottom) {
    if (st->shot_age >= 2) {
        unsigned step = st->shot_age/2;
        if (!(st->shot_age & 1)) step--;
        const int8_t *v = (const int8_t *)trajectories()+12*(st->shot_kind==2);
        int x = st->shot_x, old = x-st->shot_dir*v[2*step];
        if ((st->shot_dir > 0 ? old <= right && x >= left : x <= right && old >= left) &&
            // 21:78FE replaces both Y bounds with the visible world interval.
            (st->shot_kind==2 ? top <= 159 && bottom >= 0 :
             st->shot_y >= top && st->shot_y-10 <= bottom)) return 1;
    }
    return 0;
}

static inline __attribute__((always_inline)) int actor_hit(StreetState *st, int target, int y, int height, int below) {
    if (shot_hits(st,target-7,target+7,y-height,y+below)) return 2;
    StrikeBounds box;
    if (strike_bounds(st,&box) && box.right >= target-7 && box.left <= target+7 &&
        box.top <= y+below && box.bottom >= y-height) return 1;
    return 0;
}

static int guard_hit(StreetState *st, int target, int y, int height) {
    return actor_hit(st,target,y,height,31);
}

static int floor_anchor(const StreetState *st, unsigned action);

static void apply_damage(StreetState *st, unsigned amount, int sound) {
    if (st->protection || !st->lives) return;
    if (sound) effect(19);
    // 24:76F6 enters 77AF only on borrow. Zero HP is still playable.
    int lost = st->health < amount;
    if (lost) {
        st->health = 20;
        hud_lives(--st->lives);
        st->falling = st->recovering = 0;
    } else st->health -= amount;
    health_bar(st->health);
    // 24:770C clears C9 bits 0 and 1 but leaves 0211 intact.
    // 21:6FD1 consumes the queued run pose when the five hit ticks end.
    st->hit_clock = !lost && st->queued_stride && !st->recovering ? 9 : 0;
    if (st->hit_clock) st->recovering = 1;
    st->queued_stride = 0;
    st->freeze = lost ? 40 : 9;
    st->phase = 3; // four idle ticks unless interrupted at 21:6E3E
    // 21:756B clears CF.3 on the standing continuation, not pose 36.
    st->hook_recoil = st->action >= 28 && st->action <= 35;
    st->action = lost ? 46 : 36;
    st->duration = st->rise = st->travel = st->drop = st->chain = 0;
    st->y = floor_anchor(st,st->action);
    st->run = 0;
    st->facing_left = 0;
}

static void damage_points(StreetState *st, unsigned amount) {
    apply_damage(st,amount,1);
}

static void damage_hero(StreetState *st) {
    damage_points(st,1);
}

// 20:4B76 compares the hero anchor with the open horizontal interval.
// The two vertical comparisons are independent. The lob supplies the
// lower bound first and the upper bound second, unlike a melee attack.
static int hero_hit(const StreetState *st, int left, int right, int first, int second) {
    // 24:766B skips the ordinary damage pass during Ice Blast Cape.
    if (st->action == 99 || st->protection || !st->lives) return 0;
    const uint8_t *flags = (const uint8_t *)(scene()+POSE_DATA);
    if (flags[2*st->action-2]&0x10) return 0;
    int x = st->camera+st->x;
    if (x <= left || x >= right) return 0;
    const uint8_t *poses = (const uint8_t *)(scene()+POSE_DATA);
    unsigned pose = poses[2*st->action-1];
    int top = st->y-poses[201+146*(st->hero*2+st->facing_left)+2*pose];
    int bottom = st->y+st->floor_y-st->view_y-floor_anchor(st,st->action);
    return top <= second && bottom >= first;
}

// 26:72D7 uses the wind-up pose and asymmetric open X intervals.
// 24:7693 faces the hero toward the attacker on contact.
static void melee_hit(StreetState *st, int x, int y, int dir, unsigned id) {
    const uint8_t *info = (const uint8_t *)(scene()+(scene()[id]>>2));
    int top = y-info[3]+9;
    if (hero_hit(st,x+(dir>0 ? 8 : -28),x+(dir>0 ? 28 : -12),top,top+25)) {
        int retreat = st->action >= 15 && st->action <= 22 && st->facing_left == (dir < 0);
        damage_hero(st);
        st->facing_left = dir > 0;
        if (retreat) {
            st->recovering = 2;
            st->hit_clock = 0;
        }
    }
}

// 26:69CD and 6A03 use one shared FA24 slot. Directions have identical
// graphics but different trajectory entries and damage flags.
static void start_lob(StreetState *st, int x, int y, int dir) {
    if (st->lob_frame) return;
    st->lob_frame = dir > 0 ? 6 : 1;
    st->lob_timer = 10;
    st->lob_x = x+20*dir;
    st->lob_y = y-60;
}

// 26:6F87 dispatches through 8888. The first pose remains attached
// for ten ticks, then the projectile advances in four-tick increments.
static void lob_step(StreetState *st) {
    static const int8_t dy[] = {-20,10,30,30};
    if (!st->lob_frame) return;
    int from_left = st->lob_frame > 5;
    int pose = st->lob_frame-(from_left ? 5 : 0);
    if (!--st->lob_timer) {
        if (pose == 5) {
            st->lob_frame = 0;
            return;
        }
        st->lob_y += dy[pose-1];
        st->lob_x += from_left ? 20 : -20;
        ++pose;
        ++st->lob_frame;
        st->lob_timer = 4;
    }
    if (pose > 1 && hero_hit(st,st->lob_x-10,st->lob_x+10,st->lob_y+10,st->lob_y-10)) {
        damage_hero(st);
        st->facing_left = from_left;
        st->lob_frame = 0;
    }
}

// 26:6ABD, 7252 and 731D. Guard decisions use the hero anchor, then test
// the attack rectangle separately against the current vertical bounds.
static void show_hit(StreetState *st, int hit, unsigned lives) {
    if (hit == 1) {
        effect(1);
        st->impact = st->floor_y == 389 && st->rear_type == 1 && st->variant == 1 ? 5 : 4;
    }
    if (st->bar_timer) enemy_bar(st->bar_left,0,0);
    st->bar_timer = 15;
    st->bar_left = st->facing_left;
    // 26:6A89 combines the section's bar class (25:803C) with the
    // remaining hits. Its four rows match the starting resistance.
    st->bar_width = trajectories()[508+4*guard_resistance(st)+lives];
    enemy_bar(st->bar_left,1,st->bar_width);
}

static void defeat(StreetState *st, unsigned points) {
    st->bar_timer = 0;
    enemy_bar(st->bar_left,0,0);
    // 26:6C8E consumes EA first. Defeats before the separator cannot
    // reduce EB even after the first GO sign has appeared.
    if (st->section != 6 && st->remaining) {
        if (!--st->remaining && st->section != 3) st->go = 1;
    } else if (st->second_remaining && st->camera+st->x >= ((st->section == 5 || st->section == 7) ? second_gates(st)[0] : st->section == 3 ? ((const uint16_t *)factory_data())[7] : street_limits()[0])) {
        if (!--st->second_remaining) st->go = 2;
    }
    st->score += points;
    hud_number(st->score,196,16,8,244);
}

// Only the handlers at 26:740D and 7421 test attack flag 10h.
// Type 2 uses 7417, and projectile contacts bypass this branch.
static int evade_low(const StreetState *st, int hit) {
    if (hit != 1 || st->action != 48) return 0;
    unsigned flags = trajectories()[352+55*st->hero+5*(12-4)];
    return (flags & 0x10) && guard_evades(st->evade_sample,trajectories()[970+st->difficulty]);
}

// 26:71B9 uses 24:7063 for the two moving edge slots. Unlike fixed
// patrols, F801 and F809 do not follow the hero between the two bounds.
static int edge_walk(const StreetState *st, int *x, int dir) {
    int left = 50, right = 2360;
    switch (st->section) {
    case 1: right = 730; break;
    case 2: left = 340; right = 760; break;
    case 3:
        if (*x <= 536) right = 325;
        else if (*x > 1470 || st->floor_y == 389) { left = 635; right = 3100; }
        else { left = 555; right = 1470; }
        break;
    case 5: left = 30; right = 1500; break;
    case 7:
        left = 20;
        right = 3710;
        if (guard_height(st) == 358) {
            if (*x <= 1800) right = 1800;
            else { left = 2170; right = 3840; }
        } else if (guard_height(st) == 240) {
            if (*x <= 1690) right = 1690;
            else left = 2316;
        }
        break;
    }
    *x += 2*dir;
    if (dir < 0 ? *x > left : *x < right) return dir;
    *x = dir < 0 ? left : right;
    const uint8_t *poses = (const uint8_t *)(scene()+POSE_DATA);
    unsigned pose = poses[2*st->action-1];
    int top = st->y+st->view_y-poses[201+146*(st->hero*2+st->facing_left)+2*pose];
    int bottom = st->y+st->floor_y-floor_anchor(st,st->action);
    if (top <= guard_height(st) && bottom >= guard_height(st) &&
        (st->camera+st->x-*x)*dir > 0) return dir;
    return -dir;
}

static void walk_front(StreetState *st) {
    st->guard_right = edge_walk(st,&st->guard,st->guard_right ? 1 : -1) > 0;
}

static int guard_anchor(int kind, int frame) {
    unsigned id = (kind == 1 ? 187 : kind == 2 ? 146 : 166)+frame-1;
    return ((const uint8_t *)scene())[scene()[id]+3];
}

static void guard_step(StreetState *st) {
    if (!st->guard_frame) {
        spawn_guard(st);
        return;
    }
    // 26:75B7..75F3 clears the slot before dispatch, including during
    // recoil. Both endpoints are inside. Respawn on the next tick.
    int y = guard_height(st)-st->view_y;
    if (st->guard < st->camera-40 || st->guard > st->camera+240 ||
        y < -60 || y > 220 || (st->section == 1 && st->view_y < 239)) {
        st->guard_frame = 0;
        return;
    }
    // Level 1 Stage 1. 26:67CA loads FE from byte 6 of the current
    // pose. A kick can pass above a type 2 sprint (74D5). The 31 at
    // 741C extends the lower edge only. Other stages are unchanged.
    int sprint = st->variant == 2 && st->guard_frame >= 5 && st->guard_frame <= 10;
    int height = (st->section < 3 && st->action == 10 && sprint) || st->shot_age >= 2 ?
                 guard_anchor(st->variant,st->guard_frame) : 31;
    int hit = !guard_reacting(st) && !evade_offset(st->variant,st->guard_frame) ? guard_hit(st,st->guard-st->camera,y,height) : 0;
    if (st->variant != 2 && evade_low(st,hit)) {
        st->guard_frame = st->variant == 1 ? 34 : 8;
        // The cartridge sets seven and immediately decrements F6.
        st->guard_timer = 6;
        return;
    }
    if (hit) {
        st->guard_frame = guard_stagger(st->variant,st->facing_left);
        st->guard_timer = 3;
        // 26:68CC clears the two remaining-hit bits for a projectile.
        if (hit == 2) st->guard_lives = 0;
        show_hit(st,hit,st->guard_lives);
        return;
    }
    if (st->attack_live && st->guard_frame == 11 && st->variant == 2 &&
        hero_hit(st,st->guard+(st->guard_right ? 14 : -38),st->guard+(st->guard_right ? 38 : -14),guard_height(st)-st->view_y,guard_height(st)+10-st->view_y)) {
        st->attack_live = 0;
        damage_hero(st);
    }
    if (--st->guard_timer) return;
    unsigned frame = st->guard_frame;
    int gap = st->guard - st->camera - st->x;
    int strike = 0;
    if (st->variant != 2) {
        // 26:68F1 and 6BDA move before checking range. 737C and 729B
        // also run when the idle timer expires without displacement.
        int heavy = st->variant == 1;
        int walking = heavy ? frame >= 5 && frame <= 10 : frame >= 2 && frame <= 7;
        if (walking) {
            walk_front(st);
            gap = st->guard - st->camera - st->x;
        }
        if (st->guard_right) gap = -gap;
        if (walking || frame == 1) {
            const uint8_t *poses = (const uint8_t *)(scene()+POSE_DATA);
            unsigned pose = poses[2*st->action-1];
            int top = st->y-poses[201+146*(st->hero*2+st->facing_left)+2*pose];
            int in_reach = top+st->view_y <= guard_height(st) && st->y+st->floor_y-floor_anchor(st,st->action) >= guard_height(st);
            if (gap > 0 && gap <= 25 && in_reach) {
                st->guard_frame = heavy ? 2 : 9;
                st->guard_timer = 3;
                return;
            }
            // 26:73BE enters the long-range wind-up only at exactly 100.
            if (heavy && gap == 100 && st->guard-st->camera < 200 && in_reach) {
                st->guard_frame = 19;
                st->guard_timer = 10;
                return;
            }
            if (walking) {
                st->half_step ^= 1;
                if (st->half_step) {
                    st->guard_timer = 2;
                    return;
                }
            }
        }
        const uint8_t *table = heavy ? trajectories()+604+70*st->difficulty :
                                        actions()-4*38+38*st->difficulty;
        st->guard_frame = table[2*frame];
        st->guard_timer = table[2*frame+1];
        strike = st->guard_frame == (heavy ? 4 : 11);
        if (heavy && st->guard_frame == 20) start_lob(st,st->guard,guard_height(st)-st->view_y,st->guard_right ? 1 : -1);
    } else {
        if (frame == 11) {
            st->guard_frame = 1;
            st->guard_timer = 2;
            return;
        }
        if (frame <= 10) {
            int fast = frame >= 5;
            if (st->guard_right) gap = -gap;
            if (gap > 0 && gap <= 35 && st->action != 47 &&
                st->y+st->floor_y-floor_anchor(st,st->action) >= guard_height(st)) {
                st->guard_frame = fast ? 11 : 12;
                st->guard_timer = fast ? 12 : 7;
                strike = fast;
            } else {
                walk_front(st);
                st->guard_timer = fast ? 1 : 2;
                st->half_step ^= 1;
                if (st->half_step) return;
            }
        }
        if (frame >= 12 || st->guard_frame == (int)frame) {
            const uint8_t *next = (const uint8_t *)(scene()+POSE_DATA) + 200+584+4 + 42*st->difficulty + 2*frame;
            st->guard_frame = next[0];
            st->guard_timer = next[1];
            if (st->guard_frame == 1 && frame < 11) {
                st->guard_frame = walk_pose(st->actor_sample);
            }
            strike = st->guard_frame == 14;
        }
    }
    unsigned front = guard_stagger(st->variant,0), back = guard_stagger(st->variant,1);
    if (frame == front || frame == back) {
        if (st->guard_lives) {
            st->guard_lives--;
            st->guard_frame = 1;
            st->guard_timer = 7;
            return;
        }
        defeat(st,st->variant == 2 ? 750 : 500);
    }
    if (frame == front) st->guard += 20;
    if (frame == back) st->guard -= 20;
    if (st->variant != 2) {
        int shift = st->variant == 1 ? 10 : 5;
        if (frame == front+1) st->guard += shift;
        if (frame == back+1) st->guard -= shift;
    }
    if (strike) {
        if (st->variant == 2) {
            st->attack_live = st->guard_frame == 11;
            if (hero_hit(st,st->guard+(st->guard_right ? 14 : -38),st->guard+(st->guard_right ? 38 : -14),guard_height(st)-st->view_y,guard_height(st)+10-st->view_y)) {
                st->attack_live = 0;
                damage_hero(st);
            }
        } else {
            melee_hit(st,st->guard,guard_height(st)-st->view_y,st->guard_right ? 1 : -1,(st->variant == 1 ? 187 : 166)+frame-1);
        }
    }
}

static int cycle_item(StreetState *st) {
    // 21:6116, 6E76 and 719C allow cycling without cancelling the
    // current attack or flight. CF.3 locks the hook until 21:756B.
    int pose = st->action;
    if (pose == 36 && st->hook_recoil) return 0;
    if ((pose >= 28 && pose <= 35) || pose == 50 || (pose >= 57 && pose <= 61)) return 0;
    // 21:6D86 visits the two ammo slots first, then the three flag slots.
    static const unsigned masks[] = {2,16,4,8,32};
    do {
        if (++st->item == 5) st->item = 0;
    } while (!(st->items & masks[st->item]));
    return 1;
}

static void refresh_item(const StreetState *st) {
    volatile uint16_t *map = (volatile uint16_t *)0x0600d000;
    for (unsigned y = 1; y < 3; y++)
        for (unsigned x = 13; x <= 16; x++) map[32*y+x] = 128;
    patch(0,item_icon(st),200);
    if (!st->hide_ammo && st->item < 2) hud_number(st->ammo[st->item],125,14,2,236);
}

// 26:7105 checks the active list at F91C before either half-step.
// Edge actors wait behind a fixed patrol, but still cycle their poses.
static int patrol_ahead(const StreetState *st, int x, int dir) {
    for (unsigned i = 0; i < (unsigned)patrol_count(st); ++i) {
        const Patrol *p = &st->patrol[i];
        if (p->frame && p->x-st->camera >= -40 && p->x-st->camera <= 240 &&
            p->y+st->view_y == guard_height(st) && (unsigned)((p->x-x)*dir) <= 25)
            return 1;
    }
    return 0;
}

// Bank 26:6BDA and 71B9. Reverse on reaching the endpoint, before
// drawing the sprite. A movement half-step and a pose change have independent timers.
static void patrol_step(StreetState *st, Patrol *p) {
    // 26:6710 skips the timer as well as rendering outside the active window.
    if (!p->frame || p->x-st->camera < -40 || p->x-st->camera > 240 ||
        p->y < -80 || p->y > 200) return;
    const uint8_t *bounds = (const uint8_t *)(scene()+POSE_DATA) + 200+584+4+4*42;
    int rear = p == &st->rear;
    int heavy = rear ? st->rear_type == 1 : p >= st->patrol+8;
    const uint8_t *stagger = trajectories()+884+(heavy ? 0 : 4);
    int reaction = p->frame-stagger[p->dir>0];
    // Pose 15 dispatches straight to the timer (26:83CF -> 68E3,
    // 26:85B7 -> 6BCC). A stagger here would strand the guard in midair.
    int dropping = p->frame == 15 && (heavy || st->section == 4 || st->section == 6);
    if (!dropping && p->frame != (heavy ? 34 : 8) && (unsigned)reaction > 2 && !st->impact && (st->shot_age >= 2 ||
        (st->action >= 4 && st->action <= 14) || st->action == 48)) {
        unsigned id = (heavy ? 187 : 166)+p->frame-1;
        const uint8_t *info = (const uint8_t *)(scene()+(scene()[id]>>2));
        int hit = guard_hit(st,p->x-st->camera,p->y,info[3]);
        if (evade_low(st,hit)) {
            p->frame = heavy ? 34 : 8;
            p->timer = 6;
            return;
        }
        if (hit) {
            p->dir = st->facing_left ? 1 : -1;
            p->frame = stagger[st->facing_left];
            p->timer = 3;
            if (hit == 2) p->lives = 0;
            show_hit(st,hit,p->lives);
            return;
        }
    }
    if (--p->timer) return;
    // 26:699C and 6C61 consume one life after the stagger expires.
    if (reaction == 0) {
        if (p->lives) {
            --p->lives;
            p->frame = 1;
            p->timer = 7;
            return;
        }
        defeat(st,500);
        p->x -= 20*p->dir;
    } else if (reaction == 1) {
        p->x -= (heavy ? 10 : 5)*p->dir;
        p->y += heavy ? 20 : 26;
    }
    // 26:6980 waits on a ledge until the hero approaches within 50
    // pixels. 73CD then drops the guard six pixels per update.
    if (heavy && p->frame == 14) {
        p->timer = 2;
        if (p->x < st->camera+st->x+50) {
            p->frame = 15;
            p->timer = 1;
            p->left = 0;
            p->right = 2399;
        }
        return;
    }
    if (dropping) {
        p->timer = 1;
        p->y += 6;
        if (p->y+st->view_y >= guard_height(st)) {
            p->y = guard_height(st)-st->view_y;
            p->frame = 1;
        }
        return;
    }
    if (p->frame == 1 || (heavy ? p->frame >= 5 && p->frame <= 10 :
                                  p->frame >= 2 && p->frame <= 7)) {
        int turn = rear && p->frame != 1 && st->guard_frame && p->dir > 0 &&
                   (unsigned)(st->guard-p->x) <= 25;
        if (turn) p->dir = -1;
        int blocked = !turn && rear && p->frame != 1 && patrol_ahead(st,p->x,p->dir);
        if (p->frame != 1 && !blocked) {
            // 26:7105 tests same-height actors at their current positions.
            if (st->section >= 2 && !rear) {
                for (unsigned i = 0; i < (st->section == 2 ? 4u : st->section == 7 ? 16u : 18u); ++i) {
                    Patrol *other = st->patrol+(st->section >= 3 ? i : i ? i-1 : 8);
                    if (p != other && other->frame && other->y == p->y &&
                        (unsigned)((other->x-p->x)*p->dir) <= 25) {
                        p->dir = -p->dir;
                        break;
                    }
                }
            }
            if (rear) p->dir = edge_walk(st,&p->x,p->dir);
            else p->x += 2*p->dir;
        }
        // 26:729B/77F8 tests the anchor against the hero's vertical span.
        const uint8_t *data = (const uint8_t *)(scene()+POSE_DATA);
        unsigned pose = data[2*st->action-1];
        int top = st->y - data[201+146*(st->hero*2+st->facing_left)+2*pose];
        int gap = st->camera+st->x-p->x;
        int bottom = st->y+st->floor_y-st->view_y-floor_anchor(st,st->action);
        int level = top <= p->y && bottom >= p->y;
        // 26:7227 turns toward the hero after moving.
        if (!rear && p->frame != 1) {
            if (p->x <= p->left) {
                p->x = p->left;
                p->dir = level && gap < 0 ? -1 : 1;
            } else if (p->x >= p->right) {
                p->x = p->right;
                p->dir = level && gap > 0 ? 1 : -1;
            } else if (level) p->dir = gap+2*p->dir > 0 ? 1 : -1;
        }
        if (!blocked && level && gap*p->dir > 0 && gap*p->dir <= 25) {
            p->frame = heavy ? 2 : 9;
            p->timer = 3;
            return;
        }
        if (rear && heavy && !blocked && level && gap*p->dir == 100 &&
            p->x > st->camera && p->x < st->camera+200) {
            p->frame = 19;
            p->timer = 10;
            return;
        }
        if (p->frame != 1) p->half ^= 1;
        if (p->frame != 1 && p->half) {
            p->timer = 2;
            return;
        }
    }
    const uint8_t *next = heavy ? trajectories()+604+70*st->difficulty+2*p->frame :
                                  bounds+4+38*st->difficulty+2*p->frame;
    if (next[0] == (heavy ? 4 : 11))
        melee_hit(st,p->x,p->y,p->dir,(heavy ? 187 : 166)+p->frame-1);
    if (heavy && next[0] == 20) start_lob(st,p->x,p->y,p->dir);
    p->frame = next[0];
    p->timer = next[1];
}

// 24:6F2E and 704E. Crossing an actor while airborne changes which
// edge owns it only once the hero comes back within 20 pixels vertically.
static void order_guards(StreetState *st) {
    Patrol *p = &st->rear;
    int x = st->camera+st->x, y = st->view_y+st->y;
    int height = guard_height(st);
    if (y < height-20 || y > height+20) return;
    // 24:6F9B, 6FC7 and 6FE1 also restore facing without a slot swap.
    if (st->guard_frame && p->frame && st->guard < x && x < p->x) return;
    st->guard_right = 0;
    p->dir = 1;
    if (st->guard_frame && p->frame) {
        if ((p->x <= x && x <= st->guard) || st->guard < p->x) return;
    } else if (st->guard_frame ? x < st->guard : !p->frame || x > p->x) return;
    int old_x = st->guard, frame = st->guard_frame, timer = st->guard_timer;
    int variant = st->variant, half = st->half_step, lives = st->guard_lives;
    st->guard = p->x;
    st->guard_frame = p->frame;
    st->guard_timer = p->timer;
    if (p->frame) st->variant = st->rear_type;
    st->half_step = p->half;
    st->guard_lives = p->lives;
    p->x = old_x;
    p->frame = frame;
    p->timer = timer;
    st->rear_type = frame ? variant : 0;
    p->half = half;
    p->lives = lives;
    st->attack_live = 0;
}

// 26:61E3 and 760E. The second street slot starts just off the left edge.
static void rear_step(StreetState *st) {
    Patrol *p = &st->rear;
    int hero = st->camera+st->x;
    p->y = guard_height(st)-st->view_y;
    if (p->frame && (p->y < -60 || p->y > 220 ||
                     p->x-st->camera < -40 || p->x-st->camera > 240)) {
        p->frame = st->rear_type = 0;
        return;
    }
    if (!p->frame) {
        if (hero >= st->rear_spawn && hero <= st->rear_spawn+100 && hero < st->last_spawn) return;
        if (st->section == 7) {
            if (!bridge_spawn(st,1)) return;
        } else if (st->section == 5) {
            if (st->camera < 60 || hero > second_gates(st)[1]) return;
        } else if (st->section == 3) {
            if (hero > factory_actors()[85]) return;
            if (st->floor_y == 389) {
                if (st->camera < (hero <= 330 ? 50 : 1600)) return;
            } else if (st->floor_y != 269 || st->camera < 560 || hero > 1470) return;
        } else if (st->camera < (st->section == 2 ? 340 : 50) ||
                   hero > (st->section ? 750 : street_limits()[1])) return;
        p->x = st->rear_spawn = st->camera-20;
        if (p->y > 220) return;
        st->rear_type = guard_kind(st->actor_sample,st->section,st->guard_frame ? st->variant : 0,1);
        p->frame = p->dir = p->timer = 1;
        p->lives = guard_resistance(st);
        p->half = 0;
        return;
    }
    if (st->rear_type != 2) {
        patrol_step(st,p);
        return;
    }
    // Both F801 and F809 dispatch type 2 to 26:6ABD. Poses 15..20
    // bypass collision until the last frame of the fall.
    if (p->frame < 15 && st->shot_age >= 2 &&
        actor_hit(st,p->x-st->camera,p->y,guard_anchor(2,p->frame),31) == 2) {
        p->frame = st->facing_left ? 18 : 15;
        p->timer = 3;
        p->lives = 0;
        show_hit(st,2,0);
        return;
    }
    if (--p->timer) return;
    if (p->frame == 11) {
        p->frame = 1;
        p->timer = 2;
        return;
    }
    if (p->frame < 11) {
        p->dir = edge_walk(st,&p->x,p->dir);
        p->timer = p->frame >= 5 ? 1 : 2;
        p->half ^= 1;
        if (p->half) return;
    }
    if (p->frame == 15 || p->frame == 18) {
        if (p->lives) {
            --p->lives;
            p->frame = 1;
            p->timer = 7;
            return;
        }
        defeat(st,750);
        p->x += p->frame == 15 ? 20 : -20;
    }
    const uint8_t *next = (const uint8_t *)(scene()+POSE_DATA)+200+584+4+42*st->difficulty+2*p->frame;
    p->frame = next[0];
    p->timer = next[1];
    if (p->frame == 1) p->frame = walk_pose(st->actor_sample);
}

// 21:75AE keeps the bottom of a grounded pose fixed when its anchor changes.
static int floor_anchor(const StreetState *st, unsigned action) {
    const uint8_t *data = (const uint8_t *)(scene()+POSE_DATA);
    unsigned pose = data[2*action-1];
    unsigned height = ((const uint8_t *)(scene()+(scene()[pose+73*st->hero]>>2)))[1];
    return st->floor_y-st->view_y + data[200+146*(st->hero*2+st->facing_left)+2*pose+1] - height;
}

static void ground_pose(StreetState *st, unsigned action, unsigned duration) {
    if (action == 23 && st->action != 23) st->crouch_anchor = st->facing_left;
    st->action = action;
    st->duration = duration;
    st->y = floor_anchor(st,action);
    st->run = st->phase = 0;
    st->chain = st->travel = st->rise = st->drop = 0;
}

static const uint16_t *terrain(const StreetState *st, unsigned which) {
    const uint16_t *data = (const uint16_t *)(trajectories()+974);
    if (st->section == 13) return data+data[!which && st->exit_open ? 53 : 48+which];
    return data+data[which+(st->section ? 3+5*st->section : 0)];
}

// 21:6667 and 676F use the anchor for horizontal crossings and the
// complete vertical span for the wall. The two directions have distinct tables.
static int wall(const StreetState *st, int delta) {
    int from = st->camera+st->x, to = from+delta;
    if (st->section == 6) {
        const uint8_t *bounds = (const uint8_t *)(lift_data()+2);
        return to < bounds[6] || to > bounds[2];
    }
    const uint8_t *poses = (const uint8_t *)(scene()+POSE_DATA);
    unsigned pose = poses[2*st->action-1];
    int top = st->view_y+st->y-poses[201+146*(st->hero*2+st->facing_left)+2*pose];
    int bottom = st->floor_y+st->y-floor_anchor(st,st->action);
    for (const uint16_t *p = terrain(st,delta > 0 ? 2 : 3); p[0] != 0xffff; p += 3) {
        if (top >= p[2] || bottom < p[1]) continue;
        if (delta > 0 ? from <= p[0] && to > p[0] : from >= p[0] && to <= p[0]) return 1;
    }
    return 0;
}

// Return whether a fixed patrol blocked this stride.
static int horizontal(StreetState *st, int delta) {
    if (wall(st,delta)) {
        st->travel = 0;
        return 0;
    }
    int x = st->x + delta;
    int camera = st->camera + delta;
    if (st->section == 13) {
        if ((x >= 134 && delta > 0 && camera <= 234) ||
            (x < 50 && delta < 0 && camera >= 0)) st->camera = camera;
        else if (x >= 0 && x < 200) st->x = x;
        return 0;
    }
    // Bank 21:7919 blocks forward motion when the new anchor falls within
    // twenty pixels of a live actor whose vertical span overlaps the hero.
    int gap = st->guard-st->camera-x;
    if (delta > 0 && st->guard_frame && !guard_reacting(st) && gap >= 0 && gap <= 20 &&
        st->y + st->floor_y - floor_anchor(st,st->action) >= guard_height(st)-25) {
        st->travel = 0;
        return 0;
    }
    if (st->section != 1 && (st->section == 2 || st->view_y < 239 || (st->action >= 30 && st->action <= 35))) {
        const uint8_t *poses = (const uint8_t *)(scene()+POSE_DATA);
        unsigned pose = poses[2*st->action-1];
        int top = st->y-poses[201+146*(st->hero*2+st->facing_left)+2*pose];
        int bottom = st->y+st->floor_y-st->view_y-floor_anchor(st,st->action);
        for (int i = 0; i < patrol_count(st); ++i) {
            const Patrol *p = st->patrol+i;
            int distance = (p->x-st->camera-x)*(delta > 0 ? 1 : -1);
            if (st->view_y >= 0 && p->frame && distance >= 0 && distance <= 20 &&
                p->y+25 >= top && p->y-25 <= bottom) {
                st->travel = 0;
                return 1;
            }
        }
    }
    // Bank 21:6C6A scrolls at x=134 moving right and below 50 moving left.
    // 20:4E18 compares the old camera, so one last step past the limit
    // is legal. The running animation continues while scrolling is held.
    int end = st->section == 8 ? 56 : st->section == 6 ? 0 : st->section == 7 ? 3800 : st->section == 5 ? 1400 : st->section == 4 ? 64 : st->section == 3 ? 3000 : st->section ? 600 : 2200;
    if (delta > 0 && x >= 134 && camera < end &&
        ((st->section == 5 || st->section == 7) ? st->camera+200 > (st->remaining ? second_gates(st)[0] :
                            st->second_remaining ? second_gates(st)[1] : 0xffff) :
         st->section == 3 ? st->camera+200 > (!st->exit_open ? ((const uint16_t *)factory_data())[7] :
                             st->second_remaining ? factory_actors()[85] : 0xffff) :
         st->section ? st->remaining && st->camera+200 > ((const uint16_t *)tunnel_data())[7] :
        st->camera+200 > street_limits()[st->remaining ? 0 : st->second_remaining ? 1 : 2])) return 0;
    if ((delta > 0 && x >= 134 && camera < end) ||
        (delta < 0 && x < 50 && camera >= 0)) st->camera = camera;
    else if (x >= 0 && x < 200) st->x = x;
    return 0;
}

static void camera_y(StreetState *st, int delta) {
    st->view_y += delta;
    if (st->section == 13) return;
    for (int i = 0; i < patrol_count(st); ++i) st->patrol[i].y -= delta;
    if (st->lob_frame) st->lob_y -= delta;
    if (st->shot_age) st->shot_y -= delta;
}

// 21:68F5 tests the anchor against open horizontal intervals and
// catches a downward crossing only after the feet pass the surface.
static int stair_height(const StreetState *st, int x) {
    if (st->section == 3) {
        const uint16_t *s = (const uint16_t *)(factory_data()+4);
        for (int i = 0; i < 2; ++i, s += 4)
            if (x >= s[0] && x <= s[1]) return s[2]+s[0]-x;
        return 0;
    }
    if (st->section != 2) return 0;
    const uint16_t *p = (const uint16_t *)(plant_data()+14);
    return x >= p[0] && x <= p[1] ? p[2]+p[0]-x : 0;
}

static int landing(const StreetState *st, int before, int after) {
    int x = st->camera+st->x;
    if (st->section == 6) return after >= st->floor_y ? st->floor_y : 0;
    const uint16_t *p = terrain(st,0);
    for (; p[0] != 0xffff; p += 3)
        if (x > p[0] && x < p[1] && before <= p[2] && after > p[2]) return p[2];
    int stair = stair_height(st,x);
    return stair && before <= stair && after >= stair ? stair : 0;
}

// 21:67A6 compares the vertical anchor with the ceiling. The
// high-bit entries are conditional grabs and do not stop a normal jump.
static void ascend(StreetState *st, int dy) {
    int x = st->camera+st->x, y = st->view_y+st->y;
    if (st->section == 6) {
        st->y -= dy;
        return;
    }
    // 21:67C1 stops the step after crossing local zero. 6CC0 allows
    // one pan past the top, then 6481 moves CE within that viewport.
    int tunnel_hook = st->section == 1 && st->action == 30;
    if (tunnel_hook && y < 239) {
        st->rise = 0;
        return;
    }
    for (const uint16_t *p = terrain(st,1); p[0] != 0xffff; p += 3) {
        if (tunnel_hook && y-dy < 239) break;
        if (x > p[0] && x < p[1] && !(p[2]&0x8000) &&
            y >= p[2] && y-dy <= p[2]) {
            dy = y-p[2];
            st->rise = 0;
            break;
        }
    }
    const uint8_t *poses = (const uint8_t *)(scene()+POSE_DATA);
    unsigned pose = poses[2*st->action-1];
    int top = st->y-poses[201+146*(st->hero*2+st->facing_left)+2*pose];
    // At the roof the cartridge can wrap C6:C7 to FFFB, exposing
    // unrelated graphics. Keep the world anchor but clamp the viewport.
    int pan = top-dy < 10 && (st->section == 1 ? tunnel_hook && st->view_y == 239 : st->view_y > 0) ? dy : 0;
    // A hook or jump can cross row zero in one step on any upper
    // platform. A negative view hides patrols even during combat.
    if (pan > st->view_y) pan = st->view_y;
    if (pan) camera_y(st,-pan);
    st->y -= dy-pan;
}

static void air_motion(StreetState *st, unsigned keys, int takeoff) {
    int previous = st->action;
    int old_feet = st->floor_y+st->y-floor_anchor(st,previous);
    const uint8_t *moves = trajectories()+464;
    if ((keys & B) && st->action != 10) {
        begin_kick(st);
        // A late 21:727A at the apex has no ascent left. The first
        // downward step belongs to the following actor update.
        if ((keys & APEX_STRIKE) && previous == 12 && !st->rise) {
            st->duration = moves[30];
            return;
        }
        // 21:727A arms the kick at the apex before 20:4BC3 counts
        // the first descending step. At Y 317, 0210 already holds 5.
        st->duration = moves[30] - (previous == 12 && !st->rise);
    } else if (st->action == 10 && st->duration && !--st->duration) {
        // 21:73EE and 73F4 both pass 00h to 6D31 for horizontal travel.
        st->travel = 0;
        // Expiry at the apex still displays the upward recovery. The
        // downward distance in 021D is installed on the following tick.
        if (!st->rise && !st->drop) {
            st->action = 55;
            return;
        }
        st->action = st->rise ? 55 : 54;
    } else if (st->action == 10 && st->kick_stride && !st->travel) {
        // 21:72E7 clears C9.0 one tick after 021B reaches zero.
        // Pose 10 has no continuation in 22:8EAF, so 732E clears
        // both deltas for that tick. The timer above still advances.
        st->kick_stride = 0;
        return;
    }
    int descent = 0;
    if (st->rise) {
        // 21:6BDF. A running jump rises at constant speed. A standing
        // jump slows twice, with a final two-pixel step near the apex.
        unsigned dy = st->action == 52 ? 4 :
                      st->rise > 30 ? 10 : st->rise > 10 ? 6 : 2;
        if (dy > st->rise) dy = st->rise;
        st->rise -= dy;
        ascend(st,dy);
    } else {
        if (st->action == 52) {
            // With 021B cleared by a collision, 21:72E7 bypasses
            // 738D. Wait for 0210 to expire and enter via 7412.
            int short_stride = st->duration != 0;
            if (short_stride && --st->duration) return;
            // 20:4A27 adjusts the anchor before movement on 34h -> 5Eh.
            st->action = moves[34];
            st->y = st->y < 20 ? 0 : st->y-20;
            st->travel = short_stride ? moves[39] : moves[37];
            st->duration = short_stride ? moves[35] : 0;
            st->drop = moves[38];
        } else if (st->action != 10 && st->action != 94) st->action = 54;
        if (previous == 94 && st->action == 94 && st->duration) {
            // 21:7412 restarts pose 94 with the remaining horizontal
            // stride. At 72E7 the following tick can reload it again.
            if (!--st->duration) st->duration = moves[35];
            if (!st->travel) st->travel = moves[37];
        }
        unsigned dy = st->action == 94 ? 8 : 6;
        if (!st->drop) st->drop = st->action == 94 ? moves[38] : 126;
        if (dy > st->drop) dy = st->drop;
        st->drop -= dy;
        descent = dy;
    }
    // 21:6947 checks the stair at the current X before horizontal travel.
    // A landing cancels the last stride (gallery X 376, feet 363 -> 365).
    int stair_before = descent ? stair_height(st,st->camera+st->x) : 0;
    if (stair_before) {
        int feet = st->floor_y+st->y-floor_anchor(st,st->action);
        if (feet <= stair_before && feet+descent >= stair_before) {
            st->floor_y = stair_before;
            ground_pose(st,1,0);
            st->phase = 3;
            return;
        }
    }
    // 21:7264 takes the kick before 72E7 renews a spent stride.
    // A kick inherits zero via 6D42 until another running jump step.
    if (st->action == 52 && !st->travel) st->travel = moves[27];
    if (st->travel) {
        unsigned dx = st->action == 52 ? 4 : st->action == 94 ? 6 : 2;
        if (dx > st->travel) dx = st->travel;
        st->travel -= dx;
        // 21:7295 -> 6D31 reads +20 directly at 22:8EA5 (pose 52).
        // Only inherited travel (6D42, 72DB) takes its sign from CF.2.
        int patrol = horizontal(st,st->facing_left && !takeoff ? -(int)dx : (int)dx);
        if (st->action == 52) {
            // A fixed patrol can pin the hero from takeoff. Edge
            // actors and terrain retain the ordinary travel cycle.
            if (!patrol) st->duration = 0;
            else if (st->duration) --st->duration;
        }
    } else if (st->action == 94) st->travel = moves[37];
    if (descent) {
        int feet = st->floor_y+st->y-floor_anchor(st,st->action);
        // 21:7539/7EF2 checks the change of pose itself. Unfolding the
        // legs after a kick can cross the floor before the downward step.
        int floor = 0;
        if (previous != st->action && old_feet < feet && st->section != 6) {
            int x = st->camera+st->x;
            for (const uint16_t *p = terrain(st,0); p[0] != 0xffff; p += 3) {
                if (x >= p[0] && x <= p[1] && old_feet <= p[2] && p[2] <= feet) {
                    floor = p[2];
                    break;
                }
            }
            int stair = stair_height(st,x);
            if (!floor && old_feet <= stair && stair <= feet) floor = stair;
        }
        if (!floor) floor = landing(st,feet,feet+descent);
        // A rising slope can also cross the feet during the stride.
        if (!floor && stair_before && feet <= stair_before) {
            int stair = stair_height(st,st->camera+st->x);
            if (stair && stair < feet) floor = stair;
        }
        if (floor) {
            st->floor_y = floor;
            ground_pose(st,1,0);
            st->phase = 3;
        } else if (feet+descent-st->view_y >= 150 && st->view_y+descent <= 239) {
            camera_y(st,descent);
        } else st->y += descent;
    }
}

static void air_step(StreetState *st, unsigned keys) {
    air_motion(st,keys,0);
}

static void hook_step(StreetState *st) {
    const uint8_t *moves = actions()+3*64*3;
    if (st->action == 28 || st->action == 29) {
        if (--st->duration) return;
        // 21:7045 selects the standing continuation at 88EA above the
        // stage's minimum hook anchor (9CE4).
        const uint16_t *limits = (const uint16_t *)(trajectories()+974+108);
        int anchor = st->view_y+st->y-(st->section == 1 ? 239 : 0);
        if (st->action == 29 && anchor < limits[st->section]) {
            ground_pose(st,1,0);
            return;
        }
        const uint8_t *next = moves+5*(st->action-1);
        ground_pose(st,next[0],next[1]);
        if (st->action == 29) return;
        st->rise = 256-next[4];
    }
    if (st->action == 30 && st->rise) {
        int dy = st->rise > 30 ? 10 : st->rise > 10 ? 6 : 2;
        st->rise -= dy;
        ascend(st,dy);
        return;
    }
    // 21:6B8C and 6C4E. Each release pose has 20 pixels of
    // horizontal travel. A blocked step exhausts the pose immediately.
    if (!st->travel && st->action >= 34) {
        int feet = st->floor_y+st->y-floor_anchor(st,st->action);
        // 21:64F1 accelerates the last two steps down the open shaft.
        int depth = st->view_y+st->y;
        if (((!st->section && st->exit_open) || st->section == 3) && depth >= 366) {
            st->y += depth < 376 ? 10 : 20;
            return;
        }
        int floor = landing(st,feet,feet+6);
        if (floor) {
            if (floor-st->view_y > 150 && st->view_y < 239) camera_y(st,1);
            st->floor_y = floor;
            ground_pose(st,1,0);
            st->phase = 3;
            return;
        }
    }
    if (!st->travel) {
        if (st->action == 33) st->duration = 6;
        if (st->action < 34) ++st->action;
        st->travel = 20;
    }
    if (st->action >= 34 && !st->duration) {
        st->action = st->action == 34 ? 35 : 34;
        st->duration = 6;
    }
    if (st->action >= 34) --st->duration;
    int dx = st->action < 34 ? 5 : 2;
    st->travel -= dx;
    horizontal(st,st->facing_left ? -dx : dx);
    int dy = st->action < 34 ? 2 : 6;
    int feet = st->floor_y + st->y-floor_anchor(st,st->action);
    int floor = landing(st,feet,feet+dy);
    if (floor) {
        if (st->section != 1 && floor-st->view_y > 150 && st->view_y < 239) camera_y(st,1);
        st->floor_y = floor;
        ground_pose(st,1,0);
        st->phase = 3;
    } else {
        if (feet+dy-st->view_y >= 150 && st->view_y+dy <= 239) camera_y(st,dy);
        else st->y += dy;
    }
}

static void ledge_fall(StreetState *st) {
    if (!--st->duration) {
        st->duration = 6;
        st->action = st->action == 54 ? 49 : 54;
    }
    int feet = st->floor_y+st->y-floor_anchor(st,st->action);
    int floor = landing(st,feet,feet+6);
    int dy = floor ? floor-feet : 6;
    if (!floor && feet+dy-st->view_y >= 150 && st->view_y+dy <= 239) camera_y(st,dy);
    else st->y += dy;
    if (floor) {
        if (floor-st->view_y > 150 && st->view_y < 239) {
            // Down+A can land directly into another crouch. Finish the
            // street pan here, before the next pose can block idle ticks.
            int target = floor < 389 ? floor-150 : 239;
            camera_y(st,!st->section && st->falling == 2 ? target-st->view_y : 1);
        }
        st->falling = 0;
        st->floor_y = floor;
        ground_pose(st,1,0);
        st->phase = 3;
    }
}

// 21:6DF1 sets C9.5 on the transition from running to standing.
// 20:426A and 24:75FB advance the slide independently of the idle poses.
static void ice_motion(StreetState *st, int stopped) {
    if (stopped && !st->blades && (st->section == 3 || st->section == 4 || st->section == 13))
        st->slide = 20;
    if (!st->slide) return;
    if (st->action > 3 && st->action != 56) {
        st->slide = 0;
        return;
    }
    int x = st->camera+st->x;
    int dx = st->facing_left ? -2 : 2;
    if (st->section != 13 || (x+dx >= 16 && x+dx <= 418)) horizontal(st,dx);
    if (st->camera+st->x == x) {
        st->slide = 0;
        return;
    }
    --st->slide;
    // A coast can cross the same platform edge as a running step.
    // In particular, the upper left platform at 22:9AA1 ends at X 48.
    if (!landing(st,st->floor_y,st->floor_y+1)) {
        st->slide = 0;
        ground_pose(st,54,6);
        st->falling = 1;
    }
}

static void follow_floor(StreetState *st, int delta) {
    // 21:69DA tracks the diagonal separately from the overlapping
    // horizontal platform above it. The camera follows the feet.
    if (st->section >= 2) {
        int stair = stair_height(st,st->x+st->camera);
        if (stair && stair >= st->floor_y-6 && stair <= st->floor_y+6) {
            int view = stair-150;
            // On the first step 21:6A58 starts the pan before the
            // one-pixel camera correction. The next step is aligned.
            if (stair == 389 && delta > 0) --view;
            camera_y(st,view-st->view_y);
            st->floor_y = stair;
            st->y = floor_anchor(st,st->action);
            return;
        }
    }
    // 21:6504 switches to the airborne pose on the first unsupported
    // step. Horizontal motion stops until the next landing.
    if (!landing(st,st->floor_y,st->floor_y+1)) {
        int y = st->y;
        ground_pose(st,54,6);
        if (!st->section && st->exit_open && st->floor_y == 389) st->y = y;
        st->falling = 1;
    }
}

// 21:72C8 moves two pixels per update. The 8EAF continuation
// completes the stride before a stop or reversal, even if Down is up.
static void crouch_step(StreetState *st, unsigned keys) {
    const uint8_t *move = crouch_moves();
    unsigned horizontal_keys = keys & (LEFT|RIGHT);
    unsigned forward = st->facing_left ? LEFT : RIGHT;
    if (!st->run) {
        if (horizontal_keys != forward) {
            if (horizontal_keys == LEFT || horizontal_keys == RIGHT)
                st->facing_left = horizontal_keys == LEFT;
            ground_pose(st,move[2],move[3]);
            return;
        }
        unsigned next = st->action == 23 ? move[0] : move[4+st->action-24];
        ground_pose(st,next,0);
        st->run = move[1]/2;
    }
    int delta = st->facing_left ? -2 : 2;
    int x = st->camera+st->x+delta;
    if (st->section != 13 || (x >= 16 && x <= 418)) horizontal(st,delta);
    --st->run;
    follow_floor(st,delta);
}

// 21:625A checks CC on the input poll, before the next animation step.
static int item_pose_allowed(const StreetState *st) {
    return !st->falling && st->action >= 1 && st->action <= 64 &&
           item_poses()[st->action-1] && st->action != 28 && st->action != 29;
}

// 21:6170/61B7 debit the item at input time. 28:6E44 displays
// the new number on the first LCD pass, before the next motion.
static int begin_throw(StreetState *st, unsigned wait) {
    if (st->item >= 2 || (st->items != ALL_ITEMS && !st->ammo[st->item])) return 0;
    st->opening_throw = st->action == 53;
    if (st->items != ALL_ITEMS) {
        --st->ammo[st->item];
        if (!wait && !st->hide_ammo) hud_number(st->ammo[st->item],125,14,2,236);
    }
    ground_pose(st,st->item ? 59 : 50,3+wait);
    return 1;
}

static int hero_action(StreetState *st, unsigned keys) {
    if ((st->action == 50 || st->action == 59) && st->duration > 3) {
        // A late edge in pose 53 writes CC before the LCD transfer.
        // Keep the previous pose until the same pass as the ammo.
        if (--st->duration > 3 && st->opening_throw) {
            st->lcd_action = 53;
            st->lcd_y = floor_anchor(st,53);
        } else if (st->duration == 3 && !st->hide_ammo)
            hud_number(st->ammo[st->item],125,14,2,236);
        return 1;
    }
    if (keys & L) {
        if (cycle_item(st)) refresh_item(st);
        keys &= ~L;
    }
    // 21:6209 sets CF.0 until the room changes. Selecting the icon
    // alone does not equip the blades.
    if ((keys & R) && st->item == 4 && !st->shot_age &&
        st->action != 50 && (st->action < 57 || st->action > 61) &&
        (st->action < 28 || st->action > 35)) {
        // 21:6218 enters 1 via 75AE (preserve the feet), then 54
        // retains that anchor if no floor is supporting the hero.
        int height = floor_anchor(st,st->action)-st->y;
        st->blades = 1;
        // 21:6210 resets 021B/021D, but the current C9.5 coast
        // still runs to the end of 02E1. CF.0 prevents the next one.
        st->falling = 0;
        ground_pose(st,1,0);
        if (height > 0) {
            st->y -= height;
            st->falling = 1;
            st->action = 54;
            st->duration = 6;
            // 21:7EF2 clips the new feet even before the first fall step.
            int before = st->floor_y-height;
            int after = st->floor_y+st->y-floor_anchor(st,54);
            int floor = landing(st,before,after);
            if (floor) st->y -= after-floor;
        } else st->run = 1;
        return 1;
    }
    // 21:61EA/625A. Pose 99 has no entry in the 64-action continuation table.
    if (st->action == 99) {
        if (!--st->duration) {
            ground_pose(st,1,0);
        }
        return 1;
    }
    int use = (keys & R) && !st->shot_age && item_pose_allowed(st);
    if (use && st->item == 3) {
        if (st->run & 1) horizontal(st,st->facing_left ? -2 : 2);
        ground_pose(st,99,40);
        return 1;
    }
    // Bank 21:627A matches both endpoints and the exact standing height.
    // The high bit selects two vault poses before the ordinary fall.
    if (st->section != 6 && st->action == 23 && (keys & A)) {
        int x = st->camera+st->x;
        for (const uint16_t *p = terrain(st,4); p[0] != 0xffff; p += 3) {
            if (x < p[0] || x > p[1] || st->floor_y != (p[2]&0x7fff)) continue;
            if (p[2]&0x8000) {
                st->action = 96;
                st->duration = 2;
                st->y -= st->hero ? 17 : 20;
            } else {
                ++st->y;
                st->action = 54;
                st->duration = 6;
                st->falling = 2;
                ledge_fall(st);
            }
            return 1;
        }
    }
    if (st->action == 96 || st->action == 97) {
        if (--st->duration) return 1;
        if (st->action == 96) {
            st->action = 97;
            st->duration = 3;
        } else {
            st->action = 54;
            st->duration = 7;
            st->falling = 2;
            ledge_fall(st);
        }
        return 1;
    }
    if (st->falling) {
        if (!st->section && st->exit_open && st->view_y == 239 && st->floor_y == 389) {
            // 21:6D16 adds any overshoot below the LCD to the descent.
            // The kick changes the bottom of the next pose, not this one.
            int bottom = 150+st->y-floor_anchor(st,st->action);
            if ((keys & B) && st->action != 10) {
                begin_kick(st);
                st->duration = trajectories()[464+30];
            } else if (st->duration) --st->duration;
            st->y += 6 + (bottom+6 > 160 ? bottom+6-160 : 0);
            return 1;
        }
        ledge_fall(st);
        return 1;
    }
    if (st->action >= 28 && st->action <= 35) {
        hook_step(st);
        return 1;
    }
    const uint8_t *tables = actions();
    const uint8_t *moves = trajectories()+464;
    if (st->action == 10 || st->action == 12 || st->action == 52 ||
        st->action == 54 || st->action == 55 || st->action == 94) {
        if (st->section != 6 && (keys & A) && (st->action == 12 || st->action == 52)) {
            const uint8_t *boost = trajectories()+984;
            st->action = boost[0];
            st->duration = 0;
            st->travel = boost[3];
            st->rise = 256-boost[4];
            // 21:7295 can start the boost between two LCD draws.
            if (keys & EARLY_JUMP) air_step(st,0);
        }
        if (st->action == 52 && st->rise && (keys & B)) {
            // Complete the current stride if the input arrives on a
            // movement tick. An earlier input enters the kick first.
            if (keys & RUN_KICK_ON_TICK) {
                air_step(st,0);
                // The LCD already has pose 52 when 21:727A arms the kick.
                st->lcd_jump_x = st->camera+st->x;
                st->lcd_y = st->view_y+st->y;
                air_step(st,keys);
                st->lcd_y -= st->view_y;
                st->lcd_action = 52;
                return 1;
            } else {
                air_step(st,keys);
                keys &= ~B;
            }
        }
        air_step(st,keys);
        return 1;
    }
    // 21:7088 checks Down before the punch at 70AC. A simultaneous
    // press while running enters the crouch through 71B7.
    if (st->action >= 15 && st->action <= 22 &&
        ((keys & A) || ((keys & B) && !(keys & DOWN)))) {
        if (keys & A) {
            if (keys & JUMP_ON_TICK) horizontal(st,st->facing_left ? -2 : 2);
            st->action = moves[24];
            st->duration = moves[25]+1;
            st->y = floor_anchor(st,st->action);
            st->rise = 256-moves[28];
            st->travel = moves[27];
            air_motion(st,0,1);
            if (!(keys & EARLY_JUMP)) air_step(st,0);
        } else {
            const uint8_t *strike = tables+3*(2*64);
            ground_pose(st,strike[0],strike[1]-1);
        }
        return 1;
    }
    if (st->action == 23 && (keys & B)) {
        const uint8_t *low = tables+3*(2*64+22);
        ground_pose(st,low[0],low[1]-1);
        return 1;
    }
    // Horizontal input can leave the crouch before its idle timer expires.
    if (st->action == 23 && !(keys & DOWN) &&
        ((keys & (LEFT|RIGHT)) == LEFT || (keys & (LEFT|RIGHT)) == RIGHT)) {
        ground_pose(st,1,0);
        return 0;
    }
    // 21:6337 leaves the four-tick standing continuation in 0210
    // after a Stage 2 throw. Movement resumes on the last tick.
    if (st->section == 3 && st->action == 1 && st->shot_age >= 2 && st->shot_age < 5)
        return 1;
    // 21:6E86 calls 612E even during a timed pose. 22:9311 allows
    // throws from crouch or a standing continuation. Resolve the
    // buffered running jump or strike above before dispatching R.
    if (use) {
        if (st->item == 2) {
            if (st->queued_effect != 9) effect(9);
            ground_pose(st,28,4);
            return 1;
        }
        if (begin_throw(st,0)) return 1;
    }
    if (st->action >= 24 && st->action <= 27) {
        const uint8_t *move = crouch_moves();
        if (keys & B) ground_pose(st,move[8],move[9]-1);
        else crouch_step(st,keys);
        return 1;
    }
    if (st->action == 23 && (keys & CROUCH_TURN) && (keys & DOWN)) {
        // 21:60E2 emits the initial displacement before the first
        // motion tick. Check support separately after each half-step.
        st->run = 0;
        crouch_step(st,keys);
        if (!st->falling && st->run) crouch_step(st,keys);
        return 1;
    }
    // The standing continuation after a combo holds horizontal motion
    // for four ticks. A fresh action can interrupt it (21:6E3E).
    if (st->section == 8 && st->action == 1 && st->duration) {
        if (!(keys & (A|B|R|L|DOWN)) && --st->duration) {
            ++st->phase;
            return 1;
        }
        st->duration = 0;
    }
    if (st->duration) {
        // 21:6E22 can write 0211 between timer events, even with one
        // tick left. On the event itself the continuation runs first.
        if ((keys & B) && st->action >= 4 && st->action <= 9 &&
            (st->duration > 1 || st->section == 13 ||
             (st->section == 8 && !(keys & STRIKE_ON_TICK))))
            st->chain = st->action;
        if (--st->duration) return 1;
        if (st->action == 23) {
            if (keys & DOWN) st->duration = 9;
            else {
                ground_pose(st,2,0);
                st->phase = 4;
            }
            return 1;
        }
        const uint8_t *next = tables+3*64*3+5*(st->action-1);
        if (st->chain) {
            const uint8_t *queued = moves+4*(st->chain-4);
            if (queued[0] & 0x20) next = queued+1;
        }
        if (st->action == 58 || st->action == 61) {
            st->shot_kind = st->action == 61 ? 2 : st->hero;
            st->shot_dir = st->facing_left ? -1 : 1;
            const int8_t *v = (const int8_t *)trajectories()+12*(st->shot_kind==2);
            st->shot_x = st->x + st->shot_dir*v[0];
            st->shot_y = st->y + v[1];
            // 21:700C and 21:7038 select different launch samples.
            effect(st->shot_kind == 2 ? 11 : 8);
            st->shot_age = 2;
        }
        if (next[2] == 3 && next[0] == 12) {
            st->action = 12;
            // 21:7539/7EF2 clips the new feet against the floor only
            // when they cross it. Robin's pose 12 ends one pixel above it.
            int limit = floor_anchor(st,12);
            if (st->y > limit) st->y = limit;
            st->rise = 256-next[4];
            air_step(st,0);
            return 1;
        }
        if (next[0] && next[0] <= 64) {
            // At the upper street entrance the input edge can land on the
            // tick which switches the wind-up to the next active strike.
            int queue = (st->section == 7 || st->section == 13 || (keys & STRIKE_ON_TICK)) &&
                        (keys & B) && (next[0] == 6 || next[0] == 9);
            int combo_end = st->section == 8 && st->action >= 4 && st->action <= 9;
            ground_pose(st,next[0],next[0] == 1 && !combo_end ? 0 : next[1]);
            if (queue) st->chain = next[0];
        }
        return 1;
    }
    if (keys & (DOWN|A|B)) {
        if ((keys & DOWN) && st->action >= 15 && st->action <= 22) {
            // 21:71B7 enters pose 24 with 80h in the distance field.
            if (keys & (LEFT|RIGHT)) {
                unsigned half = st->run & 1;
                if (!half && (keys & CROUCH_STRIDE) &&
                    (keys & (LEFT|RIGHT)) == (st->facing_left ? LEFT : RIGHT)) {
                    int delta = st->facing_left ? -2 : 2;
                    int before = st->camera+st->x;
                    horizontal(st,delta);
                    follow_floor(st,delta);
                    if (st->falling) return 1;
                    // The running half-step is still on the LCD when
                    // 71B7 starts pose 24 between motion updates.
                    if (st->camera+st->x != before) {
                        st->lcd_action = 15 + ((st->run >> 1) & 7);
                        st->lcd_y = floor_anchor(st,st->lcd_action);
                    }
                    half = 1;
                }
                ground_pose(st,crouch_moves()[10],0);
                st->run = half;
                crouch_step(st,keys);
                return 1;
            }
            // Complete the outstanding half of this stride (021B).
            if (st->run & 1) horizontal(st,st->facing_left ? -2 : 2);
            ground_pose(st,1,0);
        }
        unsigned table = keys & DOWN ? 0 : keys & A ? 1 : 2;
        const uint8_t *entry = tables + 3*(64*table+st->action-1);
        if (entry[0] && entry[0] <= 64) {
            // Entering from the stationary start consumes the first
            // timer event immediately. A cycling idle pose keeps it.
            // After a running landing the idle tick can finish before
            // the strike handler writes 4 to CC and 2 to 0210. The LCD
            // already has pose 2. Accept B now and retain both timer ticks.
            int landing_strike = (keys & LANDING_STRIKE) && entry[0] == 4 &&
                                 st->action == 1 && st->phase == 3;
            int full = landing_strike ||
                        (entry[0] == 4 && (keys & STRIKE_ON_TICK)) ||
                        (entry[0] == 11 && st->action != 53 && !(keys & EARLY_JUMP)) ||
                        // On the icy floor Robin's entry poll precedes
                        // the timer edge. Pose 11 spans five full ticks.
                        (entry[0] == 11 && st->section == 4 && st->hero && (keys & JUMP_ON_TICK)) ||
                        (entry[0] == 4 && st->section == 7 && st->action == 53);
            ground_pose(st,entry[0],entry[1]-!full);
            if (landing_strike) {
                st->lcd_action = 2;
                st->lcd_y = floor_anchor(st,2);
            }
            return 1;
        }
    }
    return 0;
}

static void run_step(StreetState *st, unsigned keys) {
    int forward = st->facing_left == !!(keys & LEFT);
    if (st->facing_left != !!(keys & LEFT)) {
        st->run = 0;
        if (st->action > 1 && st->action <= 3 && st->phase != 6) {
            st->action = 1;
            st->facing_left = !!(keys & LEFT);
            return;
        }
        if (st->action == 53) {
            // 00CC changes before the first new pose reaches the LCD.
            st->leaving_intro = 1;
            return;
        }
    }
    st->facing_left = !!(keys & LEFT);
    int delta = st->facing_left ? -2 : 2;
    // The standing handler enters the running handler before the first
    // visible run step. Both apply the two-pixel displacement.
    if (st->action == 53 || (forward && (st->action == 2 || st->action == 3 || st->action == 56 ||
        (st->action == 1 && st->run == 1)))) {
        st->run = 1;
        horizontal(st,delta);
    }
    int before = st->x + st->camera;
    horizontal(st,delta);
    // A blocked run still advances the pose. The displacement path
    // normally holds it for a second tick.
    if (before == st->x+st->camera && (st->run&1) == 0) ++st->run;
    st->action = 15 + ((st->run >> 1) & 7);
    if (++st->run == 16) st->run = 0;
    follow_floor(st,delta);
}

// 24:7829 and 7888. The 21h objects test inclusive pose bounds while
// crouching. Handler 5 at 79CE adds five tens and clears one slot.
static unsigned pickup_at(const StreetState *st, unsigned action, int anchor_y) {
    if (st->section && st->section != 3 && st->section != 5 && st->section != 7) return 0;
    const uint8_t *data = (const uint8_t *)(scene()+POSE_DATA);
    unsigned pose = data[2*action-1];
    const uint8_t *offset = data+200+146*(st->hero*2+anchor_side(st,action))+2*pose;
    const uint8_t *size = (const uint8_t *)(scene()+(scene()[pose+73*st->hero]>>2));
    const StreetObject *obj = (const StreetObject *)(scene()+OBJECTS);
    int left = st->camera+st->x-offset[0], top = st->view_y+anchor_y-offset[1];
    if (st->section == 3) {
        if (!(st->broken & (1u<<4)) || (st->collected & (1u<<3))) return 0;
        const StreetObject *bonus = gallery_objects()+7;
        const uint32_t *art = (const uint32_t *)(gallery_switch()+4);
        const uint8_t *dim = (const uint8_t *)(art+(art[bonus->frames[0]-1]>>2));
        if (left+size[0] >= bonus->x && left <= bonus->x+dim[0] &&
            top+size[1] >= bonus->y && top <= bonus->y+dim[1]) return 1u<<3;
        return 0;
    }
    if (st->section) {
        // 24:7838 checks active flag 21h, then 24:792C dispatches
        // response 5. Both streets use the same nine by seven image.
        int upper = st->section == 7;
        const uint16_t *pos = (const uint16_t *)(second_street(st->section)+2)+(upper ? 75 : 70);
        for (unsigned i = upper ? 1 : 4; i < (upper ? 15u : 19u); ++i) {
            int bonus = upper && i >= 12;
            if (bonus && !(st->rewards & (1u<<(i-12)))) continue;
            if (st->collected & (1u<<i)) continue;
            if (left+size[0] >= pos[2*i] && left <= pos[2*i]+(bonus ? 20 : 9) &&
                top+size[1] >= pos[2*i+1] && top <= pos[2*i+1]+(bonus ? 18 : 7)) return 1u<<i;
        }
        return 0;
    }
    for (unsigned i = 0; i < 17; ++i, ++obj) {
        int ammo = obj->id == 7 && (st->broken & 1);
        if ((!ammo && obj->flags != 0x21) || (st->collected & (1u<<obj->id))) continue;
        const uint8_t *item = (const uint8_t *)(scene()+(scene()[ammo ? AMMO_PICKUP : 226]>>2));
        int x = obj->x, y = obj->y;
        if (left+size[0] < x || left > x+item[0] ||
            top+size[1] < y || top > y+item[1]) continue;
        return 1u<<obj->id;
    }
    return 0;
}

// The original dispatches the sound command as the button is accepted.
// The actor and score are drawn only on the following LCD update.
static void queue_effect(StreetState *st, unsigned keys) {
    if (st->queued_effect || st->freeze || st->falling || st->duration ||
        st->recovering || (keys & (A|B|L))) return;
    int running = st->action >= 15 && st->action <= 22;
    if (!running && st->action > 3 && st->action != 53 && st->action != 56) return;
    if ((keys & R) && st->item == 2) st->queued_effect = 9;
    // On the later streets a new attack can override Down before the
    // next actor update. Emit 7943 only when collect_item accepts it.
    else if (!st->section && running && (keys & DOWN) && !(keys & R) &&
             pickup_at(st,23,floor_anchor(st,23))) st->queued_effect = 7;
    if (st->queued_effect) effect(st->queued_effect);
    if (st->queued_effect == 7) st->pickup_delay = 36;
}

// 24:77E6 requires bit 0 of D2, set by the melee handler at 21:76EF.
// A thrown item in 0292 alone does not open this path.
static void strike_target(StreetState *st) {
    StrikeBounds box;
    if (st->impact || !strike_bounds(st,&box)) return;
    const StreetObject *obj = (const StreetObject *)(scene()+OBJECTS);
    for (unsigned i = 0; i < 17; ++i, ++obj) {
        if (!(obj->flags & 0x10) || (st->broken & (1u<<obj->id)) ||
            box.right+st->camera < obj->x || box.bottom+st->view_y < obj->y) continue;
        const uint8_t *size = (const uint8_t *)(scene()+(scene()[obj->frames[st->object_phase]]>>2));
        if (box.left+st->camera > obj->x+size[0] || box.top+st->view_y > obj->y+size[1]) continue;
        st->broken |= 1u<<obj->id;
        if (obj->flags & 0x40) {
            st->target = i;
            st->spark = 4;
        } else st->impact = 5;
        effect(1);
        return;
    }
}

// 24:7A1F checks the melee rectangle against 24:7ACA. After ten
// successful strikes it enables four flame slots and clears the door.
static void strike_switch(StreetState *st) {
    StrikeBounds box;
    if (st->impact || !strike_bounds(st,&box)) return;
    // 24:7908 runs before the door test at 79F3. This target
    // changes two slots without contributing a hit to the switch.
    const StreetObject *target = gallery_objects()+4;
    const uint32_t *art = (const uint32_t *)(gallery_switch()+4);
    const uint8_t *size = (const uint8_t *)(art+(art[target->frames[0]-1]>>2));
    if (!(st->broken & (1u<<4)) && box.right+st->camera >= target->x &&
        box.left+st->camera <= target->x+size[0] && box.bottom+st->view_y >= target->y &&
        box.top+st->view_y <= target->y+size[1]) {
        st->broken |= 1u<<4;
        st->spark = 4;
        effect(1);
        return;
    }
    if (st->exit_open) return;
    const uint16_t *area = gallery_switch();
    if (box.left+st->camera > area[1] || box.right+st->camera < area[0] ||
        box.top+st->view_y > area[3] || box.bottom+st->view_y < area[2]) return;
    st->impact = 4;
    effect(1);
    if (++st->target == 10) {
        st->exit_open = 1;
        st->remaining = 0;
        st->go = 1;
    }
}

static void award_item(StreetState *st, unsigned mask, int draw) {
    st->collected |= mask;
    if (st->section == 7 && mask == (1u<<13)) {
        // 24:79A2 calls 20:48EC.
        st->health = 20;
        health_bar(st->health);
    } else if (st->section == 7 && mask == (1u<<14)) {
        // 24:7997 increments the life count without a score award.
        ++st->lives;
        hud_lives(st->lives);
    } else if ((!st->section && mask == (1u<<7)) ||
               (st->section == 3 && mask == (1u<<3)) ||
               (st->section == 7 && mask == (1u<<12))) {
        // 24:79A6 updates the low five bits of 0208.
        st->ammo[0] = st->ammo[0] > 21 ? 31 : st->ammo[0]+10;
        if (draw && !st->hide_ammo && !st->item) hud_number(st->ammo[0],125,14,2,236);
    } else {
        st->score += 50;
        hud_number(st->score,196,16,8,244);
    }
    if (st->queued_effect != 7) {
        effect(7);
        st->pickup_delay = 36;
    }
}

static void collect_item(StreetState *st) {
    if (st->action < 23 || st->action > 27) return;
    unsigned mask = pickup_at(st,st->action,st->y);
    if (!mask) return;
    award_item(st,mask,1);
    // Upper street slots 8 and 14 overlap. Both 7943 requests occur
    // before the next LCD refresh, in slot order.
    if (st->section == 7 && mask == (1u<<8) && (st->rewards & 4)) {
        mask = pickup_at(st,st->action,st->y);
        if (mask) award_item(st,mask,1);
    }
}

// BG2 holds the tunnel below the actors. BG1 overlays the fixed shade
// pattern, leaving BG0 for the original HUD and BG3 for transitions.
static void tunnel_scroll(unsigned camera, unsigned old) {
    const uint16_t *ids = (const uint16_t *)(tunnel_data()+11);
    volatile uint16_t *map = (volatile uint16_t *)0x0600f000;
    REG(0x18) = camera-20;
    REG(0x1a) = 0;
    unsigned first = camera>>3;
    if (old != 0xffff && first == old>>3) return;
    unsigned end = first+26;
    if (old != 0xffff) {
        if (camera > old) first += 25;
        else end = first+1;
    }
    for (unsigned x = first; x < end && x < 100; ++x)
        for (unsigned y = 0; y < 20; ++y)
            map[32*y+(x&31)] = ids[100*y+x];
}

static void vault_scroll(unsigned camera, unsigned old, int closed) {
    const uint16_t *ids = (const uint16_t *)(vault_data()+4)+(closed ? 660 : 0);
    volatile uint16_t *map = (volatile uint16_t *)0x0600f000;
    REG(0x18) = camera-20;
    REG(0x1a) = 0;
    unsigned first = camera>>3;
    if (first == old>>3) return;
    unsigned end = first+26;
    if (old != 0xffff) {
        if (camera > old) first += 25;
        else end = first+1;
    }
    for (unsigned x = first; x < end && x < 33; ++x)
        for (unsigned y = 0; y < 20; ++y)
            map[32*y+(x&31)] = ids[33*y+x];
}

// 26:63A2 fills each vacant side after advancing the existing actors.
// FA38 counts arrivals. The first empty slot after the limit raises D3.
static void vault_step(StreetState *st) {
    if (st->target && st->broken < 6) st->exit_open = 1;
    for (unsigned i = 0; i < 2; ++i) patrol_step(st,st->patrol+8+i);
    for (unsigned i = 0; i < 2; ++i) patrol_step(st,st->patrol+i);
    unsigned limit = ((const uint8_t *)vault_data())[6+st->difficulty];
    for (unsigned i = 0; i < 2; ++i) {
        if (st->patrol[i].frame || st->patrol[8+i].frame) continue;
        if (st->target >= limit) {
            st->go = 1;
            continue;
        }
        ++st->target;
        Patrol *p = st->patrol+i+patrol_index(st->actor_sample);
        p->x = i ? 40 : 230;
        p->y = 51;
        p->frame = 15;
        p->timer = 2;
        p->dir = i ? 1 : -1;
        p->lives = guard_resistance(st);
        p->left = 30;
        p->right = 234;
        p->half = 0;
    }
    // 24:77FA ignores blows until D3 is set. 24:727D waits for two
    // animation intervals, then removes the door and signals the exit.
    StrikeBounds box;
    if (st->broken == 6) {
        if (st->collected && !--st->collected) st->exit_open = 0;
    } else if (st->go && !st->impact && strike_bounds(st,&box)) {
        const uint32_t *art = vault_data()+664+vault_data()[3];
        const uint8_t *size = (const uint8_t *)(art+(art[st->broken]>>2));
        if (box.left+st->camera <= 118+size[0] && box.right+st->camera >= 118 &&
            box.top <= 82+size[1] && box.bottom >= 82) {
            st->impact = 5;
            effect(1);
            if (++st->broken == 6) st->collected = 2;
        }
    }
}

// Bank 28:6000 draws the moving wall first, then the stationary car.
static void lift_wall(int y, int old) {
    const uint16_t *ids = (const uint16_t *)(lift_data()+5);
    volatile uint16_t *map = (volatile uint16_t *)0x0600f000;
    REG(0x18) = -20;
    REG(0x1a) = y;
    int first = y>>3;
    if (old >= 0 && first == old>>3) return;
    int end = old < 0 ? first+21 : first+1;
    for (int j = first; j < end; ++j)
        for (int i = 0; i < 25; ++i) map[(j&31)*32+i] = ids[25*j+i];
}

static void lift_car(int closed) {
    const uint32_t *data = lift_data();
    const uint16_t *ids = (const uint16_t *)(data+2506+data[4])+(closed ? 500 : 0);
    volatile uint16_t *map = (volatile uint16_t *)0x0600d800;
    REG(0x14) = -20;
    REG(0x16) = 0;
    for (int j = 0; j < 20; ++j)
        for (int i = 0; i < 25; ++i) map[j*32+i] = ids[25*j+i];
}

// 24:71A8 advances five pixels every five actor updates. Enemy and
// hero collision coordinates stay relative to the car (26:602C).
// 26:667A enables both plants once. The last two slots are world
// coordinates here, excluded from the ordinary patrol and camera loops.
static void vine_step(StreetState *st, unsigned side) {
    Patrol *p = st->patrol+16+side;
    int x = st->camera+st->x;
    if (!(st->broken & (1u<<side))) {
        if (x < 3910) return;
        const uint16_t *pos = (const uint16_t *)(upper_objects()+33);
        int hp = ((const uint8_t *)(upper_objects()+35))[st->difficulty];
        *p = (Patrol){pos[2*side],pos[2*side+1],side ? 1 : -1,4,2,0,0,0,hp};
        st->broken |= 1u<<side;
    }
    if (!p->frame || p->x-st->camera > 240) return;
    int dx = p->x-st->camera, dy = p->y-st->view_y;
    // 24:6D72 tests the active strike against the mouth.
    StrikeBounds box;
    // The right-facing branch at 24:6D7E falls through to 6D89,
    // applying both pairs of offsets to the same anchor.
    int left = dx-(p->dir > 0 ? 28 : 26);
    int right = dx+(p->dir > 0 ? 28 : 2);
    if (p->frame < 8 && ((strike_bounds(st,&box) && box.right >= left &&
        box.left <= right && box.bottom >= dy-10 && box.top <= dy+10) ||
        shot_hits(st,left,right,dy-10,dy+10))) {
        effect(1);
        if (side) p->x -= 15;
        else if (p->x <= 3975) p->x += 25;
        if (st->bar_timer) enemy_bar(st->bar_left,0,0);
        if (--p->lives) {
            st->bar_timer = 15;
            st->bar_left = side;
            st->bar_width = boss_bar_width(st,p->lives);
            enemy_bar(side,1,st->bar_width);
        } else st->bar_timer = 0;
        p->frame = 8;
        return;
    }
    if (--p->timer) return;
    p->timer = 5;
    // 24:6B84 dispatches on the ten animation states.
    switch (p->frame) {
    case 2:
        if (!side) p->dir = 1;
        break;
    case 4: {
        const uint8_t *poses = (const uint8_t *)(scene()+POSE_DATA);
        unsigned pose = poses[2*st->action-1];
        int top = st->y-poses[201+146*(st->hero*2+st->facing_left)+2*pose];
        int bottom = st->y+st->floor_y-st->view_y-floor_anchor(st,st->action);
        int edge = x-poses[200+146*(st->hero*2+st->facing_left)+2*pose];
        if (p->dir < 0) edge += *(const uint8_t *)(scene()+(scene()[pose+73*st->hero]>>2));
        int gap = (edge-p->x)*p->dir;
        if (dy >= top && dy < bottom && gap >= 0 && gap <= (p->dir > 0 ? 14 : 15)) break;
        p->timer = 2;
        int descending = side ? p->dir > 0 : p->dir < 0;
        if (descending ? p->y <= 365 : p->y >= 265+side) p->y += descending ? 5 : -5;
        int next = p->x+3*p->dir;
        // 24:6BFF-6C77 tests only the limit ahead. A hit can push a
        // head past the opposite limit, where it must still move back.
        if (p->dir < 0 ? next >= (side ? 3830 : 3910) : next <= (side ? 3890 : 3980))
            p->x = next;
        else if (descending) {
            p->frame = side ? 3 : 1;
            if (side) p->dir = -1;
            p->timer = 5;
        } else p->dir = -p->dir;
        return;
    }
    case 6: {
        int start = p->x+(p->dir > 0 ? 10 : -48);
        if (hero_hit(st,start,start+38,dy+9,dy+13)) {
            damage_hero(st);
            st->facing_left = p->dir > 0;
        }
        break;
    }
    case 7:
    case 8:
        if (!p->lives) break;
        p->frame = side ? 3 : 1;
        if (side) p->dir = -1;
        return;
    case 10:
        p->frame = 0;
        return;
    }
    ++p->frame;
}

// 26:615E uses mutually exclusive slots FAE8 and FAEF. Both walk
// one pixel per tick and share the same attack rectangle at F965.
// 26:6657 visits eight slots. 24:6967 arms a grille one update
// before it starts falling. Only one shared damage box exists at F96E.
static void grille_step(StreetState *st) {
    const uint16_t *pos = (const uint16_t *)(upper_objects()+38);
    for (unsigned i = 0; i < 8; ++i) {
        int x = pos[2*i], y = st->grille_y[i];
        if (!y || x+40 < st->camera || x > st->camera+240 ||
            y+40 < st->view_y || y > st->view_y+200) continue;
        unsigned bit = 1u<<i;
        if (!(st->grille_ready & bit)) {
            st->grille_ready |= bit;
            continue;
        }
        if (!(st->grille_falling & bit)) {
            if (!st->grille_falling && st->floor_y == 161 &&
                (unsigned)(x-st->camera-st->x) <= 40) st->grille_falling |= bit;
            continue;
        }
        y += 2;
        if (y >= 161 || hero_hit(st,x-36,x+36,y-st->view_y,y+13-st->view_y)) {
            if (y < 161) damage_hero(st);
            st->grille_y[i] = 0;
            st->grille_falling &= ~bit;
        } else st->grille_y[i] = y;
    }
}

static void snake_step(StreetState *st) {
    Patrol *p = &st->snake;
    int x = st->camera+st->x;
    if (!p->frame) {
        if (x < 300 || (x >= 1500 && x < 2600) || st->falling ||
            (st->floor_y != 389 && st->floor_y != 271 && st->floor_y != 161) ||
            (st->facing_left && st->floor_y != 389 && x > 3500)) return;
        *p = (Patrol){st->camera+(st->facing_left ? 210 : -10),st->floor_y-5,
                      st->facing_left ? -1 : 1,1,2,0,0,0,
                      ((const uint8_t *)(upper_objects()+36))[st->difficulty]};
    }
    int dx = p->x-st->camera, dy = p->y-st->view_y;
    if (dx < -160 || dx > 360) {
        p->frame = 0;
        return;
    }
    if (p->frame < 5) {
        // 26:67CA loads FE from the head pose. 7435 uses five
        // pixels below the anchor, independently of that height.
        const uint32_t *objects = upper_objects();
        const uint8_t *head = (const uint8_t *)objects+objects[24+p->frame];
        int hit = actor_hit(st,dx,dy,head[3],5);
        if (hit) {
            if (hit == 2) p->lives = 0;
            p->frame = 5;
            p->timer = 5;
            show_hit(st,hit,p->lives);
            return;
        }
    }
    if (--p->timer) return;
    p->timer = 1;
    if (p->frame == 6) {
        p->frame = 0;
        return;
    }
    if (p->frame == 4) {
        p->frame = 3;
        p->timer = 30;
        if (hero_hit(st,p->x-15,p->x+15,dy-8,dy+2)) {
            damage_hero(st);
            st->facing_left = p->dir > 0;
        }
        return;
    }
    // 26:6E47 consumes resistance after pose 5. Only 6D77
    // advances the quota and awards the five hundreds.
    if (p->frame == 5) {
        if (!p->lives) {
            p->frame = 6;
            p->timer = 5;
            defeat(st,500);
            return;
        }
        --p->lives;
    } else if (st->floor_y-5 == p->y && (unsigned)(x-p->x+4) <= 8) {
        p->frame = p->frame == 3 ? 4 : 3;
        p->timer = 7;
        return;
    }
    p->frame = p->frame == 1 ? 2 : 1;
    if (p->dir < 0) {
        if (p->x == 20 || (p->y == 266 && p->x == 2330) || (p->y == 384 && p->x == 2200)) return;
    } else if (p->y == 156 ? p->x == 3700 : p->y == 266 ?
               (p->x == 1680 || p->x == 3700) : p->x == 1800) return;
    p->x += p->dir;
}

// The cartridge's five-tick gate still owns stops, guards and doors.
// After the initial drop, scroll BG2 on its own refresh clock. At the
// measured 17-18 ticks/s a pixel takes 3 or 4 refreshes. Correct drift
// gradually so a hit never holds the background for a whole combat tick.
static void lift_scroll(StreetState *st) {
    int y = st->remaining, old = st->shaft_y;
    if (y > 1419 || st->exit_open || y == 4) {
        st->shaft_delay = 3;
    } else {
        if (--st->shaft_delay > 0) return;
        int floor = y > 964 ? 964 : y > 484 ? 484 : 4;
        int target = y - (5-(int)st->object_timer);
        st->shaft_delay = old > target ? 3 : 4;
        if (old <= floor) return;
        y = old-1;
    }
    if (old != y) {
        lift_wall(y,old);
        st->shaft_y = y;
    }
}

static void lift_step(StreetState *st) {
    if (!st->exit_open && !--st->object_timer) {
        st->object_timer = 5;
        int y = st->remaining;
        if (y < 5) st->go = 1;
        else {
            st->remaining -= 5;
            if (st->remaining == 964 || st->remaining == 484) {
                st->exit_open = 1;
                lift_car(0);
            }
        }
    }
    for (int i = 8; i < 10; ++i) patrol_step(st,st->patrol+i);
    for (int i = 0; i < 2; ++i) patrol_step(st,st->patrol+i);
    patrol_step(st,st->patrol+10);
    if (st->exit_open) {
        // 26:65AD waits for both sides, then sends three guards
        // through the rear door one at a time.
        if (st->patrol[8].frame || st->patrol[9].frame || st->patrol[0].frame ||
            st->patrol[1].frame || st->patrol[10].frame) return;
        if (st->broken == 3) {
            st->broken = st->exit_open = 0;
            lift_car(1);
            return;
        }
        ++st->broken;
        Patrol *p = st->patrol+10;
        *p = (Patrol){90,102,-1,30,7,0,37,161,guard_resistance(st)};
    } else for (unsigned i = 0; i < 2 && st->target < 50; ++i) {
        if (st->patrol[i].frame || st->patrol[8+i].frame) continue;
        ++st->target;
        Patrol *p = st->patrol+i+patrol_index(st->actor_sample);
        *p = (Patrol){i ? 55 : 140,41,i ? 1 : -1,15,2,0,37,161,guard_resistance(st)};
    }
}

// 26:7848 and 7BAF. Each fighter has a separate pose table, a half
// step on the walking cycle, and a delayed health update on recovery.
static void boss_throw(StreetState *st, const Patrol *p) {
    // C0.1 protects during recovery. The cape alone cannot stop a grab.
    if (st->protection) return;
    // Both 24:7BAE and 20:4BE2 attach the hero to three poses.
    unsigned i = p->frame-(st->target ? 25 : 12);
    const int8_t *t = (const int8_t *)(boss_objects()+63)+130+15*st->target;
    st->action = t[i];
    // 24:7BDB reads the direction from F9EE before 26:6F45
    // writes back the turn on pose 11.
    st->facing_left = (p->dir > 0) ^ (!st->target && (!i ^ t[9+i]));
    int x = p->x-st->camera+t[(st->facing_left ? 6 : 3)+i];
    st->x = x <= 0 ? 10 : x >= 150 ? 155 : x;
    st->y = p->y+t[12+i];
    st->falling = st->duration = st->freeze = st->shot_age = 0;
    if (i == 2) {
        // 24:7C57 and 20:4C76 request effect 19 at release. Damage
        // follows later when pose 42 touches the floor.
        effect(19);
        st->action = 40;
        st->facing_left = (p->dir > 0) ^ (!st->target && t[11]);
        st->y = p->y+t[14];
        st->freeze = 0;
        st->travel = 50;
    }
}

static void thrown_step(StreetState *st) {
    if (st->action < 40) return;
    if (!st->travel && st->action < 42) {
        ++st->action;
        st->travel = 10;
    }
    if (st->action == 42) {
        st->y += 6;
        if (st->y >= 115) {
            // 24:731F consumes D2 bit 6 on return to standing.
            if (st->health < 7) {
                apply_damage(st,7,0);
                return;
            }
            st->health -= 7;
            health_bar(st->health);
            ground_pose(st,1,0);
            st->phase = 3;
        }
        return;
    }
    int speed = st->action == 40 ? 10 : 2;
    int x = st->x+st->camera+(st->facing_left ? -speed : speed);
    // 21:63B9 and 6411 test the room walls before scrolling a throw.
    // The section 8 entries at 9703 and 971F stop at world X 225 and 30.
    int edge = terrain(st,st->facing_left ? 3 : 2)[0];
    if (st->facing_left ? x <= edge : x > edge) {
        st->x = edge-st->camera;
        st->travel = 0;
        return;
    }
    if (st->facing_left && st->camera >= speed) st->camera -= speed;
    else if (!st->facing_left && st->camera+speed < 56) st->camera += speed;
    st->x = x-st->camera;
    st->travel -= speed;
}

// 26:7C37 spawns FAE1 in front of the second boss. 26:7080
// initially uses the boss anchor and then the projectile center.
static void boss_wave(StreetState *st, const Patrol *p, int start) {
    Patrol *shot = &st->snake;
    if (start) {
        *shot = (Patrol){p->x+50*p->dir,p->y-30,p->dir,1,7,0,0,0,0};
    } else {
        if (!shot->frame) return;
        if (shot->x < st->camera || shot->x > st->camera+200) {
            shot->frame = 0;
            return;
        }
        if (!--shot->timer) {
            if (shot->frame == 2) {
                shot->frame = 0;
                return;
            }
            shot->frame = 2;
            shot->timer = 7;
            shot->x += 20*p->dir;
        }
    }
    int x = shot->frame == 1 ? p->x : shot->x;
    int y = shot->frame == 1 ? p->y : shot->y;
    int left = x < 46 ? 0 : x-46;
    if (hero_hit(st,left,left+72,y-14,y+14)) {
        shot->frame = 0;
        damage_points(st,4);
        st->facing_left = shot->dir > 0;
    }
}

static void boss_step(StreetState *st) {
    const uint8_t *table = (const uint8_t *)(boss_objects()+63);
    int second = st->target;
    Patrol *p = st->patrol+16+second;
    if (second) boss_wave(st,p,0);
    if (!p->frame) return;
    int f = p->frame;
    int x = st->camera+st->x;
    if (second && f >= 32) {
        if (--p->timer) return;
        p->timer = 1;
        p->x += p->dir*2;
        if (p->y == 119) p->frame = 1;
        else {
            if (p->y == 89) p->frame = 33;
            p->y += 2;
        }
        return;
    }
    if (f < (second ? 25 : 21)) {
        // 26:67C8 loads the vertical anchor of the current pose into FE.
        const uint32_t *objects = boss_objects();
        const uint8_t *sprite = (const uint8_t *)objects+objects[28*second+f];
        int hit = guard_hit(st,p->x-st->camera,p->y,sprite[3]);
        if (hit) {
            if (hit == 1) {
                effect(1);
                st->impact = 5;
            } else st->shot_age = 0;
            p->dir = st->facing_left ? 1 : -1;
            p->frame = (second ? 28 : 21)+(p->dir > 0 ? (second ? 2 : 4) : 0);
            p->timer = 5;
            if (p->dir > 0 ? p->x >= 40 : p->x <= 230) p->x -= 20*p->dir;
            if (st->bar_timer) enemy_bar(st->bar_left,0,0);
            st->bar_timer = 15;
            st->bar_left = st->facing_left;
            st->bar_width = boss_bar_width(st,p->lives);
            enemy_bar(st->bar_left,1,st->bar_width);
            return;
        }
    }
    if (--p->timer) return;
    if ((!second && (f == 21 || f == 25)) || (second && (f == 28 || f == 30))) {
        if (!p->lives) {
            ++p->frame;
            p->timer = second ? 5 : 10;
            if (second) {
                st->score += 10000;
                hud_number(st->score,196,16,8,244);
            }
            return;
        }
        --p->lives;
        if (second) {
            // 26:7CD3 undoes recoil, then chooses a throw or ranged attack.
            if (p->dir > 0 ? p->x >= 40 : p->x <= 230) p->x += 20*p->dir;
            p->timer = 7;
            int gap = x-p->x;
            p->frame = gap >= -35 && gap <= 35 ? 25 : 21;
            if (p->frame == 25) boss_throw(st,p);
        } else {
            p->frame = 1;
            p->timer = 5;
        }
        return;
    }
    if (!second && f > 21) {
        if (f == 24 || f == 28) {
            p->frame = 0;
            st->score += 5000;
            hud_number(st->score,196,16,8,244);
            st->target = 1;
            int left = st->x >= 100;
            st->patrol[17] = (Patrol){st->camera+(left ? 0 : 200),49,left ? 1 : -1,
                                      32,2,0,0,0,table[122+st->difficulty]};
            return;
        }
        p->timer = 10;
        p->x -= p->dir*(f == 22 || f == 26 ? 5 : 10);
        if (f == 23 || f == 27) p->y += 12;
        ++p->frame;
        return;
    }
    int walking = second ? f >= 4 && f <= 17 : f >= 3 && f <= 10;
    if (walking) {
        p->x += 2*p->dir;
        if (p->x <= 50 || p->x >= 210) p->dir = p->x <= 50 ? 1 : -1;
        p->timer = 2;
    }
    if (f <= (second ? 9 : 10)) {
        int gap = (x-p->x)*p->dir;
        if (gap < 0 || gap < (second ? 10 : p->dir > 0 ? 20 : 21)) {
            if (gap < 0) p->dir = -p->dir;
            p->frame = second ? (gap < 0 ? 21 : 25) :
                       gap >= 0 ? first_boss_pose(st->actor_sample,p->x,x) : 15;
            p->timer = second ? 7 : 5;
            if (second && p->frame == 25) boss_throw(st,p);
            return;
        }
        int attack = second ? second_boss_pose(st->actor_sample,gap) : 0;
        if (attack) {
            p->frame = attack;
            p->timer = 7;
            return;
        }
    }
    if (walking && (p->half ^= 1)) return;
    if (second && f == 23) boss_wave(st,p,1);
    if (!second && f == 11) p->dir = -p->dir;
    const uint8_t *next = table+(second ? 58 : 0)+2*f;
    p->frame = next[0];
    p->timer = next[1];
    if ((!second && p->frame >= 12 && p->frame <= 14) ||
        (second && p->frame >= 25 && p->frame <= 27)) boss_throw(st,p);
    if ((!second && p->frame == 16) || (second && p->frame == 19)) {
        int start = p->x+(p->dir > 0 ? 15 : -45);
        if (hero_hit(st,start,start+30,p->y-25,p->y+5)) {
            damage_points(st,second ? 4 : 5);
            st->facing_left = p->dir > 0;
        }
    }
}

static void section_start(StreetState *st, unsigned section) {
    const uint32_t *data = section == 8 ? boss_room() : section == 6 ? lift_data() : (section == 5 || section == 7) ? second_street(section) : section == 4 ? vault_data() : section == 1 ? tunnel_data() : section == 2 ? plant_data() : factory_data();
    if (section == 1) {
        copy(data+1011,0x06000000,data[10]);
        tunnel_scroll(0,0xffff);
    }
    if (section == 4) {
        copy(data+664,0x06000000,data[3]);
        vault_scroll(0,0xffff,0);
    }
    st->section = section;
    st->blades = st->slide = 0;
    st->snake.frame = 0;
    if (section == 7) {
        const uint16_t *pos = (const uint16_t *)(upper_objects()+38);
        for (int i = 0; i < 8; ++i) st->grille_y[i] = pos[2*i+1];
        st->grille_ready = st->grille_falling = st->rewards = 0;
    }
    st->remaining = ((const uint8_t *)data)[2*st->difficulty];
    st->second_remaining = st->exit_open = st->go = 0;
    st->camera = st->facing_left = st->last_spawn = st->rear_spawn = 0;
    st->view_y = 239;
    st->floor_y = 389;
    if (section == 6) {
        st->view_y = st->broken = st->target = 0;
        // 21:68BB uses 133 as the last pixel of the inclusive floor.
        st->floor_y = ((const uint8_t *)data)[8]+1;
        st->shaft_y = st->remaining = 1439;
        st->shaft_delay = 3;
        st->object_timer = 5;
        copy(data+2505,0x06000000,data[4]);
        const uint32_t *car = data+2505+data[4];
        copy(car+501,0x06004000,car[0]);
        lift_wall(1439,-1);
        lift_car(1);
    }
    if (section == 4) {
        st->view_y = st->remaining = st->target = st->broken = st->collected = 0;
        st->floor_y = 150;
    }
    st->x = 70;
    st->falling = st->freeze = st->recovering = st->protection = 0;
    st->impact = st->spark = st->shot_age = st->lob_frame = 0;
    st->guard_frame = st->rear.frame = st->rear_type = 0;
    for (unsigned i = 0; i < 18; ++i) st->patrol[i].frame = 0;
    if (section == 8) {
        st->target = st->remaining = st->view_y = st->broken = 0;
        st->floor_y = 150;
        copy(data+321,0x06000000,data[0]);
        copy(data+1,0x0600f000,320);
        REG(0x18) = -20;
        REG(0x1a) = 0;
        const uint8_t *params = (const uint8_t *)(boss_objects()+63);
        const uint16_t *pos = (const uint16_t *)(params+126);
        st->patrol[16] = (Patrol){pos[0],pos[1],-1,0,1,0,0,0,params[122+st->difficulty]};
    }
    if (st->bar_timer) enemy_bar(st->bar_left,0,0);
    st->bar_timer = 0;
    ground_pose(st,53,0);
    street_frame(st);
}

static void factory_enter(StreetState *st) {
    int city = st->section == 5 || st->section == 7;
    const uint16_t *slot = city ? (const uint16_t *)(second_street(st->section)+2) : factory_actors();
    unsigned heavy = city ? 8 : 10;
    for (unsigned i = 0; i < (st->section == 7 ? 15u : city ? 14u : 17u); ++i, slot += 5) {
        Patrol *p = st->patrol+(i < heavy ? i+8 : i-heavy);
        p->x = slot[0];
        p->y = slot[1]-st->view_y;
        p->left = slot[2];
        p->right = slot[3];
        p->dir = slot[4]&64 ? 1 : -1;
        // 24:6606 hides F841 and F848 until the lower corridor.
        p->frame = st->section == 7 ? 1 : city ? !(i >= 5 && i <= 7) : !(i == 7 || i == 8);
        p->timer = 2;
        p->lives = guard_resistance(st);
        p->half = 0;
    }
    st->object_phase = st->target = st->broken = st->collected = 0;
    st->object_timer = 256-59;
    if (st->section == 3) {
        // 24:65DD initializes FA31..FA37 at world (1096,140).
        st->gunner = 22;
        st->gun_timer = 10;
        st->gun_lives = guard_resistance(st);
        st->gun_attack = st->gun_right = st->gun_stun = 0;
    }
    st->second_remaining = ((const uint8_t *)(city ? second_street(st->section) : factory_data()))[2*st->difficulty+1];
}

// 26:774E skips 67CA. The last active guard before 6330 leaves
// its pre-movement anchor in FE. Without one, 24:6233 can leave
// the gallery emitter's anchor (25:886C) from the last draw.
static int gallery_anchor(const StreetState *st) {
    for (int i = 6; st->view_y >= 0 && i >= -10; --i) {
        int heavy = i < 0;
        const Patrol *p = st->patrol+(heavy ? i+18 : i);
        if (p->frame && (unsigned)(p->x-st->camera+40) <= 280 &&
            (unsigned)(p->y+80) <= 280)
            return guard_anchor(heavy ? 1 : 3,p->frame);
    }
    if (st->rear.frame && (unsigned)(st->rear.x-st->camera+40) <= 280)
        return guard_anchor(st->rear_type,st->rear.frame);
    if (st->guard_frame && (unsigned)(st->guard-st->camera+40) <= 280)
        return guard_anchor(st->variant,st->guard_frame);
    return 7;
}

// 26:774E and 77AB pause FA31 outside the camera margins. The
// attack in F965 stays live until contact or the next pose change.
static __attribute__((noinline)) void tank_step(StreetState *st, int shot_height) {
    if (!st->gunner || st->camera < 856 || st->camera > 1136 || st->view_y > 180) return;
    if (!st->gun_stun && !st->impact) {
        const uint8_t *info = (const uint8_t *)(scene()+(scene()[186+st->gunner]>>2));
        int hit = actor_hit(st,1096-st->camera,140-st->view_y,shot_height ? shot_height : info[3],0);
        if (hit) {
            st->gun_attack = 0;
            st->gun_stun = 1;
            st->gun_timer = 5;
            st->gun_right = st->facing_left;
            if (hit == 2 || !st->gun_lives) {
                if (hit == 1) effect(1);
                st->gunner = 0;
                defeat(st,500);
            } else {
                show_hit(st,hit,st->gun_lives);
                --st->gun_lives;
            }
            return;
        }
    }
    if (!--st->gun_timer) {
        // 24:69D9. Test the upper lane before the three horizontal lanes.
        int x = st->camera+st->x;
        int bottom = st->floor_y+st->y-floor_anchor(st,st->action);
        int lane = bottom <= 187 && x >= 1008 && x <= 1062 ? 3 :
                   x < 1000 ? -1 : x < 1064 ? 0 : x < 1120 ? 1 : x < 1220 ? 2 : -1;
        st->gun_stun = st->gun_attack = 0;
        st->gun_timer = 15;
        st->gun_right = lane == 2 || x >= 1220;
        if (lane < 0) st->gunner = st->gun_right ? 28 : 24;
        else {
            const uint8_t *next = (const uint8_t *)(gallery_switch()+4)+11*4;
            st->gunner = next[8*lane+st->gunner-22];
            static const uint8_t active[] = {25,27,28,23};
            if (st->gunner == active[lane]) {
                st->gun_attack = lane+1;
                effect(20);
            }
        }
    }
    if (st->gun_attack && !st->freeze) {
        static const uint16_t box[][4] = {
            {1010,1040,200,269}, {1080,1100,200,269},
            {1150,1180,200,269}, {1000,1100,79,179}
        };
        const uint16_t *b = box[st->gun_attack-1];
        if (hero_hit(st,b[0],b[1],b[2]-st->view_y,b[3]-st->view_y)) {
            st->gun_attack = st->falling = 0;
            damage_hero(st);
            st->facing_left = st->gun_right;
        }
    }
}

// 26:6341 runs after the patrol updates. 26:66C9 writes the low
// address byte to the first slot, leaving the adjacent sign in place.
static void gallery_ambush(StreetState *st) {
    int x = st->camera+st->x;
    if (st->view_y+st->y < 320 || x < 800 || x > 1408) return;
    for (unsigned i = x > 1360; i < 2; ++i) {
        unsigned mask = 1u<<(2*i);
        if (st->broken & mask) continue;
        st->broken |= mask;
        Patrol *p = st->patrol+15+i;
        p->frame = 30;
        p->timer = 7;
    }
}

static void tunnel_light(void) {
    volatile uint16_t *map = (volatile uint16_t *)0x0600d800;
    for (unsigned i = 0; i < 640; ++i) map[i] = 64;
    patch(1,106,64);
    REG(10) = (27<<8) | (1<<2);
    REG(0x14) = REG(0x16) = 0;
}

static void tunnel_enter(StreetState *st) {
    const uint16_t *spawn = (const uint16_t *)(tunnel_data()+4);
    for (unsigned i = 0; i < 3; ++i, spawn += 4) {
        Patrol *p = st->patrol+i;
        p->x = spawn[0];
        p->y = spawn[1];
        p->left = spawn[2];
        p->right = spawn[3];
        p->dir = p->frame = 1;
        // The first active view still displays the initial descriptor.
        p->timer = 2;
    }
    st->ticks = 1;
    street_frame(st);
    st->action = 1;
}

static void tunnel_patrol(StreetState *st) {
    for (unsigned i = 0; i < 3; ++i) {
        Patrol *p = st->patrol+i;
        if (p->x-st->camera < -40 || p->x-st->camera > 240 || --p->timer) continue;
        p->timer = 1;
        p->frame = 3-p->frame;
        p->x += 2*p->dir;
        if (p->x >= p->right) { p->x = p->right; p->dir = -1; }
        if (p->x <= p->left) { p->x = p->left; p->dir = 1; }
    }
}

// The interior tile dictionary fits into two character blocks. Scroll
// the 32x32 BG2 map over it without replacing the character data.
static void plant_scroll(int camera, int old, int y, int old_y, int factory) {
    const uint16_t *ids = (const uint16_t *)(factory ? factory_data()+9 : plant_data()+17);
    interior_fill(camera,y);
    int width = factory ? 400 : 100;
    volatile uint16_t *map = (volatile uint16_t *)0x0600f000;
    REG(0x18) = camera-20;
    REG(0x1a) = y;
    int x = camera>>3, top = y>>3;
    int prev = old>>3, before = old_y>>3;
    if (old >= 0 && x == prev && top == before) return;
    for (int j = top; j < top+21 && j < 50; ++j) {
        int begin = x, end = x+26;
        if (old >= 0 && j >= before && j < before+21) {
            if (x == prev) continue;
            if (x > prev) begin += 25;
            else end = x+1;
        }
        for (int i = begin; i < end && i < width; ++i) {
            unsigned slot = 32*(j&31)+(i&31);
            unsigned id = ids[width*j+i];
            // Stage 2 exceeds the 1024-tile BG dictionary. Cache only
            // the visible 26x21 rectangle, replacing exposed strips.
            if (factory) copy(factory_data()+10009+8*id,0x06000000+slot*32,8);
            map[slot] = factory ? slot : id;
        }
    }
}

// Initial street view. Both planes start at (0,239). Stream whole columns
// so the 26- and 21-slot wraps need no division inside the tile loop.
static unsigned second_load(const StreetState *st, unsigned first) {
    unsigned end = first ? first+7 : 5;
    const uint16_t *ids = (const uint16_t *)(second_street(st->section)+58);
    unsigned width = st->section == 7 ? 500 : 200;
    const uint32_t *tiles = (const uint32_t *)(ids + 50*width);
    volatile uint16_t *map = (volatile uint16_t *)0x0600d800;
    REG(0x14) = REG(0x18) = -20;
    REG(0x16) = REG(0x1a) = 239;
    for (unsigned i = first; i < end; ++i) {
        column(1,i,i,29);
        unsigned row = 8;
        for (unsigned j = 29; j < 50; ++j) {
            unsigned tile = 64+i*21+row;
            copy(tiles+8*ids[width*j+i],0x06004000+32*tile,8);
            map[32*(j&31)+i] = tile;
            if (++row == 21) row = 0;
        }
    }
    return end == 26 ? 0 : end;
}

// 28:66E8 keeps the half-speed skyline until X 800. The foreground
// covers the right half of the map with solid pixels beyond that point.
static void second_scroll(const StreetState *st, int camera, int old, int y, int old_y) {
    const uint16_t *ids = (const uint16_t *)(second_street(st->section)+58);
    int width = st->section == 7 ? 500 : 200;
    const uint32_t *tiles = second_street(st->section)+58+25*width;
    volatile uint16_t *map = (volatile uint16_t *)0x0600d800;
    REG(0x14) = camera-20;
    REG(0x16) = REG(0x1a) = y;
    REG(0x18) = (camera>>1)-20;
    for (unsigned far = 0; far <= 1; ++far) {
        int x = camera>>(3+far), prev = old>>(3+far);
        int top = y>>3, before = old_y>>3;
        if (old >= 0 && x == prev && top == before) continue;
        // A horizontal crossing updates one column per layer. Compute
        // the wrapping cache coordinates once, outside the DMA loop.
        if (old >= 0 && top == before) {
            int i = x > prev ? x+25 : x;
            if (i >= width) continue;
            unsigned slot = i%26;
            if (far) {
                column(1,i,slot,top);
            } else {
                unsigned row = top >= 21 ? top-21 : top;
                for (int j = top; j < top+21 && j < 50; ++j) {
                    unsigned tile = 64+slot*21+row;
                    copy(tiles+8*ids[width*j+i],0x06004000+32*tile,8);
                    map[32*(j&31)+(i&31)] = tile;
                    if (++row == 21) row = 0;
                }
            }
            continue;
        }
        for (int j = top; j < top+21 && j < 50; ++j) {
            int begin = x, end = x+26;
            if (old >= 0 && j >= before && j < before+21) {
                if (x == prev) continue;
                if (x > prev) begin += 25;
                else end = x+1;
            }
            for (int i = begin; i < end && i < width; ++i) {
                if (far) stream_tile(1,i,i%26,j);
                else {
                    unsigned tile = 64+(i%26)*21+j%21;
                    copy(tiles+8*ids[width*j+i],0x06004000+32*tile,8);
                    map[32*(j&31)+(i&31)] = tile;
                }
            }
        }
    }
}

static void plant_enter(StreetState *st) {
    const uint16_t *spawn = (const uint16_t *)(plant_data()+4);
    for (unsigned i = 0; i < 4; ++i, spawn += 5) {
        Patrol *p = st->patrol+(i ? i-1 : 8);
        p->x = spawn[0];
        p->y = spawn[1]-239;
        p->left = spawn[2];
        p->right = spawn[3];
        p->dir = spawn[4]&64 ? 1 : -1;
        p->frame = 1;
        p->timer = i == 1 || i == 2 ? 1 : 2;
        p->lives = guard_resistance(st);
        p->half = 0;
    }
    st->ticks = 1;
    street_frame(st);
}

#include "motion.h"

static void street_tick(StreetState *st, unsigned keys) {
    if (!st->section) remember_street(st);
    int last_action = st->action, last_y = st->y, last_x = st->x;
    int buffered = st->lcd_action;
    st->lcd_action = 0;
    sample_timer(st);
    ++st->ticks;
    // 20:4229 and 21:7752. Entry zero holds the initial descriptor.
    if (st->section != 6 && !--st->object_timer) {
        // 21:77AC advances both pending replacements on the shared tick.
        st->broken |= (st->broken & 0x60u)<<16;
        st->object_timer = 12;
        if (!st->object_phase) st->object_phase = 2;
        else if (++st->object_phase > 12) st->object_phase = 1;
    }
    if (st->leaving_intro) {
        st->action = 1;
        st->leaving_intro = 0;
    }
    unsigned old = st->camera, old_y = st->view_y < 0 ? 0 : st->view_y;
    int old_floor = st->floor_y;
    if (st->section != 1 && !st->falling && !st->freeze && st->floor_y-st->view_y > 150 && st->view_y < 239 &&
        st->action <= 3) {
        int dy = st->floor_y == 389 && (keys & (LEFT|RIGHT)) ? 239-st->view_y : 1;
        camera_y(st,dy);
        st->y -= dy;
        // A single correction reaches the street before the next logic
        // tick. The first two-pixel stride has already started in 021B.
        if (st->view_y == 239 && dy == 1 && (keys & (LEFT|RIGHT))) st->run = 1;
    }
    if (st->protection) --st->protection;
    if (st->section == 8 && st->action >= 38 && st->action <= 42) {
        thrown_step(st);
        boss_step(st);
        street_frame(st);
        REG(0x18) = st->camera-20;
        return;
    }
    if (st->hit_clock) --st->hit_clock;
    unsigned direction = keys & (LEFT|RIGHT);
    int resume_run = st->action == 1 && st->freeze == 1 &&
                     direction == st->held_direction &&
                     direction == (st->facing_left ? LEFT : RIGHT);
    st->held_direction = direction;
    if (st->action == 46 || st->action == 47) {
        if (st->freeze && !--st->freeze) {
            if (st->action == 46) {
                const uint8_t *next = actions()+3*64*3+5*45;
                ground_pose(st,next[0],0);
                st->freeze = next[1];
            } else if (st->lives) {
                ground_pose(st,1,0);
                st->protection = 90;
                st->freeze = 1;
            } else st->freeze = 1;
        }
    } else if (st->freeze) {
        if (st->floor_y == 389 && st->view_y < 239) {
            camera_y(st,1);
            st->y = floor_anchor(st,st->action);
        }
        // 21:6E3E accepts actions during the standing continuation.
        // Test the pose before advancing the timer so the return from
        // damage or a lost life cannot consume an earlier button press.
        if (st->action == 1 && (keys & (A|B|R))) st->freeze = 1;
        if (--st->freeze == 4 && st->recovering) {
            st->freeze = 0;
            ground_pose(st,16,0);
            st->run = 2;
        } else if (st->freeze == 4) {
            st->y = floor_anchor(st,1);
            st->action = 1;
        }
    }
    unsigned flying = st->shot_age;
    // Keep a jump tapped just before landing or leaving hit stun,
    // or a new punch tapped as a descending kick ends.
    if (keys & (A|B|R|L)) {
        st->buffer_ticks = 0;
        if ((keys & A) && ((st->freeze && st->freeze <= 2) ||
            st->action == 54 || st->action == 55 || st->action == 10)) {
            st->buffered_key = A;
            st->buffer_ticks = 2;
        } else if ((keys & B) && st->action == 10 && st->drop) {
            st->buffered_key = B;
            st->buffer_ticks = 2;
        }
    } else if (st->buffer_ticks) {
        --st->buffer_ticks;
        if (!st->freeze && st->action <= 3 && !(keys & (R|L|DOWN))) {
            keys |= st->buffered_key;
            st->buffer_ticks = 0;
        }
    }
    int cape = st->action == 99;
    int stopped = 0;
    if (!st->freeze && st->recovering) {
        run_step(st,st->facing_left ? LEFT : RIGHT);
        --st->recovering;
    } else if (!st->freeze && !hero_action(st,keys)) {
        if ((keys & (LEFT|RIGHT)) == LEFT || (keys & (LEFT|RIGHT)) == RIGHT) {
            run_step(st,keys);
        } else if (st->action >= 15 && st->action <= 22) {
            stopped = 1;
            st->action = 1;
            st->freeze = 0;
            st->run = 0;
            st->phase = 0;
        } else if (st->action != 53) {
            static const uint8_t idle[] = {1,1,1,1,2,2,2,3,3,3,56,56,56};
            if (++st->phase == sizeof(idle)) st->phase = 1;
            st->action = idle[st->phase];
        }
    }
    // On the held direction after the standing timer, 21:6354 and
    // 6EFD leave pose 16 pending for the next timed transition.
    if (st->action < 15 || st->action > 22) st->queued_stride = 0;
    else if (resume_run) st->queued_stride = 1;
    ice_motion(st,stopped || (cape && st->action == 1));
    if (st->impact) --st->impact;
    if (st->bar_timer && !--st->bar_timer) enemy_bar(st->bar_left,0,0);
    int shot_height = 0;
    if (st->section == 8) boss_step(st);
    else if (st->section == 6) lift_step(st);
    else if (st->section == 4) {
        int closed = st->exit_open;
        vault_step(st);
        if (closed != st->exit_open) old = 0xffff;
    } else {
        order_guards(st);
        if (st->section == 3 && st->gunner && st->shot_age >= 2 && st->shot_kind != 2)
            shot_height = gallery_anchor(st);
        guard_step(st);
        rear_step(st);
    }
    if (st->section == 1) tunnel_patrol(st);
    else if (st->section == 7) {
        for (unsigned i = 8; i < 16; ++i) patrol_step(st,st->patrol+i);
        for (unsigned i = 0; i < 7; ++i) patrol_step(st,st->patrol+i);
        grille_step(st);
        snake_step(st);
        vine_step(st,0);
        vine_step(st,1);
        // 24:750D and 752D latch the two rewards. FA41 starts at
        // pose 4 even before the plants are visible (24:66B7).
        if (!st->remaining && st->second_remaining) st->rewards |= 2;
        if (!st->remaining && !st->second_remaining &&
            (st->broken & 2) && !st->patrol[17].frame) st->rewards |= 4;
    }
    else if (st->section == 5) {
        // 26:646C opens three doors on the second street.
        for (unsigned i = 8; i < 16; ++i) patrol_step(st,st->patrol+i);
        for (unsigned i = 0; i < 6; ++i) patrol_step(st,st->patrol+i);
        int x = st->camera+st->x;
        if (x >= 1480) {
            st->second_remaining = 0;
            st->go = 2;
        } else if (x >= 850) {
            unsigned door = x < 1040 ? 1 : x < 1250 ? 2 : 3;
            if (!(st->broken & (1u<<door))) {
                st->broken |= 1u<<door;
                st->patrol[12+door].frame = 30;
            }
        }
    }
    else if (st->section == 3) {
        // 26:6748 compares unsigned C6:C7 before 67A8. A jump past
        // row zero excludes both fixed groups from the active list.
        if (st->view_y >= 0) {
            for (unsigned i = 8; i < 18; ++i) patrol_step(st,st->patrol+i);
            for (unsigned i = 0; i < 7; ++i) patrol_step(st,st->patrol+i);
        }
        tank_step(st,shot_height);
        gallery_ambush(st);
    }
    else if (st->section == 2) {
        // 26:62FF updates F810 before F8CD, F8D4 and F8DB.
        patrol_step(st,st->patrol+8);
        for (unsigned i = 0; i < 3; ++i) patrol_step(st,st->patrol+i);
    }
    else if (!st->section && st->view_y >= 0)
        for (unsigned i = 0; i < 15; i++) patrol_step(st,&st->patrol[i]);
    lob_step(st);
    if (flying) projectile_step(st);
    if (st->spark) --st->spark;
    if (!st->section) strike_target(st);
    else if (st->section == 3) strike_switch(st);
    collect_item(st);
    // 24:7232 clears the prompt at the previous limit. 24:72DA moves
    // the cover from slot 0248 to 024B once the hero reaches the exit.
    if (st->go && st->camera+st->x >= ((st->section == 5 || st->section == 7) ? second_gates(st)[st->go-1] : st->section == 3 ? (st->go == 1 ? ((const uint16_t *)factory_data())[7] : factory_actors()[85]) : st->section ? 750 : street_limits()[st->go-1])) st->go = 0;
    if (!st->section && st->camera+st->x >= street_limits()[3]) st->exit_open = 1;
    st->queued_effect = 0;
    // Bank 20:4E3D keeps the previous pass while airborne. At the
    // bottom of the building all three rails occlude the street.
    if (st->falling == 2 && st->floor_y <= 305 && st->camera+st->x >= 194)
        st->layer = st->floor_y == 161 ? 2 : st->floor_y == 231 ? 3 : 1;
    else if (old_floor != st->floor_y) {
        int x = st->camera+st->x;
        st->layer = x < 194 ? 4 : st->floor_y <= 161 || st->floor_y > 305 ? 1 :
                    st->floor_y <= 231 ? 2 : 3;
    }
    if (st->lcd_action == 52 && st->action != 10) st->lcd_action = 0;
    // On a standing jump sampled at the pose 53 tick the LCD trails the input handler
    // by one tick. 21:727A arms the kick before the next movement. Both
    // happen between transfers, so that first kick position is logic only.
    if (st->x == last_x && st->camera == old && st->view_y == old_y &&
        (((keys & JUMP_ON_TICK) && st->action == 11) ||
         (buffered && ((buffered == 10 && last_action == 10) ||
                       last_action == 11 || last_action == 12 || last_action == 54) &&
          (st->action == 11 || st->action == 12 || st->action == 54 ||
           st->action == 10 || st->action == 55 || st->action == 1)))) {
        st->lcd_action = last_action;
        st->lcd_y = last_y;
        // The last descent still occupies this transfer. Start counting
        // idle poses once the landing itself reaches the LCD.
        if (st->action == 1 && st->phase == 3) --st->phase;
    }
    if (!st->section) {
        street_present(st,1);
        return;
    }
    street_frame(st);
    if (st->section == 1) tunnel_scroll(st->camera,old);
    else if (st->section == 5 || st->section == 7) second_scroll(st,st->camera,old,st->view_y < 0 ? 0 : st->view_y,old_y);
    else if (st->section == 4) vault_scroll(st->camera,old,st->exit_open);
    else if (st->section == 8) REG(0x18) = st->camera-20;
    else if (st->section == 6) return;
    else if (st->section >= 2) plant_scroll(st->camera,old,st->view_y < 0 ? 0 : st->view_y,old_y,st->section == 3);
}
