ENTRY(_start)
SECTIONS {
    . = 0x08000000;
    .text : {
        *(.text.start) *(EXCLUDE_FILE(*sm8500.o *gamecom.o *pcm_isr.o) .text EXCLUDE_FILE(*sm8500.o *gamecom.o *pcm_isr.o) .text.*) *(.romcode .rodata .rodata.*)
        . = ALIGN(4);
    }
    .iwram 0x03000000 : AT(ADDR(.text) + SIZEOF(.text)) {
        __iwram_start = .;
        *(.iwram .iwram.*) *sm8500.o(.text .text.*) *gamecom.o(.text .text.*) *pcm_isr.o(.text .text.*) *(.data .data.*)
        . = ALIGN(4);
        __iwram_end = .;
    }
    __iwram_load = LOADADDR(.iwram);
    assets = __iwram_load + SIZEOF(.iwram);
    .iwram_scratch (NOLOAD) : AT(assets) {
        *(.iwram_scratch)
        . = ALIGN(4);
        __iwram_scratch_end = .;
    }
    .ewram 0x02000000 (NOLOAD) : {
        __bss_start = .;
        *(.ewram .ewram.* .bss .bss.* COMMON)
        . = ALIGN(4);
        __bss_end = .;
    }
    .ewram_scratch (NOLOAD) : {
        *(.ewram_scratch)
        . = ALIGN(4);
    }
    ASSERT(SIZEOF(.ewram) + SIZEOF(.ewram_scratch) <= 256K, "work RAM exceeds EWRAM")
    /* Stack starts at 0x03007e00, leaving at least 2.5 KiB below it. */
    ASSERT(__iwram_scratch_end <= 0x03007400, "IWRAM code and scratch exceed 29 KiB")
    /DISCARD/ : { *(.ARM.attributes) *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
