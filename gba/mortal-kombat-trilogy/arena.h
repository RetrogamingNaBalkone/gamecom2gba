/* Each camera exposes at most 26 eight-pixel strips. A 28-strip tile cache
   per BG leaves room for the stationary bezel, HUD and menu overlay. */
struct Arena {
    const uint8_t *base, *columns[2];
    int width[2], camera, previous[2];
};
static void arena_init(struct Arena *a,int stage)
{
    a->base=directories()+word(directories()+8);
    for(int layer=0;layer<2;layer++) {
        const uint8_t *record=a->base+16*stage+8*layer;
        a->width[layer]=word(record);
        a->columns[layer]=a->base+word(record+4);
        a->previous[layer]=-32;
    }
    a->camera=(a->width[1]-200)/2;
    MMIO16(0x04000008)=(31<<8)|3;
    MMIO16(0x0400000c)=(29<<8)|(1<<2)|2;
}
static void arena_draw(struct Arena *a)
{
    for(int layer=0;layer<2;layer++) {
        int position=layer?a->camera:(a->camera*(a->width[0]-200)+(a->width[1]-200)/2)/(a->width[1]-200);
        int start=position/8;
        MMIO16(layer?0x04000018:0x04000010)=(position-20)&255;
        int previous=a->previous[layer];
        if(start==previous) continue;
        volatile uint16_t *map=(volatile uint16_t *)(layer?0x0600e800:0x0600f800);
        for(int col=start;col<=start+25 && col*8<a->width[layer];col++) {
            if(col>=previous && col<=previous+25) continue;
            unsigned tile=(col%28)*20+(layer?48:0);
            unsigned address=(layer?0x06004000:0x06000000)+tile*32;
            upload(a->base+word(a->columns[layer]+col*4),address,640);
            for(int y=0;y<20;y++) map[y*32+(col&31)]=tile+y;
        }
        a->previous[layer]=start;
    }
}
// Action 26 can extend up to 72 pixels behind the standing origin.
// Frame the full body during the fall, even at a hard camera stop.
static void frame_defeat(struct Arena *a,struct Match *m)
{
    struct Fighter *loser=m->player.action==MOVE_DEFEAT?&m->player:&m->cpu;
    if(loser->action!=MOVE_DEFEAT) return;
    struct Fighter *winner=loser==&m->player?&m->cpu:&m->player;
    const uint8_t *pose=loser->frame;
    for(int i=loser->step+1;i<loser->sequence[0];i++) pose+=16+4*pose[5];
    int shift=0;
    for(int part=0;part<2;part++) {
        const uint8_t *box=pose+7+4*part;
        int x=(int8_t)box[0],w=box[2];
        int left=(loser->x>>4)+(loser->facing>0?x:-x-w);
        shift=clamp(shift,2-left,198-left-w);
    }
    if(!shift) return;
    // Shao Khan has a single pose, already prone.
    if(loser->sequence[0]>1) shift=clamp(shift,-2,2);
    loser->x+=shift*16;
    winner->x=clamp(winner->x+shift*16,20*16,180*16);
    a->camera=clamp(a->camera-shift,0,a->width[1]-200);
}
static void arena_follow(struct Arena *a,struct Match *m)
{
    int left=m->player.x<m->cpu.x?m->player.x:m->cpu.x;
    int right=m->player.x+m->cpu.x-left;
    int delta=0;
    if(left<20*16 && right<176*16) delta=-1;
    if(right>180*16 && left>24*16) delta=1;
    int next=clamp(a->camera+delta,0,a->width[1]-200);
    int shift=(a->camera-next)*16;
    m->player.x+=shift;
    m->cpu.x+=shift;
    for(int i=0;i<2;i++) if(m->effects[i].sequence) m->effects[i].x+=shift;
    a->camera=next;
    m->left_wall=next==0;
    m->right_wall=next==a->width[1]-200;
}
static void menu_background(void)
{
    MMIO16(0x04000008)=(31<<8)|2;
    MMIO16(0x04000010)=0;
    volatile uint16_t *map=(volatile uint16_t *)0x0600f800;
    for(int y=0;y<20;y++) for(int x=0;x<30;x++) map[y*32+x]=y*30+x;
}
