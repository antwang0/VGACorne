// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// The display board in the compact right case hangs on the trackpad's connector, and
// carries one of two displays:
//
//   0.91" OLED   SSD1306 at I2C address 0x3C. DMA moves the bytes while the keys are scanned.
//   nice!view    Sharp's LS011B7DH03 memory LCD. It takes a clock, data and an active-high
//                select, never answers and has no address: SCL is the clock, SDA the data
//                and RDY the select. No SPI peripheral reaches those pins, so this moves
//                the bits by hand, one line of 160 dots at a time: 0.2 ms, in which the key
//                scan waits, as it does for the trackball.
//
// The nice!view can't be asked whether it is there. Its board says so: a resistor holds
// RDY low against the MCU's pull-up, which also keeps the display unselected while the
// wires carry anything else. A trackpad may hold RDY low too, but it answers on I2C and
// raises the line when it has started up. So the nice!view is taken to be there once all
// has been quiet for DISPLAY_ROUNDS looks, a second apart, and only for as long as RDY
// stays low. (The trackball's module pulls it up.)
//
// Only what has changed is sent, and one more piece now and then all the same, so that a
// dot upset by a spark doesn't stay.
//
// Timing and levels: Sharp's specification LD-29Y03. The panel's polarity has to be
// switched all the time, or the picture burns in: 57 to 70 times a second, by a bit at
// the start of any transfer, or of one that is nothing else (25 us). Its inputs want to
// be within 0.1 V of the supply or ground. So the select line is pulled *down* between
// transfers, and up only for the moment it takes to see that the board is still there.

#include "quantum.h"

#ifdef POINTING_DEVICE_ENABLE

#    include <ch.h>
#    include <hal.h>
#    include "i2c_master.h"
#    include "display.h"

#    ifndef DISPLAY_REST_MS
#        define DISPLAY_REST_MS 2 // between two pieces of a picture
#    endif
#    ifndef DISPLAY_TICK_MS
#        define DISPLAY_TICK_MS 500 // the extra piece
#    endif
#    define SHARP_POLARITY_MS 16 // 62 times a second
#    ifndef DISPLAY_ROUNDS
#        define DISPLAY_ROUNDS 2
#    endif

#    define OLED_ADDRESS (0x3C << 1)
#    define OLED_TIMEOUT_MS 20 // a page takes 3
#    define OLED_FAILURES 5    // in a row: it is gone
#    define OLED_W 32
#    define OLED_H 128
#    define SHARP_W 68 // upright: its 68 lines are the picture's columns
#    define SHARP_H 160

#    define CLOCK_PIN I2C1_SCL_PIN
#    define DATA_PIN I2C1_SDA_PIN
#    define SELECT_PIN TRACKBALL_NCS_PIN

static display_kind_t kind;
static screen_t       wanted, drawn; // from the main loop; what the thread is drawing
static bool           news;          // ``wanted`` isn't what is being drawn

static uint8_t  sent[SHARP_W][SHARP_H / 8]; // what the display shows (the OLED: 4 pages of 128)
static uint8_t  next;                       // the piece to look at next
static uint8_t  clean;                      // so many in a row were as they should be
static uint32_t tick_at;
static uint8_t  tick_piece; // whose turn it is for the extra sending
static bool     polarity;
static uint32_t polarity_at;
static bool     lit;
static uint8_t  refused;

void display_show(const screen_t *screen) {
    chSysLock();
    if (memcmp(&wanted, screen, sizeof(wanted))) {
        wanted = *screen;
        news   = true;
    }
    chSysUnlock();
}

display_kind_t display_found(void) {
    return kind;
}

// ---------------------------------------------------------------------------
// The nice!view
// ---------------------------------------------------------------------------

static void half_bit(void) {
    chSysPolledDelayX(CPU_CLOCK / 2000000); // 0.5 us: 1 MHz
}

// Least significant bit first, taken when the clock rises.
static void put(uint8_t byte) {
    for (uint8_t i = 0; i < 8; i++, byte >>= 1) {
        gpio_write_pin(DATA_PIN, byte & 1);
        half_bit();
        gpio_write_pin_high(CLOCK_PIN);
        half_bit();
        gpio_write_pin_low(CLOCK_PIN);
    }
}

// Lines are numbered from 1. Without one: nothing but the polarity.
static void sharp_send(uint8_t line, const uint8_t *dots) {
    gpio_write_pin_low(CLOCK_PIN);
    gpio_set_pin_output(CLOCK_PIN);
    gpio_write_pin_low(DATA_PIN);
    gpio_set_pin_output(DATA_PIN);
    gpio_write_pin_high(SELECT_PIN);
    gpio_set_pin_output(SELECT_PIN);
    wait_us(6);
    put((line ? 0x01 : 0) | (polarity ? 0x02 : 0)); // write, or not; the polarity
    if (line) {
        put(line);
        for (uint8_t i = 0; i < SHARP_H / 8; i++) put(dots[i]);
        put(0);
    }
    put(0);
    wait_us(2);
    gpio_write_pin_low(SELECT_PIN);
    wait_us(2);
    gpio_set_pin_input_low(SELECT_PIN); // let go of the wires
    gpio_set_pin_input_high(DATA_PIN);
    gpio_set_pin_input_high(CLOCK_PIN);
}

// Is a display's board holding RDY low, and nothing driving it high?
static bool held_low(void) {
    if (gpio_read_pin(SELECT_PIN)) return false;
    gpio_set_pin_input_high(SELECT_PIN);
    wait_us(5);
    const bool low = !gpio_read_pin(SELECT_PIN);
    if (low) gpio_set_pin_input_low(SELECT_PIN);
    return low;
}

static uint8_t reversed(uint8_t b) {
    b = b >> 4 | b << 4;
    b = (b & 0xCC) >> 2 | (b & 0x33) << 2;
    return (b & 0xAA) >> 1 | (b & 0x55) << 1;
}

// One column of the picture as a line of the display. With its pins to the front, line 1
// is at the left and a line's first dot at the bottom. A set bit is a white dot there.
static bool sharp_piece(uint8_t x, bool anyway) {
    uint8_t bits[SHARP_H / 8], dots[SHARP_H / 8];
    screen_column(&drawn, SHARP_W, SHARP_H, x, bits);
    if (!anyway && !memcmp(bits, sent[x], sizeof(bits))) return false;
    memcpy(sent[x], bits, sizeof(bits));
    for (uint8_t i = 0; i < sizeof(bits); i++) dots[i] = ~reversed(bits[sizeof(bits) - 1 - i]);
    sharp_send(x + 1, dots);
    return true;
}

// ---------------------------------------------------------------------------
// The OLED
// ---------------------------------------------------------------------------

static bool oled_write(const uint8_t *data, uint16_t length) {
    const bool ok = i2c_transmit(OLED_ADDRESS, data, length, OLED_TIMEOUT_MS) == I2C_STATUS_SUCCESS;
    refused       = ok ? 0 : refused + 1;
    return ok;
}

// The module maker's own sequence (HS91L02W2C01 data sheet), but for the first dot being
// at the end away from the pins (A0), which is the top here, and less contrast.
static bool oled_start(void) {
    static const uint8_t setup[] = {
        0x00,                               // commands follow
        0xAE, 0xD5, 0x80, 0xA8, OLED_W - 1, // off; clock; lines
        0xD3, 0x00, 0x40, 0x8D, 0x14,       // no offset; the charge pump on
        0x20, 0x02, 0xA0, 0xC8,             // a page at a time; which end is up
        0xDA, 0x00, 0x81, 0x7F,             // how the panel is wired; contrast
        0xD9, 0x1F, 0xDB, 0x40, 0xA4, 0xA6, // precharge; the RAM's picture, not inverted
    };
    return oled_write(setup, sizeof(setup));
}

static void oled_light(bool on) {
    const uint8_t command[] = {0x00, on ? 0xAF : 0xAE};
    if (oled_write(command, sizeof(command))) lit = on;
}

// A page: eight columns of the picture, all 128 dots of them.
static bool oled_piece(uint8_t page, bool anyway) {
    static uint8_t data[1 + OLED_H]; // DMA reads it
    uint8_t       *shown = (uint8_t *)sent + page * OLED_H;
    memset(data, 0, sizeof(data));
    for (uint8_t i = 0; i < 8; i++) {
        uint8_t bits[OLED_H / 8];
        screen_column(&drawn, OLED_W, OLED_H, page * 8 + i, bits);
        for (uint8_t y = 0; y < OLED_H; y++) data[1 + y] |= (bits[y >> 3] >> (y & 7) & 1) << i;
    }
    if (!anyway && !memcmp(data + 1, shown, OLED_H)) return false;
    const uint8_t where[] = {0x00, 0xB0 | page, 0x00, 0x10};
    data[0]               = 0x40; // the picture follows
    if (oled_write(where, sizeof(where)) && oled_write(data, sizeof(data))) memcpy(shown, data + 1, OLED_H);
    return true;
}

// ---------------------------------------------------------------------------
// Either
// ---------------------------------------------------------------------------

static bool piece(uint8_t i, bool anyway) {
    return kind == DISPLAY_SHARP ? sharp_piece(i, anyway) : oled_piece(i, anyway);
}

// Milliseconds until the polarity is due to switch.
static uint32_t polarity_due(void) {
    const uint32_t since = timer_elapsed32(polarity_at);
    return since < SHARP_POLARITY_MS ? SHARP_POLARITY_MS - since : 0;
}

static void rest(uint32_t ms) {
    if (kind == DISPLAY_SHARP) ms = MIN(ms, polarity_due());
    if (ms) chThdSleepMilliseconds(ms);
}

bool display_find(void) {
    static uint8_t quiet; // rounds in a row
    kind = DISPLAY_NONE;
    if (!held_low()) { // no display's board
        quiet = 0;
        return false;
    }
    if (oled_start()) {
        kind = DISPLAY_OLED;
        lit  = false;
    } else {
        if (++quiet < DISPLAY_ROUNDS) return false;
#    ifdef TRACKPAD_RDY_PIN
        palDisableLineEvent(TRACKPAD_RDY_PIN); // its edges are this file's own from here on
#    endif
        i2cStop(&I2C_DRIVER);
        kind = DISPLAY_SHARP;
    }
    quiet = 0;
    // What it shows at first is anybody's guess: draw all of it.
    memset(sent, 0xA5, sizeof(sent));
    next = clean = tick_piece = refused = 0;
    tick_at = timer_read32();
    news    = true;
    return true;
}

bool display_step(void) {
    const uint8_t pieces = kind == DISPLAY_SHARP ? SHARP_W : OLED_W / 8;
    if (!held_low() || refused >= OLED_FAILURES) {
        kind = DISPLAY_NONE;
        return false;
    }
    if (kind == DISPLAY_SHARP && !polarity_due()) {
        polarity_at += SHARP_POLARITY_MS; // a steady beat
        if (!polarity_due()) polarity_at = timer_read32();
        polarity = !polarity;
        sharp_send(0, NULL);
        rest(1); // the keys first
        return true;
    }
    if (news) {
        chSysLock();
        drawn = wanted;
        news  = false;
        chSysUnlock();
        clean = 0;
    }
    if (kind == DISPLAY_OLED && drawn.blank) { // dark, and no dot ages
        if (lit) oled_light(false);
        chThdSleepMilliseconds(20);
        return true;
    }
    if (timer_elapsed32(tick_at) >= DISPLAY_TICK_MS) {
        tick_at    = timer_read32();
        tick_piece = (tick_piece + 1) % pieces;
        piece(tick_piece, true);
        rest(DISPLAY_REST_MS);
        return true;
    }
    while (clean < pieces) {
        const bool changed = piece(next, false);
        next               = (next + 1) % pieces;
        clean++;
        if (changed) {
            rest(DISPLAY_REST_MS);
            return true;
        }
    }
    if (kind == DISPLAY_OLED && !lit) oled_light(true); // the picture is in
    rest(20);
    return true;
}

#endif // POINTING_DEVICE_ENABLE
