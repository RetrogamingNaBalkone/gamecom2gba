.syntax unified
.cpu arm7tdmi
.arm
.section .text.start,"ax"
.global _start
_start:
    b boot
    .space 188
#include "../palette.inc"
.asciz "SRAM_V113"
.balign 4
boot:
    ldr sp, =0x03007e00
    mov r0, #0x04000000
    mov r1, #0x80
    strh r1, [r0]
    ldr r0, =0x04000204         @ WAITCNT: ROM 3/1 wait states with prefetch
    ldr r1, =0x4317
    strh r1, [r0]
    ldr r0, =__bss_start
    ldr r1, =__bss_end
    mov r2, #0
clear_bss:
    cmp r0, r1
    strlo r2, [r0], #4
    blo clear_bss
    ldr r0, =__iwram_start
    ldr r1, =__iwram_end
clear_iwram:
    cmp r0, r1
    strlo r2, [r0], #4
    blo clear_iwram
    ldr r0, =__audio_iwram_load
    ldr r1, =__audio_iwram_start
    ldr r2, =__audio_iwram_end
copy_audio:
    cmp r1, r2
    ldrlo r3, [r0], #4
    strlo r3, [r1], #4
    blo copy_audio
    ldr r0, =__audio_iwram_end
    ldr r1, =0x03007e00
    ldr r2, =0x5354414b
stack_watermark:
    cmp r0, r1
    strlo r2, [r0], #4
    blo stack_watermark
    ldr r1, =play
    bx r1
.ltorg
.balign 4

.section .rodata
.asciz "SONIC_JAM_GC"

@ ARM EABI unsigned quotient (r0) and remainder (r1) for freestanding C.
.section .iwram.code,"ax"
.arm
.global __aeabi_uidiv
.global __aeabi_uidivmod
__aeabi_uidiv:
__aeabi_uidivmod:
    mov r2, r0
    mov r0, #0
    mov r3, #1
    cmp r1, #0
    beq div_done
div_align:
    cmp r1, r2, lsr #1
    movls r1, r1, lsl #1
    movls r3, r3, lsl #1
    bls div_align
div_bit:
    cmp r2, r1
    subhs r2, r2, r1
    orrhs r0, r0, r3
    mov r1, r1, lsr #1
    movs r3, r3, lsr #1
    bne div_bit
div_done:
    mov r1, r2
    bx lr

@ Signed quotient (r0) and remainder (r1), rounding toward zero.
.global __aeabi_idiv
.global __aeabi_idivmod
__aeabi_idiv:
__aeabi_idivmod:
    push {r4, r5, lr}
    eor r4, r0, r1
    mov r5, r0
    cmp r0, #0
    rsblt r0, r0, #0
    cmp r1, #0
    rsblt r1, r1, #0
    bl __aeabi_uidivmod
    cmp r4, #0
    rsblt r0, r0, #0
    cmp r5, #0
    rsblt r1, r1, #0
    pop {r4, r5, lr}
    bx lr
