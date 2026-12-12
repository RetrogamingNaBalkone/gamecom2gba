struct Menu {
    int main, search, option, panel, row, sample, countdown, secret, code, stamp;
    int value[8];
};

static void setup_overlay(void)
{
    volatile uint16_t *map=(volatile uint16_t *)0x0600f000;
    for(int y=0;y<20;y++) for(int x=0;x<30;x++) map[y*32+x]=96+y*30+x;
    MMIO16(0x04000008)=(31<<8)|2;
    MMIO16(0x0400000a)=(30<<8)|(2<<2);
}
static void erase_overlay(void)
{
    volatile uint32_t *dma=(volatile uint32_t *)0x040000d4;
    volatile uint32_t zero=0;
    dma[0]=(uintptr_t)&zero;
    dma[1]=0x06008c00;
    dma[2]=0x85000000|(SCREEN_BYTES/4);
}
static void dot(int x,int y,int shade)
{
    unsigned tile=(y/8)*30+x/8;
    volatile uint16_t *row=overlay_pixels+tile*16+(y&7)*2+(x&7)/4;
    unsigned shift=4*(x&3);
    *row=(*row&~(15u<<shift))|(shade<<shift);
}
static void outline(int x,int y,int w,int h)
{
    for(int i=0;i<w;i++) { dot(x+i,y,4); dot(x+i,y+h-1,4); }
    for(int i=0;i<h;i++) { dot(x,y+i,4); dot(x+w-1,y+i,4); }
}
static void text_at(int x,int y,const char *label)
{
    const uint8_t *font=directories()-26*64;
    for(;*label;label++,x+=8) {
        if(*label<'A' || *label>'Z') continue;
        const uint8_t *glyph=font+(*label-'A')*64;
        for(int v=0;v<9;v++) for(int u=0;u<8;u++) {
            int shade=(glyph[4*v+u/2]>>((u&1)*4))&15;
            if(shade) dot(x+u,y+v,shade);
        }
    }
}
static void number_at(int x,int y,int digit)
{
    const uint8_t *glyph=directories()-26*64-13*1024-1280+128*digit;
    for(int v=0;v<12;v++) for(int u=0;u<12;u++) {
        int pos=(v/8*2+u/8)*32+4*(v&7)+(u&7)/2;
        int shade=(glyph[pos]>>((u&1)*4))&15;
        if(shade) dot(x+u,y+v,shade);
    }
}
static int options_input(struct Menu *m,int scene,int pressed)
{
    if(scene==OPTIONS) {
        const int sequence[4]={UP,512,256,B};
        if(pressed) {
            if(pressed&sequence[m->code]) {
                if(++m->code==4) { m->secret=1; m->code=0; }
            } else m->code=0;
        }
        if((pressed&RIGHT) && m->option<3) {
            m->option++; if(!m->secret && m->option==2) m->option++;
        }
        if((pressed&LEFT) && m->option>0) {
            m->option--; if(!m->secret && m->option==2) m->option--;
        }
        if(pressed&A) {
            if(m->option==3) return MENU;
            m->panel=m->option; m->row=0;
            if(m->panel==1) m->sample=1;
            return PANEL;
        }
        if((pressed&B) && !m->secret && !m->code) return MENU;
    } else {
        int rows=m->panel==0?6:m->panel==1?2:4;
        if((pressed&UP) && m->row>0) m->row--;
        if((pressed&DOWN) && m->row+1<rows) m->row++;
        if(pressed&(RIGHT|LEFT)) {
            int dir=(pressed&RIGHT)?1:-1;
            if(m->row<rows-1) {
                if(m->panel==1) {
                    m->sample=clamp(m->sample+dir,1,9);
                } else {
                    int i=m->row+(m->panel==2?5:0);
                    m->value[i]=(m->value[i]+dir)&(i==0?3:1);
                }
            }
        }
        if(pressed&A) {
            if(m->panel==1 && m->row==0) sound(m->sample);
            else return OPTIONS;
        }
        if(pressed&B) return OPTIONS;
    }
    return scene;
}
// Four successive DMA widths from the cartridge, including the last pixel.
static int banner_width(const struct Match *fight)
{
    static const uint8_t widths[4][4]={
        {21,41,61,81}, {50,100,150,197}, {43,83,113,153}, {40,80,110,151}
    };
    int age=result_age(fight);
    if(!fight->over || !fight->finish_move || age<2) return 0;
    int period=fight->finish_move==31?12:fight->finish_move==32?15:16;
    return widths[fight->finish_move-30][clamp((age-2)/period,0,3)];
}

static void paint_banner(const struct Match *fight)
{
    static const uint8_t left[]={80,20,45,45};
    int width=banner_width(fight);
    if(!width) return;
    int i=fight->finish_move-30;
    const uint8_t *base=directories();
    const uint8_t *tiles=base+word(base+4)-(4-i)*4*30*32;
    for(int y=0;y<32;y++) for(int x=left[i];x<left[i]+width;x++) {
        int pixel=tiles[(y/8*30+x/8)*32+y%8*4+x%8/2]>>((x&1)*4)&15;
        if(pixel) dot(x,48+y,pixel);
    }
}

static int meter_pixels(const struct Fighter *f)
{
    return clamp(f->meter,0,70)*20/70;
}
static int overlay_stamp(const struct Menu *m,int scene,const struct Match *fight)
{
    if(scene==KONTINUE) return m->countdown;
    if(scene==ARENA) return (banner_width(fight)<<20)+(fight->round<<18)+(meter_pixels(&fight->player)<<13)+
        (meter_pixels(&fight->cpu)<<8)+(fight->player.hp<15)*128+(fight->cpu.hp<15)*64+
        fight->paused*16+(fight->finishing?4+fight->finishing:fight->over?3:
        fight->frames<90?0:fight->frames<150?1:2);
    int h=m->main+4*(m->search!=0)+8*m->option+32*m->row+256*m->sample;
    for(int i=0;i<8;i++) h=h*2+m->value[i];
    return h;
}
// A meter or DANGER change only affects the top five tile rows, unless
// AGGRESSOR appears or disappears near the bottom of the LCD.
static int overlay_bytes(int previous,int next)
{
    if((previous^next)&~0x3ffc0) return SCREEN_BYTES;
    for(int shift=8;shift<=13;shift+=5)
        if((((previous>>shift)&31)==20)!=(((next>>shift)&31)==20)) return SCREEN_BYTES;
    return 5*30*32;
}
static void paint_overlay(const struct Menu *m,int scene,const struct Match *fight,int bytes)
{
    if(scene==ARENA) upload(assets+32+ARENA*SCREEN_BYTES,(uintptr_t)fight_overlay,bytes);
    else erase_overlay();
    if(scene==MENU) {
        if(m->search) {
            text_at(79,69,"LINK PLAY");
            text_at(87,85,"WAITING");
        } else outline(37+59*m->main,50,47,57);
    } else if(scene==OPTIONS) {
        static const char *const labels[]={"GAME KONFIGURE","SOUND TEST","SECRET OPTIONS","KOMBAT"};
        outline(27+50*m->option,7,42,44);
        text_at(64,100,labels[m->option]);
    } else if(scene==PANEL) {
        static const char *const labels[]={"DIFFICULTY","BLOOD","TIMER","AGGRESSOR","SELECT SCREEN",
            "ONE BUTTON","INSTANT AGGRESSOR","LOW DAMAGE"};
        static const char *const difficulty[]={"VERY EASY","EASY","MEDIUM","HARD"};
        if(m->panel==1) {
            text_at(80,24,"SOUND TEST"); text_at(28,66,"SOUND NUMBER");
            number_at(152,64,m->sample);
            text_at(28,97,"EXIT"); outline(27,63+31*m->row,154,16);
        } else {
            int first=m->panel==0?0:5, count=m->panel==0?5:3;
            for(int i=0;i<count;i++) {
                int k=first+i;
                text_at(28,40+15*i,labels[k]);
                const char *value=k==0?difficulty[m->value[0]]:
                    k==4?(m->value[k]?"FAST":"ON"):m->value[k]?"ON":"OFF";
                int length=0; while(value[length]) length++;
                text_at(196-8*length,40+15*i,value);
            }
            text_at(100,145,"EXIT");
            outline(m->row==count?97:26,m->row==count?143:38+15*m->row,
                    m->row==count?38:174,13);
        }
    } else if(scene==KONTINUE) {
        text_at(36,100,"PLAYER"); number_at(92,99,1);
        text_at(26,110,"PRESS A KEY"); text_at(34,120,"TO KONTINUE");
        number_at(64,130,m->countdown);
    } else if(scene==GAME_OVER) {
        text_at(84,74,"GAME OVER");
    } else if(scene==ARENA) {
        number_at(64,3,fight->wins);
        number_at(202,3,fight->losses);
        for(int side=0;side<2;side++) {
            const struct Fighter *f=side?&fight->cpu:&fight->player;
            int x=side?194:26;
            if(fight->aggressor) {
                outline(x,24,22,8);
                int fill=meter_pixels(f);
                for(int j=0;j<20;j++) for(int y=26;y<30;y++)
                    dot(x+1+j,y,(side?19-j:j)<fill?4:3);
                if(bytes==SCREEN_BYTES && !fight->over && !fight->finishing && f->meter>=70) text_at(side?133:27,137,"AGGRESSOR");
            }
            if(!fight->over && f->hp>0 && f->hp<15) text_at(side?162:53,27,"DANGER");
        }
        if(bytes!=SCREEN_BYTES) return;
        if(fight->paused) text_at(96,60,"PAUSED");
        else if(fight->finishing==1) {
            int id=(fight->wins>=2?fight->cpu.cart_id:fight->player.cart_id);
            text_at(80,60,id==0 || id==4 || id==5?"FINISH HER":"FINISH HIM");
        }
        else if(fight->over) {
            static const char *const names[]={"KITANA","RAIN","RAYDEN","REPTILE","MILEENA","JADE",
                "CYRAX","SEKTOR","NIGHT WOLF","MOTARO","SHAO KHAN","ERMAC","NOOB SAIBOT"};
            const struct Fighter *winner=fight->player.hp>=fight->cpu.hp?&fight->player:&fight->cpu;
            const char *name=names[winner->cart_id];
            int len=0; while(name[len]) len++;
            int x=120-4*(len+5);
            text_at(x,35,name); text_at(x+(len+1)*8,35,"WINS");
            paint_banner(fight);
        }
        else if(fight->frames<90) {
            text_at(83,50,"ROUND"); number_at(145,48,fight->round);
        } else if(fight->frames<150) text_at(99,51,"FIGHT");
    }
}
