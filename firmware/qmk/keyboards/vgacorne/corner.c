// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// A 1.09" OLED with an SSD1312, lying on its side: 128 dots wide and 64 high. It takes the
// picture a column at a time, as eight bytes from the top down.
//
// It only listens, so it can't be asked whether it is there. Its board says so: a resistor
// there holds D/C low against the MCU's pull-up. That line is free between two transfers.
//
// Only what has changed is sent, sixteen columns at a time. DMA moves them in 0.2 ms while
// the keys are scanned; then this thread rests, so that the main loop gets on. Now and then
// it sends one more piece all the same, and in each round the settings too: a display that
// a spark has upset, or reset, is right again within seconds.

#include "quantum.h"
#include "corner.h"

#ifdef CORNER_CS_PIN

#    include <ch.h>
#    include <hal.h>

#    define CORNER_W 128
#    define CORNER_H 64
#    define CORNER_BAND 16 // columns in a piece
#    define PIECES (CORNER_W / CORNER_BAND)

#    ifndef CORNER_START_MS
#        define CORNER_START_MS 200 // its board lets go of the chip's reset some 80 ms after power-on
#    endif
#    ifndef CORNER_LOOK_MS
#        define CORNER_LOOK_MS 1000 // while it isn't there
#    endif
#    ifndef CORNER_REST_MS
#        define CORNER_REST_MS 2 // between two pieces of a picture
#    endif
#    ifndef CORNER_TICK_MS
#        define CORNER_TICK_MS 500 // the extra piece
#    endif
// Which way up the picture is: as in BuyDisplay's example for a display lying down. The
// drawing in its data sheet says the opposite for the lines, so if the picture is upside
// down and mirrored, make them 0xC8. Just mirrored: columns 0xA0. Just upside down: both.
#    ifndef CORNER_COLUMNS
#        define CORNER_COLUMNS 0xA1
#    endif
#    ifndef CORNER_LINES
#        define CORNER_LINES 0xC0
#    endif
#    ifndef CORNER_CONTRAST
#        define CORNER_CONTRAST 0x60 // the dimmer, the longer it lasts
#    endif

static bool     found;
static screen_t wanted, drawn; // from the main loop; what the thread is drawing
static bool     news;          // ``wanted`` isn't what is being drawn

static uint8_t  sent[PIECES][CORNER_BAND * CORNER_H / 8]; // what the display shows ...
static uint8_t  known;                                    // ... a bit for each piece that it surely does
static uint8_t  next;                                     // the piece to look at next
static uint8_t  clean;                                    // so many in a row are as they should be
static uint8_t  tick_piece;                               // whose turn it is for the extra sending
static uint32_t tick_at;
static bool     lit, ready; // the settings are in

static THD_WORKING_AREA(corner_stack, 1024);

void corner_show(const screen_t *screen) {
    chSysLock();
    if (memcmp(&wanted, screen, sizeof(wanted))) {
        wanted = *screen;
        news   = true;
    }
    chSysUnlock();
}

bool corner_found(void) {
    return found;
}

// Mode 0, most significant bit first, PCLK1 / 8: 5.6 MHz. The chip takes 20.
static const SPIConfig spi = {.cr1 = SPI_CR1_BR_1};

static void send(bool dots, const uint8_t *data, size_t length) {
    gpio_write_pin(CORNER_DC_PIN, dots);
    gpio_write_pin_low(CORNER_CS_PIN);
    spiSend(&CORNER_SPI, length, data); // sleeps meanwhile
    gpio_write_pin_high(CORNER_CS_PIN);
}

// Is its board holding D/C low?
static bool there(void) {
    gpio_set_pin_input_high(CORNER_DC_PIN);
    wait_us(20);
    if (gpio_read_pin(CORNER_DC_PIN)) return false;
    gpio_write_pin_low(CORNER_DC_PIN);
    gpio_set_pin_output(CORNER_DC_PIN);
    return true;
}

// The wires while nothing is there: quiet, and none left floating.
static void let_go(void) {
    if (found) spiStop(&CORNER_SPI);
    found = false;
    gpio_set_pin_input_high(CORNER_CS_PIN);
    gpio_set_pin_input_high(CORNER_DC_PIN);
    gpio_set_pin_input_high(CORNER_SCK_PIN);
    gpio_set_pin_input_high(CORNER_SDI_PIN);
}

// The chip makes the panel's 7.5 V itself (0x8D), and only while the panel is lit.
static void light(bool on) {
    static const uint8_t commands[2][3] = {{0xAE, 0x8D, 0x10}, {0x8D, 0x12, 0xAF}};
    send(false, commands[on], sizeof(commands[on]));
    lit = on;
}

// BuyDisplay's sequence for the ER-OLED1.09-2, but for how the picture's memory is written:
// a column of eight bytes after the other.
static void settle(void) {
    static const uint8_t settings[] = {
        0xD5, 0x80, 0xA8, CORNER_H - 1, 0xD3, 0x00, 0x40, // clock; lines; no offset
        0x20, 0x01, CORNER_COLUMNS, CORNER_LINES,         // a column at a time; which end is up
        0xDA, 0x10, 0x81, CORNER_CONTRAST,                // how the panel is wired; contrast
        0xD9, 0x22, 0xDB, 0x30, 0xA4, 0xA6,               // precharge; the memory's picture, not inverted
    };
    send(false, settings, sizeof(settings));
}

static void take_hold(void) {
    gpio_write_pin_high(CORNER_CS_PIN);
    gpio_set_pin_output(CORNER_CS_PIN);
    // The slowest edges that are fast enough: 10 ns
    palSetLineMode(CORNER_SCK_PIN, PAL_MODE_ALTERNATE(CORNER_SPI_PAL_MODE) | PAL_STM32_OSPEED_MID1);
    palSetLineMode(CORNER_SDI_PIN, PAL_MODE_ALTERNATE(CORNER_SPI_PAL_MODE) | PAL_STM32_OSPEED_MID1);
    spiStart(&CORNER_SPI, &spi);
    found = true;
    light(false); // it may have been on, with an old picture
    ready = false;
    news  = true;
}

// Sixteen columns of the picture, unless the display shows them already.
static void piece(uint8_t i, bool anyway) {
    static uint8_t dots[CORNER_BAND * CORNER_H / 8]; // on their way: DMA reads them
    const uint8_t  x = i * CORNER_BAND;
    for (uint8_t c = 0; c < CORNER_BAND; c++) screen_column(&drawn, CORNER_W, CORNER_H, x + c, dots + c * (CORNER_H / 8));
    if (!anyway && known >> i & 1 && !memcmp(dots, sent[i], sizeof(dots))) return;
    const uint8_t where[] = {0x21, x, x + CORNER_BAND - 1, 0x22, 0, CORNER_H / 8 - 1};
    send(false, where, sizeof(where));
    send(true, dots, sizeof(dots));
    memcpy(sent[i], dots, sizeof(dots));
    known |= 1 << i;
}

// One thing at a time, and a rest after it.
void corner_step(void) {
    if (!found) {
        if (!there()) {
            chThdSleepMilliseconds(CORNER_LOOK_MS);
            return;
        }
        take_hold();
    }
    if (news) {
        chSysLock();
        drawn = wanted;
        news  = false;
        chSysUnlock();
        clean = 0;
    }
    if (drawn.blank) { // dark, and no dot ages
        if (lit) light(false);
        ready = false;
        chThdSleepMilliseconds(20);
        return;
    }
    if (!ready) { // what it shows is anybody's guess: draw all of it
        settle();
        ready = true;
        known = clean = tick_piece = 0;
        tick_at                    = timer_read32();
    }
    uint32_t rest = CORNER_REST_MS;
    if (timer_elapsed32(tick_at) >= CORNER_TICK_MS) {
        tick_at = timer_read32();
        if (!there()) {
            let_go();
            return;
        }
        tick_piece = (tick_piece + 1) % PIECES;
        if (!tick_piece) {
            settle();
            if (lit) light(true);
        }
        piece(tick_piece, true);
    } else if (clean < PIECES) {
        piece(next, false);
        next = (next + 1) % PIECES;
        clean++;
    } else {
        if (!lit) light(true); // the picture is in
        rest = 20;
    }
    chThdSleepMilliseconds(rest);
}

static THD_FUNCTION(corner_thread, arg) {
    (void)arg;
    chThdSleepMilliseconds(CORNER_START_MS);
    while (true) corner_step();
}

// As the trackpad's thread: above the main loop, which never sleeps.
void corner_setup(void) {
    let_go();
    chThdCreateStatic(corner_stack, sizeof(corner_stack), NORMALPRIO + 1, corner_thread, NULL);
}

#else

void corner_setup(void) {}
void corner_show(const screen_t *screen) { (void)screen; }
bool corner_found(void) { return false; }

#endif
