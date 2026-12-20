@ Immediately after the GBA header. Filled by Palette.WriteBank.
.global palette_bank
palette_bank:
    .space 4 + 11 * 8
