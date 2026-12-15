#ifndef BATMAN_DECISIONS_H
#define BATMAN_DECISIONS_H

// The caller samples 0112 once for the current actor update.
static inline int guard_kind(unsigned t, int section, int other, int rear) {
    if (section == 7) return t < 128 ? 3 : 1;
    if (t < 80) return 3;
    if (t < 160) return 1;
    return other == 2 ? (rear ? 3 : 1) : 2;
}

static inline int walk_pose(unsigned t) { return t < 128 ? 11 : 5; }
static inline int patrol_index(unsigned t) { return t < 128 ? 8 : 0; }
static inline int blink_visible(unsigned t) { return (t & 0x18) != 0; }
static inline int guard_evades(unsigned t, unsigned threshold) { return t >= threshold; }
static inline int freeze_low_hit(unsigned t) { return t < 20; }

// 26:7A25 checks the actor's position as well as the distance.
static inline int first_boss_pose(unsigned t, int actor, int hero) {
    return t >= 150 && (hero < actor ? actor <= 180 : actor >= 100) ? 11 : 15;
}

static inline int second_boss_pose(unsigned t, int gap) {
    if (gap >= 45 && gap <= 50 && t <= 200) return 10;
    if (gap >= 79 && gap <= 80 && t <= 180) return 21;
    return 0;
}

// 24:7174 uses inclusive comparisons, unlike 26:60F4.
static inline int freeze_carry(unsigned t, int x) {
    return x < 120 || (x > 120 && x < 310 && t < 160 && t != 80);
}

static inline int freeze_pose(unsigned t, int x) {
    if (x <= 120 || x >= 310 || t > 160) return 10;
    return t > 80 ? 14 : 19;
}

#endif
