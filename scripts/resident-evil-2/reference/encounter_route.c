#include "sys/gcsystem.h"
#include <stdio.h>
#include <fcntl.h>
#include <io.h>
static gcsystem_t machine;
int route_boot(const char *inner,const char *outer,const char *cart)
{
    gcsystem_init(&machine);
    if (gcsystem_load_internal(&machine,inner) || gcsystem_load_external(&machine,outer) ||
        gcsystem_load_cart(&machine,cart)) return 0;
    gcsystem_reset(&machine);
    return 1;
}
const uint8_t *route_input(unsigned n,unsigned a,unsigned b,unsigned c,int column,int row)
{
    gcbus_set_buttons(&machine.bus,a,b,c);
    for (int i=0;i<13;++i) gcbus_set_touch(&machine.bus,i,i==column?1u<<row:0);
    for (unsigned i=0;i<n;++i) {
        gcsystem_run_frame(&machine);
        if (machine.cpu.trapped) return 0;
    }
    return machine.bus.ram;
}
int main(int argc,char **argv)
{
    if (argc!=4 || !route_boot(argv[1],argv[2],argv[3])) return 1;
    _setmode(_fileno(stdout),_O_BINARY);
    unsigned n,a,b,c; int col,row;
    while (scanf("%u%x%x%x%d%d",&n,&a,&b,&c,&col,&row)==6) {
        const uint8_t *state=route_input(n,a,b,c,col,row);
        if (!state) return 2;
        fwrite(state,1,0x29c,stdout);
        fflush(stdout);
    }
    return 0;
}

