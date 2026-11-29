#include "native_race.h"

#ifdef INDY_ORDERED_MIXER

#if defined(__arm__)
#define COLLISION_CODE __attribute__((target("arm"), section(".iwram.code")))
#else
#define COLLISION_CODE
#endif

enum {
    ROAD_LIMIT = 200,
    RIVAL_TABLES = 24,
    SHAPE_Y = 0x599f,
    WIDTH_DEFAULT = 0x5ae1, WIDTH_ANGLED = 0x5b0f, WIDTH_SHARP = 0x5b3d,
    HEIGHT_ANGLED = 0x5b6b, HEIGHT_DEFAULT = 0x5b99, HEIGHT_SHARP = 0x5bc7,
    TRIM_ANGLED = 0x5bf5, TRIM_DEFAULT = 0x5c23, TRIM_SHARP = 0x5c51
};

static inline uint32_t bounds_word(unsigned x, unsigned y, unsigned width, unsigned height) {
    return (uint8_t)x | (uint32_t)(uint8_t)y << 8 |
           (uint32_t)(uint8_t)width << 16 | (uint32_t)(uint8_t)height << 24;
}

COLLISION_CODE uint32_t indy_player_bounds(const uint8_t *data, unsigned cockpit, int pose, unsigned lateral) {
    if (cockpit) return bounds_word(64, 124, 136, 160);
    unsigned offset = (unsigned)(pose < 0 ? -pose : pose) * 2;
    unsigned left = data[offset];
    unsigned top = data[offset + 1];
    unsigned end = ((left << 8) | top) + ((data[12 + offset] << 8) | data[13 + offset]);
    int shift = indy_chase_shift(lateral);
    return bounds_word(left + shift, top, (end >> 8) + shift, end);
}

static inline int between(unsigned value, unsigned start, unsigned end) {
    return start <= value && value <= end;
}

COLLISION_CODE unsigned indy_bounds_contact(uint32_t player, uint32_t rival) {
    if (!rival) return INDY_BOUNDS_MISS;
    unsigned left = (uint8_t)player, top = (uint8_t)(player >> 8);
    unsigned right = (uint8_t)(player >> 16), bottom = player >> 24;
    unsigned x = (uint8_t)rival, y = (uint8_t)(rival >> 8);
    /* 81:79AE adds the packed coordinate pairs, including carry into X. */
    unsigned end = (x << 8 | y) + (((rival >> 16) & 255) << 8 | rival >> 24);
    unsigned end_x = (uint8_t)(end >> 8), end_y = (uint8_t)end;
    if (!between(left, x, end_x) && !between(right, x, end_x)) return INDY_BOUNDS_MISS;
    if (!between(top, y, end_y) && !between(bottom, y, end_y)) return INDY_BOUNDS_MISS;
    /* 81:79D5 classifies edges within three inclusive pixels. */
    if (between(end_x, left, (uint8_t)(left + 3)) || between(right, x, (uint8_t)(x + 3)) ||
        between(end_y, top, (uint8_t)(top + 3))) return INDY_BOUNDS_GLANCE;
    return INDY_BOUNDS_DIRECT;
}

COLLISION_CODE void indy_collision_road(const uint8_t *data, indy_collision_view_t *view) {
    int edge = data[view->curvature] + (int8_t)view->lateral;
    if (edge < 0) edge = 0;
    if (edge > ROAD_LIMIT) edge = ROAD_LIMIT;
    view->edge_x = (uint8_t)edge;
    if (edge) {
        view->edge_y = edge < 116 ? (uint8_t)(116 - edge) : 0;
    } else {
        unsigned other = (uint8_t)(data[12 + view->curvature] - view->lateral);
        view->edge_y = other > ROAD_LIMIT ? ROAD_LIMIT : (uint8_t)other;
    }
}

COLLISION_CODE uint32_t indy_rival_bounds(const uint8_t *data, const indy_collision_view_t *view,
                                          unsigned depth, unsigned lane, unsigned type, uint32_t scratch) {
    unsigned index = depth;
    if (!type) index += 0x17;
    else if (type <= 3) index += 0x26;
    else if (!view->full_size) index = (depth >> 1) + 0x0f;
    const uint8_t *shape = data + RIVAL_TABLES + index;
    unsigned lateral = view->lateral;
    unsigned curvature = view->curvature;
    unsigned magnitude = lane < 0x80 ? lane : 256 - lane;
    unsigned span = 0;
    unsigned spread;
    int x;
    int crop;
    int width;
    unsigned width_table;
    unsigned height_table;
    unsigned trim_table;
    unsigned y = shape[0] - view->phase % 3;
    uint32_t hidden = scratch & 0xffff0000u;

    if (curvature > 2) {
        unsigned origin = ROAD_LIMIT - view->edge_x;
        origin = origin > 4 ? origin - 4 : 0;
        unsigned outer = origin + depth * 21;
        if (outer > 255) outer = 255;
        unsigned inner = (uint8_t)(origin - 38 + (lane < 0x80 ? depth * 5 : 0));
        span = (uint8_t)(outer - inner);
        spread = span * magnitude >> 7;
        if (inner >= outer) {
            unsigned edge_crop = (uint8_t)(0 - inner);
            if (lane >= 0x80 || spread <= edge_crop) {
                if (lane >= 0x80) {
                    crop = (uint8_t)(edge_crop + spread);
                } else {
                    crop = (int)(edge_crop - spread);
                    if (lateral > 0x30) {
                        unsigned amount = (lateral < 0x6f ? lateral : 0x6f) - 0x20;
                        crop = (uint8_t)(crop + (span * amount >> 7));
                    }
                }
                width = shape[WIDTH_SHARP - SHAPE_Y] - crop;
                return width > 0 ? bounds_word(0, y, width, shape[HEIGHT_SHARP - SHAPE_Y]) : hidden;
            }
        }
        x = lane < 0x80 ? (uint8_t)(inner + spread) : (int)inner;
    } else {
        unsigned pivot = (uint8_t)(0xc6 - view->edge_x);
        unsigned edge = (uint8_t)(view->edge_y + 2);
        unsigned center = (uint8_t)(((edge + pivot) >> 1) - depth * 5);
        spread = ((magnitude * 5 >> 5) * (depth + 2)) & 255;
        if (lane >= 0x80) x = (int)center;
        else x = (center < pivot ? center : (uint8_t)(0 - center)) + spread;
    }

    unsigned amount = 0;
    int unbounded = 0;
    if (lane < 0x80) {
        if (x >= ROAD_LIMIT) return hidden;
        if (lateral >= 0x30 && lateral < 0x80)
            amount = (lateral < 0x6f ? lateral : 0x6f) - 0x20;
        else if (lateral >= 0x80 && lateral <= 0xd0)
            amount = lateral <= 0x90 ? 0x41 : 0xd0 - lateral;
    } else {
        if (x >= ROAD_LIMIT) x = (uint8_t)-x;
        x -= (int)spread;
        if (x < 0) goto clip_left;
        unbounded = lateral <= 0x30 || lateral > 0xd0;
        if (!unbounded)
            amount = lateral < 0x80 ? (lateral < 0x6f ? lateral : 0x6f) - 0x30 :
                     0xd0 - (lateral > 0x90 ? lateral : 0x90);
    }
    if (!unbounded) {
        unsigned correction = curvature > 2 ? span * amount >> 7 :
                              ((amount * 5 >> 5) * (depth + 2)) & 255;
        if (lateral < 0x80) {
            x -= (int)correction;
            if (x < 0) goto clip_left;
        } else {
            x = (uint8_t)(x + correction);
        }
        if (x >= ROAD_LIMIT) return hidden;
        if (x + shape[WIDTH_DEFAULT - SHAPE_Y] > ROAD_LIMIT) {
            width = ROAD_LIMIT - x;
            if (lane >= 0xd0 && depth == 7 && lateral <= 0x90) {
                width -= 18;
                x += 18;
                if (width <= 0) return bounds_word(0, 0, width, scratch >> 24);
            }
            height_table = lane >= 0x80 && curvature > 4 ? HEIGHT_SHARP : HEIGHT_ANGLED;
            return bounds_word(x, y, width, shape[height_table - SHAPE_Y]);
        }
    }

    if ((lane < 0x80 && curvature > 2) || (unbounded && curvature > 4)) {
        width_table = WIDTH_SHARP;
        height_table = HEIGHT_SHARP;
        trim_table = TRIM_SHARP;
    } else if (lane <= 0x30 || lane > 0xcf) {
        width_table = WIDTH_DEFAULT;
        height_table = HEIGHT_DEFAULT;
        trim_table = TRIM_DEFAULT;
    } else {
        width_table = WIDTH_ANGLED;
        height_table = HEIGHT_ANGLED;
        trim_table = TRIM_ANGLED;
    }
    unsigned height = shape[height_table - SHAPE_Y];
    unsigned trim = shape[trim_table - SHAPE_Y];
    return bounds_word(x, y, shape[width_table - SHAPE_Y], height > trim ? height - trim : height);

clip_left:
    width = shape[WIDTH_DEFAULT - SHAPE_Y] + x;
    if (width <= 0) return hidden;
    if (lane < 0x80) {
        if (depth == 7 && lateral >= 0x60 && lane <= 0x2a) width -= 12;
        height_table = curvature > 2 ? HEIGHT_SHARP : HEIGHT_ANGLED;
    } else {
        if (depth >= 6 && lateral >= 0x60 && lateral < 0x80) width -= 12;
        height_table = curvature > 4 ? HEIGHT_SHARP : HEIGHT_ANGLED;
    }
    return bounds_word(0, y, width, shape[height_table - SHAPE_Y]);
}

#endif
