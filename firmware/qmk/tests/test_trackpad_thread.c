// Host test for trackpad_thread.c: a simulated pad that has news every 10 ms and
// can only be read while it says so. Two runs: with its data-ready line working,
// and with that wire broken.
// SPDX-License-Identifier: GPL-2.0-or-later
#include <stdio.h>
#include <string.h>

#include "quantum.h"
#include "hal.h"
#include "pointing_device.h"
#include "trackpad_thread.h"

void trackpad_thread_step(void);
bool trackpad_thread_find(void);

// --- the pad, and ChibiOS around it ------------------------------------------
#define CYCLE 10 // ms between readings
#define WINDOW 6 // ms it waits to be read
static uint32_t now, slept;
static bool     locked, rdy_works = true, rdy_stuck, rdy_enabled, fitted = true;
static uint32_t taken = UINT32_MAX;   // the cycle that was read last
static int      failures, refused, inits;
static uint8_t  finger_buttons;       // what the pad reports ...
static int8_t   finger_x, finger_y;
static uint16_t pad_cpi = 600;
static int      thread_priority;
static void (*thread)(void *);

static bool window_open(void) { return now % CYCLE < WINDOW && now / CYCLE != taken; }
int         palReadLine(pin_t line) {
    if (line != TRACKPAD_RDY_PIN) failures++;
    return rdy_stuck || (rdy_works && window_open());
}
msg_t palWaitLineTimeoutS(pin_t line, sysinterval_t timeout) {
    if (line != TRACKPAD_RDY_PIN || !locked || !rdy_enabled) failures++;
    for (uint32_t t = 0; t < timeout; t++) {
        const bool was = palReadLine(line);
        now++, slept++;
        if (!was && palReadLine(line)) return MSG_OK;
    }
    return MSG_TIMEOUT;
}
void palEnableLineEvent(pin_t line, int mode) { rdy_enabled = line == TRACKPAD_RDY_PIN && mode == PAL_EVENT_MODE_RISING_EDGE; }
void chThdCreateStatic(void *stack, size_t size, int priority, void (*f)(void *), void *arg) {
    (void)stack, (void)size, (void)arg;
    thread_priority = priority;
    thread          = f;
}
void chThdSleepMilliseconds(uint32_t ms) {
    if (locked) failures++;
    now += ms, slept += ms;
}
void chSysLock(void) { failures += locked, locked = true; }
void chSysUnlock(void) { failures += !locked, locked = false; }
void gpio_set_pin_input_low(pin_t pin) { (void)pin; }

// QMK's driver, as azoteq_iqs5xx.c behaves: it starts from the buttons it is
// given and only ever adds to them. A refused read reports nothing.
static bool           stock_init(void) { return inits++, fitted; }
static report_mouse_t stock_report(report_mouse_t old) {
    report_mouse_t r = {.buttons = old.buttons};
    if (!window_open()) return refused++, r;
    taken = now / CYCLE;
    r.buttons |= finger_buttons;
    r.x = finger_x, r.y = finger_y;
    return r;
}
extern const pointing_device_driver_t *pointing_device_driver;
static uint16_t meanwhile; // a resolution the main loop asks for while the bus is busy
static void     stock_set_cpi(uint16_t cpi) {
    if (window_open()) pad_cpi = cpi; else failures++;
    if (meanwhile) {
        const uint16_t next = meanwhile;
        meanwhile           = 0;
        pointing_device_driver->set_cpi(next);
    }
}
static uint16_t stock_get_cpi(void) { return window_open() ? pad_cpi : 0; }
static const pointing_device_driver_t stock = {stock_init, stock_report, stock_set_cpi, stock_get_cpi};
const pointing_device_driver_t *pointing_device_driver = &stock;

// QMK's main loop: whatever buttons it last had come back in with the next call.
static report_mouse_t last;
static report_mouse_t main_loop(void) { return last = pointing_device_driver->get_report((report_mouse_t){.buttons = last.buttons}); }

#define CHECK(cond, msg)                                    \
    do {                                                    \
        if (!(cond)) {                                      \
            printf("FAIL: %s (line %d)\n", msg, __LINE__);  \
            return 1;                                       \
        }                                                   \
        printf("ok   %s\n", msg);                           \
    } while (0)

int main(void) {
    trackpad_thread_setup();
    CHECK(pointing_device_driver != &stock, "the thread stands in for QMK's driver");
    CHECK(pointing_device_driver->init() && thread && thread_priority > NORMALPRIO && inits == 0, "start-up: only starts the thread, above the main loop");
    CHECK(main_loop().x == 0 && !trackpad_thread_stats().found, "before the pad is found: nothing moves");

    CHECK(trackpad_thread_find() && trackpad_thread_stats().found && inits == 1, "the pad is found");
    CHECK(pointing_device_driver->get_cpi() == 600, "its resolution is read while it listens");

    // A second of steady movement.
    finger_x = 5, finger_y = -3;
    int x = 0, y = 0;
    const uint32_t begin = now;
    while (now - begin < 1000) {
        trackpad_thread_step();
        const report_mouse_t r = main_loop();
        x += r.x, y += r.y;
    }
    CHECK(refused == 0 && trackpad_thread_stats().unready == 0, "every read falls in the pad's window");
    CHECK(x >= 98 * 5 && x <= 102 * 5 && y * 5 == x * -3, "every reading arrives, once");
    CHECK(main_loop().x == 0, "nothing new: nothing reported");

    while (now % CYCLE != 2) now++; // the thread gets its turn only once the window is open
    const uint32_t late = now;
    trackpad_thread_step();
    CHECK(taken == late / CYCLE, "already in the window: read at once, not a cycle later");
    main_loop();

    // The main loop is held up for five readings: they add up, and what doesn't
    // fit one report goes into the next.
    finger_x = 100, finger_y = 0;
    for (int i = 0; i < 5; i++) trackpad_thread_step();
    finger_x = 0;
    int sum = 0, reports = 0;
    for (report_mouse_t r = main_loop(); r.x; r = main_loop()) sum += r.x, reports++;
    CHECK(sum == 500 && reports == 4, "movement during a hold-up isn't lost");

    // A tap: QMK's driver reports the button once and leaves it set.
    finger_buttons = 1;
    trackpad_thread_step();
    finger_buttons = 0;
    CHECK(main_loop().buttons == 1 && main_loop().buttons == 1, "a tap presses the button");
    trackpad_thread_step();
    CHECK(main_loop().buttons == 0, "and the next reading lets go of it");
    finger_buttons = 2;
    trackpad_thread_step();
    finger_buttons = 0;
    trackpad_thread_step(); // over before the main loop looks
    CHECK(main_loop().buttons == 2 && main_loop().buttons == 0, "a tap the main loop came late for still counts, once");
    finger_buttons = 1;
    trackpad_thread_step();
    trackpad_thread_step();
    CHECK(main_loop().buttons == 1 && (trackpad_thread_step(), main_loop().buttons == 1), "held: stays pressed");
    finger_buttons = 0;
    trackpad_thread_step();
    CHECK(main_loop().buttons == 0, "and lets go");

    pointing_device_driver->set_cpi(900);
    CHECK(pointing_device_driver->get_cpi() == 900 && pad_cpi == 600, "a new resolution waits for the thread");
    trackpad_thread_step();
    CHECK(pad_cpi == 900 && pointing_device_driver->get_cpi() == 900, "which sets it in the pad's window");

    meanwhile = 1200;
    pointing_device_driver->set_cpi(700);
    trackpad_thread_step();
    trackpad_thread_step();
    CHECK(pad_cpi == 1200 && pointing_device_driver->get_cpi() == 1200, "one asked for while the last is being set isn't lost");

    // The computer sleeps.
    finger_x = 9;
    trackpad_thread_step();
    trackpad_thread_pause(true);
    const uint32_t reads = trackpad_thread_stats().reads;
    for (int i = 0; i < 20; i++) trackpad_thread_step();
    CHECK(trackpad_thread_stats().reads == reads, "asleep: the pad is left alone");
    trackpad_thread_pause(false);
    CHECK(main_loop().x == 0, "awake: the pointer doesn't jump");
    trackpad_thread_step();
    CHECK(main_loop().x == 9, "and moves again");

    // The data-ready wire breaks (or the line turns out to work the other way
    // round): readings are missed, but the pad still works and says why.
    rdy_works = false;
    x         = 0;
    const uint32_t blind = now, unready = trackpad_thread_stats().unready, all = trackpad_thread_stats().reads;
    while (now - blind < 1000) {
        trackpad_thread_step();
        x += main_loop().x;
    }
    CHECK(x >= 10 * 9, "no data-ready line: still moves");
    CHECK(trackpad_thread_stats().unready - unready == trackpad_thread_stats().reads - all, "no data-ready line: counted, for HE_DBG");
    // Stuck high: the thread must still sleep between reads, or the keys would stop.
    rdy_stuck = true;
    slept     = 0;
    for (int i = 0; i < 100; i++) trackpad_thread_step();
    CHECK(slept >= 100 * 5, "data-ready stuck high: the main loop still gets its time");
    rdy_stuck = false;
    CHECK(failures == 0, "locks, the right pin, and no bus traffic outside the thread's turn");

    // No pad fitted.
    fitted = false;
    inits  = 0;
    const uint32_t start = now;
    CHECK(!trackpad_thread_find() && inits == 5 && now - start < 10000, "no pad: a few tries, then the thread ends");

    printf("all passed\n");
    return 0;
}
