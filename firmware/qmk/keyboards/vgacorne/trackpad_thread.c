// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// The trackpad, read in a thread of its own when its data-ready line says so.
//
// QMK reads a trackpad from its main loop, and the key scan waits until the bus
// is done: about half a millisecond every 11 ms, and up to 10 ms when the pad,
// asked at a moment that doesn't suit it, holds the clock. Here QMK's own driver
// for the pad (POINTING_DEVICE_DRIVER in rules.mk) runs in a thread that sleeps
// until the pad raises its data-ready line, reads it, and adds the movement up.
// The main loop collects the sum without touching the bus. ChibiOS moves the
// bytes by DMA, so while they travel only this thread waits.
//
// It also mends QMK's Azoteq driver, which presses a button on a tap and leaves
// it to its next call to carry the old buttons on: it gets an empty report to
// start from each time, so a tap ends with the next reading.

#include "quantum.h"

#ifdef POINTING_DEVICE_ENABLE

#    include <ch.h>
#    include <hal.h>
#    include "pointing_device.h"
#    include "trackpad_thread.h"

#    ifndef TRACKPAD_REST_MS
// Leave the pad (and the lower-priority main loop) alone this long after a read,
// whatever the data-ready line does. The pad has news every 10 ms.
#        define TRACKPAD_REST_MS 5
#    endif
#    ifndef TRACKPAD_READY_MS
// No sign from the data-ready line for this long: read anyway, as QMK would. The
// line is a help, not a condition, so the pad works with that wire broken.
#        define TRACKPAD_READY_MS 20
#    endif
#    ifndef TRACKPAD_TRIES
#        define TRACKPAD_TRIES 5 // to find the pad at start-up, a second apart; then there is none
#    endif

#    define ACC_MAX 20000 // plenty: 1.5 s of the fastest movement

extern const pointing_device_driver_t *pointing_device_driver; // in pointing_device.c, declared in no header

static const pointing_device_driver_t *pad; // QMK's driver for it

// What the pad has reported and the main loop hasn't taken yet.
static struct {
    int16_t x, y, h, v;
    uint8_t buttons; // as of the last reading
    uint8_t tapped;  // any seen since the last take, so that a short tap isn't missed
} pending;

static trackpad_stats_t  stats;
static volatile bool     paused;
static volatile uint16_t cpi, wanted_cpi; // 0 = not known, nothing wanted

static THD_WORKING_AREA(trackpad_stack, 1024);

static int16_t add(int16_t sum, int16_t step) {
    const int32_t v = (int32_t)sum + step;
    return v > ACC_MAX ? ACC_MAX : v < -ACC_MAX ? -ACC_MAX : v;
}

// Sleep until the pad has data. False: no sign of it in time.
static bool wait_ready(void) {
#    ifdef TRACKPAD_RDY_PIN
    chSysLock(); // or the edge could fall between looking and waiting
    const bool ready = palReadLine(TRACKPAD_RDY_PIN) == PAL_HIGH || palWaitLineTimeoutS(TRACKPAD_RDY_PIN, TIME_MS2I(TRACKPAD_READY_MS)) == MSG_OK;
    chSysUnlock();
    return ready;
#    else
    chThdSleepMilliseconds(TRACKPAD_REST_MS); // 10 ms with the one after each read
    return true;
#    endif
}

// One reading: wait for it, make it, add it up.
void trackpad_thread_step(void) {
    if (paused) {
        chThdSleepMilliseconds(50);
        return;
    }
    const bool ready = wait_ready();
    const uint16_t want = wanted_cpi;
    if (want) {
        pad->set_cpi(want);
        cpi = want;
        if (wanted_cpi == want) wanted_cpi = 0; // else changed meanwhile: next time
    }
    const report_mouse_t r = pad->get_report((report_mouse_t){0});
    chSysLock();
    pending.x       = add(pending.x, r.x);
    pending.y       = add(pending.y, r.y);
    pending.h       = add(pending.h, r.h);
    pending.v       = add(pending.v, r.v);
    pending.buttons = r.buttons;
    pending.tapped |= r.buttons;
    stats.reads++;
    stats.unready += !ready;
    chSysUnlock();
    chThdSleepMilliseconds(TRACKPAD_REST_MS);
}

bool trackpad_thread_find(void) {
    for (uint8_t tries = 0; tries < TRACKPAD_TRIES; tries++) {
        if (tries) chThdSleepMilliseconds(1000);
        if (!pad->init()) continue;
#    ifdef TRACKPAD_RDY_PIN
        palEnableLineEvent(TRACKPAD_RDY_PIN, PAL_EVENT_MODE_RISING_EDGE);
#    endif
        wait_ready();
        cpi = pad->get_cpi();
        return stats.found = true;
    }
    return false; // none fitted
}

static THD_FUNCTION(trackpad_thread, arg) {
    (void)arg;
    if (!trackpad_thread_find()) return;
    while (true) trackpad_thread_step();
}

// ---------------------------------------------------------------------------
// What QMK sees: a driver that is always there and answers at once
// ---------------------------------------------------------------------------

static bool start(void) {
#    ifdef TRACKPAD_RDY_PIN
    gpio_set_pin_input_low(TRACKPAD_RDY_PIN); // pulled down: without a pad it floats
#    endif
    // Above the main loop, which never sleeps for long: below it, the thread would
    // get no turn. It is asleep nearly all of the time.
    chThdCreateStatic(trackpad_stack, sizeof(trackpad_stack), NORMALPRIO + 1, trackpad_thread, NULL);
    return true;
}

static report_mouse_t collect(report_mouse_t old) {
    (void)old; // its buttons are the last report's: see the top
    report_mouse_t report = {0};
    chSysLock();
    report.x       = CONSTRAIN_HID_XY(pending.x);
    report.y       = CONSTRAIN_HID_XY(pending.y);
    report.h       = CONSTRAIN_HID(pending.h);
    report.v       = CONSTRAIN_HID(pending.v);
    report.buttons = pending.buttons | pending.tapped;
    pending.x -= report.x; // what didn't fit goes with the next one
    pending.y -= report.y;
    pending.h -= report.h;
    pending.v -= report.v;
    pending.tapped = 0;
    chSysUnlock();
    return report;
}

static void set_cpi(uint16_t value) {
    wanted_cpi = value; // the thread sets it with its next reading
}

static uint16_t get_cpi(void) {
    return wanted_cpi ? wanted_cpi : cpi;
}

static const pointing_device_driver_t threaded_driver = {
    .init       = start,
    .get_report = collect,
    .set_cpi    = set_cpi,
    .get_cpi    = get_cpi,
};

void trackpad_thread_setup(void) {
    pad                    = pointing_device_driver;
    pointing_device_driver = &threaded_driver;
}

void trackpad_thread_pause(bool pause) {
    if (pause == paused) return;
    paused = pause;
    chSysLock();
    memset(&pending, 0, sizeof(pending));
    chSysUnlock();
}

trackpad_stats_t trackpad_thread_stats(void) {
    chSysLock();
    const trackpad_stats_t s = stats;
    chSysUnlock();
    return s;
}

#endif // POINTING_DEVICE_ENABLE
