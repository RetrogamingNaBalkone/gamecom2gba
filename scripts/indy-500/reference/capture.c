/* Replay an input tape on the verified Indy 500 cartridge using the user's Tigerbyte sources.
   stdin rows: frames in0 in1 in2 column row  (frames<0: advance without a snapshot)
   For every snapshot, stdout receives 32000 LCD shade bytes, 4096 bytes of RAM 0000-0FFF
   and 8192 bytes of RAM E000-FFFF. */
#include <stdint.h>
#include <limits.h>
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
static int current_frame;
/* Read-only timestamp for optional CPU diagnostics in the disposable build. */
int capture_frame_number(void) { return current_frame; }
static int trace_through = INT_MAX;
static int watch_from;
#ifdef INDY_TRAFFIC
static FILE *traffic;
static int traffic_start;
static FILE *contacts;
static int contact_start;

static void trace_contacts(uint16_t pc) {
    static int scan_open;
    if (!contacts || current_frame < contact_start || current_frame > trace_through) return;
    const uint8_t *r = machine.bus.ram;
    if (pc < 0x4000 || pc >= 0x8000) return;
    unsigned bank = r[pc < 0x6000 ? 0x26 : 0x27];
    switch (pc) {
    case 0x42de:
        if (bank != 0x80) return;
        scan_open = 1;
        break;
    case 0x42e3: case 0x42e9: case 0x42fe:
    case 0x40db: case 0x43e1: case 0x43fc: case 0x4418:
        if (bank != 0x80 || !scan_open) return;
        break;
    case 0x5183: case 0x51d3:
    case 0x584b: case 0x5853: case 0x58a6:
    case 0x58d1: case 0x58d9: case 0x592c: case 0x596f:
        if (bank != 0x80) return;
        break;
    case 0x6079: case 0x60af: case 0x60c0: case 0x60f8: case 0x6128:
    case 0x6144: case 0x6147: case 0x6181: case 0x6184: case 0x61be: case 0x61c1:
    case 0x6314: case 0x632a: case 0x6390: case 0x645d: case 0x655d: case 0x65b7:
    case 0x6689: case 0x66d3: case 0x6836: case 0x6846: case 0x6927: case 0x6ae7:
    case 0x69ef: case 0x6a63:
    case 0x751f: case 0x754c: case 0x78e2:
        if (bank != 0x81) return;
        break;
    default:
        return;
    }
    const uint8_t *registers = machine.cpu.reg + (machine.cpu.ps0 & 0xf8);
    fprintf(contacts, "%d,%d,%04x,%u,%u,%u,%u,%u,%u,%u,", current_frame, machine.bus.cur_cycle,
            pc, (r[0xc6] >> 6) & 1, r[0xca], (r[0xc8] << 8) | r[0xc9],
            r[0xce], registers[0], r[0xcc], r[0xd0]);
    for (unsigned address = 0x220; address < 0x230; ++address) fprintf(contacts, "%02x", r[address]);
    fputc(',', contacts);
    for (unsigned address = 0x25c; address < 0x26b; ++address) fprintf(contacts, "%02x", r[address]);
    fprintf(contacts, ",%02x,%u,%u,%04x,%02x%02x%02x%02x,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",
            bank, r[0x278], r[0x276], (registers[2] << 8) | registers[3],
            registers[8], registers[9], registers[12], registers[13], registers[1], r[0xcf],
            r[0xc6], r[0xc7], r[0xe7], r[0x255], r[0x25b], r[0x28], r[0x25a], r[0xe6],
            r[0xe8], r[0xe9], registers[7], registers[15], r[0xd9]);
    if (pc == 0x40db) scan_open = 0;
}

static void trace_traffic(uint16_t pc) {
    if (!traffic || current_frame < traffic_start || current_frame > trace_through ||
        pc < 0x4000 || pc >= 0x8000) return;
    const uint8_t *r = machine.bus.ram;
    unsigned bank;
    switch (pc) {
    case 0x40fa: case 0x4188: case 0x41a0: case 0x41d2:
    case 0x4221: case 0x4224: case 0x4227:
    case 0x42c7: case 0x42ca: case 0x42cd: case 0x42d0: case 0x42ef:
    case 0x4ad5: case 0x4e1c:
    case 0x5098: case 0x50d7: case 0x50d9:
    case 0x42fe: case 0x431e: case 0x4348: case 0x4369: case 0x4418:
    case 0x488d: case 0x4892: case 0x48a4: case 0x55d0:
    case 0x4a40: case 0x4f95: case 0x4fb2:
        bank = r[0x26];
        if (bank != 0x80) return;
        break;
    case 0x768e: case 0x7696: case 0x76aa: case 0x76b0: case 0x76c4:
        bank = r[0x27];
        if (bank != 0x83) return;
        break;
    case 0x6046: case 0x605b: case 0x60c9: case 0x6bbc: case 0x6bd8: case 0x6dcc: case 0x6e62:
    case 0x6df1: case 0x6e45: case 0x6e50: case 0x6e54: case 0x6e5b: case 0x6e5f:
    case 0x6e8d: case 0x6e9c: case 0x6e9e: case 0x6ea5: case 0x6eb1: case 0x6ebb:
    case 0x6efa: case 0x6f24: case 0x6f26: case 0x6f38: case 0x6f80: case 0x6f95:
    case 0x6f96: case 0x6fa1: case 0x6fab: case 0x6fbc:
    case 0x6fc2: case 0x6fcc: case 0x6fd4: case 0x6fd6:
    case 0x7006: case 0x701d: case 0x7023: case 0x7033: case 0x7039: case 0x703f: case 0x708d:
    case 0x709e: case 0x70a3:
    case 0x70b9: case 0x7161: case 0x717b:
    case 0x73fe: case 0x745e: case 0x7460: case 0x7491: case 0x7497:
    case 0x74e1: case 0x7505:
        bank = r[0x27];
        if (bank != 0x81) return;
        break;
    default:
        return;
    }
    const uint8_t *registers = machine.cpu.reg + (machine.cpu.ps0 & 0xf8);
    fprintf(traffic, "%d,%d,%02x,%04x,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n", current_frame,
            machine.bus.cur_cycle, bank, pc, r[0xca], (r[0xc8] << 8) | r[0xc9],
            r[0xce], r[0xf0], r[0xf1], r[0x128], r[0x129], machine.cpu.ps1 >> 7,
            r[0xd1], r[0x279], r[0x156], (r[0x157] << 8) | r[0x158], registers[1], r[0xd0], r[0x272],
            registers[2], r[0xea], registers[0], r[0xcf], r[0xe7], r[0xcc],
            r[0xf6], r[0xf7], r[0xde], r[0xdf], r[0xc6], r[0xcd], machine.bus.timer[1].reload, r[0xd5], r[0x270]);
}
#endif
#ifdef INDY_COVERAGE
static uint8_t executed[0x100000];
static int dumped;
static void dump_entry_state(uint16_t pc) {
    const char *path = getenv("INDY_ENTRY_STATE");
    if (dumped || !path || pc != 0x4020 || machine.bus.ram[0x26] != 0x80) return;
    const uint8_t *bank = machine.cpu.reg + (machine.cpu.ps0 & 0xf8);
    fprintf(stderr, "cartridge entry: frame %d request %d sp %04x\n", current_frame, bank[2], machine.cpu.sp);
    const char *minimum = getenv("INDY_ENTRY_FRAME");
    if (minimum && current_frame < atoi(minimum)) return;
    dumped = 1;
    FILE *f = fopen(path, "wb");
    if (!f) return;
    /* 4096 bytes RAM/IO, 8192 bytes E000-FFFF, 256 register-file bytes, then pc, sp, ps0, ps1, r2 */
    fwrite(machine.bus.ram, 1, 4096, f);
    fwrite(machine.bus.ram + 0xe000, 1, 8192, f);
    fwrite(machine.cpu.reg, 1, 256, f);
    uint8_t tail[8] = { pc >> 8, pc & 0xff, machine.cpu.sp >> 8, machine.cpu.sp & 0xff,
                        machine.cpu.ps0, machine.cpu.ps1, machine.cpu.reg[(machine.cpu.ps0 & 0xf8) + 2], 0 };
    fwrite(tail, 1, 8, f);
    fclose(f);
    /* Emulator time phase at the entry, needed to replay the cartridge in lockstep. */
    char phase[1100];
    snprintf(phase, sizeof phase, "%s.phase", path);
    f = fopen(phase, "w");
    if (!f) return;
    const gcbus_t *b = &machine.bus;
    fprintf(f, "frame %d\ncycle %d\nclock %u\n", current_frame, b->cur_cycle, b->ck_accum);
    for (int t = 0; t < 2; ++t)
        fprintf(f, "timer%d %d %u %d %d\n", t, b->timer[t].enabled, b->timer[t].reload,
                b->timer[t].prescale_max, b->timer[t].prescale_count);
    fprintf(f, "dma %d %d %d\nuart %d %d\nirq %u\n", b->dma_cycles_left, b->dma_armed, b->dma_arm_age,
            b->uart_cycles_left, b->uart_level_accum, (unsigned)machine.cpu.iflags);
    fclose(f);
}
static FILE *pclog;
static long pclog_left;
static void trace_coverage(uint16_t pc) {
    dump_entry_state(pc);
    if (dumped && !pclog && getenv("INDY_PCLOG")) {
        pclog = fopen(getenv("INDY_PCLOG"), "w");
        pclog_left = atol(getenv("INDY_PCLOG_COUNT") ? getenv("INDY_PCLOG_COUNT") : "20000");
    }
    if (pclog && pclog_left > 0 && current_frame >= atoi(getenv("INDY_PCLOG_FROM") ? getenv("INDY_PCLOG_FROM") : "0")) {
        fprintf(pclog, "%04x %d %02x %02x\n", pc, machine.bus.cur_cycle, machine.bus.ram[0x26], machine.bus.ram[0x27]);
        if (--pclog_left == 0) fclose(pclog);
    }
    if (pc < 0x2000 || pc >= 0xa000) return;
    uint8_t page = machine.bus.ram[0x25 + ((pc - 0x2000) >> 13)];
    if (page < 0x20) return;
    executed[(((uint32_t)page << 13) | (pc & 0x1fff)) & 0xfffff] = 1;
}
#endif
#if defined(INDY_TRAFFIC) || defined(INDY_COVERAGE)
void capture_pc(uint16_t pc) {
#ifdef INDY_TRAFFIC
    trace_traffic(pc);
    trace_contacts(pc);
#endif
#ifdef INDY_COVERAGE
    trace_coverage(pc);
#endif
}
#endif
static FILE *dma;
static int dma_from;

static void record_bus(const char *event, uint16_t address, uint8_t value) {
    const uint8_t *r = machine.bus.ram;
    if (current_frame < dma_from) return;
    fprintf(dma, "%d,%d,%04x,%s,%04x,%02x", current_frame, machine.bus.cur_cycle,
            machine.cpu.pc, event, address, value);
    for (int i = 0x25; i <= 0x28; ++i) fprintf(dma, ",%02x", r[i]);
    for (int i = 0x30; i <= 0x3f; ++i) fprintf(dma, ",%02x", r[i]);
    fputc('\n', dma);
}

void capture_dma_begin(void) {
    if (dma && current_frame <= trace_through) record_bus("dma", 0x34, machine.bus.ram[0x34]);
}

static FILE *watchlog;
static unsigned watch0, watch1;
static void capture_write(void *ctx, uint16_t address, uint8_t value) {
    gcbus_write(ctx, address, value);
    if (current_frame > trace_through) return;
    if (dma && (address == 0x30 || address == 0x31)) record_bus("lcd", address, value);
    if (watchlog && current_frame >= watch_from && address >= watch0 && address <= watch1) {
        const uint8_t *r = machine.bus.ram;
        fprintf(watchlog, "%d,%04x,%02x,%02x,%04x,%02x,%d\n", current_frame, machine.cpu.pc,
                r[0x26], r[0x27], address, value, machine.bus.cur_cycle);
    }
}

static int close_log(FILE *log) {
    if (!log) return 0;
    int failed = ferror(log);
    return failed | fclose(log);
}

int main(int argc, char **argv) {
    if (argc != 7) return 2;
    gcsystem_init(&machine);
    if (gcsystem_load_internal(&machine, argv[1]) ||
        gcsystem_load_external(&machine, argv[2]) ||
        gcsystem_load_cart(&machine, argv[3])) return 1;
    FILE *trace = argv[4][0] != '-' ? fopen(argv[4], "w") : NULL;
    FILE *audio = argv[6][0] != '-' ? fopen(argv[6], "wb") : NULL;
    if ((argv[4][0] != '-' && !trace) || (argv[6][0] != '-' && !audio)) return 1;
    const char *end = getenv("INDY_TRACE_THROUGH");
    if (end && (sscanf(end, "%d", &trace_through) != 1 || trace_through < 1)) return 2;
    gcsystem_reset(&machine);
#ifdef INDY_TRAFFIC
    const char *traffic_path = getenv("INDY_TRAFFIC");
    const char *traffic_from = getenv("INDY_TRAFFIC_FROM");
    if (traffic_path) {
        if (!traffic_from || (traffic_start = atoi(traffic_from)) < 1) return 2;
        traffic = fopen(traffic_path, "w");
        if (!traffic) return 1;
        fputs("frame,cycle,bank,pc,lap,distance,speed,f0,f1,clock1,clock2,carry,place,front_lap_attempts,"
              "timer_state,timer_ticks,r1,damage,rear_checks,r2,ea,r0,lateral,curvature,impact_mode,"
              "car,weather,steering_input,brake_input,race_flags,impact_count,timer1_reload,race_phase,rear_delay\n", traffic);
    }
    const char *contact_path = getenv("INDY_CONTACTS");
    const char *contact_from = getenv("INDY_CONTACT_FROM");
    if (contact_path) {
        if (!contact_from || (contact_start = atoi(contact_from)) < 1) return 2;
        contacts = fopen(contact_path, "w");
        if (!contacts) return 1;
        fputs("frame,cycle,pc,chase,lap,distance,speed,r0,impact_mode,damage,rectangles,records,"
              "bank,draw_phase,draw_type,draw_slot,draw_candidate,r1,lateral_byte,race_flags,traffic_flags,"
              "curvature,shape_lane,shape_y_bias,shape_page,shape_index_base,road_phase,road_e8,road_e9,r7,r15,player_pose\n",
              contacts);
    }
#endif
    const char *wspec = getenv("INDY_WATCH");   /* start-end:path */
    if (wspec) {
        char path[1024];
        const char *from = getenv("INDY_WATCH_FROM");
        if (from && (sscanf(from, "%d", &watch_from) != 1 || watch_from < 1)) return 2;
        if (sscanf(wspec, "%x-%x:%1023s", &watch0, &watch1, path) != 3) return 2;
        watchlog = fopen(path, "w");
        if (!watchlog) return 1;
        fprintf(watchlog, "frame,pc,mmu2,mmu3,address,value,cycle\n");
        machine.cpu.wr = capture_write;
    }
    if (argv[5][0] != '-') {
        if (getenv("INDY_DMA_FROM")) dma_from = atoi(getenv("INDY_DMA_FROM"));
        dma = fopen(argv[5], "w");
        if (!dma) return 1;
        fprintf(dma, "frame,cycle,pc,event,address,value,mmu1,mmu2,mmu3,mmu4");
        for (int i = 0x30; i <= 0x3f; ++i) fprintf(dma, ",r%02x", i);
        fputc('\n', dma);
        machine.cpu.wr = capture_write;
    }
#ifdef _WIN32
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    const char *watch = getenv("INDY_TRACE");   /* hex start-end of RAM traced every frame */
    unsigned w0 = 0, w1 = 0;
    if (watch && sscanf(watch, "%x-%x", &w0, &w1) != 2) return 2;
    int frame = 0, frames, column, row;
    unsigned in0, in1, in2;
    if (trace) fprintf(trace, "frame,pc,mmu1,mmu2,mmu3,mmu4,dac,ram\n");
    int count;
    while ((count = scanf("%d%x%x%x%d%d", &frames, &in0, &in1, &in2, &column, &row)) == 6) {
        int observe = frames > 0;
        if (!observe) frames = -frames;
        if (frames <= 0 || column < -1 || column >= 13 || row < 0 || row >= 10) return 2;
        gcbus_set_buttons(&machine.bus, in0, in1, in2);
        for (int c = 0; c < 13; ++c)
            gcbus_set_touch(&machine.bus, c, c == column ? 1u << row : 0);
        for (int i = 0; i < frames; ++i) {
            current_frame = frame + 1;
            gcsystem_run_frame(&machine);
            if (machine.cpu.trapped) { fprintf(stderr, "CPU trapped at frame %d pc %04x\n", frame, machine.cpu.pc); return 1; }
            ++frame;
            if (frame > trace_through) continue;
            if (audio && fwrite(machine.audio, sizeof(int16_t), machine.audio_samples * 2, audio)
                         != (size_t)machine.audio_samples * 2) return 1;
            if (trace) {
                const uint8_t *r = machine.bus.ram;
                fprintf(trace, "%d,%04x,%02x,%02x,%02x,%02x,%d,", frame, machine.cpu.pc,
                        r[0x25], r[0x26], r[0x27], r[0x28], machine.bus.dac_stream_n);
                for (unsigned a = w0; a <= w1 && w1; ++a) fprintf(trace, "%02x", r[a]);
                fputc('\n', trace);
            }
        }
        if (!observe) continue;
        uint8_t shades[GC_W * GC_H];
        gc_render_shades(&machine.bus, shades);
        fwrite(shades, 1, sizeof shades, stdout);
        fwrite(machine.bus.ram, 1, 4096, stdout);
        fwrite(machine.bus.ram + 0xe000, 1, 8192, stdout);
    }
    if (count != EOF) return 2;
#ifdef INDY_COVERAGE
    FILE *cov = fopen(getenv("INDY_COVERAGE"), "wb");
    if (!cov || fwrite(executed, 1, sizeof executed, cov) != sizeof executed) return 1;
    fclose(cov);
#endif
    int status = close_log(trace) | close_log(audio) | close_log(dma) | close_log(watchlog);
#ifdef INDY_TRAFFIC
    status |= close_log(traffic) | close_log(contacts);
#endif
    status |= ferror(stdout);
    status |= fflush(stdout);
    return status != 0;
}
