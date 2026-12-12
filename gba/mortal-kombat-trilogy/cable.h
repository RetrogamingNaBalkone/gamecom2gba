/* GBA multiplayer SIO. A simulation tick consumes one matching pair of
   sequence-tagged inputs in player order on both machines. */
enum { LINK_HELLO=0x4d4b, LINK_PICK=0x5000, LINK_KEYS=0x8000 };
struct Cable {
    int active, locked, sequence, missing, role, previous[2];
    unsigned received[2];
};
static void cable_open(struct Cable *c)
{
    c->active=1;
    c->missing=c->locked=c->sequence=c->previous[0]=c->previous[1]=0;
    MMIO16(0x04000134)=0;
    MMIO16(0x04000128)=0x6003;
    MMIO16(0x04000202)=128;
    MMIO16(0x0400012a)=LINK_HELLO;
}
static void cable_close(struct Cable *c)
{
    c->active=0;
    MMIO16(0x04000128)=0;
    MMIO16(0x04000202)=128;
}
static int cable_exchange(struct Cable *c,unsigned value)
{
    unsigned status=MMIO16(0x04000128);
    MMIO16(0x0400012a)=value;
    if((status&0x8c)==8) MMIO16(0x04000128)=status|128;
    unsigned start=MMIO16(0x04000108);
    // Timer 2 is shared with the simulation clock. Bound the wait to 2.7 ms.
    while(!(MMIO16(0x04000202)&128) || (MMIO16(0x04000128)&128)) {
        if(((MMIO16(0x04000108)-start)&65535)>44) { c->missing++; return 0; }
    }
    MMIO16(0x04000202)=128;
    status=MMIO16(0x04000128);
    c->received[0]=MMIO16(0x04000120);
    c->received[1]=MMIO16(0x04000122);
    if((status&64) || c->received[1]==65535 || c->received[0]==65535) { c->missing++; return 0; }
    c->role=(status>>4)&3;
    if(c->role>1) { c->missing++; return 0; }
    c->missing=0;
    return 1;
}
static int cable_inputs(struct Cable *c,int keys,int *first,int *pressed,int *second,int *edges)
{
    unsigned tag=LINK_KEYS|((c->sequence&15)<<10);
    if(!cable_exchange(c,tag|keys)) return 0;
    if((c->received[0]&0xfc00)!=tag || (c->received[1]&0xfc00)!=tag) return 0;
    *first=c->received[0]&1023;
    *second=c->received[1]&1023;
    *pressed=*first&~c->previous[0];
    *edges=*second&~c->previous[1];
    c->previous[0]=*first;
    c->previous[1]=*second;
    c->sequence++;
    return 1;
}
