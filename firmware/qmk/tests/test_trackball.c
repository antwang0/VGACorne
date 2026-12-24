// Host test for pmw3610.c and the module detection in trackpad_thread.c: the three
// wires with their pull-ups, a PMW3610 that reads and answers them bit by bit, and a
// trackpad on the same wires. Modules come and go while it runs.
// SPDX-License-Identifier: GPL-2.0-or-later
#include <stdio.h>
#include <string.h>

#include "quantum.h"
#include "hal.h"
#include "pointing_device.h"
#include "drivers/sensors/azoteq_iqs5xx.h"
#include "display.h"
#include "pmw3610.h"
#include "trackpad_thread.h"

void            trackpad_thread_step(void);
trackpad_kind_t trackpad_thread_find(void);

static int      failures;
static uint32_t now_us, busy_us; // the time, and how much of it the thread didn't sleep
static bool     locked;
#define FAULT(cond, ...)                             \
    do {                                             \
        if (cond) {                                  \
            if (failures++ < 10) printf(__VA_ARGS__), puts(""); \
        }                                            \
    } while (0)

// --- the wires ---------------------------------------------------------------
#define SCL I2C1_SCL_PIN
#define SDA I2C1_SDA_PIN
#define RDY TRACKBALL_NCS_PIN
enum mode { IN_UP, IN_DOWN, IN_FLOATING, OUT, I2C };
static struct { enum mode mode; bool level; } mcu[64];
static enum { NOTHING, BALL, PAD } module;
static bool pad_rdy, pad_mute; // what the pad drives it to; whether it answers
static int  against; // how often the MCU has driven RDY high, as a pad may pull it low

// --- the sensor ----------------------------------------------------------------
static struct {
    uint8_t  reg[2][128];
    int      page, bits;   // of this transfer
    uint8_t  shift, addr, out;
    int      index;        // byte of a burst
    bool     reading, driving, bit, clock_on, clk, ncs;
    uint32_t selected_at, addressed_at, clock_on_at, reset_at, frames_from;
    int16_t  x, y;         // moved since the last burst
    int      resets, writes, garbage;
} ball;

static uint8_t own_bits; // in the performance register, when it is read

static bool line(pin_t p) {
    if (mcu[p].mode == OUT) return mcu[p].level;
    if (p == RDY) {
        if (module == PAD) return pad_rdy;
        return mcu[p].mode == IN_DOWN ? false : true; // R1 on the module is weaker than the pull-down
    }
    if (p == SDA && module == BALL && ball.driving) return ball.bit;
    return true; // 4.7k
}

static void sensor_reset(void) {
    memset(ball.reg, 0, sizeof(ball.reg));
    ball.reg[0][0x00] = 0x3E, ball.reg[0][0x3F] = 0xC1, ball.reg[0][0x11] = 0x01;
    ball.reg[1][0x05] = 0x86;
    ball.page = 0, ball.clock_on = false, ball.x = ball.y = 0, ball.reset_at = now_us;
}
static uint8_t sensor_byte(void) { // the next one of a read
    if (ball.page == 0 && ball.addr == 0x12) {
        const bool    moved = ball.x || ball.y;
        const uint8_t b[7]  = {moved ? 0x80 : 0, (uint8_t)ball.x, (uint8_t)ball.y,
                               (uint8_t)((ball.x >> 8 & 0xF) << 4 | (ball.y >> 8 & 0xF)), 40, 0x01, 0x23};
        const int     i     = ball.index++;
        static uint8_t held[7];
        if (i == 0) memcpy(held, b, 7), ball.x = ball.y = 0;
        FAULT(i > 6, "FAIL: burst read past its end");
        return i > 6 ? 0 : held[i];
    }
    if (ball.page == 0 && ball.addr == 0x11) return ball.reg[0][0x11] ^ own_bits;
    if (ball.page == 0 && ball.addr == 0x2D) return now_us - ball.frames_from > 8000 ? 0x0F : 0;
    return ball.reg[ball.page][ball.addr];
}
static void sensor_write(uint8_t reg, uint8_t v) {
    ball.writes++;
    if (ball.page == 0 && reg == 0x3A) {
        FAULT(v != 0x5A, "FAIL: reset with %02X", v);
        sensor_reset(), ball.resets++;
        return;
    }
    if (reg == 0x41 && ball.page == 0) {
        ball.clock_on = v == 0xBA, ball.clock_on_at = now_us;
        FAULT(v != 0xBA && v != 0xB5, "FAIL: clock request %02X", v);
        return;
    }
    if (!ball.clock_on || now_us - ball.clock_on_at < 300) {
        ball.garbage++; // it doesn't take it
        return;
    }
    if (reg == 0x7F) { ball.page = v == 0xFF; return; }
    if (reg == 0x2D) ball.frames_from = now_us;
    ball.reg[ball.page][reg] = v;
}
// Called whenever a pin may have changed.
static void sensor(void) {
    static uint32_t written_at;
    against += mcu[RDY].mode == OUT && mcu[RDY].level;
    if (module != BALL) return;
    const bool ncs = line(RDY), clk = line(SCL);
    if (ncs != ball.ncs) {
        if (!ncs) {
            FAULT(now_us - written_at < 30, "FAIL: too soon after a write");
            FAULT(!clk, "FAIL: selected with the clock low (mode 3 rests high)");
            ball.bits = 0, ball.index = 0, ball.selected_at = now_us;
        } else {
            FAULT(ball.bits % 8, "FAIL: let go of after %d bits", ball.bits);
            if (!ball.reading) written_at = now_us;
        }
        ball.ncs = ncs, ball.driving = false, ball.reading = false;
    } else if (!ncs && clk != ball.clk) {
        FAULT(mcu[SCL].mode == I2C, "FAIL: selected during I2C traffic");
        if (clk) { // rising: the sensor takes a bit, or the MCU does
            if (!ball.reading) ball.shift = ball.shift << 1 | line(SDA);
            ball.bits++;
            if (ball.bits == 8) {
                ball.addr = ball.shift & 0x7F, ball.reading = !(ball.shift & 0x80), ball.addressed_at = now_us;
            } else if (ball.bits == 16 && !ball.reading) {
                sensor_write(ball.addr, ball.shift);
            }
        } else if (ball.reading) { // falling: the next bit comes out
            FAULT(ball.bits == 8 && now_us - ball.addressed_at < 4, "FAIL: tSRAD");
            FAULT(mcu[SDA].mode == OUT, "FAIL: both drive the data line");
            if (ball.bits % 8 == 0) ball.out = sensor_byte();
            ball.driving = true, ball.bit = ball.out >> (7 - ball.bits % 8) & 1;
        }
    }
    ball.clk = clk;
}

// --- a display in the corner, on the same bus ------------------------------------
// It listens all the time: the data line falling while the clock is high starts a
// transfer, and the byte after that is an address. Its own is 0x3D.
static struct {
    bool     fitted, scl, sda, listening, on;
    uint8_t  shift, bits;
    int      starts, pieces;
} oled = {.scl = true, .sda = true};
static void overhear(void) {
    const bool scl = line(SCL), sda = line(SDA);
    if (scl && oled.scl && sda != oled.sda) {
        oled.listening = !sda, oled.bits = 0, oled.starts += !sda;
    } else if (scl && !oled.scl && oled.listening) {
        oled.shift = oled.shift << 1 | sda;
        if (++oled.bits == 8) {
            FAULT(oled.shift >> 1 == 0x3D, "FAIL: the display takes the ball's traffic for its own");
            oled.listening = false;
        }
    }
    oled.scl = scl, oled.sda = sda;
}
static void wires(void) { sensor(), overhear(); }

// --- QMK and ChibiOS -----------------------------------------------------------
static bool stopped = true; // the I2C driver
I2CDriver   I2CD1;
void        i2cStop(I2CDriver *d) { (void)d, stopped = true; }
static void mode(pin_t p, enum mode m) { mcu[p].mode = m, wires(); }
void        gpio_set_pin_input(pin_t p) { mode(p, IN_FLOATING); }
void        gpio_set_pin_input_low(pin_t p) { mode(p, IN_DOWN); }
void        gpio_set_pin_input_high(pin_t p) { mode(p, IN_UP); }
void        gpio_set_pin_output(pin_t p) {
    if (p == SCL || p == SDA) FAULT(!stopped, "FAIL: a bus pin taken from the running I2C driver");
    mode(p, OUT);
}
void gpio_write_pin(pin_t p, int level) { mcu[p].level = level, wires(); }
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
void wait_us(uint32_t us) { now_us += us, busy_us += us; }
void wait_ms(uint32_t ms) { FAULT(locked, "FAIL: asleep in a lock"); now_us += ms * 1000; }
void chThdSleepMilliseconds(uint32_t ms) { wait_ms(ms); }
void chSysLock(void) { failures += locked, locked = true; }
void chSysUnlock(void) { failures += !locked, locked = false; }
void chThdCreateStatic(void *s, size_t n, int p, void (*f)(void *), void *a) { (void)s, (void)n, (void)p, (void)f, (void)a; }
uint32_t timer_read32(void) { return now_us / 1000; }
uint32_t timer_elapsed32(uint32_t since) { return now_us / 1000 - since; }
uint8_t  get_mods(void) { return 0; }
msg_t    palWaitLineTimeoutS(pin_t p, sysinterval_t ms) {
    for (uint32_t t = 0; t < ms; t++) {
        now_us += 1000;
        pad_rdy = module == PAD && now_us / 1000 % 10 < 6;
        if (line(p)) return MSG_OK;
    }
    return MSG_TIMEOUT;
}

// The trackpad's driver: any traffic puts all kinds of levels on the bus.
static bool traffic(void) {
    FAULT(mcu[SCL].mode != I2C || mcu[SDA].mode != I2C, "FAIL: I2C without its pins");
    FAULT(module == BALL && !line(RDY), "FAIL: the ball's sensor is selected during I2C traffic");
    stopped = false;
    return module == PAD && !pad_mute;
}
static int  pad_x;
static bool init_pad(void) {
    static bool once; // QMK sets the pins up only once
    if (!once) once = true, palSetLineMode(SCL, PAL_MODE_ALTERNATE(4) | PAL_OUTPUT_TYPE_OPENDRAIN), palSetLineMode(SDA, PAL_MODE_ALTERNATE(4) | PAL_OUTPUT_TYPE_OPENDRAIN);
    wait_ms(100);
    return traffic();
}
i2c_status_t i2c_transmit(uint8_t a, const uint8_t *d, uint16_t n, uint16_t t) { // for a display: see test_display.c
    (void)t, traffic();
    if (!oled.fitted || a != 0x7A) return I2C_STATUS_TIMEOUT;
    now_us += (n + 1) * 25; // the thread sleeps
    oled.pieces += d[0] == 0x40;
    if (d[0] == 0 && d[n - 1] == 0xAF) oled.on = true;
    return I2C_STATUS_SUCCESS;
}
void         chSysPolledDelayX(uint32_t cycles) { (void)cycles; }
i2c_status_t azoteq_iqs5xx_get_base_data(azoteq_iqs5xx_base_data_t *d) {
    if (!traffic()) return I2C_STATUS_TIMEOUT;
    d->number_of_fingers = pad_x != 0, d->x.h = (uint8_t)(pad_x >> 8), d->x.l = (uint8_t)pad_x;
    return I2C_STATUS_SUCCESS;
}
static report_mouse_t           unused(report_mouse_t r) { return failures++, r; }
static uint16_t                 pad_cpi = 600;
static void                     pad_set_cpi(uint16_t c) { traffic(), pad_cpi = c; }
static uint16_t                 pad_get_cpi(void) { return traffic() ? pad_cpi : 0; }
static const pointing_device_driver_t stock = {init_pad, unused, pad_set_cpi, pad_get_cpi};
const pointing_device_driver_t *pointing_device_driver = &stock;

// --- the test ------------------------------------------------------------------
static void run(uint32_t ms) { for (const uint32_t end = now_us + ms * 1000; now_us < end;) trackpad_thread_step(); }
static void plug(int what) {
    if (module != NOTHING && what != NOTHING) module = NOTHING, run(100); // no hand is faster
    module = what;
    if (what == BALL) memset(&ball, 0, sizeof(ball)), sensor_reset(), ball.ncs = line(RDY), ball.clk = line(SCL);
    pad_rdy = false;
}
static report_mouse_t main_loop(void) { return pointing_device_driver->get_report((report_mouse_t){0}); }
static void           roll(int16_t x, int16_t y, int *gx, int *gy) { // and what the computer gets
    ball.x = x, ball.y = y;
    trackpad_thread_step();
    *gx = *gy = 0;
    for (int i = 0; i < 40; i++) {
        const report_mouse_t r = main_loop();
        *gx += r.x, *gy += r.y;
    }
}
#define FOUND trackpad_thread_stats().found
#define CHECK(cond, msg)                                    \
    do {                                                    \
        if (!(cond)) {                                      \
            printf("FAIL: %s (line %d)\n", msg, __LINE__);  \
            return 1;                                       \
        }                                                   \
        printf("ok   %s\n", msg);                           \
    } while (0)

int main(void) {
    int x, y;
    trackpad_thread_setup();
    pointing_device_driver->init();
    trackpad_thread_step();
    CHECK(FOUND == TRACKPAD_NONE, "nothing there: nothing is found");

    plug(BALL);
    run(1500);
    CHECK(FOUND == TRACKPAD_BALL, "a trackball module clipped in while it runs is found");
    CHECK(ball.reg[1][0x05] == 4 && pointing_device_driver->get_cpi() == 800, "set to 800 counts per inch");
    CHECK(ball.reg[0][0x11] == 0x0D && ball.reg[0][0x1B] == 4 && ball.reg[0][0x1C] == 4 && ball.reg[0][0x1D] == 0x0F && ball.page == 0 && !ball.clock_on,
          "with the settings PixArt recommends, back on page 0 and its clock off");
    CHECK(ball.garbage == 0, "every setting reaches it while it listens");

    roll(100, 0, &x, &y);
    CHECK(x == 100 && y == 0, "rolls sideways one to one");
    roll(0, 100, &x, &y);
    CHECK(x == 0 && y == 115, "forwards is made up for the sensor's angle");
    roll(-2048, 2047, &x, &y);
    CHECK(x == -2048 && y == 2047 * 115 / 100, "the largest steps, either way");
    int sum = 0;
    for (int i = 0; i < 100; i++) roll(0, -1, &x, &y), sum += y;
    CHECK(sum == -115 || sum == -114, "slow rolling adds up: no fraction is lost");
    CHECK(trackpad_thread_stats().squal == 40 && trackpad_thread_stats().shutter == 0x123, "surface quality and shutter, for HE_DBG");

    busy_us           = 0;
    const uint32_t t0 = now_us;
    run(1000);
    CHECK(busy_us * 100 < (now_us - t0) * 5, "reading it takes less than 5 % of the time");
    CHECK(trackpad_thread_stats().failed == 0, "a ball that lies still stays found");

    pointing_device_driver->set_cpi(1650);
    trackpad_thread_step();
    CHECK(ball.reg[1][0x05] == 8 && ball.page == 0 && pointing_device_driver->get_cpi() == 1600, "another resolution, to the nearest step below");
    pointing_device_driver->set_cpi(9999);
    trackpad_thread_step();
    CHECK(ball.reg[1][0x05] == 16 && ball.garbage == 0, "no more than it can do");
    pointing_device_driver->set_cpi(1600);
    trackpad_thread_step();

    // Typing
    const keyrecord_t key = {.event = {.pressed = true, .is_key = true}};
    run(500);
    trackpad_thread_key(KC_A, &key);
    roll(20, 0, &x, &y);
    CHECK(x == 0, "a hand that brushes the ball while typing doesn't move the pointer");
    run(500);
    roll(20, 0, &x, &y);
    CHECK(x == 20, "a moment later it does");

    // A spark resets it: the settings come back.
    sensor_reset();
    run(3000);
    CHECK(FOUND == TRACKPAD_BALL && ball.reg[0][0x11] == 0x0D && ball.reg[1][0x05] == 8, "a reset sensor is set up again, with the same resolution");

    // Swaps
    plug(NOTHING);
    main_loop();
    trackpad_thread_step();
    CHECK(FOUND == TRACKPAD_NONE && main_loop().x == 0 && main_loop().y == 0, "unclipped: noticed at once, and the pointer stays put");
    run(3000);
    plug(PAD);
    run(2500);
    CHECK(FOUND == TRACKPAD_PAD && pointing_device_driver->get_cpi() == 600, "a trackpad in its place is found");
    pad_x = 7;
    trackpad_thread_step();
    CHECK(main_loop().x == 7, "and works");
    pad_x = 0;
    CHECK(mcu[RDY].mode == IN_DOWN && against == 0, "its data-ready line is an input");
    plug(BALL);
    run(3000);
    CHECK(FOUND == TRACKPAD_BALL && ball.reg[1][0x05] == 8, "and the trackball again, as it was set before");
    CHECK(ball.garbage == 0, "nothing meant for the trackpad reached it");

    // A trackpad that doesn't answer yet drives its line one way or the other.
    pad_mute = true;
    plug(PAD);
    run(1500);
    CHECK(FOUND == TRACKPAD_NONE, "a trackpad that doesn't answer isn't taken for a trackball");
    pad_mute = false;
    run(2500);
    CHECK(FOUND == TRACKPAD_PAD, "and is found once it does");
    CHECK(against == 0, "the MCU never drives that line high");

    // A sensor that doesn't read back what was written to it
    own_bits = 0x40;
    plug(BALL);
    run(3000);
    const int resets = ball.resets;
    run(5000);
    CHECK(FOUND == TRACKPAD_BALL && ball.resets == resets, "bits of the sensor's own in a setting don't make it start over");

    // With a display in the corner
    oled.fitted = true;
    run(1500);
    CHECK(display_found() == DISPLAY_CORNER && oled.on && FOUND == TRACKPAD_BALL, "a display in the corner is found beside it, and lit");
    screen_t s = {.layer = "BASE", .live = true, .key = "J"};
    int      rolled = 0, got = 0, pieces = oled.pieces, reads = trackpad_thread_stats().reads;
    for (int i = 0; i < 500; i++) { // both busy, and every pattern on the data line
        s.depth = i, display_show(&s);
        const int16_t dx = (i * 37) % 255 - 127;
        roll(dx, i % 9 - 4, &x, &y);
        rolled += dx, got += x;
    }
    printf("     %d readings, %d pieces of the picture, %d starts overheard\n", (int)trackpad_thread_stats().reads - reads, oled.pieces - pieces, oled.starts);
    CHECK(got == rolled && FOUND == TRACKPAD_BALL, "while the picture changes, not a count is lost");
    CHECK(oled.pieces - pieces > 100 && oled.starts > 100, "and the picture is sent");
    CHECK(ball.garbage == 0, "nothing meant for the display reached the sensor");
    oled.fitted = false;
    run(6000);
    CHECK(display_found() == DISPLAY_NONE && FOUND == TRACKPAD_BALL, "gone again: noticed, and the ball works on");

    // Asleep
    plug(BALL);
    run(3000);
    ball.x = 50;
    trackpad_thread_pause(true);
    run(200);
    CHECK(ball.x == 50, "while the computer sleeps the sensor is left alone");
    trackpad_thread_pause(false);
    run(20);
    CHECK(FOUND == TRACKPAD_BALL, "and is still there after");

    CHECK(failures == 0, "the wires: mode 3, timing, one driver at a time, locks");
    printf("all passed\n");
    return 0;
}
