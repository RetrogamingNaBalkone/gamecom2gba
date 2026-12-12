.syntax unified
.cpu arm7tdmi
.thumb
.section .text
@ SWI 6 returns signed quotient in r0. All unsigned callers operate on the round clock.
.global __aeabi_idiv
.global __aeabi_uidiv
.thumb_func
__aeabi_idiv:
.thumb_func
__aeabi_uidiv:
.global __aeabi_idivmod
.thumb_func
__aeabi_idivmod:
.global __aeabi_uidivmod
.thumb_func
__aeabi_uidivmod:
    swi 6
    bx lr

.global __aeabi_memclr4
.thumb_func
__aeabi_memclr4:
    movs r2,#0
1:
    cmp r1,#0
    beq 2f
    str r2,[r0]
    adds r0,#4
    subs r1,#4
    b 1b
2:
    bx lr
