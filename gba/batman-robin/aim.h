// Bank 2A, first-person room. BG2 holds the fixed skyline and BG1
// spans two screen blocks. Keep tiles 1152 onward free for BG0 and BG3.
static void aim_rows(unsigned row, unsigned count) {
    const uint32_t *world = aim_room();
    const uint32_t *tiles = world+world[1];
    const uint16_t *map = (const uint16_t *)(world+2);
    for (unsigned i = row*38; i < (row+count)*38; ++i)
        copy(tiles+map[i]*8,0x06000000+i*32,8);
}

static void aim_background(StreetState *st, int tick) {
    const uint32_t *world = aim_room();
    const uint32_t *tiles = world+world[1];
    const uint16_t *map = (const uint16_t *)(world+2)+760;
    int gate = tick/5%2*5, prev = (tick-1)/5%2*5;
    for (int part = 0; part < 2; ++part) {
        int now = gate+(part ? tick/18 : tick/12)%5;
        int old = prev+(part ? (tick-1)/18 : (tick-1)/12)%5;
        int hp = st->moving_hp[part];
        int phase = hp <= 3 ? 2 : hp <= 5 ? 1 : 0;
        now += 10*phase;
        old += 10*st->moving_phase[part];
        st->moving_phase[part] = phase;
        unsigned count = *map++;
        if (now != old) {
            const uint16_t *next = map+(now+1)*count;
            const uint16_t *last = map+(old+1)*count;
            for (unsigned i = 0; i < count; ++i)
                if (next[i] != last[i])
                    copy(tiles+next[i]*8,0x06000000+map[i]*32,8);
        }
        map += 31*count;
    }
}

static void yard_map(int last, int phase) {
    const uint32_t *table = assets+8;
    const uint32_t *rear = table+(table[121+last]>>2);
    const uint32_t *front = rear+8*(760+(last ? 0 : 288));
    for (int i = 0; i < phase; ++i) front += 381+front[0];
    if (!phase) copy(rear,0x06000000,760*8);
    copy(front+1+(last ? 3 : 1)*380,0x06006000,front[0]);
    REG(10) = (30<<8) | 0x4003;
    REG(12) = (28<<8) | 0x4005;
    volatile uint16_t *far_map = (volatile uint16_t *)0x0600f000;
    volatile uint16_t *near_map = (volatile uint16_t *)0x0600e000;
    const uint16_t *b = (const uint16_t *)(front+1);
    for (unsigned y = 0; y < 20; ++y)
        for (unsigned x = 0; x < 38; ++x) {
            unsigned k = y*32+(x&31)+(x>>5)*1024;
            if (!phase) far_map[k] = y*38+x;
            near_map[k] = 256+*b++;
        }
    REG(0x18) = 30;
}

// The two stationary objects in 2A:776A have matching D5=0 hit records.
// Only these columns change. Keep pipes and foreground decals in place.
static void last_yard_prop(int i, int phase) {
    const uint32_t *table = assets+8;
    const uint32_t *front = table+(table[122]>>2)+760*8;
    const uint16_t *map = (const uint16_t *)(front+1)+760*phase;
    volatile uint16_t *near_map = (volatile uint16_t *)0x0600e000;
    for (int y = i ? 5 : 4; y < (i ? 11 : 20); ++y)
        for (int x = i ? 11 : 0; x < (i ? 16 : 9); ++x)
            near_map[y*32+x] = 256+map[y*38+x];
}

// Update the truck behind the fence without changing the map or scrolling.
static void yard_truck(int phase) {
    const uint32_t *table = assets+8;
    const uint32_t *patch = table+(table[121]>>2)+8*(760+(phase-1)*144);
    for (unsigned y = 0; y < 9; ++y)
        copy(patch+y*128,0x06000000+((y+2)*38+4)*32,128);
}

static void aim_setup(StreetState *st, unsigned hero, int yard) {
    // 2A:704B clears FF for a new Level 3. The room initializer at
    // 6DD2 stops at FE, even when returning through the hero menu.
    if (!yard) st->aim_polls = 0;
    st->section = 9+yard;
    st->bonuses = 0;
    // 2A:6E97, moving slots 3..5 in the first two rooms.
    st->moving_hp[0] = yard ? 0 : 8;
    st->moving_hp[1] = yard == 2 ? 0 : 10;
    st->moving_hp[2] = yard ? 0 : 6;
    st->moving_phase[0] = st->moving_phase[1] = 0;
    for (int i = 0; i < 3; ++i) {
        const uint8_t *t = (const uint8_t *)(aim_objects()+65);
        st->cover[i] = yard == 2 ? (i < 2 ? t[568+i] : 0) : yard == 1 && i == 2 ? 10 : 6;
        st->cover_timer[i] = st->moving_timer[i] = 0;
    }
    st->hero = hero;
    st->run = st->flash = st->aim_keys = st->bar_timer = 0;
    // 2A:6DD4 clears E8:E9 along with the moving prop indices EA:EB.
    st->aim_enemy[0] = (Patrol){255,45,-1,0,12,0,0,0,50};
    st->aim_enemy[1] = (Patrol){50,31,1,0,12,0,0,0,50};
    st->aim_enemy[2] = (Patrol){147,50,1,0,12,0,0,0,50};
    st->aim_enemy[3] = (Patrol){0,0,1,0,12,0,0,0,50};
    if (yard == 1) for (int i = 0; i < 4; i++) st->aim_enemy[i].timer = 8;
    st->camera = 50;
    st->x = 89;
    st->y = 69;
    // 6DD2 clears through FE before the redraw. The inventory path leaves
    // the hand animation two poses ahead when the last yard opens.
    st->hand = yard == 2 ? 2 : 0;
    st->aim_tick = st->hand_tick = st->fire = st->next_throw = 0;
    st->throws[0].age = st->throws[1].age = 0;
}

static void aim_hud(StreetState *st) {
    street_hud(st);
    health_bar(st->health);
    hud_lives(st->lives);
    hud_number(st->score,196,16,8,244);
    // 28:6DED reads the stored 0216 slot, even though room throws
    // do not consume its charges.
    if (!st->hide_ammo && st->item < 2) hud_number(st->ammo[st->item],125,14,2,236);
}

static void aim_scene(int yard) {
    REG(10) = (30<<8) | 0x4002;
    REG(12) = (27<<8) | 7;
    REG(0x14) = 30;
    REG(0x18) = -20;
    REG(0x16) = REG(0x1a) = 0;
    if (yard) { yard_map(yard == 2,0); return; }
    const uint32_t *world = aim_room();
    const uint32_t *sky = world+world[0];
    copy(sky+251,0x06006000,sky[0]);
    volatile uint16_t *map = (volatile uint16_t *)0x0600f000;
    volatile uint16_t *back = (volatile uint16_t *)0x0600d800;
    const uint16_t *bg = (const uint16_t *)(sky+1);
    for (unsigned y = 0; y < 20; ++y) {
        for (unsigned x = 0; x < 38; x++)
            map[y*32+(x&31)+(x>>5)*1024] = y*38+x;
        for (unsigned x = 0; x < 25; x++) back[y*32+x] = 256+*bg++;
    }
}

static void aim_start(StreetState *st, unsigned hero, int yard) {
    aim_setup(st,hero,yard);
    aim_hud(st);
    aim_scene(yard);
}

// Banks 2A:764E and 2A:7948 draw the pickups behind destructible
// cover. In the first room the left crate starts 23 pixels offscreen.
static unsigned aim_cover(StreetState *st, unsigned n, int camera) {
    n = actor(n,1594,253-camera,119,0,0,0);
    n = actor(n,1594,228-camera,116,0,0,0);
    for (int i = 0; i < 3; ++i) {
        static const int x[] = {-23,33,275}, y[] = {111,118,117};
        int hp = st->cover[i];
        if (hp) {
            unsigned id = hp <= 3 ? 1594+hp : i == 1 ? 1590 : 1593;
            if (hp > 3 && st->cover_timer[i]) id = i == 1 ? 1598 : 1599;
            n = actor(n,id,x[i]-camera,y[i],i == 0,0,0);
        }
        if (i == 2 && !(st->bonuses&2)) n = actor(n,1592,279-camera,131,0,0,0);
        if (!i && !(st->bonuses&1)) n = actor(n,1591,8-camera,131,0,0,0);
    }
    return n;
}

// The front plane masks these objects. At 2A:7A89 the first yard
// selects records 1 and 0 from 774C, in back-to-front order.
static unsigned yard_cover(StreetState *st, unsigned n, int camera) {
    unsigned first = n;
    for (int i = 0; i < 2; ++i) {
        int hp = st->cover[i];
        if (!hp) continue;
        if (st->section == 11) {
            if (hp <= 3) n = actor(n,1594+hp,(i ? 93 : 0)-camera,i ? 46 : 33,0,0,0);
            continue;
        }
        unsigned id = hp <= 3 ? 1594+hp : i ? 1593 : 1594;
        if (hp > 3 && st->cover_timer[i]) id = i ? 1599 : 1600;
        n = actor(n,id,(i ? 272 : 260)-camera,i ? 88 : 116,0,0,0);
    }
    if (!(st->bonuses&2)) n = actor(n,1592,279-camera,97,0,0,0);
    if (!(st->bonuses&1)) n = actor(n,1591,6-camera,89,0,0,0);
    for (; first < n; ++first)
        ((volatile uint16_t *)0x07000000)[first*4+2] = 0x800 | first*16;
    return n;
}

static void aim_draw(StreetState *st) {
    const uint8_t *t = (const uint8_t *)(aim_objects()+65);
    unsigned n = 0;
    int f = st->hand, camera = st->camera;
    REG(0x14) = camera-20;
    if (t[f] != 255) n = actor(n,1536+t[f],t[16+f],t[32+f],0,0,0);
    n = actor(n,1546,st->x,st->y,0,0,0);
    for (int i = 0; i < 2; ++i) {
        int age = st->throws[i].age;
        if (age <= 0) continue;
        int x = st->throws[i].x, y = st->throws[i].y;
        int d = (age-1)*10;
        if (x > 100+d) x = 100+d;
        if (x < 100-d) x = 100-d;
        if (y < 111-d) y = 111-d;
        n = actor(n,1575+age,x+st->throws[i].camera-camera-t[48+age],y-t[63+age],0,0,0);
    }
    int yard = st->section >= 10;
    if (yard) REG(0x18) = camera-20;
    static const int order[2][4] = {{3,1,0,2},{3,0,2,1}};
    for (int j = 0; j < 4; ++j) {
        int i = order[yard][j];
        Patrol *p = st->aim_enemy+i;
        if ((i == 1 && !p->lives) || (i < 2 && p->frame >= 16)) continue;
        // Guard the sprite lookup even during a room transition.
        unsigned offset = (i < 2 ? 46+i*16 : (i-2)*23)+p->frame;
        unsigned id = t[offset < 92 ? 78+offset : 280+offset-92];
        unsigned first = n;
        if (id < 26) n = actor(n,1547+id,p->x-camera,p->y,i < 2 && p->dir > 0,0,0);
        if (yard && i != 3 && (i || p->y == 45))
            for (unsigned k = first; k < n; ++k)
                ((volatile uint16_t *)0x07000000)[k*4+2] = 0x800 | k*16;
    }
    if (!yard && st->moving_hp[2]) {
        int hp = st->moving_hp[2];
        unsigned id = hp <= 3 ? 1594+hp : 1573+(3-(st->aim_tick/4)%3)%3;
        n = actor(n,id,238-camera,122,0,0,0);
    }
    n = yard ? yard_cover(st,n,camera) : aim_cover(st,n,camera);
    unsigned old = active_sprites;
    active_sprites = n;
    for (; n < old; ++n) ((volatile uint16_t *)0x07000000)[n*4] = 0x200;
}

static void aim_flash(int on) {
    volatile uint16_t *palette = (volatile uint16_t *)0x05000000;
    tint.flash = on;
    const uint16_t *colors = picker.color;
    for (int i = 1; i <= 4; ++i)
        palette[i] = palette[256+i] = colors[on && i > 1 ? i-1 : i];
}

static void aim_damage(StreetState *st) {
    if (!st->lives) return;
    if (st->health && !--st->health) {
        if (--st->lives) st->health = 20;
        hud_lives(st->lives);
    }
    health_bar(st->health);
    effect(19);
    aim_flash(1);
    st->flash = st->section == 10 ? 16 : 14;
}

// 2A:68C5 through 6B86. The four slots have independent movement,
// firing and knockdown counters. Taking a hit resets only that slot.
static void aim_enemies(StreetState *st) {
    const uint8_t *t = (const uint8_t *)(aim_objects()+65);
    // FF counts passes through 666E plus timer expirations at 669F.
    // Fixed point in 18ths. The tractor room still has a longer
    // 18 -> 19 interval with two extra polls.
    // The yard has no moving gate and spends less time on that redraw.
    // During the two damage flashes after Continue, FF advances
    // 31 times per eight ticks instead of the usual 35 or 36.
    unsigned polls = st->flash ? 72 : 83;
    // At 2A:693A the unobstructed opening gives 58-60 polls per
    // twelve ticks before the center enemy rises into view.
    if (st->section == 9 && st->aim_tick <= 72 && !st->flash &&
        !st->throws[0].age && !st->throws[1].age) polls = 88;
    if (st->section == 10) {
        // With throws in flight, the 8-tick slot interval contains
        // 31-32 polls at the tractor and 29 at the right edge.
        int busy = st->throws[0].age || st->throws[1].age;
        polls = busy ? (st->camera >= 81 ? 66 : 70) : st->flash ? 67 : 85;
    }
    // After both slots have advanced twice in the last yard, the
    // cartridge counts about 45 polls per 12 ticks (4908 to 4942).
    if (st->section == 11 && st->aim_tick > 24)
        polls = 67+(st->aim_tick&1);
    st->aim_polls += st->aim_tick == 1 && st->section != 9 ? 18 : polls;
    if (st->aim_tick == 19 && st->section == 10) st->aim_polls += 2*18;
    unsigned roll = (st->aim_polls/18)&255;
    int total = 0;
    for (int i = 0; i < 4; i++) total += st->aim_enemy[i].lives;
    if (total >= 5 && total <= t[257+st->difficulty]) {
        for (int i = 0; i < 4; ++i)
            st->aim_enemy[i].lives = i != 2 || st->aim_enemy[i].frame >= 6;
    }
    for (int i = 0; i < 4; i++) {
        Patrol *p = st->aim_enemy+i;
        if (!p->lives) continue;
        if (i == 1 && p->frame == 1 && p->y < 31) {
            p->y += 5;
            if (p->y > 31) p->y = 31;
            p->x += 5;
        }
        if (--p->timer > 0) continue;
        p->timer = st->section == 10 ? 8 : 12;
        int f = (p->frame+1)&255;
        if (i < 2) {
            if (f == 13) aim_damage(st);
            if (f < 7) {
                if (roll > 224 && (i ? p->x >= st->camera :
                    p->x >= 200 && p->x-185 <= st->camera)) f = 11;
                if (p->x <= (i ? 60 : 150)) p->dir = 1;
                if (p->x > (i ? 107 : 230)) p->dir = -1;
                p->x += 5*p->dir;
            }
            if (f == 7 || f == 16) f = i+1;
            if (f == 8) p->y += 24;
            if (f == 9) p->y += 15;
            if (f == 10) {
                --p->lives;
                p->x = i ? 30 : 255;
                p->y = i ? 0 : (roll&1 ? 45 : 85);
                p->dir = 1;
                if (i) p->timer = 3;
                f = i;
            }
        } else if (i == 2) {
            if (f == 12) aim_damage(st);
            if (f == 19) f = 10;
            if (f >= 6 && f < 19) p->y = t[210+f-6];
            if (f == 21) p->y += 24;
            if (f == 22) p->y += 15;
        } else {
            if (f == 16) aim_damage(st);
            if (f == 20) f = 15;
            if (f >= 9 && f < 20) {
                p->x = t[223+f-9];
                p->y = t[237+f-9];
            }
        }
        if (i >= 2 && f == 23) {
            // 2A:6B12 picks a new center slot behind the yard cover.
            if (i == 2) p->x = st->section == 10 ? (roll&1 ? 184 : 117) : 147;
            f = 0;
            --p->lives;
        }
        p->frame = f;
    }
}

static void aim_hit(StreetState *st, int i) {
    Patrol *p = st->aim_enemy+i;
    p->frame = i < 2 ? 7 : i == 2 ? 20 : 21;
    if (i == 3) p->y += 37;
    p->timer = st->section == 10 ? 8 : 12;
    p->dir = 1;
    st->score += 500;
    hud_number(st->score,196,16,8,244);
    effect(2);
}

static int aim_contact(StreetState *st, int x, int y) {
    const uint8_t *t = (const uint8_t *)(aim_objects()+65);
    for (int i = 0; i < 4; ++i) {
        Patrol *p = st->aim_enemy+i;
        int f = p->frame;
        if (!p->lives || f >= (i < 2 ? 16 : 20) ||
            (i < 2 && f >= 7 && f <= 10) || (i == 1 && f == 1)) continue;
        int id = t[78+(i < 2 ? 46+i*16 : (i-2)*23)+f];
        if (id == 255) continue;
        if (i < 2) --id;
        int left = p->x, top = p->y;
        if (i == 3) {
            left += t[254+id-7];
            top += t[251+id-7];
        }
        if (x >= left && x <= left+t[170+id] && y >= top && y <= top+t[190+id]) {
            aim_hit(st,i);
            return 1;
        }
    }
    int yard = st->section != 9;
    // 2A:7321 tests the opponent slots first, then the six scenery
    // records. Collision rectangles can differ from the visible art.
    for (int i = 0; i < (st->section == 11 ? 2 : 3); ++i) {
        const uint8_t *r = t+(st->section == 11 ? 558 : yard ? 468 : 264)+5*i;
        int tractor = yard && i == 2;
        if (tractor && st->cover[i] <= 5) r += 5;
        int left = 256*r[1]+r[2];
        if (st->cover[i] > 3 && x >= left && x <= left+r[3] && y >= r[0] && y <= r[0]+r[4]) {
            --st->cover[i];
            if (st->section == 11) last_yard_prop(i,st->cover[i] == 3 ? 2 : 1);
            if (tractor && st->cover[i] == 5) yard_map(0,1);
            if (tractor && st->cover[i] == 3) yard_map(0,2);
            st->cover_timer[i] = st->cover[i] == 3 ? 2 : 6;
            st->score += 100;
            hud_number(st->score,196,16,8,244);
            effect(2);
            return 1;
        }
    }
    // 2A:7347 selects a rectangle using the same clock as its artwork.
    for (int i = 0; i < 3; ++i) {
        if (st->moving_hp[i] <= 3) continue;
        int pos = i == 0 ? st->aim_tick/12%5 :
                  i == 1 ? 5+st->aim_tick/18%5 : 10+st->aim_tick/4%3;
        const uint8_t *r = t+(yard ? 488 : 493+5*pos);
        int left = 256*r[1]+r[2];
        if (x >= left && x <= left+r[3] && y >= r[0] && y <= r[0]+r[4]) {
            int hp = --st->moving_hp[i];
            if (yard && (hp == 5 || hp == 3)) yard_truck(hp == 5 ? 1 : 2);
            if (hp == 3) st->moving_timer[i] = 2;
            st->score += 100;
            hud_number(st->score,196,16,8,244);
            effect(2);
            return 1;
        }
    }
    // 2A:73A1 enables repeated fire on the left and restores health
    // on the right. FC bits 6 and 7 suppress the collected graphics.
    int left = yard ? 6 : 8;
    int flag = x >= left && x <= left+20 ? 1 : x >= 279 && x <= 299 ? 2 : 0;
    int top = yard ? (flag == 1 ? 89 : 97) : 131;
    if (flag && !(st->bonuses&flag) && y >= top && y <= top+18) {
        st->bonuses |= flag;
        if (flag == 2) {
            st->health = 20;
            health_bar(20);
        }
        effect(2);
        return 1;
    }
    return 0;
}

static void aim_move(StreetState *st, unsigned keys) {
    if (keys & UP) st->y = st->y < 4 ? 0 : st->y-4;
    else if (keys & DOWN) st->y = st->y > 135 ? 139 : st->y+4;
    if (keys & LEFT) {
        if (st->x < 90 && st->camera >= 4) {
            st->camera -= 4;
            if (st->x) --st->x;
        } else {
            if (st->x < 90) st->camera = 0;
            st->x = st->x < 4 ? 0 : st->x-4;
        }
    } else if (keys & RIGHT) {
        if (st->x > 109 && st->camera+4 < 100) {
            st->camera += 4;
            if (st->x < 179) ++st->x;
        } else {
            if (st->x > 109) st->camera = 100;
            // 2A:6FA4 jumps directly to the clamp at 6F91, skipping
            // the one-pixel adjustment used while the camera moves.
            st->x = st->x > 175 ? 179 : st->x+4;
        }
    }
}

static void aim_step(StreetState *st, unsigned keys, int advance) {
    // At 6EAF the input loop runs between timer updates. Count the
    // fractional extra polls in 120ths, including diagonal movement.
    if (keys & (UP|DOWN|LEFT|RIGHT)) {
        int scroll = (keys&LEFT && st->x < 90 && st->camera) ||
                     (keys&RIGHT && st->x > 109 && st->camera < 100);
        // The extra directional samples while the camera scrolls also
        // advance FF, which selects the next guard attack.
        if (scroll && st->section == 10) st->aim_polls += 9;
        int center_start = !(st->aim_keys & (LEFT|RIGHT|UP|DOWN)) && st->camera == 50;
        if (st->section == 9) {
            // With E8:E9 cleared the first poll can already repeat.
            // Diagonal movement slows the left sweep until DA clamps.
            int left = keys & LEFT;
            if (center_start) st->run = left ? 111 : 92;
            if (!left) st->run += 30;
            else if (st->camera == 2) st->run += 58;
            else st->run += st->camera && (keys & (UP|DOWN)) ? 35 : 39;
        } else if (st->section == 10) {
            // The tractor sweep repeats on the fourth refresh. Bare
            // vertical movement and the left edge have shorter periods.
            int right = keys & RIGHT;
            // On the return sweep after either vehicle clears, 2A:6EAF
            // averages one movement poll per refresh. Extra polls can
            // carry DD beyond the rear truck's right edge at 74E7.
            if (!st->cover[2] || !st->moving_hp[1]) st->run = 0;
            else {
                if (center_start) st->run = right ? 64 : 46;
                st->run += right ? 16 : st->camera ? 20 : 24;
            }
        } else {
            // The last yard repeats on the third refresh, then every
            // six or seven refreshes during a continuous sweep.
            if (center_start) st->run = keys & LEFT ? 65 : 72;
            st->run += (keys & LEFT) || st->camera == 100 ? 20 : 18;
        }
        aim_move(st,keys);
        if (st->run >= 120) {
            aim_move(st,keys);
            st->run -= 120;
        }
    } else st->run = 0;
    if (advance && st->section >= 10) ++st->aim_tick;
    else if (advance) aim_background(st,++st->aim_tick);
    if (st->flash && !--st->flash) aim_flash(0);
    if (advance) for (int i = 0; i < 3; ++i)
        if (st->moving_timer[i] && !--st->moving_timer[i] && --st->moving_hp[i])
            st->moving_timer[i] = 2;
    if (advance) {
        for (int i = 0; i < 3; ++i)
            if (st->cover_timer[i] && !--st->cover_timer[i]) {
                if (st->cover[i] > 3) {
                    if (st->section == 11) last_yard_prop(i,0);
                } else if (st->cover[i] && --st->cover[i]) st->cover_timer[i] = 2;
            }
    }
    unsigned tap = st->bonuses&1 ? keys : keys & ~st->aim_keys;
    st->aim_keys = keys;
    // 2A:6FC0 returns even when the hand is busy. A simultaneous
    // punch cannot bypass a rejected fresh throw.
    if (tap & R) {
        int i = st->throws[0].age ? 1 : 0;
        if (!st->fire && st->hand < 10 && !st->throws[i].age) {
            st->fire = 1;
            st->next_throw = i;
            st->throws[i].camera = st->camera;
            st->throws[i].x = st->x+10;
            st->throws[i].y = st->y+10;
        }
    } else if ((tap & B) && st->hand <= 3) {
        st->hand = 10;
        st->hand_tick = 0;
    }
    // 2A:6895 reads EF indexed by R7. Use that same slot for the
    // reset at 68A2 and the release at 68B6. See the input replay
    // in check_vault.py --cover and the Tigerbyte discrepancy in port.md.
    int redraw = advance || (keys & (LEFT|RIGHT|UP|DOWN)) || (tap & B);
    for (int i = 0; i < 2; ++i) {
        if (!st->throws[i].age) continue;
        if (advance && ++st->throws[i].tick == 3) {
            st->throws[i].tick = 0;
            if (++st->throws[i].age > 14) st->throws[i].age = 0;
            redraw = 1;
        }
    }
    if (advance && ++st->hand_tick == 3) {
        st->hand_tick = 0;
        ++st->hand;
        if (st->hand == 4 || st->hand == 9 || st->hand == 15) st->hand = 0;
        if (st->hand == 12 && st->camera <= 96 &&
            st->aim_enemy[3].frame >= 9 && st->aim_enemy[3].frame < 20) aim_hit(st,3);
        if (st->fire && st->hand && st->hand <= 3) {
            st->hand = 5;
            int i = st->next_throw;
            st->throws[i].age = st->throws[i].y >= 118 ? 2 : 1;
            st->throws[i].tick = 0;
            effect(8);
        }
        if (st->hand == 7) st->fire = 0;
    }
    if (advance) {
        aim_enemies(st);
        // Three more input polls before GAME OVER stops the room loop.
        if (!st->lives) st->aim_polls += 3*18;
    }
    if (redraw) aim_draw(st);
    // 6C1E tests impacts after drawing the projectile's contact frame.
    for (int i = 0; i < 2; ++i) {
        int d = (st->throws[i].age-1)*10;
        if (d <= 0) continue;
        int x = st->throws[i].x, y = st->throws[i].y;
        if (x >= 100-d && x <= 100+d && y >= 111-d &&
            aim_contact(st,st->throws[i].camera+x,y)) st->throws[i].age = 0;
    }
}
