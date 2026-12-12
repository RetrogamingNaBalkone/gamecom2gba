/* Trace banked cartridge code, cartridge reads and blits on the original. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
#include "sys/gcsystem.h"
#include "sys/ppu.h"

static gcsystem_t machine;
static unsigned frame;
static unsigned phase;
static unsigned last_pc, last_bank, last_sp, dma_pc, dma_bank;
static unsigned game_updates;
static FILE *functions, *dma, *sound, *events, *updates, *trace;
static unsigned trace_update;
static uint8_t coverage[4][GC_CART_SIZE];
static uint8_t called[4][GC_CART_SIZE];
static uint8_t reads[GC_CART_SIZE];
static unsigned last_opcode;

static unsigned mapped_bank(unsigned pc) {
    const uint8_t *r = machine.bus.ram;
    if (pc >= 0x2000 && pc < 0xa000) {
        unsigned bank = r[0x25 + ((pc - 0x2000) >> 13)];
        if (bank < 0x20 || (r[0x17] & 0xc0) == 0x40) return bank;
    }
    return 0x100;
}

static unsigned offset(unsigned bank, unsigned address) {
    return (bank << 13) | (address & 0x1fff);
}

void capture_pc(uint16_t pc, int interrupt_cycles) {
    unsigned bank = mapped_bank(pc);
    const uint8_t *r = machine.bus.ram;
    const uint8_t *regs = machine.cpu.reg + (machine.cpu.ps0 & 0xf8);
    if (bank == 0x23 && pc == 0x6053) {
        /* The state after the previous level update, before the next one. */
        if (updates) {
            fprintf(updates, "%u,%u,", frame, game_updates);
            for (int j = 0; j < 0x400; ++j) fprintf(updates, "%02x", r[j]);
            fputc('\n', updates);
        }
        ++game_updates;
        /* The traced update starts with the external RAM E000-FFFF. */
        if (trace && game_updates == trace_update) {
            fputs("ext ", trace);
            for (int j = 0xe000; j < 0x10000; ++j) fprintf(trace, "%02x", r[j]);
            fputc('\n', trace);
        }
    }
    if (bank == 0x20 && pc == 0x488a)
        fprintf(events, "%u,effect,%02x\n", frame, regs[5]);
    if (bank == 0x20 && pc == 0x5f02)
        fprintf(events, "%u,music,%02x\n", frame, r[0xc7]);
    if (bank == 0x20 && pc == 0x4020)
        fprintf(events, "%u,entry,%02x\n", frame, regs[2]);
    if (bank == 0x29 && pc == 0x69fe)
        fprintf(events, "%u,stage-init,%02x\n", frame, r[0xde]);
    /* CAPTURE_TRACE_UPDATE=n and CAPTURE_TRACE=path list the cartridge
       instruction addresses of level update n, with RAM 00F0-00FF, after
       a line "ext" with the external RAM E000-FFFF at its start. */
    if (trace && game_updates == trace_update && bank >= 0x20 && bank < 0x100) {
        fprintf(trace, "%02x:%04x ", bank, pc);
        for (int j = 0xf0; j < 0x100; ++j) fprintf(trace, "%02x", r[j]);
        fputc('\n', trace);
    }
    if (bank >= 0x20 && bank < 0x100) {
        unsigned win = (pc - 0x2000) >> 13;
        unsigned off = offset(bank, pc);
        coverage[win][off] = 1;
        /* The previous opcode may have been interrupted before its target ran.
           A directly encoded target must also match the actual next PC. */
        int direct = last_opcode == 0x49 && last_bank >= 0x20 &&
            last_bank < 0x100 && (last_pc & 0x1fff) < 0x1ffe;
        if (direct) {
            const uint8_t *p = machine.bus.cart + offset(last_bank, last_pc);
            direct = pc == ((unsigned)p[1] << 8 | p[2]);
        }
        int indirect = last_opcode == 0x3f &&
            (uint16_t)(last_sp - 2) == machine.cpu.sp;
        if (!interrupt_cycles && (direct || indirect || (bank == 0x20 && pc == 0x4020)) &&
            !called[win][off]) {
            called[win][off] = 1;
            fprintf(functions, "%u,%02x,%04x,%02x,%04x\n", frame, last_bank, last_pc, bank, pc);
        }
    }
    last_bank = bank;
    last_pc = pc;
    last_sp = machine.cpu.sp;
    last_opcode = gcbus_read(&machine.bus, pc);
}

static uint8_t read_bus(void *ctx, uint16_t address) {
    unsigned bank = mapped_bank(address);
    if (bank >= 0x20 && bank < 0x100) reads[offset(bank, address)] = 1;
    return gcbus_read(ctx, address);
}

static void write_bus(void *ctx, uint16_t address, uint8_t val) {
    if (address == 0x34) {
        dma_pc = last_pc;
        dma_bank = last_bank;
    }
    if ((address >= 0x40 && address < 0x50) ||
        (address >= 0x60 && address < 0x80)) {
        /* Log initial sound writes at each tape step and summarize all frames separately. */
        if (sound && frame - phase <= 6)
            fprintf(sound, "%u,%d,%02x,%04x,%02x,%02x\n", frame, machine.bus.cur_cycle,
                    last_bank, last_pc, address, val);
    }
    gcbus_write(ctx, address, val);
}

void capture_dma_begin(void) {
    if (!dma) return;
    /* Bound detailed DMA traces to the episode under investigation. */
    const char *first = getenv("CAPTURE_DMA_FROM"), *last = getenv("CAPTURE_DMA_TO");
    if ((first && frame < (unsigned)atoi(first)) || (last && frame > (unsigned)atoi(last))) return;
    const uint8_t *r = machine.bus.ram;
    fprintf(dma, "%u,%d,%02x,%04x", frame, machine.bus.cur_cycle, dma_bank, dma_pc);
    for (int i = 0x34; i <= 0x3d; ++i) fprintf(dma, ",%02x", r[i]);
    fputc('\n', dma);
}

static int write_binary(const char *path, const void *data, size_t size) {
    if (!strcmp(path, "-")) return 1;
    FILE *file = fopen(path, "wb");
    if (!file) return 0;
    size_t written = fwrite(data, 1, size, file);
    return fclose(file) == 0 && written == size;
}

int main(int argc, char **argv) {
    if (argc != 12) return 2;
#ifdef _WIN32
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    gcsystem_init(&machine);
    if (gcsystem_load_internal(&machine, argv[1]) ||
        gcsystem_load_external(&machine, argv[2]) ||
        gcsystem_load_cart(&machine, argv[3])) return 1;
    gcsystem_reset(&machine);
    machine.cpu.rd = read_bus;
    machine.cpu.wr = write_bus;
    functions = fopen(argv[6], "w");
    int record_state = strcmp(argv[7], "-") != 0;
    int record_dma = strcmp(argv[8], "-") != 0;
    FILE *state = record_state ? fopen(argv[7], "w") : NULL;
    dma = record_dma ? fopen(argv[8], "w") : NULL;
    int record_sound = strcmp(argv[9], "-") != 0;
    int record_updates = strcmp(argv[11], "-") != 0;
    sound = record_sound ? fopen(argv[9], "w") : NULL;
    events = fopen(argv[10], "w");
    updates = record_updates ? fopen(argv[11], "w") : NULL;
    if (getenv("CAPTURE_TRACE") && getenv("CAPTURE_TRACE_UPDATE")) {
        trace = fopen(getenv("CAPTURE_TRACE"), "w");
        trace_update = (unsigned)atoi(getenv("CAPTURE_TRACE_UPDATE"));
    }
    if (!functions || (record_state && !state) || (record_dma && !dma) ||
        (record_sound && !sound) || !events || (record_updates && !updates)) return 1;
    if (updates) fprintf(updates, "frame,updates,ram_0000_03ff\n");
    fprintf(functions, "frame,from_bank,from_pc,bank,pc\n");
    if (state) fprintf(state, "frame,bank,pc,mmu1,mmu2,mmu3,mmu4,dac,wave,updates,ram_00c0_00ff,ram_0200_02ff,ram_0300_03ff\n");
    if (dma) fprintf(dma, "frame,cycle,bank,pc,dmc,sx,sy,w_minus_1,h_minus_1,dx,dy,pal,dmbr,dmvp\n");
    if (sound) fprintf(sound, "frame,cycle,bank,pc,register,value\n");
    fprintf(events, "frame,event,id\n");
    int duration, column, row, fields;
    unsigned p0, p1, p2;
    while ((fields = scanf("%d%x%x%x%d%d", &duration, &p0, &p1, &p2, &column, &row)) == 6) {
        int observe = duration > 0;
        if (!observe) duration = -duration;
        if (duration <= 0 || column < -1 || column >= 13 || row < 0 || row >= 10) return 2;
        gcbus_set_buttons(&machine.bus, p0, p1, p2);
        for (int c = 0; c < 13; ++c)
            gcbus_set_touch(&machine.bus, c, c == column ? 1u << row : 0);
        phase = frame;
        for (int i = 0; i < duration; ++i) {
            ++frame;
            gcsystem_run_frame(&machine);
            if (machine.cpu.trapped) {
                fprintf(stderr, "CPU trap at frame %u, PC %04x\n", frame, machine.cpu.trap_pc);
                return 1;
            }
            if (!state) continue;
            const uint8_t *r = machine.bus.ram;
            fprintf(state, "%u,%02x,%04x,%02x,%02x,%02x,%02x,%d,%d,%u,", frame,
                    mapped_bank(machine.cpu.pc), machine.cpu.pc, r[0x25], r[0x26], r[0x27], r[0x28],
                    machine.bus.dac_stream_n, machine.bus.wave_stream_n, game_updates);
            for (int j = 0xc0; j < 0x100; ++j) fprintf(state, "%02x", r[j]);
            fputc(',', state);
            for (int j = 0x200; j < 0x300; ++j) fprintf(state, "%02x", r[j]);
            fputc(',', state);
            for (int j = 0x300; j < 0x400; ++j) fprintf(state, "%02x", r[j]);
            fputc('\n', state);
        }
        if (observe) {
            uint8_t shades[GC_W * GC_H];
            gc_render_shades(&machine.bus, shades);
            if (fwrite(shades, 1, sizeof shades, stdout) != sizeof shades) return 1;
        }
    }
    int status = fclose(functions) | (state ? fclose(state) : 0) | (dma ? fclose(dma) : 0) |
        (sound ? fclose(sound) : 0) |
        fclose(events) | (updates ? fclose(updates) : 0) | (trace ? fclose(trace) : 0) | fflush(stdout);
    return fields == EOF && status == 0 &&
        write_binary(argv[4], coverage, sizeof coverage) &&
        write_binary(argv[5], reads, sizeof reads) ? 0 : 1;
}
