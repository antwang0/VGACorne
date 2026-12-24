// Host test for display.c, screen.c and how trackpad_thread.c finds a display: the three
// wires with a memory LCD that reads them bit by bit, an SSD1306 that takes I2C commands,
// and trackpads that must not be taken for either. With a file name as its argument it
// also draws both screens in every state (PBM), to look at.
// SPDX-License-Identifier: GPL-2.0-or-later
#include <stddef.h>
#include <stdio.h>
#include <string.h>

#include "quantum.h"
#include "hal.h"
#include "pointing_device.h"
#include "drivers/sensors/azoteq_iqs5xx.h"
#include "display.h"
#include "he_matrix.h"
#include "trackpad_thread.h"

void trackpad_thread_step(void);

static int      failures;
static uint32_t now_us, half_us, busy_us, longest_us;
static bool     locked;
#define FAULT(cond, ...)                                        \
    do {                                                        \
        if (cond) {                                             \
            if (failures++ < 10) printf(__VA_ARGS__), puts(""); \
        }                                                       \
    } while (0)

// --- the wires -----------------------------------------------------------------
#define SCL I2C1_SCL_PIN
#define SDA I2C1_SDA_PIN
#define RDY TRACKBALL_NCS_PIN
enum mode { IN_UP, IN_DOWN, IN_FLOATING, OUT, I2C };
static struct { enum mode mode; bool level; } mcu[64];
static enum { NOTHING, SHARP, OLED, PAD } there;
static uint32_t pad_starts_at, pad_fights; // it answers from then on; the MCU drove its line against it
static bool     pad_rdy;

static bool line(pin_t p) {
    if (mcu[p].mode == OUT) return mcu[p].level;
    if (p == RDY) {
        if (there == PAD) return pad_rdy;
        return there == NOTHING && mcu[p].mode == IN_UP; // the display's board pulls it down harder
    }
    return true;
}

// --- the memory LCD --------------------------------------------------------------
static struct {
    uint8_t  dots[68][20]; // as sent: bit 0 of the first byte is a line's first dot, set for white
    uint8_t  in[24];
    int      bits, lines, switches;
    bool     selected, clk, data, polarity;
    uint32_t selected_at, clocked_at, switched_at;
} lcd;

static void lcd_wires(void) {
    if (there == PAD) pad_fights += mcu[RDY].mode == OUT && mcu[RDY].level;
    if (there != SHARP) return;
    const bool select = line(RDY), clk = line(SCL), data = line(SDA);
    if (select && !lcd.selected) {
        FAULT(clk, "FAIL: selected with the clock high");
        memset(lcd.in, 0, sizeof(lcd.in)), lcd.bits = 0, lcd.selected_at = now_us;
    } else if (!select && lcd.selected) {
        const bool write = lcd.in[0] & 1;
        FAULT(lcd.bits != (write ? 8 * 24 : 8 * 2), "FAIL: let go of after %d bits", lcd.bits);
        FAULT(now_us - lcd.clocked_at < 2, "FAIL: let go of too soon");
        FAULT(lcd.in[0] & ~3, "FAIL: mode %02X", lcd.in[0]);
        if (write) {
            FAULT(lcd.in[1] < 1 || lcd.in[1] > 68, "FAIL: line %u", lcd.in[1]);
            FAULT(lcd.in[22] || lcd.in[23], "FAIL: dots after the line's end");
            if (lcd.in[1] >= 1 && lcd.in[1] <= 68) memcpy(lcd.dots[lcd.in[1] - 1], lcd.in + 2, 20);
            lcd.lines++;
        }
        const bool polarity = lcd.in[0] & 2;
        if (polarity != lcd.polarity || !lcd.switched_at) { // the first line starts the clock
            lcd.polarity = polarity, lcd.switched_at = now_us, lcd.switches++;
        }
    } else if (select) {
        FAULT(clk && lcd.clk && data != lcd.data, "FAIL: data changes while the clock is high");
        if (clk && !lcd.clk) {
            FAULT(now_us - lcd.selected_at < 6, "FAIL: clocked too soon");
            if (lcd.bits < 8 * 24) lcd.in[lcd.bits / 8] |= data << lcd.bits % 8;
            lcd.bits++, lcd.clocked_at = now_us;
        }
    }
    lcd.selected = select, lcd.clk = clk, lcd.data = data;
}
static void watch(void) { // the longest a polarity lasts: 57 Hz at least
    static uint32_t worst;
    if (there != SHARP || !lcd.switched_at) return;
    const uint32_t lasts = now_us - lcd.switched_at;
    FAULT(lasts > 1000000 / 57 && lasts > worst, "FAIL: %u ms with one polarity", lasts / 1000);
    if (lasts > worst) worst = lasts;
}

// --- the OLED --------------------------------------------------------------------
static struct {
    uint8_t ram[4][128];
    int     page, column, pages; // written in all
    bool    on, set_up, pumped;
    bool    dead; // it no longer answers
} oled;

// --- the OLED in the corner ----------------------------------------------------------
// An SSD1312: 128 rows (SEG) of 8 pages (COM, 8 dots each, the least significant first).
static struct {
    bool    fitted;
    uint8_t ram[128][8];
    uint8_t from[2], to[2], at[2]; // row and page: the window, and where the next byte goes
    uint8_t mode;
    int     pieces; // in all
    bool    on, set_up, pumped;
    uint32_t longest_us; // the bus taken in one turn
} corner;
static i2c_status_t corner_takes(const uint8_t *d, uint16_t n) {
    if (d[0] == 0x40) {
        FAULT(corner.mode != 1, "FAIL: dots without the addressing mode");
        for (uint16_t i = 1; i < n; i++) {
            corner.ram[corner.at[0]][corner.at[1]] = d[i];
            if (corner.at[1]++ < corner.to[1]) continue;
            corner.at[1] = corner.from[1];
            if (corner.at[0]++ < corner.to[0]) continue;
            corner.at[0] = corner.from[0];
            FAULT(i != n - 1, "FAIL: more dots than the window holds");
        }
        FAULT(corner.at[0] != corner.from[0] || corner.at[1] != corner.from[1], "FAIL: fewer dots than the window holds");
        corner.pieces++;
        return I2C_STATUS_SUCCESS;
    }
    FAULT(d[0] != 0, "FAIL: control byte %02X", d[0]);
    for (uint16_t i = 1; i < n; i++) {
        const uint8_t c = d[i];
        if (c == 0x21 || c == 0x22) {
            FAULT(i + 2 >= n, "FAIL: window without its ends");
            const int k = c == 0x22;
            corner.from[k] = corner.at[k] = d[i + 1], corner.to[k] = d[i + 2], i += 2;
            FAULT(corner.from[k] > corner.to[k] || corner.to[k] > (k ? 7 : 127), "FAIL: window %u to %u", corner.from[k], corner.to[k]);
        } else if (c == 0xAE || c == 0xAF) {
            corner.on = c & 1;
            FAULT(corner.on && !(corner.set_up && corner.pumped), "FAIL: lit before it was set up");
            for (int x = 0; corner.on && x < 128; x++)
                FAULT(corner.ram[x][0] == 0x5A && corner.ram[x][7] == 0x5A, "FAIL: lit with dots nobody drew");
        } else if (c == 0x20 || c == 0x81 || c == 0xA8 || c == 0xD3 || c == 0xD5 || c == 0xD9 || c == 0xDA || c == 0xDB || c == 0x8D) {
            FAULT(++i >= n, "FAIL: command %02X without its value", c);
            if (c == 0x20) corner.mode = d[i];
            if (c == 0xA8) corner.set_up = d[i] == 63;
            if (c == 0x8D) corner.pumped = d[i] == 0x12;
            FAULT(c == 0x8D && corner.on && !corner.pumped, "FAIL: lit without its supply");
        } else {
            FAULT(c != 0x40 && c != 0xA1 && c != 0xC0 && c != 0xA4 && c != 0xA6, "FAIL: command %02X", c);
        }
    }
    return I2C_STATUS_SUCCESS;
}

static bool stopped = true; // the I2C driver
static void traffic(void) {
    FAULT(mcu[SCL].mode != I2C || mcu[SDA].mode != I2C, "FAIL: I2C without its pins");
    FAULT(there == SHARP && lcd.selected, "FAIL: the memory LCD is selected during I2C traffic");
    stopped = false;
}
i2c_status_t i2c_transmit(uint8_t address, const uint8_t *d, uint16_t n, uint16_t timeout) {
    traffic();
    FAULT(address != 0x78 && address != 0x7A, "FAIL: address %02X", address);
    FAULT(locked, "FAIL: I2C in a lock");
    now_us += (n + 1) * 25; // 400 kHz: the thread sleeps
    FAULT(n * 25u > timeout * 1000u, "FAIL: %u bytes don't make it in time", n);
    if (address == 0x7A) return corner.fitted ? corner_takes(d, n) : I2C_STATUS_TIMEOUT;
    if (there != OLED || oled.dead) return I2C_STATUS_TIMEOUT;
    if (d[0] == 0x40) {
        for (uint16_t i = 1; i < n; i++) {
            FAULT(oled.column > 127, "FAIL: past the end of a page");
            if (oled.column < 128) oled.ram[oled.page][oled.column++] = d[i];
        }
        oled.pages++;
        return I2C_STATUS_SUCCESS;
    }
    FAULT(d[0] != 0, "FAIL: control byte %02X", d[0]);
    for (uint16_t i = 1; i < n; i++) {
        const uint8_t c = d[i];
        if (c == 0xAE || c == 0xAF) {
            oled.on = c & 1;
            FAULT(oled.on && !(oled.set_up && oled.pumped), "FAIL: lit before it was set up");
        } else if ((c & 0xF8) == 0xB0) {
            FAULT((c & 7) > 3, "FAIL: page %u", c & 7);
            oled.page = c & 3;
        } else if (c < 0x10) {
            oled.column = (oled.column & 0xF0) | c;
        } else if (c < 0x20) {
            oled.column = (oled.column & 0x0F) | (c & 0xF) << 4;
        } else if (c == 0x20 || c == 0x81 || c == 0xA8 || c == 0xD3 || c == 0xD5 || c == 0xD9 || c == 0xDA || c == 0xDB || c == 0x8D) {
            FAULT(++i >= n, "FAIL: command %02X without its value", c);
            if (c == 0x20) FAULT(d[i] != 2, "FAIL: not a page at a time");
            if (c == 0xA8) oled.set_up = d[i] == 31;
            if (c == 0x8D) oled.pumped = d[i] == 0x14;
        } else {
            FAULT(c != 0x40 && c != 0xA0 && c != 0xC8 && c != 0xA4 && c != 0xA6, "FAIL: command %02X", c);
        }
    }
    return I2C_STATUS_SUCCESS;
}

// --- QMK and ChibiOS -------------------------------------------------------------
I2CDriver I2CD1;
void      i2cStop(I2CDriver *d) { (void)d, stopped = true; }
static void mode(pin_t p, enum mode m) { mcu[p].mode = m, lcd_wires(); }
void        gpio_set_pin_input(pin_t p) { mode(p, IN_FLOATING); }
void        gpio_set_pin_input_low(pin_t p) { mode(p, IN_DOWN); }
void        gpio_set_pin_input_high(pin_t p) { mode(p, IN_UP); }
void        gpio_set_pin_output(pin_t p) {
    if (p == SCL || p == SDA) FAULT(!stopped, "FAIL: a bus pin taken from the running I2C driver");
    mode(p, OUT);
}
void gpio_write_pin(pin_t p, int level) { mcu[p].level = level, lcd_wires(); }
void gpio_write_pin_high(pin_t p) { gpio_write_pin(p, 1); }
void gpio_write_pin_low(pin_t p) { gpio_write_pin(p, 0); }
int  gpio_read_pin(pin_t p) { return line(p); }
void palSetLineMode(pin_t p, int m) {
    FAULT(m != (PAL_MODE_ALTERNATE(4) | PAL_OUTPUT_TYPE_OPENDRAIN), "FAIL: pin mode %x", m);
    mode(p, I2C);
}
int  palReadLine(pin_t p) { return line(p); }
void palEnableLineEvent(pin_t p, int m) { (void)p, (void)m; }
void palDisableLineEvent(pin_t p) { (void)p; }
static uint32_t stretch; // since the thread last slept
static void     busy(uint32_t us) {
    now_us += us, busy_us += us, stretch += us;
    if (stretch > longest_us) longest_us = stretch;
}
void wait_us(uint32_t us) { busy(us); }
void chSysPolledDelayX(uint32_t cycles) {
    FAULT(cycles < CPU_CLOCK / 2200000, "FAIL: clocked faster than 1.1 MHz");
    if (++half_us % 2) busy(1);
}
void wait_ms(uint32_t ms) {
    FAULT(locked, "FAIL: asleep in a lock");
    for (stretch = 0; ms; ms--) now_us += 1000, watch();
}
void     chThdSleepMilliseconds(uint32_t ms) { wait_ms(ms); }
void     chSysLock(void) { failures += locked, locked = true; }
void     chSysUnlock(void) { failures += !locked, locked = false; }
void     chThdCreateStatic(void *s, size_t n, int p, void (*f)(void *), void *a) { (void)s, (void)n, (void)p, (void)f, (void)a; }
uint32_t timer_read32(void) { return now_us / 1000; }
uint32_t timer_elapsed32(uint32_t since) { return now_us / 1000 - since; }
uint8_t  get_mods(void) { return 0; }
msg_t    palWaitLineTimeoutS(pin_t p, sysinterval_t ms) {
    for (uint32_t t = 0; t < ms; t++) {
        now_us += 1000, stretch = 0;
        pad_rdy = there == PAD && now_us >= pad_starts_at && now_us / 1000 % 10 < 6;
        if (line(p)) return MSG_OK;
    }
    return MSG_TIMEOUT;
}

// The trackpad's driver
static bool pad_answers(void) {
    traffic();
    return there == PAD && now_us >= pad_starts_at;
}
static bool init_pad(void) {
    static bool once; // QMK sets the pins up only once
    if (!once) once = true, palSetLineMode(SCL, PAL_MODE_ALTERNATE(4) | PAL_OUTPUT_TYPE_OPENDRAIN), palSetLineMode(SDA, PAL_MODE_ALTERNATE(4) | PAL_OUTPUT_TYPE_OPENDRAIN);
    return pad_answers();
}
i2c_status_t azoteq_iqs5xx_get_base_data(azoteq_iqs5xx_base_data_t *d) { return (void)d, pad_answers() ? I2C_STATUS_SUCCESS : I2C_STATUS_TIMEOUT; }
static report_mouse_t           unused(report_mouse_t r) { return failures++, r; }
static void                     set_cpi(uint16_t c) { (void)c; }
static uint16_t                 get_cpi(void) { return 600; }
static const pointing_device_driver_t stock = {init_pad, unused, set_cpi, get_cpi};
const pointing_device_driver_t *pointing_device_driver = &stock;

// --- the test --------------------------------------------------------------------
static void run(uint32_t ms) { for (const uint32_t end = now_us + ms * 1000; now_us < end;) trackpad_thread_step(); }
static void plug(int what) {
    there = NOTHING, run(1500);
    there = what, pad_rdy = false;
    memset(&lcd, 0, sizeof(lcd)), memset(&oled, 0, sizeof(oled));
    memset(lcd.dots, 0x5A, sizeof(lcd.dots)), memset(oled.ram, 0x5A, sizeof(oled.ram)); // whatever it wakes up with
}
static bool ink(const screen_t *s, int w, int h, int x, int y) {
    uint8_t bits[SCREEN_MAX_H / 8];
    screen_column(s, w, h, x, bits);
    return bits[y / 8] >> (y % 8) & 1;
}
static bool lcd_shows(const screen_t *s) {
    for (int x = 0; x < 68; x++)
        for (int y = 0; y < 160; y++)
            // Sharp's figure 6-12, with the pins to the front: line 1 is the left column, its first dot at the bottom
            if ((lcd.dots[x][(159 - y) / 8] >> ((159 - y) % 8) & 1) == ink(s, 68, 160, x, y)) return false; // ink is dark
    return true;
}
static bool oled_shows(const screen_t *s) {
    for (int x = 0; x < 32; x++)
        for (int y = 0; y < 128; y++)
            if ((oled.ram[x / 8][y] >> (x % 8) & 1) != ink(s, 32, 128, x, y)) return false;
    return true;
}
static bool corner_shows(const screen_t *s) {
    for (int x = 0; x < 128; x++)
        for (int y = 0; y < 64; y++)
            if ((corner.ram[x][y / 8] >> (y % 8) & 1) != ink(s, 128, 64, x, y)) return false;
    return true;
}
static int inked(const screen_t *s, int w, int h, int y0, int y1) {
    int n = 0;
    for (int x = 0; x < w; x++)
        for (int y = y0; y < y1; y++) n += ink(s, w, h, x, y);
    return n;
}
static bool same(const screen_t *a, const screen_t *b, int w, int h) {
    for (int x = 0; x < w; x++)
        for (int y = 0; y < h; y++)
            if (ink(a, w, h, x, y) != ink(b, w, h, x, y)) return false;
    return true;
}
#define FOUND trackpad_thread_stats().found
#define CHECK(cond, msg)                                   \
    do {                                                   \
        if (!(cond)) {                                     \
            printf("FAIL: %s (line %d)\n", msg, __LINE__); \
            return 1;                                      \
        }                                                  \
        printf("ok   %s\n", msg);                          \
    } while (0)

static const screen_t base = {.layer = "BASE", .key = "J", .actuation = 96, .step = 19};
#define STATES 7
static screen_t state(int i) {
    screen_t s = base;
    if (i == 1) strcpy(s.layer, "RAISE"), s.profile = 1, s.caps_lock = true, s.actuation = 64, s.rapid = true;
    if (i == 2) strcpy(s.layer, "ADJUST"), strcpy(s.key, "ESC"), s.live = true, s.depth = 130;
    if (i == 3) s.link_fault = HE_LINK_NO_CABLE;
    if (i == 4) s.problem = HE_KEY_ODD_REST, strcpy(s.problem_key, "Q");
    if (i == 5) s.calibrating = true;
    if (i == 6) s.blank = true;
    return s;
}
static void draw(const char *path, bool lying) { // all but the blank one side by side, both sizes, as they look
    FILE     *f = fopen(path, "w");
    if (lying) { // the one that lies down: two rows of three
        const int W = 3 * 136 + 8, H = 2 * 72 + 8;
        fprintf(f, "P2\n%d %d\n2\n", W, H);
        for (int y = 0; y < H; y++) {
            for (int x = 0; x < W; x++) {
                const int u = x - 8, v = y - 8;
                int       dot = 1;
                if (u >= 0 && v >= 0 && u % 136 < 128 && v % 72 < 64) {
                    const screen_t s = state(u / 136 + 3 * (v / 72));
                    dot              = ink(&s, 128, 64, u % 136, v % 72) ? 2 : 0;
                }
                fprintf(f, "%d ", dot);
            }
            fputc('\n', f);
        }
        fclose(f);
        return;
    }
    const int W = (STATES - 1) * 76 + 8, H = 160 + 128 + 24;
    fprintf(f, "P2\n%d %d\n2\n", W, H);
    for (int y = 0; y < H; y++) {
        for (int x = 0; x < W; x++) {
            const screen_t s = state((x - 8) / 76 % STATES);
            const int      u = x < 8 ? -1 : (x - 8) % 76, v = y - 176;
            int            dot = 1; // the background
            if (u >= 0 && u < 68 && y >= 8 && y < 168) dot = ink(&s, 68, 160, u, y - 8) ? 0 : 2;
            if (u >= 18 && u < 50 && v >= 0 && v < 128) dot = ink(&s, 32, 128, u - 18, v) ? 2 : 0;
            fprintf(f, "%d ", dot);
        }
        fputc('\n', f);
    }
    fclose(f);
}

int main(int argc, char **argv) {
    if (argc > 1) return draw(argv[1], argc > 2), 0;
    screen_t s = base;
    trackpad_thread_setup();
    pointing_device_driver->init();
    display_show(&s);
    run(3000);
    CHECK(FOUND == TRACKPAD_NONE && display_found() == DISPLAY_NONE, "nothing there: nothing is found");

    // The memory LCD
    plug(SHARP);
    run(3000);
    CHECK(FOUND == TRACKPAD_DISPLAY && display_found() == DISPLAY_SHARP, "a nice!view is found by its board's resistor");
    CHECK(lcd_shows(&s), "and shows the whole picture, dot for dot");
    run(100);
    int lines = lcd.lines;
    run(1100);
    CHECK(lcd.lines - lines <= 3, "a picture that stands still isn't sent over and over");
    int switches = lcd.switches;
    busy_us = 0, run(1000);
    printf("     polarity switched %d times a second, %u us busy\n", lcd.switches - switches, busy_us);
    CHECK(lcd.switches - switches >= 55 && lcd.switches - switches <= 70, "but its polarity switches 57 to 70 times a second");
    CHECK(busy_us < 5000, "in less than 0.5 % of the time");
    CHECK(mcu[RDY].mode == IN_DOWN, "its select line rests at ground, not half way up");
    const uint32_t from = now_us;
    s = state(2), display_show(&s);
    busy_us = longest_us = 0, lines = lcd.lines;
    while (!lcd_shows(&s) && now_us - from < 1000000) trackpad_thread_step();
    printf("     a new layer is drawn in %u ms, %d lines, %u us each\n", (now_us - from) / 1000, lcd.lines - lines, busy_us / (lcd.lines - lines));
    CHECK(now_us - from < 250000, "another layer shows within a quarter of a second");
    CHECK(longest_us < 250, "the key scan never waits longer than 0.25 ms for it");
    lines = lcd.lines;
    s.depth += 8, display_show(&s), run(60);
    CHECK(lcd_shows(&s) && lcd.lines - lines < 20, "a key moving redraws just the bar");
    lcd.dots[33][7] ^= 0x10;
    run(40000);
    CHECK(lcd_shows(&s), "a dot upset by a spark is put right within a minute");
    s = state(6), display_show(&s), trackpad_thread_pause(true);
    run(500), switches = lcd.switches, run(1000);
    CHECK(lcd_shows(&s), "blank while the computer sleeps");
    CHECK(lcd.switches - switches >= 55, "and its polarity still switches");
    trackpad_thread_pause(false);
    s = base, display_show(&s), run(300);
    CHECK(lcd_shows(&s), "back when it wakes");
    there = NOTHING;
    run(100);
    CHECK(FOUND == TRACKPAD_NONE && display_found() == DISPLAY_NONE, "unplugged: noticed");
    CHECK(mcu[SCL].mode == I2C && mcu[SDA].mode == I2C, "and the bus goes back to I2C");

    // The OLED
    plug(OLED);
    run(2000);
    CHECK(FOUND == TRACKPAD_DISPLAY && display_found() == DISPLAY_OLED, "an OLED is found by its address");
    CHECK(oled_shows(&s) && oled.on, "it shows the whole picture, dot for dot, and is lit");
    s = state(1), display_show(&s), longest_us = 0, run(60);
    CHECK(oled_shows(&s), "another layer shows within 60 ms");
    CHECK(longest_us < 50, "and the key scan doesn't wait for it");
    int pages = oled.pages;
    run(1000);
    CHECK(oled.pages - pages <= 3, "a picture that stands still isn't sent over and over");
    s = state(6), display_show(&s), run(100);
    CHECK(!oled.on, "blank turns it off");
    pages = oled.pages, trackpad_thread_pause(true), run(3000), trackpad_thread_pause(false);
    CHECK(!oled.on && oled.pages == pages, "off and quiet while the computer sleeps");
    s = base, display_show(&s), run(100);
    CHECK(oled.on && oled_shows(&s), "lit again by the next key, with the right picture");
    oled.dead = true;
    run(6000);
    CHECK(display_found() != DISPLAY_OLED, "one that stops answering is given up");
    plug(OLED);
    run(3000);
    CHECK(display_found() == DISPLAY_OLED && oled_shows(&s) && oled.on, "and found again once it is back");

    // The OLED in the corner, with nothing in the bay, then a trackpad, on the same bus
    plug(NOTHING);
    run(3000);
    CHECK(display_found() == DISPLAY_NONE, "no display anywhere: none is found");
    corner.fitted = true, memset(corner.ram, 0x5A, sizeof(corner.ram));
    run(3000);
    CHECK(display_found() == DISPLAY_CORNER && FOUND == TRACKPAD_NONE, "one in the corner is found with nothing in the bay");
    CHECK(corner_shows(&s) && corner.on, "it shows the whole picture, dot for dot, and is lit");
    plug(PAD), pad_starts_at = now_us;
    run(3000);
    CHECK(FOUND == TRACKPAD_PAD && display_found() == DISPLAY_CORNER, "a trackpad is found beside it");
    const uint32_t since = now_us;
    uint32_t       reads = trackpad_thread_stats().reads;
    s = state(1), display_show(&s);
    while (!corner_shows(&s) && now_us - since < 1000000) trackpad_thread_step();
    printf("     a new layer is drawn in %u ms, beside the trackpad\n", (now_us - since) / 1000);
    CHECK(now_us - since < 150000, "another layer shows within 0.15 s");
    CHECK(trackpad_thread_stats().reads - reads + 1 >= (now_us - since) / 10000, "and the trackpad is read as often as ever");
    pages = corner.pieces;
    run(1000);
    CHECK(corner.pieces - pages <= 3, "a picture that stands still isn't sent over and over");
    s = state(2), display_show(&s), run(300), pages = corner.pieces;
    s.depth += 2, display_show(&s), run(100);
    CHECK(corner_shows(&s) && corner.pieces - pages <= 2, "a key moving redraws just the bar's end");
    corner.ram[33][7] ^= 0x10;
    run(6000);
    CHECK(corner_shows(&s), "a dot upset by a spark is put right within seconds");
    s = state(6), display_show(&s), run(100);
    CHECK(!corner.on && !corner.pumped, "blank turns it off, its supply too");
    s = base, display_show(&s), run(300);
    CHECK(corner.on && corner_shows(&s), "lit again by the next key, with the right picture");
    s = state(6), display_show(&s), trackpad_thread_pause(true), run(200);
    pages = corner.pieces, reads = trackpad_thread_stats().reads, run(3000);
    CHECK(!corner.on && corner.pieces == pages && trackpad_thread_stats().reads == reads, "dark while the computer sleeps, and the bus quiet");
    trackpad_thread_pause(false), s = base, display_show(&s), run(300);
    CHECK(corner.on && corner_shows(&s), "back when it wakes");
    corner.fitted = false, run(6000);
    CHECK(display_found() == DISPLAY_NONE && FOUND == TRACKPAD_PAD, "one that stops answering is given up, and the trackpad works on");
    corner.fitted = true, memset(&corner.on, 0, sizeof(corner) - offsetof(typeof(corner), on)), memset(corner.ram, 0x5A, sizeof(corner.ram));
    run(3000);
    CHECK(display_found() == DISPLAY_CORNER && corner_shows(&s) && corner.on, "and found again once it is back");
    corner.fitted = false, run(6000);

    // Trackpads: not to be mistaken for a display's board
    plug(PAD), pad_starts_at = now_us, pad_fights = 0;
    run(3000);
    CHECK(FOUND == TRACKPAD_PAD && display_found() == DISPLAY_NONE, "a trackpad in its place is found");
    plug(PAD), pad_starts_at = now_us + 1200000, pad_fights = 0;
    run(5000);
    CHECK(FOUND == TRACKPAD_PAD && pad_fights == 0, "one that is silent for its first 1.2 s isn't taken for a display");
    plug(PAD), pad_starts_at = now_us + 9000000;
    run(8000);
    CHECK(display_found() == DISPLAY_SHARP, "one that keeps silent for longer is ...");
    pad_starts_at = now_us, pad_rdy = true;
    run(4000);
    CHECK(FOUND == TRACKPAD_PAD, "... until it raises its line");

    // The pictures
    for (int i = 0; i < 3; i++) {
        const int w = i == 2 ? 128 : i ? 32 : 68, h = i == 2 ? 64 : i ? 128 : 160;
        screen_t  a = base, b = base;
        for (int f = HE_LINK_NO_CABLE; f <= HE_LINK_SAG; f++) {
            for (int g = f + 1; g <= HE_LINK_SAG; g++) {
                a.link_fault = f, b.link_fault = g;
                CHECK(!same(&a, &b, w, h), "two faults of the left half look different");
            }
        }
        a = b = base, a.actuation = 90, b.actuation = 96;
        CHECK(!same(&a, &b, w, h), "a tenth of a millimetre shows");
        a.actuation = 97, b.key[0] = 'K';
        CHECK(!same(&a, &b, w, h), "so does which key it is");
        a = b = base, a.live = b.live = true, b.depth = HE_FULL_TRAVEL;
        CHECK(inked(&b, w, h, 0, h) > inked(&a, w, h, 0, h) + 300, "a key bottomed out fills the bar");
        a = base, a.key[0] = 0;
        CHECK(!inked(&a, w, h, i == 2 ? 36 : h / 2, h), "no key pressed yet: no bar");
        a = state(6);
        CHECK(!inked(&a, w, h, 0, h), "blank is blank");
        a = base, strcpy(a.layer, "ADJUST"), b = base, strcpy(b.layer, "ADJ.");
        CHECK(same(&a, &b, w, h) == (i == 1), "a layer's name too long for the 0.91 inch OLED is cut short there");
        a = b = base, b.caps_lock = true;
        CHECK(!same(&a, &b, w, h), "Caps Lock shows");
        a.profile = 1;
        b         = base;
        CHECK(!same(&a, &b, w, h), "and the profile");
    }
    CHECK(failures == 0, "the wires: timing, polarity, one driver at a time, locks");
    printf("all passed\n");
    return 0;
}
