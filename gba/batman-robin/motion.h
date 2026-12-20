// Stage 1-1. Retain the poses selected by the actor pass even if the
// next input poll has already started a different move.
static StreetState picture __attribute__((section(".ewram")));

typedef struct { int x,y; } StreetPoint;
typedef struct {
    StreetPoint shot, lob;
    int shot_age, lob_frame, health;
    unsigned broken, collected;
    int hero_x, hero_y, action, facing, layer, guard, rear, patrol[15];
    unsigned score, live, moving;
} StreetMotion;
static StreetMotion motion __attribute__((section(".iwram.cache")));

static void remember_street(const StreetState *st) {
    motion.health = st->health;
    motion.broken = st->broken;
    motion.collected = st->collected;
    motion.score = st->score;
    motion.layer = st->lcd_action ? -1 : (int)st->layer;
    motion.hero_x = st->x;
    motion.hero_y = st->y;
    motion.action = st->action;
    motion.facing = st->facing_left;
    motion.guard = st->guard;
    motion.rear = st->rear.x;
    motion.live = (st->guard_frame != 0)<<15 | (st->rear.frame != 0)<<16;
    for (int i = 0; i < 15; ++i) {
        motion.patrol[i] = st->patrol[i].x;
        if (st->patrol[i].frame) motion.live |= 1u<<i;
    }
    motion.shot_age = st->shot_age;
    motion.lob_frame = st->lob_frame;
    if (st->shot_age) motion.shot = (StreetPoint){st->shot_x,st->shot_y+st->view_y};
    if (st->lob_frame) motion.lob = (StreetPoint){st->lob_x,st->lob_y+st->view_y};
}

// Move toward the last confirmed position. A short tick may interrupt
// a step; resume from the pixel actually on screen. Never extrapolate.
static int approach_pixel(int from, int to, int frames) {
    int d = to-from;
    if (frames <= 1 || d < -64 || d > 64) return to;
    int distance = d < 0 ? -d : d;
    // Rounded thirds, exact for these short displacements on ARM7TDMI.
    int step = frames == 2 ? (distance+1)>>1 : ((distance+1)*171)>>9;
    return from + (d < 0 ? -step : step);
}

static int walks(int from, int to, int camera) {
    return from != to && (unsigned)(to-from+12) <= 24 &&
           (unsigned)(to-camera+40) <= 280;
}

static int same_stride_anchor(const StreetState *st) {
    if (motion.facing != st->facing_left) return 0;
    if (motion.action == st->action) return 1;
    // Consecutive running or crouching poses can share an X anchor.
    // With different anchors an intermediate X can overshoot the new pose.
    if (!(((unsigned)(motion.action-15) < 8 && (unsigned)(st->action-15) < 8) ||
          ((unsigned)(motion.action-24) < 4 && (unsigned)(st->action-24) < 4))) return 0;
    const uint8_t *data = (const uint8_t *)(scene()+POSE_DATA);
    const uint8_t *offset = data+200+146*(st->hero*2+st->facing_left);
    return offset[2*data[2*motion.action-1]] == offset[2*data[2*st->action-1]];
}

static unsigned walking_actors(const StreetState *st) {
    unsigned mask = 0;
    if (st->guard_frame && walks(motion.guard,st->guard,st->camera)) mask |= 1u<<15;
    if (st->rear.frame && walks(motion.rear,st->rear.x,st->camera)) mask |= 1u<<16;
    for (int i = 0; i < 15; ++i) {
        const Patrol *p = &st->patrol[i];
        if (p->frame && (unsigned)(p->y+80) <= 280 && walks(motion.patrol[i],p->x,st->camera))
            mask |= 1u<<i;
    }
    mask &= motion.live;
    if (!st->lcd_action && motion.layer == (int)st->layer && !st->attack_live) {
        // A kick changes both the anchor and the sprite height. Transferring
        // the old feet to the new pose briefly reverses the jump.
        if (walks(motion.hero_x,st->x,0) && same_stride_anchor(st)) mask |= 1u<<17;
        if (motion.action == st->action && motion.facing == st->facing_left && motion.hero_y != st->y) {
            int floor = floor_anchor(st,st->action);
            if (st->y < floor && motion.hero_y < floor) mask |= 1u<<18;
        }
    }
    return mask;
}

static void street_present(StreetState *st, int tick) {
    int old = st->screen_x, top = st->screen_y;
    int y = st->view_y < 0 ? 0 : st->view_y;
    if (tick) {
        // A hit, pickup or broken prop must show the exact tested pose.
        int contact = motion.health != (int)st->health || st->bar_timer == 15 ||
                      motion.score != st->score || motion.broken != st->broken ||
                      motion.collected != st->collected;
        int shot = motion.shot_age && st->shot_age > 2 && (st->shot_age&1);
        int lob = motion.lob_frame && st->lob_frame == motion.lob_frame+1;
        motion.moving = contact ? 0 : walking_actors(st);
        st->subframes = !contact && (old != st->camera || top != y || shot || lob || motion.moving) ? 3 : 1;
        if (st->subframes > 1)
            copy((const uint32_t *)st,(uintptr_t)&picture,sizeof picture/4);
        if (!shot) motion.shot_age = 0;
        if (!lob) motion.lob_frame = 0;
    }
    // The buffered stride uses a world X. A delayed camera would pull
    // the stationary image backwards just before the kick.
    int x = st->lcd_action == 52 ? st->camera : approach_pixel(old,st->camera,st->subframes);
    y = approach_pixel(top,y,st->subframes);
    st->screen_x = x;
    st->screen_y = y;
    // Latch both planes before a hit can trigger a large OBJ upload.
    REG(0x14) = x-20;
    REG(0x18) = (x>>1)-20;
    REG(0x16) = REG(0x1a) = y;
    if (tick && st->subframes == 1) street_frame(st);
    else {
        picture.camera = x;
        unsigned mask = motion.moving;
        for (int i = 0; i < 15 && (mask & 0x7fff); ++i) {
            if (!(mask & (1u<<i))) continue;
            picture.patrol[i].x = motion.patrol[i] =
                approach_pixel(motion.patrol[i],st->patrol[i].x,st->subframes);
            mask &= ~(1u<<i);
        }
        if (mask & (1u<<15)) picture.guard = motion.guard = approach_pixel(motion.guard,st->guard,st->subframes);
        if (mask & (1u<<16)) picture.rear.x = motion.rear = approach_pixel(motion.rear,st->rear.x,st->subframes);
        if (mask & (1u<<17)) picture.x = motion.hero_x = approach_pixel(motion.hero_x,st->x,st->subframes);
        if (mask & (1u<<18)) picture.y = motion.hero_y = approach_pixel(motion.hero_y,st->y,st->subframes);
        // Patrol and projectile heights are screen-relative. Apply the
        // same camera correction as camera_y without changing collision
        // anchors. Keep the signed origin used to cull rooftop patrols.
        int origin = st->view_y < 0 && !y ? st->view_y : y;
        int dy = picture.view_y-origin;
        if (dy) {
            // Keep the planted feet on the balcony as the last pixels
            // of a drop scroll into view across display refreshes.
            if (st->action == 1 && st->phase == 3 && !st->falling && !st->lcd_action)
                picture.y += dy;
            picture.view_y = origin;
            for (int i = 0; i < 15; ++i) picture.patrol[i].y += dy;
        }
        if (picture.shot_age) {
            if (motion.shot_age) {
                motion.shot.x = approach_pixel(motion.shot.x,st->shot_x,st->subframes);
                motion.shot.y = approach_pixel(motion.shot.y,st->shot_y+st->view_y,st->subframes);
                picture.shot_x = motion.shot.x;
                picture.shot_y = motion.shot.y-origin;
            } else picture.shot_y += dy;
        }
        if (picture.lob_frame) {
            if (motion.lob_frame) {
                motion.lob.x = approach_pixel(motion.lob.x,st->lob_x,st->subframes);
                motion.lob.y = approach_pixel(motion.lob.y,st->lob_y+st->view_y,st->subframes);
                picture.lob_x = motion.lob.x;
                picture.lob_y = motion.lob.y-origin;
            } else picture.lob_y += dy;
        }
        street_frame(&picture);
    }
    --st->subframes;
    scroll(x,old,y,top);
}
