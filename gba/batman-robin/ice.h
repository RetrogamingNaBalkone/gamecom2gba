// 28:646F clears the LCD to shade 1 before drawing the cliff.
// A 32x32 wrapping tile cache covers the whole visible region plus edges.
static void ice_scroll(int room, int camera, int y, int old_x, int old_y) {
    const uint32_t *wall = room ? assets+8+(assets[8+126]>>2) : ice_wall();
    int width = room ? 55 : 50, height = room ? 48 : 475;
    int tiles = 1+width*height/2;
    const uint16_t *ids = (const uint16_t *)(wall+1);
    volatile uint16_t *map = (volatile uint16_t *)0x0600f000;
    REG(0x18) = camera-20;
    REG(0x1a) = y;
    int x = camera>>3, top = y>>3;
    int prev = old_x>>3, before = old_y>>3;
    if (old_x >= 0 && x == prev && top == before) return;
    for (int j = top; j < top+21 && j < height; ++j) {
        for (int i = x; i < x+26 && i < width; ++i) {
            if (old_x >= 0 && j >= before && j < before+21 && i >= prev && i < prev+26) continue;
            unsigned slot = 32*(j&31)+(i&31);
            copy(wall+tiles+8*ids[width*j+i],0x06000000+slot*32,8);
            map[slot] = slot;
        }
    }
}

// Four target rectangles, difficulty timers, eight sprite locations,
// then the 12-frame animation for each location.
static const uint16_t *freeze_targets(void) {
    return (const uint16_t *)(ice_objects()+112);
}

static unsigned freeze_display(StreetState *st, unsigned n) {
    const uint16_t *positions = freeze_targets()+18;
    const uint8_t *animation = (const uint8_t *)(positions+16);
    // 28:6F69 gates the original 2B:9E7A digits on odd D1.
    if (st->panel_phase & 1) {
        unsigned value = st->countdown >> 1;
        n = actor(n,1854+value/10,176,80,0,0,0);
        n = actor(n,1854+value%10,188,80,0,0,0);
    }
    for (unsigned i = 0; i < 8; i++) {
        if ((i < 4) == (st->panel_hp[i&3] != 0)) continue;
        int x = positions[2*i]-st->camera, y = positions[2*i+1]-st->view_y;
        unsigned frame = animation[12*i+st->panel_phase];
        if (frame && x > -32 && x < 200 && y > -40 && y < 160)
            n = actor(n,1833+frame,x,y,i == 0 || i == 4,0,0);
    }
    return n;
}

// 24:6000 draws all segments through FAC7 in order, anchored to FAC8:A.
static unsigned freeze_ray(const StreetState *st, unsigned n) {
    const uint8_t *length = (const uint8_t *)(ice_objects()+153);
    volatile uint16_t *oam = (volatile uint16_t *)0x07000000;
    int x = st->ray_x-st->camera, y = st->ray_y-st->view_y;
    for (int i = 0; i < st->ray_count; ++i) {
        int size = length[i], vertical = i&1;
        if (!vertical && st->ray_dir < 0) x -= size;
        if (vertical && i != 3) y -= size;
        unsigned tile = vertical ? (size > 32 ? 3 : 2) : (size == 30);
        for (int j = 0; j < size && n < 128; j += 32) {
            int top = y+(j ? size-32 : 0);
            oam[4*n] = (vertical ? 0x8000 : 0x4000) | (top&255);
            oam[4*n+1] = 0x4000 | ((x+20)&511);
            oam[4*n+2] = 0x400 | (960+4*tile);
            ++n;
        }
        if (!vertical && st->ray_dir > 0) x += size-3;
        if (i == 3) { y += size-3; x += 3; }
    }
    return n;
}

// 24:6EB3 seeds ten FA81..FAC0 entries relative to the current camera.
// Every entry moves by the same amount, with independent removal.
static const uint8_t shard_height[] = {0,10,20,5,40,30,40,20,25,15};

static unsigned freeze_shards(const StreetState *st, unsigned n) {
    volatile uint16_t *oam = (volatile uint16_t *)0x07000000;
    for (int i = 0; i < 10; ++i) {
        if (!(st->shards & (1u<<i))) continue;
        int x = st->shard_left+20*i-st->camera-3;
        int y = st->shard_top+shard_height[i]-st->view_y-5;
        if (x <= -6 || x >= 200 || y <= -10 || y >= 160) continue;
        oam[4*n] = 0x8000 | (y&255);
        oam[4*n+1] = (x+20)&511;
        oam[4*n+2] = 0x400 | 976;
        ++n;
    }
    return n;
}

static void ice_render(StreetState *st, int guards) {
    const uint8_t *data = (const uint8_t *)(scene()+POSE_DATA);
    int pose = data[2*(st->action-1)+1];
    const uint8_t *offset = data+200+146*(st->hero*2+anchor_side(st,st->action))+2*pose;
    unsigned n = 0;
    if (st->section == 12 && st->spark) n = actor(n,1792+st->spark,st->x,st->y,0,-1,0);
    if (st->section == 13 && st->action >= 28 && st->action <= 30)
        n = tether(n,st->x,st->y-offset[1]);
    if (st->section == 13 && st->shot_age && (unsigned)st->shot_x < 200 &&
        (st->shot_kind != 2 || (unsigned)st->shot_y < 160))
        n = actor(n,184+st->shot_kind,st->shot_x,st->shot_y,0,0,0);
    // 28:6120 suppresses the hero on the low phase of 0112.
    if (st->section != 13 || !st->protection || blink_visible(st->draw_sample))
        n = actor(n,pose+st->hero*73,st->x,st->y,st->action < 62 ? st->facing_left : (data[2*(st->action-1)]&2)!=0,offset[0],offset[1]);
    if (st->lob_frame) n = actor(n,1803,st->lob_x-st->camera,st->lob_y-st->view_y,0,-1,0);
    for (int i = guards && st->section == 12 ? 26 : -1; i >= 0; --i) {
        const Patrol *p = st->ice_guard+i;
        int x = p->x-st->camera, y = p->y-st->view_y;
        if (x >= -45 && x < 245 && y >= -45 && y < 205)
            n = actor(n,1800+p->frame,x,y,p->dir > 0,-1,0);
    }
    if (st->section == 13) {
        const Patrol *p = st->ice_guard;
        if (st->exit_open == 1) n = freeze_display(st,n);
        if (st->shards) n = freeze_shards(st,n);
        if (st->ray_count) n = freeze_ray(st,n);
        if (st->blast_age)
            n = actor(n,1827+st->blast_age,st->blast_x-st->camera,st->blast_y-st->view_y,st->blast_age >= 16,-1,0);
        if (p->frame) n = actor(n,1803+p->frame,p->x-st->camera,p->y-st->view_y,p->dir > 0,-1,0);
    }
    unsigned old = active_sprites;
    active_sprites = n;
    for (; n < old; ++n) ((volatile uint16_t *)0x07000000)[n*4] = 0x200;
}

static void ice_draw(StreetState *st) {
    ice_render(st,1);
}

static void ice_start(StreetState *st, int respawn) {
    st->section = 12;
    st->blades = st->slide = 0;
    st->ledge = 0;
    st->ice_lock = st->ice_mode = st->ice_release = 0;
    st->ice_repeat = 0;
    st->camera = st->facing_left = st->spark = st->bar_timer = 0;
    st->x = 110;
    st->y = 109;
    st->view_y = 0xd5d;
    st->action = 62;
    st->phase = 0;
    st->travel = st->run = st->freeze = st->lob_frame = st->ice_clock = 0;
    const uint16_t *positions = (const uint16_t *)(ice_objects()+72);
    for (int i = 0; i < 27; ++i)
        st->ice_guard[i] = (Patrol){positions[2*i],positions[2*i+1],1,0,2,0,0,0,0};
    if (!respawn) street_hud(st);
    ice_scroll(0,0,st->view_y,-1,-1);
    // The opening wipe reveals the wall and hero before the throwers.
    ice_render(st,respawn);

}

// The first nine lists at 2B:971B contain handholds, the last entry
// describes the lower landing. 21:6559 compares the entire body rectangle.
static int ice_grip(const StreetState *st, int x, int y) {
    const uint32_t *list = ice_holds();
    const uint16_t *r = (const uint16_t *)(list+1);
    const uint8_t *data = (const uint8_t *)(scene()+POSE_DATA);
    int pose = data[2*(st->action-1)+1];
    const uint8_t *offset = data+200+146*(st->hero*2+anchor_side(st,st->action))+2*pose;
    const uint32_t *s = scene();
    int width = ((const uint8_t *)(s+(s[pose+st->hero*73]>>2)))[0];
    for (unsigned i = 0; i < list[0]; i++,r += 4) {
        if (x-offset[0] > r[1] || x-offset[0]+width < r[0]) continue;
        if (y >= r[2] && y-offset[1] <= r[3]) return 1;
    }
    return 0;
}

// 26:6910 and 6A20 share one falling projectile slot between the
// 27 throwers. Once spawned its direction is independent of the hero.
static void ice_patrols(StreetState *st, int x, int y) {
    for (int i = 0; i < 27; ++i) {
        Patrol *p = st->ice_guard+i;
        if (p->y < st->view_y-80 || p->y > st->view_y+200 ||
            p->x < st->camera-40 || p->x > st->camera+240 || --p->timer) continue;
        p->timer = 10;
        if (++p->frame == 3) p->frame = 0;
        if (p->frame != 1) continue;
        if (st->lob_frame || p->y > y+29) {
            p->frame = 0;
            continue;
        }
        p->dir = p->x < x ? 1 : -1;
        st->last_spawn = p->x;
        st->lob_x = p->x+40*p->dir;
        st->lob_y = p->y;
        st->lob_frame = 1;
        st->lob_timer = 10;
    }
    // 26:70C1 clips the center before advancing the flight timer.
    if (st->lob_x < st->camera || st->lob_x > st->camera+200 ||
        st->lob_y < st->view_y || st->lob_y > st->view_y+160) st->lob_frame = 0;
    if (st->lob_frame && !--st->lob_timer) {
        if (++st->lob_frame > 5) st->lob_frame = 0;
        else {
            st->lob_timer = 4;
            st->lob_x += st->lob_x < st->last_spawn ? -10 : 10;
            st->lob_y += 20;
        }
    }
}

// 21:67DF blocks upward motion across a horizontal edge when the
// center is strictly between its endpoints.
static int ice_ceiling(int x, int y) {
    const uint32_t *list = ice_stops();
    const uint16_t *r = (const uint16_t *)(list+1);
    for (unsigned i = 0; i < list[0]; i++,r += 3)
        if (x > r[0] && x < r[1] && y >= r[2] && y-2 <= r[2]) return 1;
    return 0;
}

static void ice_damage(StreetState *st, int right) {
    st->freeze = 5;
    st->ice_lock = st->ice_mode = st->travel = 0;
    st->run = 0;
    st->action = 98;
    st->facing_left = right;
    if (st->health) --st->health;
    else if (!st->ledge) {
        // 24:77AF and 20:4972 start the fall. The last life is
        // still visible until timer 020F expires at 20:4253.
        st->health = 20;
        st->action = 84;
        st->freeze = 30;
    } else if (st->lives && --st->lives) st->health = 20;
    health_bar(st->health);
    hud_lives(st->lives);
    effect(19);
}

// 21:684E snaps the camera to the sill before the pull-up.
static void ice_landing(StreetState *st, unsigned keys) {
    static const uint8_t pull[] = {109,109,109,109,103,97,95,93,92,86,80,78,76,74,72};
    if (st->ledge <= (int)sizeof pull) {
        st->y = pull[st->ledge-1];
        st->action = st->ledge <= 4 ? 81 : st->ledge <= 9 ? 82 : 83;
        ++st->ledge;
        return;
    }
    st->y = 51;
    if (keys & (LEFT|RIGHT)) {
        int left = (keys & LEFT) != 0;
        int first = st->action < 15 || st->action > 22;
        if (first || left != st->facing_left) st->run = first;
        st->facing_left = left;
        int dx = (left ? -2 : 2)*(first ? 2 : 1);
        st->x += dx;
        if (st->x > 132 && st->camera < 200) { st->camera += st->x-132; st->x = 132; }
        if (st->x < 50 && st->camera >= 2) { st->camera -= 2; st->x += 2; }
        if (st->x < 16) st->x = 16;
        if (st->x > 184) st->x = 184;
        st->action = 15+((st->run++ >> 1)&7);
        // 22:9BBA sets bit 3. Only 21:7B86 (moving left) tests it.
        int x = st->x+st->camera;
        if (left && x <= 148 && x-dx >= 148) st->exit_open = 1;
        st->phase = st->spark = 0;
    } else {
        static const uint8_t idle[] = {2,3,56,1};
        st->action = idle[(st->phase++ / 3)&3];
        st->spark = st->phase < 3 ? 0 : (st->phase+1)/3;
        if (st->spark >= 7) {
            st->phase = st->spark = 0;
            ice_damage(st,0);
        }
        st->run = 0;
    }
}

static void ice_step(StreetState *st, unsigned keys) {
    int old_x = st->camera, old_y = st->view_y;
    int x = st->camera+st->x, y = st->view_y+st->y;
    if (st->action == 84) {
        if (!--st->freeze) {
            // 24:7374 reinitializes the wall and its throwers first.
            ice_start(st,1);
            if (st->lives) --st->lives;
            hud_lives(st->lives);
            return;
        }
        // 21:6CF0 pans when the next bottom edge reaches LCD Y 150.
        // Pose 84 extends 12 pixels below the anchor for both heroes.
        if (st->y+12+6 >= 150) st->view_y += 6;
        else st->y += 6;
        ice_patrols(st,x,y+6);
        ice_scroll(0,st->camera,st->view_y,old_x,old_y);
        ice_draw(st);
        return;
    }
    if (st->ledge) {
        ice_landing(st,keys);
        ice_scroll(0,st->camera,st->view_y,old_x,old_y);
        ice_draw(st);
        return;
    }
    st->ice_release &= keys;
    keys &= ~st->ice_release;
    if (st->freeze) {
        if (!--st->freeze) {
            st->action = 62;
            if (st->travel == UP && !ice_ceiling(x,y) && ice_grip(st,x,y-2)) st->view_y -= 2;
            st->travel = 0;
        }
    } else {
        static const uint8_t climb[] = {67,67,73,73,73,74,74,74,75,75,75,90,90,90,91,91,91,92,92,92,67};
        // The three five-tick poses complete before changing direction.
        // On release 21:7151 can branch to a short diagonal or pose 93.
        if (st->run == 19 && (st->travel & (LEFT|RIGHT))) {
            if (!(st->travel & keys)) {
                st->ice_lock = 3;
                st->travel = 0;
            } else {
                st->run = 0;
                st->action = st->travel == LEFT ? 63 : 64;
                goto ice_contact;
            }
        }
        if (st->ice_lock) {
            --st->ice_lock;
            st->action = 93;
            st->travel = UP;
            st->run = 1;
        } else if (st->travel == UP && !(keys & (LEFT|RIGHT|UP)) &&
                   st->run > 2 && st->run <= 20 && st->action != 72) {
            if ((st->run-2)%3 == 0) {
                st->action = 72;
                st->run = 2;
            } else {
                st->action = climb[st->run++];
                if (!ice_ceiling(x,y) && ice_grip(st,x,y-2)) st->view_y -= 2;
            }
        } else if (!(st->travel & (LEFT|RIGHT)) && (keys & UP) && st->view_y >= 2) {
            if (st->run >= sizeof climb || st->travel != UP) st->run = st->travel == UP ? 2 : 0;
            st->travel = UP;
            st->action = climb[st->run];
            if (st->run >= 2 && st->run < 20) {
                if (x >= 81 && x <= 320 && y >= 544 && y <= 546) {
                    st->view_y = 420;
                    st->ledge = 1;
                    st->exit_open = st->phase = st->spark = st->facing_left = 0;
                    ice_landing(st,keys);
                } else if (!ice_ceiling(x,y) && ice_grip(st,x,y-2)) st->view_y -= 2;
            }
            ++st->run;
        } else if ((st->travel|keys) & (LEFT|RIGHT)) {
            if (!(st->travel & (LEFT|RIGHT))) {
                st->travel = keys & LEFT ? LEFT : RIGHT;
                st->run = st->ice_mode = 0;
            }
            int left = st->travel == LEFT;
            st->facing_left = left;
            unsigned step = st->run++;
            if (step == 2 && !(keys & st->travel)) st->ice_mode = keys & UP ? 2 : 1;
            int dx = 0, dy = 0;
            if (step < 2) st->action = 64-left;
            else if (st->ice_mode == 2) {
                st->action = (left ? 70 : 68)+(step-2)/3;
                dx = left ? -2 : 2;
                dy = -2;
            } else if (step == 2) st->action = left ? 88 : 65;
            else {
                if (step == 3 && !(keys & st->travel)) st->ice_mode = 1;
                st->action = st->ice_mode ? (left ? 89 : 66) : (left ? 76 : 85)+(step-3)/5;
                dx = step == 3 || !left ? 2 : -2;
            }
            if (dx && x+dx >= 16 && x+dx <= 384 && ice_grip(st,x+dx,y+dy)) {
                st->x += dx;
                st->view_y += dy;
                if (st->x > 132 && st->camera < 200) { st->camera += 2; st->x -= 2; }
                if (st->x < 50 && st->camera >= 2) { st->camera -= 2; st->x += 2; }
            }
            if (st->run >= (st->ice_mode ? 8u : 18u)) {
                st->run = 19;
                st->ice_mode = 0;
            }
        } else {
            st->travel = st->run = 0;
            st->action = 62;
        }
    }
ice_contact:
    ice_patrols(st,st->camera+st->x,st->view_y+st->y);
    // 24:6DC8 restarts the ice break animation when the hero moves.
    if (x != st->camera+st->x || y != st->view_y+st->y || (y > 515 && y <= 568)) {
        st->ice_repeat = 0;
        st->phase = st->spark = 0;
    } else {
        ++st->phase;
        st->spark = st->phase < 3 ? 0 : 1+(st->phase-2)/3;
        if (st->spark == 7) {
            st->ice_repeat = 1;
            st->phase = st->spark = 0;
            ice_damage(st,0);
        }
    }
    if (st->lob_frame && !st->freeze) {
        const uint8_t *data = (const uint8_t *)(scene()+POSE_DATA);
        int pose = data[2*(st->action-1)+1];
        const uint8_t *offset = data+200+146*(st->hero*2+anchor_side(st,st->action))+2*pose;
        // 26:6A69 installs the initial box at the thrower. 26:6F27
        // moves it to the projectile after the ten-tick windup.
        int dx = st->camera+st->x-(st->lob_frame == 1 ? st->last_spawn : st->lob_x);
        int dy = st->view_y+st->y-st->lob_y;
        if (dx > -10 && dx < 10 && dy-offset[1] <= -10 && dy+offset[1] >= 10) {
            unsigned direction = st->travel;
            ice_damage(st,st->lob_x > st->last_spawn);
            st->travel = direction;
            st->lob_frame = 0;
        }
    }
    if (st->action == 84) st->travel = st->spark = 0;
    if (st->freeze == 5) st->ice_release |= keys & (UP|LEFT|RIGHT);
    ice_scroll(0,st->camera,st->view_y,old_x,old_y);
    ice_draw(st);
}

// 26:6E80 updates FA00 before the next attack. 26:7032 registers
// the horizontal shot only on a change of pose.
static void freeze_projectile(StreetState *st) {
    int id = st->blast_age;
    if (!id) return;
    // 26:70C1 cancels a shot outside the viewport before its timer runs.
    if ((unsigned)(st->blast_x-st->camera) > 200 ||
        (unsigned)(st->blast_y-st->view_y) > 160) {
        st->blast_age = 0;
        return;
    }
    if (!st->blast_kind || --st->blast_kind) return;
    if (id == 15 || id == 22) {
        st->shards = 0x3ff;
        st->shard_left = st->camera+20;
        st->shard_top = st->view_y;
        copy(ice_objects()+287,0x06017a00,16);
    }
    if (id == 4 || id == 8 || id == 15 || id == 22) {
        st->blast_age = 0;
        return;
    }
    st->blast_kind = 5;
    ++st->blast_age;
    if (id <= 8) st->blast_x += st->blast_dir*20;
    else if (id < 13 || (id >= 16 && id < 20)) {
        st->blast_x += st->blast_dir*12;
        st->blast_y -= 12;
    }
}

// 21:727A registers the aerial attack before moving the hero. The
// 0289 rectangle stays at that world position throughout pose 10.
static int freeze_bounds(const StreetState *st, StrikeBounds *box) {
    return !st->impact && strike_bounds(st,box);
}

static void freeze_actor(StreetState *st) {
    Patrol *p = st->ice_guard;
    if (!p->frame) {
        if (!st->exit_open) p->frame = 1;
        return;
    }
    // 26:7A65 checks 0289 against a fourteen-pixel strip at the
    // opponent's anchor. Consume the active strike once, before 7F17.
    StrikeBounds box;
    if (p->frame < 22) {
        const uint32_t *objects = ice_objects();
        const uint8_t *sprite = (const uint8_t *)objects+objects[11+p->frame];
        int target = p->x-st->camera, y = p->y-st->view_y;
        int melee = freeze_bounds(st,&box) && (st->action != 48 || freeze_low_hit(st->actor_sample)) &&
                    box.left <= target+7 && box.right >= target-7 &&
                    box.bottom >= y-sprite[3] && box.top <= y+31;
        // 26:7AAA tests 0292 after 0289. 7B22 consumes only the
        // hero's projectile. The boss can have a blast in flight too.
        if (melee || shot_hits(st,target-7,target+7,y-sprite[3],y+31)) {
            if (melee) st->impact = 1;
            else st->shot_age = 0;
            p->dir = st->facing_left ? 1 : -1;
            if (p->dir > 0 ? p->x >= 60 : p->x <= 370) p->x -= 10*p->dir;
            p->frame = 22;
            p->timer = 2;
            if (st->bar_timer) enemy_bar(st->bar_left,0,0);
            st->bar_timer = 15;
            st->bar_left = st->facing_left;
            st->bar_width = boss_bar_width(st,p->lives);
            enemy_bar(st->bar_left,1,st->bar_width);
            effect(1);
            return;
        }
    }
    if (--p->timer) return;
    if (p->frame == 22) {
        if (!p->lives) {
            p->frame = 23;
            p->timer = 12;
        } else {
            --p->lives;
            p->frame = st->blast_age ? 3 : 10;
            p->timer = 4;
        }
        return;
    }
    if (p->frame == 24) {
        p->frame = 0;
        st->exit_open = 1;
        st->countdown = ((const uint8_t *)(freeze_targets()+16))[st->difficulty];
        for (int i = 0; i < 4; ++i) st->panel_hp[i] = 10;
        st->score += 20000;
        hud_number(st->score,196,16,8,244);
        // 26:7F4B passes 2 to the BCD score adder, not the audio queue.
        if (st->bar_timer) enemy_bar(st->bar_left,0,0);
        st->bar_timer = 0;
        return;
    }
    int x = st->x+st->camera;
    // 26:7DEF tests carry in the current direction. Equal X flips
    // the facing bit. Both recovery poses leave the previous bit alone.
    int prior_dir = p->dir;
    if (st->action != 46 && st->action != 47)
        p->dir = x == p->x ? -p->dir : x > p->x ? 1 : -1;
    // 26:7E12 holds the current walking pose until FA81..FAC0 clear.
    // F7 bit 4 changes the walking sprite every other two-pixel step.
    int walking = p->frame >= 3 && p->frame <= 9;
    if (walking) {
        p->timer = 1;
        if (st->shards) return;
        p->x += 2*p->dir;
    }
    // 24:7106 selects the attack using the free-running low timer byte.
    int range = (x-p->x)*p->dir;
    if (p->frame <= 9 && !st->blast_age && !st->shards && range <= 100 && st->y >= 80) {
        // 26:7E50 tests carry left by 24:7148..7180 for poses 1/2.
        // Equal comparisons (including T=80 or 160) fall through to
        // 7E3F. Walking poses instead test the return value at 7E32.
        int t = st->actor_sample;
        if (walking || range < 0 || freeze_carry(t,p->x)) {
            p->frame = range < 0 ? 14 : freeze_pose(t,p->x);
            p->timer = 4;
            return;
        }
    }
    if (walking && (p->half ^= 1)) return;
    // 26:7ED3 allocates a separate effect, independent of FA00.
    if (p->frame == 19) {
        st->ray_dir = p->dir;
        st->ray_x = p->x+18*p->dir;
        st->ray_y = p->y-18;
        st->ray_count = st->ray_hits = 1;
        // 24:68A8 reads F9FE before the changed facing is written back.
        st->ray_right = prior_dir > 0;
        st->ray_timer = 10;
        copy(ice_objects()+159,0x06017800,128);
    }
    if (p->frame == 10 || p->frame == 14) {
        int high = p->frame == 14;
        st->blast_dir = p->dir;
        st->blast_age = high ? (p->dir > 0 ? 16 : 9) : (p->dir > 0 ? 5 : 1);
        st->blast_kind = 5;
        st->blast_x = p->x+p->dir*(high ? (p->dir > 0 ? 26 : 28) : 30);
        st->blast_y = p->y-(high ? 48 : 17);
    }
    const uint8_t *next = (const uint8_t *)(ice_objects()+99)+2*p->frame;
    p->frame = next[0];
    p->timer = next[1];
}

// 24:7621 clears each hint as the matching target becomes active.
static void freeze_panels(StreetState *st) {
    if (st->exit_open == 2) {
        if (st->countdown) --st->countdown;
        return;
    }
    StrikeBounds box;
    if (!freeze_bounds(st,&box)) return;
    const uint16_t *r = freeze_targets();
    for (unsigned i = 0; i < 4; ++i,r += 4) {
        if (!st->panel_hp[i] || box.right+st->camera < r[0] || box.left+st->camera > r[1] ||
            box.bottom+st->view_y < r[2] || box.top+st->view_y > r[3]) continue;
        st->impact = 1;
        effect(1);
        --st->panel_hp[i];
        if (!(st->panel_hp[0]|st->panel_hp[1]|st->panel_hp[2]|st->panel_hp[3])) {
            st->exit_open = 2;
            st->countdown = 13;
        }
        return;
    }
}

static void freeze_step(StreetState *st, unsigned keys) {
    static const uint8_t idle[] = {1,2,3,56};
    int before = st->camera, old_y = st->view_y;
    // 20:4225 advances D1 independently of the boss. Bit 7 of C9
    // enables 02E3 only after 24:745B, retaining the partial interval.
    if (!--st->panel_tick) {
        st->panel_tick = 12;
        st->panel_phase = (st->panel_phase+1)%12;
        if (st->exit_open == 1 && st->countdown) --st->countdown;
    }
    sample_timer(st);
    if (st->bar_timer && !--st->bar_timer) enemy_bar(st->bar_left,0,0);
    if (st->protection) --st->protection;
    int stopped = 0;
    int flying = st->shot_age;
    int returning = st->action == 36 && st->freeze == 1;
    if (st->freeze) {
        if (st->action == 46 && st->freeze == 41) {
            ground_pose(st,47,0);
        }
        if (!--st->freeze) {
            // 24:75E1 starts 02CC only on return to pose 1. Bank
            // 20:4255 clears both protection flags after 90 updates.
            if (st->action == 47 && st->lives) st->protection = 90;
            st->y = floor_anchor(st,1);
            st->phase = 0;
            st->action = 1;
            if (st->x < 114 && !st->leaving_intro) st->leaving_intro = 1;
        }
    }
    if (!st->freeze) {
        unsigned controls = keys & (A|B|L|R|DOWN|LEFT|RIGHT|CROUCH_TURN);
        unsigned previous = st->action;
        if ((st->duration || st->falling || (st->action >= 24 && st->action <= 27) || st->action == 10 || st->action == 12 ||
             st->action == 52 || st->action == 54 || st->action == 55 || st->action == 94 ||
             (st->action >= 28 && st->action <= 35) || (controls & (A|B|L|R|DOWN))) &&
            hero_action(st,controls)) {
            st->leaving_intro = 2;
        } else if (st->leaving_intro == 1 && !(keys & (LEFT|RIGHT))) {
            st->x += 2;
            st->action = st->x <= 74 ? 15 : st->x == 76 ? 1 : idle[(st->phase++ / 3)&3];
            if (st->x == 114) st->leaving_intro = 2;
        } else if (keys & (LEFT|RIGHT)) {
            st->leaving_intro = 2;
            st->facing_left = (keys&LEFT) != 0;
            int x = st->camera+st->x+(st->facing_left ? -2 : 2);
            if (x >= 16 && x <= 418) {
                if (x-st->camera > 132 && st->camera < 234) st->camera += 2;
                if (x-st->camera < 68 && st->camera > 0) st->camera -= 2;
                st->x = x-st->camera;
            }
            st->action = 15+((st->run++ >> 1)&7);
            st->phase = 0;
            if (st->exit_open && !landing(st,st->floor_y,st->floor_y+1)) {
                st->falling = 1;
                st->duration = 6;
                st->action = 54;
            }
        } else if (st->action != 53) {
            // The first standing pose after a hit lasts four ticks
            // (0210 = 4). Subsequent idle poses last three each.
            st->action = returning ? 1 : idle[(st->phase++ / 3)&3];
            st->run = 0;
        }
        stopped = (previous == 99 || (previous >= 15 && previous <= 22)) &&
                  st->action == 1 && st->leaving_intro != 1;
    }
    // 24:7B5A consumes D2 bit 0 once, including a sustained kick.
    if (st->action != 6 && st->action != 9 && st->action != 10 && st->action != 14) st->impact = 0;
    // 26:607A calls 24:683F before the boss pose handler.
    if (st->ray_count && !--st->ray_timer) {
        st->ray_timer = 3;
        if (++st->ray_count > 7) st->ray_count = st->ray_hits = 0;
        else if (st->ray_count&1) {
            unsigned bit = 1u<<(st->ray_count/2);
            st->ray_hits |= bit;
            if (st->ice_guard[0].dir > 0) st->ray_right |= bit;
        }
    }
    // 26:6064 updates the shot before the slots. The initial two-count
    // delay consumes its first tick on the same step as the spawn.
    int falling = st->shards != 0;
    freeze_projectile(st);
    int shard_hit = 0;
    if (falling) {
        st->shard_top += 4;
        for (int i = 0; i < 10; ++i) {
            if (!(st->shards & (1u<<i))) continue;
            int x = st->shard_left+20*i, y = st->shard_top+shard_height[i];
            if (y >= 370 || x+40 < st->camera || x > st->camera+240 ||
                y+36 < st->view_y || y > st->view_y+204) {
                st->shards &= ~(1u<<i);
                continue;
            }
            // 24:67FA registers a 40 by 5 region. 7762 clears the group.
            if (!st->freeze && hero_hit(st,x-20,x+20,y-st->view_y,y+5-st->view_y)) {
                shard_hit = 1;
                break;
            }
        }
    }
    if (flying) projectile_step(st);
    if (st->exit_open) freeze_panels(st);
    else freeze_actor(st);
    // 26:7032 leaves the last F95A region active until the next
    // registration at count two. 20:4B76 requires the pose to span
    // both vertical limits, and excludes the horizontal endpoints.
    int hit = 0;
    if (st->blast_age && st->blast_age <= 8) {
        int x = st->blast_x, y = st->blast_y-st->view_y;
        if (st->blast_kind > 2) x -= 20*st->blast_dir;
        if (st->blast_kind <= 2 || (st->blast_age != 1 && st->blast_age != 5))
            hit = hero_hit(st,x-30,x+30,y+20,y-10);
    }
    if (hit && !st->freeze && !st->protection) st->blast_age = 0;
    if (shard_hit) st->shards = 0;
    hit |= shard_hit;
    if (!hit && st->ray_hits && !st->freeze && !st->protection) {
        const uint8_t *r = (const uint8_t *)(ice_objects()+155);
        for (int i = 0; i < 4; ++i, r += 4) {
            if (!(st->ray_hits & (1<<i))) continue;
            int left = st->ray_x+((st->ray_right & (1u<<i)) ? r[2] : -r[1]);
            int top = st->ray_y+40-r[3]-st->view_y;
            if (hero_hit(st,left,left+r[0],top,top+3)) {
                st->ray_hits &= ~(1<<i);
                // 24:7720 also clears the owner byte at slot+9 for
                // F95A/F965. Earlier hit regions remain registered.
                if (i >= 2) st->ray_count = 0;
                hit = 1;
                break;
            }
        }
    }
    if (hit && !st->freeze && !st->protection) {
        // 24:7604 cancels C9.5 when BE no longer describes an idle pose.
        st->slide = 0;
        st->action = 36;
        st->freeze = 5;
        st->y = floor_anchor(st,36);
        st->chain = st->duration = st->falling = st->rise = st->drop = 0;
        if (st->health < 7) {
            st->health = 20;
            if (st->lives) --st->lives;
            hud_lives(st->lives);
            ground_pose(st,46,0);
            st->freeze = 80;
            st->protection = 0;
        } else st->health -= 7;
        health_bar(st->health);
        effect(19);
    }
    // 24:766B resolves damage before 7438 calls 75FB. A hit stops
    // the remaining slide before the next two-pixel step.
    if (!st->freeze) ice_motion(st,stopped);
    if (st->view_y > 223) {
        st->y += st->view_y-223;
        st->view_y = 223;
    }
    // The ending replaces the whole scene in this VBlank.
    if (st->exit_open == 2 && !st->countdown) return;
    ice_scroll(1,st->camera,st->view_y,before,old_y);
    ice_draw(st);
}
