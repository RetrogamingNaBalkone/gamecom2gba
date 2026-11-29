ENTRY(_start)
SECTIONS {
    . = 0x08000000;
    .text : {
        *(.text.start) *(.text .text.*) *(.rodata .rodata.*)
        . = ALIGN(4);
        assets = .;
    }
    /* start.S does not copy initialised data; such a section would also
     * shift the converter's assets that follow the runtime. */
    .data : { *(.data .data.*) }
    ASSERT(SIZEOF(.data) == 0, "Sonic Jam statics must not be initialised (no .data copy)")
    .ewram 0x02000000 (NOLOAD) : {
        __bss_start = .;
        *(.ewram .ewram.* .bss .bss.* COMMON)
        . = ALIGN(4);
        __bss_end = .;
    }
    ASSERT(SIZEOF(.ewram) <= 256K, "Sonic Jam work RAM exceeds EWRAM")
    .iwram 0x03000000 (NOLOAD) : {
        __iwram_start = .;
        *(.iwram .iwram.*)
        . = ALIGN(4);
        __iwram_end = .;
    }
    /* The stack grows down from 03007E00. */
    ASSERT(SIZEOF(.iwram) <= 16K, "Sonic Jam IWRAM data leaves too little stack")
    /DISCARD/ : { *(.ARM.attributes) *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
