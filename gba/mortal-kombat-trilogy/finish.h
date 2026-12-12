/* Bank 22:733D compares button edges and held directions with the four
   finishing sequences. Command bytes are normalized to a right-facing actor. */
static int finish_command(struct Match *m,const struct Fighter *winner,int keys,int pressed)
{
    static const uint8_t sequence[4][12]={
        {128,0,128,32,33}, {32,128,0,128,0,128,4},
        {128,0,64,0,64,1}, {1,0,1,4,8,2,4,8,2,4,1,4}
    };
    static const uint8_t length[]={5,7,6,12};
    if(m->one_button) {
        if(pressed&B) return 30;
        if(pressed&512) return 31;
        if(pressed&256) return 32;
        if(pressed&A) return 33;
    }
    int code=pressed&A?1:pressed&B?2:pressed&512?4:pressed&256?8:0;
    if(keys&UP) code|=16;
    if(keys&DOWN) code|=32;
    if(keys&(winner->facing>0?RIGHT:LEFT)) code|=128;
    if(keys&(winner->facing>0?LEFT:RIGHT)) code|=64;
    // Let the player start a fresh command after releasing the winning attack.
    if(keys) m->finish_idle=0;
    else if(++m->finish_idle==15)
        for(int i=0;i<4;i++) m->finish_step[i]=0;
    for(int i=0;i<4;i++) {
        int step=m->finish_step[i];
        if(code==sequence[i][step]) {
            if(++step==length[i]) return 30+i;
        } else if(code && code!=m->finish_previous) step=code==sequence[i][0];
        m->finish_step[i]=step;
    }
    m->finish_previous=code;
    return 0;
}
static void finish_phase(struct Match *m,int keys,int pressed)
{
    struct Fighter *winner=m->wins>=2?&m->player:&m->cpu;
    struct Fighter *loser=winner==&m->player?&m->cpu:&m->player;
    if(m->finishing==1) {
        if(controllable(winner->action)) winner->facing=winner->x<=loser->x?1:-1;
        if(!m->finish_move) {
            if(winner==&m->player || m->linked) m->finish_move=finish_command(m,winner,keys,pressed);
            else if(m->finish_wait==60 && random_byte(m)>180) m->finish_move=30;
        }
        if(m->finish_move) {
            static const uint8_t spacing[2][13]={
                {26,26,70,90,100,50,0,78,50,0,0,40,60},
                {40,70,50,60,50,60,70,80,90,0,0,80,120}
            };
            int dx=(loser->x-winner->x)/16;
            int wanted=m->finish_move<32?spacing[m->finish_move-30][winner->cart_id]:
                       m->finish_move==33?22:0;
            int distance=dx<0?-dx:dx;
            if(wanted && (distance>wanted+4 || distance<wanted-4) && m->finish_wait<460) {
                int speed=distance>wanted?1:-1;
                int next=winner->x+winner->facing*speed*16;
                winner->x=clamp(next,8*16,192*16);
                if(next!=winner->x) loser->x=clamp(loser->x+winner->x-next,8*16,192*16);
                if(winner->action!=(speed>0?MOVE_FORWARD:MOVE_BACK))
                    action(winner,speed>0?MOVE_FORWARD:MOVE_BACK);
            } else {
                m->effects[0].sequence=m->effects[1].sequence=0;
                action(m->finish_move==32?loser:winner,m->finish_move);
                m->finishing=2;
            }
        } else if(winner==&m->player || m->linked) {
            int dx=(loser->x-winner->x)/16;
            control(winner,keys,pressed,dx<0?-dx:dx);
            contact(winner,loser,m);
            update_effect(winner,loser,&m->effects[winner==&m->cpu],m);
        }
        if(m->finishing==1 && ++m->finish_wait<468) {
            advance(winner);
            advance(loser);
            if(loser->action==MOVE_IDLE) action(loser,25);
            return;
        }
    }
    if(m->finishing==2) {
        struct Fighter *actor=m->finish_move==32?loser:winner;
        struct Fighter *effect=&m->effects[winner==&m->cpu];
        update_effect(winner,loser,effect,m);
        if(actor==winner) {
            if(actor->action==33 && actor->frame[6] && !actor->landed) {
                actor->landed=1;
                blood_hit(m,actor,loser);
                action(loser,MOVE_TUMBLE);
                sound(6);
            }
            advance(loser);
            if(loser->action==MOVE_IDLE) action(loser,25);
        }
        // The last effect may outlive its owner animation. Keep ticking it
        // before switching to the result screen, which stops combat updates.
        if(effect->sequence && actor->left<=1 && actor->step+1==actor->sequence[0]) return;
        advance(actor);
        if(actor->action==m->finish_move) return;
    }
    m->finishing=0;
    m->over=1;
    winner->y=155*16;
    action(winner,27);
}
