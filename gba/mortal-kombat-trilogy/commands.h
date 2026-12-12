/* Each row follows the bank 22 handler selected at 7C2E + 2 * cartridge ID.
   The first sequence ends at F3=0F (action 29), the second at 8F (28). */
enum CommandKey { END, FWD, BACK, DUCK, DB, DF, NEUTRAL, PUNCH, HIGH, LOW, GUARD,
                  PUNCH_GUARD, BOTH_KICKS, PREV_GUARD, PREV_LOW, PREV_DOWN, HOLD_PUNCH };
static const uint8_t commands[13][2][8]={
    {{FWD,NEUTRAL,FWD,PUNCH_GUARD},{PREV_DOWN,DB,BACK,PUNCH}},
    {{BACK,FWD,NEUTRAL,FWD,PUNCH},{DUCK,FWD,FWD,PUNCH}},
    {{DUCK,DF,PREV_GUARD},{BACK,NEUTRAL,BACK,FWD}},
    {{BACK,FWD,LOW},{FWD,NEUTRAL,FWD,PUNCH_GUARD}},
    {{HOLD_PUNCH,NEUTRAL,PUNCH},{FWD,NEUTRAL,FWD,LOW}},
    {{DUCK,DF,PREV_LOW},{BACK,FWD,PUNCH}},
    {{BACK,NEUTRAL,BACK,BOTH_KICKS},{FWD,NEUTRAL,FWD,BOTH_KICKS}},
    {{FWD,NEUTRAL,FWD,LOW},{FWD,NEUTRAL,DUCK,DUCK,BACK,PUNCH}},
    {{DUCK,DB,GUARD},{DUCK,DF,PUNCH}},
    {{BACK,DUCK,LOW},{FWD,NEUTRAL,FWD,PUNCH}},
    {{DUCK,DF,FWD,GUARD},{DUCK,DF,FWD,PUNCH}},
    {{DUCK,DB,BACK,GUARD},{BACK,DUCK,BACK,HIGH}},
    {{FWD,NEUTRAL,FWD,PUNCH},{DUCK,DF,FWD,GUARD}}
};

static int special_input(struct Fighter *f,int keys)
{
    int forward=f->facing>0?RIGHT:LEFT, back=f->facing>0?LEFT:RIGHT;
    int direction=keys&(LEFT|RIGHT|UP|DOWN);
    int attacks=keys&(A|B|256|512);
    int match=0;
    for(int branch=0;branch<2;branch++) {
        const uint8_t *seq=commands[f->cart_id][branch];
        int step=f->command_step[branch];
        if(f->deadline[branch] && !--f->deadline[branch]) step=0;
        int valid=0;
        switch(seq[step]) {
        case FWD: valid=direction==forward; break;
        case BACK: valid=direction==back; break;
        case DUCK: valid=direction==DOWN && !(attacks&A); break;
        case DB: valid=direction==(DOWN|back); break;
        case DF: valid=direction==(DOWN|forward); break;
        case NEUTRAL: valid=!direction && !attacks; break;
        case PUNCH: valid=!direction && (attacks&A); break;
        case GUARD: valid=(attacks&~A)==512; break;
        case HIGH: valid=(attacks&~A)==B; break;
        case LOW: valid=(attacks&~A)==256; break;
        case PUNCH_GUARD: valid=!direction && attacks==(A|512); break;
        case BOTH_KICKS: valid=(attacks&~A)==(B|256); break;
        case PREV_DOWN: valid=(f->prior_keys&(UP|DOWN|LEFT|RIGHT|A))==DOWN; break;
        case PREV_GUARD: valid=(f->prior_keys&(512|256|B))==512; break;
        case PREV_LOW: valid=(f->prior_keys&(512|256|B))==256; break;
        case HOLD_PUNCH: valid=f->held_punch>=17 && keys==A; break;
        }
        if(valid) {
            f->deadline[branch]=f->cart_id==4?28:15;
            if(seq[++step]==END) { match=29-branch; step=0; }
        }
        f->command_step[branch]=step;
    }
    f->prior_keys=keys;
    f->held_punch=keys==A?clamp(f->held_punch+1,0,17):0;
    if(match) f->command_step[0]=f->command_step[1]=0;
    return match;
}
