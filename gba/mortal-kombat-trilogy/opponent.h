/* The close attack selector at bank 22:701F consumes an eight-bit draw.
   Bosses use the five ranges at 71AC instead of the ordinary stance tree. */
static unsigned random_byte(struct Match *m)
{
    m->random=m->random*1664525u+1013904223u;
    return m->random>>24;
}
// 23:76B0 writes 0271. Bank 22:6EAD adds twice the ladder index,
// with two extra additions after the fourth opponent when P1 is tied or ahead.
static int decision_threshold(const struct Match *m)
{
    static const int base[]={0,0x30,0x90,0xf0};
    int step=2*m->floor;
    if(step>6 && m->player.hp>=m->cpu.hp) step*=3;
    // Keep Hard at the maximum byte draw instead of wrapping on later floors.
    return clamp(base[m->difficulty]+step,0,255);
}
static void cpu_special(struct Match *m,int move)
{
    struct Fighter *cpu=&m->cpu;
    if(effect_active(m,cpu)) return;
    action(cpu,move);
    sound(9);
}
static void opponent_input(struct Match *m,int distance)
{
    struct Fighter *cpu=&m->cpu;
    struct Fighter *p=&m->player;
    if(!controllable(cpu->action)) return;
    if(distance<0) distance=-distance;
    int forward=cpu->facing>0?RIGHT:LEFT;
    int close=cpu->cart_id==9?42:32;
    int threshold=decision_threshold(m);
    if(m->think>0) { m->think--; return; }
    // 22:6E62 tests the projectile flag during casting, before emission.
    // 6E34 sends C (guard), 6E94 sends B+D (B takes priority at 63EC).
    if(m->difficulty>=2 && casts_projectile(p)) {
        int x=p->emitted?m->effects[0].x:p->x;
        if((x-cpu->x)*p->facing<=10*16 &&
           (cpu->action==MOVE_BLOCK || random_byte(m)<=0x80)) {
            int key=cpu->action==MOVE_BLOCK || random_byte(m)<0x80?512:B|256;
            control(m,cpu,key,key,distance);
            return;
        }
    }
    if(cpu->action==MOVE_LOW_BLOCK) action(cpu,MOVE_IDLE);
    // 6F6B checks the health deficit before the distance branches.
    if(p->hp-cpu->hp>30 && random_byte(m)>=0x60 && (cpu->cart_id!=10 || distance<60)) {
        int move=cpu->cart_id==9?(distance<=60?28:29):(random_byte(m)&1?28:29);
        cpu_special(m,move);
        return;
    }
    // Bank 22:6DF0 backs out to the 60-pixel band after a successful attack.
    // Make this choice once, so crossing 32 again does not restart the retreat.
    if(cpu->action==MOVE_BACK && distance<=60 && cpu->x>21*16 && cpu->x<178*16) return;
    if(cpu->action==MOVE_IDLE && distance<=60 && cpu->hp>p->hp && random_byte(m)>threshold) {
        action(cpu,MOVE_BACK);
        return;
    }
    if(distance>close) {
        // 22:6ED1 can enter the distance tree repeatedly between LCD
        // refreshes. The forward walk is interruptible at 6FD9. The original
        // draw depends on six live timers, so approximate its polling rate.
        if(cpu->action==MOVE_IDLE && cpu->hp==p->hp) {
            int ready=0;
            for(int i=0;i<4;i++) {
                if(random_byte(m)<=threshold) { ready=1; break; }
            }
            if(!ready) return;
        }
        if(distance>100 && (cpu->action==MOVE_IDLE || cpu->action==MOVE_FORWARD)) {
            if(random_byte(m)>0xc0) {
                action(cpu,random_byte(m)>0x80?9:10);
                return;
            }
        }
        control(m,cpu,forward,0,distance);
        return;
    }
    if(cpu->action==MOVE_FORWARD) action(cpu,MOVE_IDLE);
    unsigned roll=random_byte(m);
    if(cpu->cart_id==9 || cpu->cart_id==10) {
        if(roll>0x99) cpu_special(m,roll>0xcc?28:29);
        else { int key=roll<=0x33?A:roll<=0x66?B:256; control(m,cpu,key,key,distance); }
        return;
    }
    if(p->action==3 && roll>0xa0) { action(cpu,MOVE_JUMP); return; }
    if((p->action==2 || p->action==12 || p->action==14 ||
        (p->action>=22 && p->action<=24)) && roll>=0xa0) { action(cpu,3); return; }
    if(roll>=0xf0) {
        int move=roll>=0xf8?28:29;
        if(move==29 && distance>42 && (cpu->cart_id==5 || cpu->cart_id==8)) move=28;
        if(cpu->cart_id==0 && p->x>30*16 && p->x<170*16) move=29;
        cpu_special(m,move);
    } else if(roll>=0xa0 && distance<=30) {
        action(cpu,roll<0xba?18:roll<0xd4?19:20);
    } else if(roll<0x50) {
        action(cpu,roll<0x28?2:3);
    } else {
        if(roll>=0x6a && roll<0x84 && distance>28) { action(cpu,MOVE_FORWARD); m->think=4; return; }
        int key=roll<0x6a?A:roll<0x84?B:256;
        control(m,cpu,key,key,distance);
    }
}
