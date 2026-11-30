ENTRY(_start)
SECTIONS {
    . = 0x08000000;
    .text : {
        *(.text.start) *(.text .text.*) *(.rodata .rodata.*)
        . = ALIGN(4);
    }
    .iwram_code 0x03004000 : AT(ALIGN(LOADADDR(.text) + SIZEOF(.text), 4)) {
        __audio_iwram_start = .;
        *(.iwram.code)
        . = ALIGN(4);
        __audio_iwram_end = .;
    }
    __audio_iwram_load = LOADADDR(.iwram_code);
    assets = LOADADDR(.iwram_code) + SIZEOF(.iwram_code);
    /* Code ends by 03007400; the main stack starts at 03007E00.
     * start.S fills the gap with a watermark checked by performance.py. */
    ASSERT(SIZEOF(.iwram_code) <= 13K, "Sonic Jam hot code leaves too little stack")
    /* start.S does not copy initialised data; such a section would also
     * shift the converter's assets that follow the runtime. */
    .data : { *(.data .data.*) }
    ASSERT(SIZEOF(.data) == 0, "Sonic Jam statics must not be initialised (no .data copy)")
    .ewram 0x02000000 (NOLOAD) : AT(0x02000000) {
        __bss_start = .;
        *(.ewram .ewram.* .bss .bss.* COMMON)
        . = ALIGN(4);
        __bss_end = .;
    }
    ASSERT(SIZEOF(.ewram) <= 256K, "Sonic Jam work RAM exceeds EWRAM")
    .iwram 0x03000000 (NOLOAD) : AT(0x03000000) {
        __iwram_start = .;
        *(.iwram .iwram.*)
        . = ALIGN(4);
        __iwram_end = .;
    }
    /* The stack grows down from 03007E00. */
    ASSERT(SIZEOF(.iwram) <= 16K, "Sonic Jam IWRAM data leaves too little stack")
    /DISCARD/ : { *(.ARM.attributes) *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
