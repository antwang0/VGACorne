// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// The display's picture, see screen.h. It is drawn a column at a time because both
// displays are mounted sideways: a column of the picture is what they take in one go.
// A whole one is drawn in microseconds, and there is no picture to keep in memory.

#include "screen.h"

#include <string.h>

#include "he_matrix.h"

// A key's whole travel, 0 to 255 distance units (he_matrix.h)
#define TRAVEL_MM 4

// 5 x 7 pixels, column by column, bit 0 at the top. From '-' to 'Z'.
static const uint8_t font[][5] = {
    {0x08, 0x08, 0x08, 0x08, 0x08}, {0x00, 0x60, 0x60, 0x00, 0x00}, {0x20, 0x10, 0x08, 0x04, 0x02}, // - . /
    {0x3E, 0x51, 0x49, 0x45, 0x3E}, {0x00, 0x42, 0x7F, 0x40, 0x00}, {0x42, 0x61, 0x51, 0x49, 0x46}, // 0 1 2
    {0x21, 0x41, 0x45, 0x4B, 0x31}, {0x18, 0x14, 0x12, 0x7F, 0x10}, {0x27, 0x45, 0x45, 0x45, 0x39}, // 3 4 5
    {0x3C, 0x4A, 0x49, 0x49, 0x30}, {0x01, 0x71, 0x09, 0x05, 0x03}, {0x36, 0x49, 0x49, 0x49, 0x36}, // 6 7 8
    {0x06, 0x49, 0x49, 0x29, 0x1E}, {0x00, 0x36, 0x36, 0x00, 0x00}, {0x00, 0x56, 0x36, 0x00, 0x00}, // 9 : ;
    {0x08, 0x14, 0x22, 0x41, 0x00}, {0x14, 0x14, 0x14, 0x14, 0x14}, {0x00, 0x41, 0x22, 0x14, 0x08}, // < = >
    {0x02, 0x01, 0x51, 0x09, 0x06}, {0x3E, 0x41, 0x5D, 0x55, 0x5E},                                 // ? @
    {0x7E, 0x11, 0x11, 0x11, 0x7E}, {0x7F, 0x49, 0x49, 0x49, 0x36}, {0x3E, 0x41, 0x41, 0x41, 0x22}, // A B C
    {0x7F, 0x41, 0x41, 0x22, 0x1C}, {0x7F, 0x49, 0x49, 0x49, 0x41}, {0x7F, 0x09, 0x09, 0x09, 0x01}, // D E F
    {0x3E, 0x41, 0x49, 0x49, 0x7A}, {0x7F, 0x08, 0x08, 0x08, 0x7F}, {0x00, 0x41, 0x7F, 0x41, 0x00}, // G H I
    {0x20, 0x40, 0x41, 0x3F, 0x01}, {0x7F, 0x08, 0x14, 0x22, 0x41}, {0x7F, 0x40, 0x40, 0x40, 0x40}, // J K L
    {0x7F, 0x02, 0x0C, 0x02, 0x7F}, {0x7F, 0x04, 0x08, 0x10, 0x7F}, {0x3E, 0x41, 0x41, 0x41, 0x3E}, // M N O
    {0x7F, 0x09, 0x09, 0x09, 0x06}, {0x3E, 0x41, 0x51, 0x21, 0x5E}, {0x7F, 0x09, 0x19, 0x29, 0x46}, // P Q R
    {0x46, 0x49, 0x49, 0x49, 0x31}, {0x01, 0x01, 0x7F, 0x01, 0x01}, {0x3F, 0x40, 0x40, 0x40, 0x3F}, // S T U
    {0x1F, 0x20, 0x40, 0x20, 0x1F}, {0x3F, 0x40, 0x38, 0x40, 0x3F}, {0x63, 0x14, 0x08, 0x14, 0x63}, // V W X
    {0x07, 0x08, 0x70, 0x08, 0x07}, {0x61, 0x51, 0x49, 0x45, 0x43},                                 // Y Z
};
#define FIRST '-'

// The column being drawn.
typedef struct {
    int16_t  x, h;
    uint8_t *bits;
} column_t;

// Turn the pixels from y to y + n over: twice, and they are as before. So a bar with
// text in it is just both, in any order.
static void flip(const column_t *c, int16_t y, int16_t n) {
    for (; n > 0; y++, n--) {
        if (y >= 0 && y < c->h) c->bits[y >> 3] ^= 1u << (y & 7);
    }
}

static void block(const column_t *c, int16_t x, int16_t y, int16_t w, int16_t h) {
    if (c->x >= x && c->x < x + w) flip(c, y, h);
}

static int16_t text_width(const char *s, uint8_t size) {
    return strlen(s) * (5 * size + 1) - 1;
}

static void text(const column_t *c, int16_t x, int16_t y, uint8_t size, const char *s) {
    const int16_t at = c->x - x, wide = 5 * size + 1;
    if (at < 0 || at >= text_width(s, size) || at % wide == wide - 1) return;
    const uint8_t code = s[at / wide] - FIRST;
    if (code >= sizeof(font) / sizeof(font[0])) return; // a space, say
    const uint8_t dots = font[code][at % wide / size];
    for (uint8_t row = 0; row < 7; row++) {
        if (dots >> row & 1) flip(c, y + row * size, size);
    }
}

static void centred(const column_t *c, uint8_t w, int16_t y, uint8_t size, const char *s) {
    text(c, (w - text_width(s, size)) / 2, y, size, s);
}

// Distance units as millimetres, "1.5".
static const char *millimetres(uint8_t units, char out[4]) {
    const uint8_t tenths = (units * TRAVEL_MM * 10 + 127) / 255;
    out[0] = '0' + tenths / 10, out[1] = '.', out[2] = '0' + tenths % 10, out[3] = 0;
    return out;
}

// What is wrong, a word to a line: six letters fit at most on the nice!view, five on
// the 0.91" OLED. NULL: nothing is.
static const char *const *fault(const screen_t *s) {
    static const char *const hands_off[]   = {"HANDS", "OFF", 0};
    static const char *const no_cable[]    = {"LEFT", "HALF", "NO", "CABLE", 0};
    static const char *const silent[]      = {"LEFT", "HALF", "MUTE", 0};
    static const char *const line_stuck[]  = {"LEFT", "HALF", "LINE", "STUCK", 0};
    static const char *const mux_stuck[]   = {"LEFT", "HALF", "MUX", "STUCK", 0};
    static const char *const supply_sag[]  = {"LEFT", "HALF", "LOW", "POWER", 0};
    static const char *const at_rail[]     = {"KEY", "?", "DEAD", 0};
    static const char *const odd_rest[]    = {"KEY", "?", "ODD", "REST", 0};
    static const char *const never_still[] = {"KEY", "?", "NOT", "STILL", 0};
    if (s->calibrating) return hands_off;
    switch (s->link_fault) {
        case HE_LINK_NO_CABLE: return no_cable;
        case HE_LINK_SILENT:   return silent;
        case HE_LINK_LINE:     return line_stuck;
        case HE_LINK_SELECT:   return mux_stuck;
        case HE_LINK_SAG:      return supply_sag;
    }
    switch (s->problem) {
        case HE_KEY_RAIL:     return at_rail;
        case HE_KEY_ODD_REST: return odd_rest;
        case HE_KEY_UNSTEADY: return never_still;
    }
    return 0;
}

// The same things on a picture that lies down, 128 x 64: letters of the big size, eleven
// to a line, and the bar across the bottom.
static void wide(const column_t *c, uint8_t w, const screen_t *s) {
    block(c, 0, 0, w, 18);
    centred(c, w, 2, 2, s->layer);

    const char *const *words = fault(s);
    if (words) { // two words to a line
        const bool two = words[1] && words[2];
        block(c, 0, 20, w, c->h - 20);
        for (int16_t y = two ? 25 : 35; *words; y += 19) {
            char line[12] = "";
            for (uint8_t i = 0; i < 2 && *words; i++, words++) {
                if (i) strcat(line, " ");
                strcat(line, **words == '?' ? s->problem_key : *words);
            }
            centred(c, w, y, 2, line);
        }
        return;
    }

    text(c, 1, 20, 2, s->profile ? "GAMING" : "TYPING");
    if (s->caps_lock) {
        const int16_t cw = text_width("CAPS", 2);
        block(c, w - cw - 4, 19, cw + 4, 16);
        text(c, w - cw - 2, 20, 2, "CAPS");
    }
    if (!s->key[0]) return;

    // Which key, its actuation point and, boxed, rapid trigger's step
    char          number[4];
    const int16_t nw = text_width("0.0", 2);
    text(c, 1, 38, 2, s->key);
    text(c, 48, 38, 2, millimetres(s->actuation, number));
    if (s->rapid) {
        block(c, w - nw - 4, 37, nw + 4, 16);
        text(c, w - nw - 2, 38, 2, millimetres(s->step, number));
    }

    // Its travel, from left to right, with a mark at each millimetre
    const uint8_t mm = (w - 4) / TRAVEL_MM;
    const int16_t y = 54, tall = 8, left = 1, across = mm * TRAVEL_MM;
    block(c, left, y, across + 1, tall);
    block(c, left + 1, y + 1, across - 1, tall - 2);
    for (uint8_t i = 0; i <= TRAVEL_MM; i++) block(c, left + i * mm, y + tall, 1, 2);
    if (s->live) block(c, left + 1, y + 1, s->depth >= HE_FULL_TRAVEL ? across - 1 : s->depth * (across - 1) / 255, tall - 2);
    block(c, left + s->actuation * across / 255 - 1, y + 1, 2, tall - 2);
}

void screen_column(const screen_t *s, uint8_t w, uint8_t h, uint8_t x, uint8_t *bits) {
    memset(bits, 0, h / 8);
    if (s->blank) return;
    const column_t c    = {.x = x, .h = h, .bits = bits};
    if (w > h) {
        wide(&c, w, s);
        return;
    }
    const bool     big  = w >= 64;
    const uint8_t  size = big ? 2 : 1, line = big ? 18 : 11;

    // The layer, in a bar across the top
    block(&c, 0, 0, w, big ? 24 : 13);
    char name[sizeof(s->layer)];
    strcpy(name, s->layer);
    if (text_width(name, size) > w) strcpy(name + 3, "."); // "ADJ." for ADJUST
    centred(&c, w, big ? 5 : 3, size, name);

    int16_t y = big ? 30 : 17;
    centred(&c, w, y, size, s->profile ? (big ? "GAMING" : "GAME") : (big ? "TYPING" : "TYPE"));
    y += line;
    if (s->caps_lock) {
        const int16_t cw = text_width("CAPS", size);
        block(&c, (w - cw) / 2 - 2, y - 2, cw + 4, 7 * size + 4);
        centred(&c, w, y, size, "CAPS");
    }
    y += line + 2;

    const char *const *words = fault(s);
    if (words) {
        block(&c, 0, y, w, h - y);
        int16_t at = y + (big ? 11 : 9);
        for (; *words; words++, at += line) centred(&c, w, at, size, **words == '?' ? s->problem_key : *words);
        return;
    }
    if (!s->key[0]) return;

    // The key's travel: a box with a mark at each millimetre
    const uint8_t mm = (h - y - 4) / TRAVEL_MM, box = big ? 16 : 9, left = big ? 4 : 1;
    const int16_t tall = mm * TRAVEL_MM;
    block(&c, left, y, box, tall + 1);
    block(&c, left + 1, y + 1, box - 2, tall - 1);
    for (uint8_t i = 1; i < TRAVEL_MM; i++) block(&c, left + box, y + i * mm, 2, 1);
    if (s->live) block(&c, left + 1, y + 1, box - 2, s->depth >= HE_FULL_TRAVEL ? tall - 1 : s->depth * (tall - 1) / 255);
    const int16_t point = y + s->actuation * tall / 255 - size / 2;
    block(&c, left + 1, point, box - 2, size);
    block(&c, left + box, point, big ? 6 : 2, size);

    // Beside it: which key, its actuation point, rapid trigger's step
    char          number[4];
    const int16_t right = left + box + (big ? 9 : 4);
    text(&c, right + (big ? 3 : 1), y, size, s->key);
    text(&c, right, y + line * 3 / 2, size, millimetres(s->actuation, number));
    if (s->rapid) {
        text(&c, right, y + line * 3, size, "RT");
        text(&c, right, y + line * 4, size, millimetres(s->step, number));
    }
}
