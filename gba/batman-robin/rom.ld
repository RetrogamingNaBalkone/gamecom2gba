ENTRY(_start)
SECTIONS {
    . = 0x08000000;
    .text : {
        *(.text.start) *(.text .text.*) *(.rodata .rodata.*)
        . = ALIGN(4);
    }
    .draw 0x03000000 : AT(LOADADDR(.text) + SIZEOF(.text)) {
        *(.iwram.draw)
        . = ALIGN(4);
    }
    draw_source = LOADADDR(.draw);
    assets = LOADADDR(.draw) + SIZEOF(.draw);
    .cache (NOLOAD) : { *(.iwram.cache) }
    ASSERT(SIZEOF(.draw) > 0 && SIZEOF(.draw) + SIZEOF(.cache) <= 8K, "Check sprite code and stack placement")
    .ewram 0x02000000 (NOLOAD) : { *(.ewram.sound) *(.ewram) }
    .data : { *(.data .data.*) }
    ASSERT(SIZEOF(.data) == 0, "Startup does not copy initialized data")
    /DISCARD/ : { *(.ARM.attributes) *(.ARM.exidx*) *(.ARM.extab*) *(.comment) }
}
