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
// 23:6528 and 65B4 replace the command marker with a walk and a shared
// sixteen-action script. 20:5294 and 56AD set each attack pose to two
// timer ticks. Carry fractional refreshes across the entire chain. Timing
// groups reflect the average pose periods of the cartridge animations.
static int chain_duration(struct Match *m,const struct Fighter *winner)
{
    static const uint16_t period32[]={277,261,278,267,265,257,259,254,261,0,0,262,261};
    int total=m->finish_age+period32[winner->cart_id];
    m->finish_age=total&31;
    return total>>5;
}

static int brutality(struct Match *m,struct Fighter *winner,struct Fighter *loser)
{
    static const uint8_t moves[]={22,22,23,23,22,23,24,22,12,15,14,24,22,23,15,18};
    if(!m->chain) {
        m->finish_age=16;
        action(winner,moves[m->chain++]);
        winner->attack_left=0; // Brutality uses the script clock.
        winner->left=chain_duration(m,winner);
        // The script loads the first pose before the next contact pass.
        return 1;
    }
    // Resolve the previous reaction before sampling the new attack. Starting
    // a hit and advancing it in the same tick used to lose its first refresh.
    int x=loser->x;
    // Both actors consume the same animation ticks. A two-tick reaction
    // starting one refresh after contact still ends on the attack boundary.
    // Count the half-period too for one- and three-tick reaction poses.
    if(winner->action!=18 && (loser->action==MOVE_HIT || loser->action==36)) {
        int tick=winner->left==1 || winner->left==5;
        int next=tick && !--m->pose_fraction;
        loser->left=next?1:1+4*m->pose_fraction;
        advance(loser);
        if(next) m->pose_fraction=loser->frame[0];
    } else advance(loser);
    loser->x=x;
    if(loser->action==MOVE_IDLE) action(loser,25);
    // The uppercut is absent from the two-tick override at 20:529B.
    // The victim can launch on its first active pose, before 23:649B
    // observes the third pose (CE/E0=4) and switches to victory.
    if(winner->action==18) {
        if(loser->action!=MOVE_TUMBLE && (winner->step>=2 ||
           (body_frame(winner)[6] && loser->action==25))) {
            blood_hit(m,winner,loser);
            sound(6);
            action(loser,MOVE_TUMBLE);
        }
        if(winner->step>=2) return 0;
        advance(winner);
        return 1;
    } else if(body_frame(winner)[6] && !winner->landed && loser->action==25) {
        blood_hit(m,winner,loser);
        sound(6);
        action(loser,winner->action==MOVE_HIGH_KICK?36:MOVE_HIT);
        m->pose_fraction=loser->frame[0];
    }
    // A held attack pose cannot generate a new contact on recovery. A
    // subsequent marked pose can hit again (22:678D and the 0257 gate).
    winner->landed=1;
    int step=winner->step;
    advance(winner);
    if(winner->action==MOVE_IDLE) {
        action(winner,moves[m->chain++]);
        winner->attack_left=0; // Brutality uses the script clock.
        if(winner->action!=18) winner->left=chain_duration(m,winner);
    } else if(step!=winner->step) {
        winner->landed=0;
        winner->left=chain_duration(m,winner);
    }
    return 1;
}

static void fatality_victim(struct Match *m,struct Fighter *winner,struct Fighter *loser)
{
    int id=winner->cart_id;
    int age=m->finish_age++;
    // Effects occupy native slots 42..45. Victim actions start four slots later.
    if(m->finish_move==30) {
        // First DD=42..45 measured from CB=30, with zero and nine
        // extra neutral refreshes: 10/10, 37/38, 19/18 and 91/94.
        static const uint8_t cue[]={10,37,19,93};
        if(id<4 && age==cue[id]) action(loser,VICTIM_BASE+id);
        if(id==11 && (age==1 || age==86)) action(loser,VICTIM_BASE+5);
        if(id==11 && age==70) action(loser,25);
    } else if(id==11) {
        if(!age) action(loser,VICTIM_BASE+7);
        if(age==73) action(loser,VICTIM_BASE+8);
    }
    if(loser->action==MOVE_IDLE) action(loser,25);
    advance(loser);
}

static void finish_phase(struct Match *m,int keys,int pressed)
{
    struct Fighter *winner=m->wins>=2?&m->player:&m->cpu;
    struct Fighter *loser=winner==&m->player?&m->cpu:&m->player;
    if(m->finishing==1) {
        face_pair(winner,loser,0);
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
                       m->finish_move==33?16:0;
            int distance=dx<0?-dx:dx;
            int approach=m->finish_move==33;
            if(wanted && (approach?distance>wanted:(distance>wanted+4 || distance<wanted-4)) && m->finish_wait<460) {
                int speed=distance>wanted?1:-1;
                // 22:7253 corrects the range via 6EF4. The double forward
                // in Fatality or Friendship selects run (63B7), not a normal walk.
                int move=speed<0?MOVE_BACK:(approach || m->one_button?MOVE_FORWARD:MOVE_RUN);
                if(winner->action!=move) action(winner,move);
            } else {
                m->effects[0].sequence=m->effects[1].sequence=0;
                m->chain=m->finish_age=0;
                if(!approach) action(m->finish_move==32?loser:winner,m->finish_move);
                else if(loser->action!=25) action(loser,25);
                if(m->finish_move<32) {
                    m->pose_fraction=(winner->frame[0]*16+2)%5;
                    // This tick also calls advance below. Give the first pose
                    // its full duration, including Rain's one-tick opening.
                    winner->left++;
                }
                m->finishing=2;
            }
        } else if(winner==&m->player || m->linked) {
            int dx=(loser->x-winner->x)/16;
            control(m,winner,keys,pressed,dx<0?-dx:dx);
            contact(winner,loser,m,winner);
            update_effect(winner,loser,&m->effects[winner==&m->cpu],m);
            if(m->finish_hits>=2) {
                m->finishing=0;
                m->impact=IMPACT_TICKS;
                return;
            }
        }
        if(m->finishing==1 && ++m->finish_wait<468) {
            int previous_x=winner->x,previous_y=winner->y;
            advance(winner);
            // At the stage boundary the camera moves the loser by the
            // unconsumed fraction of the backward step (22:6F21, 6F41).
            if(m->finish_move && winner->action==MOVE_BACK) {
                int edge=clamp(winner->x,previous_x<21*16?previous_x:21*16,
                                         previous_x>177*16?previous_x:177*16);
                loser->x=clamp(loser->x+edge-winner->x,8*16,192*16);
                winner->x=edge;
            }
            advance(loser);
            if(loser->action==MOVE_IDLE) action(loser,25);
            if(previous_y<155*16 && winner->y==155*16) face_pair(winner,loser,1);
            return;
        }
    }
    if(m->finishing==3) {
        advance(winner);
        fatality_victim(m,winner,loser);
        if(--m->finish_wait) return;
    } else if(m->finishing==2 && m->finish_move==33) {
        if(brutality(m,winner,loser)) return;
    } else if(m->finishing==2 && m->finish_move==32) {
        // Babality holds the victim's single pose through WINS. On the
        // cartridge DD stays at 32 from refresh 5918 until the scene ends.
        if(++m->finish_age<57) return;
    } else if(m->finishing==2) {
        struct Fighter *actor=winner;
        struct Fighter *effect=&m->effects[winner==&m->cpu];
        update_effect(winner,loser,effect,m);
        fatality_victim(m,winner,loser);
        // Carry fifths of a refresh across the actor's pose changes. Rounding
        // every 3-tick hold up to ten refreshes drifts during repeated poses.
        int step=actor->step;
        advance(actor);
        if(actor->action==m->finish_move && actor->step!=step) {
            int duration=actor->frame[0]*16+m->pose_fraction;
            actor->left=duration/5;
            m->pose_fraction=duration%5;
        }
        if(actor->action==m->finish_move) return;
        if(m->finish_move==30) {
            // Idle intervals between CB=30 and CB=27 in the bank 23 replay.
            static const uint8_t settle[]={1,0,1,1,32,68,49,63,43,0,0,23,1};
            m->finish_wait=settle[winner->cart_id];
            if(m->finish_wait) { m->finishing=3; return; }
        }
    }
    // A command still approaching its target at timeout never executed.
    if(m->finishing==1) { m->finish_move=0; defeat(loser); }
    m->finishing=0;
    m->over=1;
    winner->y=155*16;
    action(winner,27);
}
