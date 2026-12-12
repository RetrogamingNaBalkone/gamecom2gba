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
