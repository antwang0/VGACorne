// Host test for corner.c: an SSD1312 at the end of six wires, which takes what the clock
// brings it and never answers, and its board's resistor on D/C.
// SPDX-License-Identifier: GPL-2.0-or-later
#include <stdio.h>
#include <string.h>

#include "quantum.h"
#include "hal.h"
#include "corner.h"
#include "he_matrix.h"

void corner_step(void);

static int      failures;
static uint32_t now_us, busy_us, longest_us;
static bool     locked;
#define FAULT(cond, ...)                                        \
    do {                                                        \
        if (cond) {                                             \
            if (failures++ < 10) printf(__VA_ARGS__), puts(""); \
        }                                                       \
    } while (0)

// --- the wires -------------------------------------------------------------------
#define CS CORNER_CS_PIN
#define DC CORNER_DC_PIN
#define SCK CORNER_SCK_PIN
#define SDI CORNER_SDI_PIN
enum mode { FLOATING, IN_UP, IN_DOWN, OUT, SPI };
static struct { enum mode mode; bool level; uint32_t since; } mcu[64];
static bool started; // the SPI driver
static bool fitted;

static bool line(pin_t p) {
    if (mcu[p].mode == OUT) return mcu[p].level;
    FAULT(mcu[p].mode != IN_UP, "FAIL: read without its pull-up");
    FAULT(p == DC && now_us - mcu[p].since < 10, "FAIL: read before the line has settled");
    return !(p == DC && fitted);
}

// --- the display -------------------------------------------------------------------
// 128 rows (SEG) of 8 pages (COM, 8 dots each, the least significant first)
static struct {
    uint8_t ram[128][8];
    uint8_t from[2], to[2], at[2]; // row and page: the window, and where the next byte goes
    uint8_t mode;                  // of addressing: 2 after a reset
    int     pieces, bytes;         // in all
    bool    on, set_up, pumped;
} oled;
static void reset(void) { // power-on, or a spark
    const int pieces = oled.pieces, bytes = oled.bytes;
    memset(&oled, 0, sizeof(oled)), memset(oled.ram, 0x5A, sizeof(oled.ram));
    oled.mode = 2, oled.to[0] = 127, oled.to[1] = 7, oled.pieces = pieces, oled.bytes = bytes;
}
static void takes_dots(const uint8_t *d, size_t n) {
    oled.pieces++;
    if (oled.mode != 1) { // not as it was told: they go anywhere
        for (size_t i = 0; i < n; i++) oled.ram[i % 128][1] = d[i];
        return;
    }
    for (size_t i = 0; i < n; i++) {
        oled.ram[oled.at[0]][oled.at[1]] = d[i];
        if (oled.at[1]++ < oled.to[1]) continue;
        oled.at[1] = oled.from[1];
        if (oled.at[0]++ < oled.to[0]) continue;
        oled.at[0] = oled.from[0];
        FAULT(i != n - 1, "FAIL: more dots than the window holds");
    }
    FAULT(oled.at[0] != oled.from[0] || oled.at[1] != oled.from[1], "FAIL: fewer dots than the window holds");
}
static void takes_commands(const uint8_t *d, size_t n) {
    for (size_t i = 0; i < n; i++) {
        const uint8_t c = d[i];
        if (c == 0x21 || c == 0x22) {
            FAULT(i + 2 >= n, "FAIL: window without its ends");
            const int k = c == 0x22;
            oled.from[k] = oled.at[k] = d[i + 1], oled.to[k] = d[i + 2], i += 2;
            FAULT(oled.from[k] > oled.to[k] || oled.to[k] > (k ? 7 : 127), "FAIL: window %u to %u", oled.from[k], oled.to[k]);
        } else if (c == 0xAE || c == 0xAF) {
            oled.on = c & 1;
            FAULT(oled.on && !(oled.set_up && oled.pumped), "FAIL: lit before it was set up");
        } else if (c == 0x20 || c == 0x81 || c == 0xA8 || c == 0xD3 || c == 0xD5 || c == 0xD9 || c == 0xDA || c == 0xDB || c == 0x8D) {
            FAULT(++i >= n, "FAIL: command %02X without its value", c);
            if (c == 0x20) oled.mode = d[i];
            if (c == 0xA8) oled.set_up = d[i] == 63;
            if (c == 0x8D) oled.pumped = d[i] == 0x12;
            FAULT(c == 0x8D && oled.on && !oled.pumped, "FAIL: lit without its supply");
        } else {
            FAULT(c != 0x40 && c != 0xA1 && c != 0xC0 && c != 0xA4 && c != 0xA6, "FAIL: command %02X", c);
        }
    }
}

// --- QMK and ChibiOS ---------------------------------------------------------------
static uint32_t stretch; // since the thread last slept
static void     mode(pin_t p, enum mode m) {
    FAULT(p != CS && p != DC && p != SCK && p != SDI, "FAIL: somebody else's pin");
    FAULT((p == SCK || p == SDI) && m == OUT, "FAIL: the clock or the data by hand");
    mcu[p].mode = m, mcu[p].since = now_us;
}
void gpio_set_pin_input_high(pin_t p) { mode(p, IN_UP); }
void gpio_set_pin_output(pin_t p) { mode(p, OUT); }
void gpio_write_pin(pin_t p, int level) { mcu[p].level = level; }
void gpio_write_pin_high(pin_t p) { gpio_write_pin(p, 1); }
void gpio_write_pin_low(pin_t p) { gpio_write_pin(p, 0); }
int  gpio_read_pin(pin_t p) { return line(p); }
void palSetLineMode(pin_t p, int m) {
    // AF5: SPI2 on PB13 and PB15 (data sheet, table 11). Push-pull, and not at the slowest: edges of 100 ns
    FAULT(p != B13 && p != B15, "FAIL: SPI2 isn't on that pin");
    FAULT(m != (PAL_MODE_ALTERNATE(5) | PAL_STM32_OSPEED_MID1), "FAIL: pin mode %x", m);
    mode(p, SPI);
}
SPIDriver SPID2;
static uint32_t byte_ns;
static bool     rested = true; // since the last piece of the picture
void spiStart(SPIDriver *d, const SPIConfig *c) {
    FAULT(d != &SPID2 || started, "FAIL: SPI started twice");
    FAULT(c->cr1 & (SPI_CR1_CPHA | SPI_CR1_CPOL | SPI_CR1_LSBFIRST), "FAIL: the wrong SPI mode");
    byte_ns = 8 * 1000 * (2 << (c->cr1 >> 3 & 7)) / 45; // from PCLK1, 45 MHz
    FAULT(byte_ns < 8 * 50, "FAIL: clocked faster than 20 MHz");
    started = true;
}
void spiStop(SPIDriver *d) { (void)d, started = false; }
void spiSend(SPIDriver *d, size_t n, const void *data) {
    (void)d;
    FAULT(locked || !started, "FAIL: SPI in a lock, or without its driver");
    FAULT(mcu[SCK].mode != SPI || mcu[SDI].mode != SPI, "FAIL: SPI without its pins");
    FAULT(mcu[CS].mode != OUT || mcu[DC].mode != OUT || line(CS), "FAIL: not selected, or D/C left open");
    now_us += n * byte_ns / 1000, stretch = 0; // the thread sleeps
    oled.bytes += n;
    FAULT(line(DC) && !rested, "FAIL: no rest between two pieces");
    if (line(DC)) rested = false;
    if (!fitted) return;
    if (line(DC)) takes_dots(data, n);
    else takes_commands(data, n);
}
void wait_us(uint32_t us) {
    now_us += us, busy_us += us, stretch += us;
    if (stretch > longest_us) longest_us = stretch;
}
void chThdSleepMilliseconds(uint32_t ms) {
    FAULT(locked, "FAIL: asleep in a lock");
    FAULT(started && !line(CS), "FAIL: left selected");
    now_us += ms * 1000, stretch = 0;
    if (ms) rested = true;
}
void     chSysLock(void) { failures += locked, locked = true; }
void     chSysUnlock(void) { failures += !locked, locked = false; }
static int threads;
void     chThdCreateStatic(void *s, size_t n, int p, void (*f)(void *), void *a) { (void)s, (void)n, (void)f, (void)a, threads += p > NORMALPRIO; }
uint32_t timer_read32(void) { return now_us / 1000; }
uint32_t timer_elapsed32(uint32_t since) { return now_us / 1000 - since; }

// --- the test ------------------------------------------------------------------------
static void run(uint32_t ms) { for (const uint32_t end = now_us + ms * 1000; now_us < end;) corner_step(); }
static bool ink(const screen_t *s, int x, int y) {
    uint8_t bits[SCREEN_MAX_H / 8];
    screen_column(s, 128, 64, x, bits);
    return bits[y / 8] >> (y % 8) & 1;
}
static bool shows(const screen_t *s) {
    for (int x = 0; x < 128; x++)
        for (int y = 0; y < 64; y++)
            if ((oled.ram[x][y / 8] >> (y % 8) & 1) != ink(s, x, y)) return false;
    return true;
}
#define CHECK(cond, msg)                                   \
    do {                                                   \
        if (!(cond)) {                                     \
            printf("FAIL: %s (line %d)\n", msg, __LINE__); \
            return 1;                                      \
        }                                                  \
        printf("ok   %s\n", msg);                          \
    } while (0)

int main(void) {
    screen_t s = {.layer = "BASE", .key = "J", .actuation = 96, .step = 19};
    corner_setup();
    CHECK(threads == 1, "it has a thread of its own, above the main loop");
    corner_show(&s);
    run(3000);
    CHECK(!corner_found() && !oled.bytes, "nothing there: nothing is found, and nothing sent");
    for (pin_t p = B12; p <= B15; p++) CHECK(mcu[p].mode == IN_UP, "and none of its pins floats or drives");

    reset(), fitted = true;
    run(1100);
    CHECK(corner_found(), "a display is found by its board's resistor, within a second");
    CHECK(shows(&s) && oled.on, "it shows the whole picture, dot for dot, and is lit");
    const uint32_t since = now_us;
    int            pieces;
    strcpy(s.layer, "ADJUST"), strcpy(s.key, "ESC"), s.profile = 1, s.live = true, s.depth = 130;
    corner_show(&s), longest_us = busy_us = 0;
    while (!shows(&s) && now_us - since < 1000000) corner_step();
    printf("     a new layer is drawn in %u ms\n", (now_us - since) / 1000);
    CHECK(now_us - since < 45000, "another layer shows within 45 ms");
    CHECK(longest_us <= 20, "and the key scan doesn't wait for it");
    run(100), pieces = oled.pieces;
    run(4000);
    CHECK(oled.pieces - pieces <= 9, "a picture that stands still isn't sent over and over");
    pieces = oled.pieces, s.depth += 2, corner_show(&s), run(60);
    CHECK(shows(&s) && oled.pieces - pieces <= 2, "a key moving redraws just the bar's end");
    oled.ram[33][7] ^= 0x10;
    run(6000);
    CHECK(shows(&s), "a dot upset by a spark is put right within seconds");
    reset(), run(6000);
    CHECK(shows(&s) && oled.on, "so is a display that the spark has reset");

    screen_t blank = {.blank = true};
    corner_show(&blank), run(100);
    CHECK(!oled.on && !oled.pumped, "blank turns it off, its supply too");
    pieces = oled.bytes, run(5000);
    CHECK(oled.bytes == pieces, "and then it is left alone");
    corner_show(&s), run(60);
    CHECK(oled.on && shows(&s), "lit again by the next key, with the right picture");
    corner_show(&blank), run(100), reset();
    corner_show(&s), run(60);
    CHECK(oled.on && shows(&s), "even if it was reset in the dark");

    fitted = false, run(1000);
    CHECK(!corner_found() && !started, "taken away: noticed");
    for (pin_t p = B12; p <= B15; p++) CHECK(mcu[p].mode == IN_UP, "and its pins let go of");
    reset(), fitted = true, run(1100);
    CHECK(corner_found() && shows(&s) && oled.on, "and found again once it is back");
    CHECK(failures == 0, "the wires: SPI mode and speed, D/C, select, supply before light, locks");
    printf("all passed\n");
    return 0;
}
