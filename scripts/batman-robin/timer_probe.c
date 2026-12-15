#include "cart_timer.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)

static unsigned test(void) {
    CartTimer t = cart_timer_init(255,2);
    CHECK(!cart_timer_advance(&t,CART_NORMAL-1,1));
    CHECK(t.value==255 && t.b4==2 && t.elapsed==CART_NORMAL-1);
    CHECK(!cart_timer_advance(&t,1,1));
    CHECK(t.value==0 && t.b4==1 && t.elapsed==0);
    CHECK(cart_timer_advance(&t,CART_NORMAL,1)==1);
    CHECK(t.value==1 && t.b4==10);
    for (unsigned flags=0; flags<256; ++flags) {
        t.flags = flags;
        unsigned old = t.value, b4 = t.b4;
        unsigned step = !(flags&0x90);
        CHECK(cart_timer_advance(&t,CART_NORMAL,1)==(step && b4==1));
        CHECK(t.value==(uint8_t)(old+step) && t.b4==(b4==step ? 10 : b4-step));
    }
    t = cart_timer_init(183,10);
    cart_timer_mode(&t,CART_PCM);
    unsigned total = 0;
    for (unsigned i=1; i<=5840; ++i) {
        total += cart_timer_advance(&t,3*CART_PCM-1,1);
        CHECK(t.ac==1 && t.elapsed==207);
        total += cart_timer_advance(&t,1,1);
        CHECK(t.ac==3 && !t.elapsed);
        if (i==39) CHECK(t.ad==1 && t.value==183 && t.b4==10);
        if (i==40) CHECK(t.ad==40 && t.value==184 && t.b4==9);
    }
    CHECK(t.value==73 && t.ad==40 && t.b4==4 && total==14);
    t.flags = 0x10;
    CHECK(!cart_timer_advance(&t,120*CART_PCM,1));
    CHECK(t.ad==40 && t.b4==4 && t.value==73);
    t.flags = 0;
    cart_timer_mode(&t,CART_WAVE);
    CHECK(!cart_timer_advance(&t,3*CART_WAVE+77,0));
    CHECK(t.elapsed==77 && t.b4==4 && t.value==73);
    CHECK(cart_timer_advance(&t,4*CART_WAVE-77,1)==1);
    CHECK(!t.elapsed && t.value==77 && t.b4==10);
    cart_timer_bios_pcm(&t);
    CHECK(!cart_timer_advance(&t,117*3*CART_PCM,1));
    CHECK(t.ad==1 && t.value==77);
    CHECK(!cart_timer_advance(&t,3*CART_PCM,1));
    CHECK(t.ad==40 && t.b4==9 && t.value==78);
    cart_timer_bios_restore(&t);
    CHECK(t.b4==10 && t.value==78 && t.period==CART_NORMAL);
    return 0x600d;
}

void play(void) {
    *(volatile unsigned *)0x03000000 = test();
    for (;;) {}
}
