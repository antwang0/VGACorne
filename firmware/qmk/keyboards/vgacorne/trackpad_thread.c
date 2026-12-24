// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// The trackpad, read in a thread of its own when its data-ready line says so, or
// the trackball that a clip-in module puts in its place.
//
// QMK reads a trackpad from its main loop, and the key scan waits until the bus
// is done: about half a millisecond every 11 ms, and up to 10 ms when the pad,
// asked at a moment that doesn't suit it, holds the clock. Here QMK's own driver
// for the pad (POINTING_DEVICE_DRIVER in rules.mk) runs in a thread that sleeps
// until the pad raises its data-ready line, reads it, and adds the movement up.
// The main loop collects the sum without touching the bus. ChibiOS moves the
// bytes by DMA, so while they travel only this thread waits.
//
// The pad sits right beside Y/H/N, and the computer takes it for a mouse, so it
// is up to this file to tell a hand that brushes it from one that points: a
// touch that starts around an ordinary key press is ignored until it lifts.
//
// Modules may be swapped while the keyboard runs: with nothing there, or once what
// was there stops answering, the thread looks once a second, first for the trackpad
// on I2C, then for the trackball's sensor (pmw3610.c), which has the same wires, and
// then for the compact right case's display (display.c), which has them too.
//
// The display in the corner behind the trackpad shares the bus with any of these but the
// last, so its picture is sent from here as well: a piece at a time, in the rest after a
// reading. To it, the trackball's traffic looks like somebody else's on the I2C bus. Only
// a byte like its address, 0x7A, right after the data line falls with the clock high would
// wake it: pmw3610.c has no such register or value (test_trackball.c listens for it).

#include "quantum.h"

#ifdef POINTING_DEVICE_ENABLE

#    include <ch.h>
#    include <hal.h>
#    include "pointing_device.h"
#    ifdef POINTING_DEVICE_DRIVER_azoteq_iqs5xx
#        include "drivers/sensors/azoteq_iqs5xx.h"
#    endif
#    include "display.h"
#    include "pmw3610.h"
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
#    ifndef TRACKPAD_START_MS
// Looking for the pad, wait this long for the data-ready line: QMK begins by
// asking for one byte and gives up on it after 1 ms, which only works while the
// pad is listening.
#        define TRACKPAD_START_MS 300
#    endif
#    ifndef TRACKPAD_FAILURES
// So many refused reads in a row: the pad is gone, so look only once a second. A
// read on a bus that something holds down can keep the keys waiting for up to
// STM32_I2C_BUSY_TIMEOUT (mcuconf.h).
#        define TRACKPAD_FAILURES 10
#    endif
#    ifndef TRACKPAD_TYPING_MS
// A touch that starts within this long of an ordinary key press, before or after
// it, is a hand brushing the pad. 0: take every touch.
#        define TRACKPAD_TYPING_MS 200
#    endif
#    ifndef TRACKPAD_LIFT_MS
// No finger for this long: it has lifted, and the next touch is a new one. A tap
// is reported once the finger is gone, so not at once. The Azoteq counts fingers;
// from other pads only movement shows, and a finger may pause.
#        ifdef POINTING_DEVICE_DRIVER_azoteq_iqs5xx
#            define TRACKPAD_LIFT_MS 50
#        else
#            define TRACKPAD_LIFT_MS 150
#        endif
#    endif

#    ifndef TRACKBALL_REST_MS
#        define TRACKBALL_REST_MS 4 // between two looks at the ball; one takes 0.15 ms, and the key scan waits for it
#    endif
#    ifndef TRACKBALL_CPI
#        define TRACKBALL_CPI 800 // a full turn of the ball moves the pointer 2500 pixels
#    endif
#    ifndef TRACKBALL_FORWARD
// The sensor looks up at the ball at 45 degrees, from the side away from the keys. So
// it sees less of the ball rolling forwards than sideways: sin(45 + 15 degrees) with
// the finger 15 degrees off the top, towards the keys. In percent, to make up for it.
#        define TRACKBALL_FORWARD 115
#    endif
#    ifndef TRACKBALL_LIFT_MS
#        define TRACKBALL_LIFT_MS 150 // as TRACKPAD_LIFT_MS: only movement shows, and a finger may pause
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

static trackpad_stats_t  stats; // .found: what the thread is reading
static volatile bool     paused, tap_clicks = true;
static volatile uint32_t typed_at; // the last ordinary key press
static volatile uint16_t cpi, wanted_cpi; // 0 = not known, nothing wanted
#    ifdef TRACKBALL_NCS_PIN
static uint16_t ball_cpi = TRACKBALL_CPI; // the ball's own, for when it comes back
#    endif

static THD_WORKING_AREA(trackpad_stack, 1024);

#    ifdef TRACKBALL_NCS_PIN
// Give the bus's pins back to the I2C driver, as QMK's i2c_init() sets them once.
static void bus_to_i2c(void) {
    palSetLineMode(I2C1_SCL_PIN, PAL_MODE_ALTERNATE(I2C1_SCL_PAL_MODE) | PAL_OUTPUT_TYPE_OPENDRAIN);
    palSetLineMode(I2C1_SDA_PIN, PAL_MODE_ALTERNATE(I2C1_SDA_PAL_MODE) | PAL_OUTPUT_TYPE_OPENDRAIN);
}
#    endif

// Leave whatever is in the bay alone for so long. Meanwhile the display in the corner gets
// its turns; one of them fits into the shortest rest.
static void rest(uint32_t ms) {
    const uint32_t from = timer_read32();
    uint32_t       gone = 0;
    do {
        if (display_corner_due()) {
#    ifdef TRACKBALL_NCS_PIN
            const bool ball = stats.found == TRACKPAD_BALL; // its select line is up now
            if (ball) bus_to_i2c();
            display_corner_step();
            if (ball) i2cStop(&I2C_DRIVER); // pmw3610.c takes the pins
#    else
            display_corner_step();
#    endif
        }
        gone = timer_read32() - from;
        if (gone < ms) chThdSleepMilliseconds(MIN(ms - gone, TRACKPAD_REST_MS));
        gone = timer_read32() - from;
    } while (gone < ms);
}

static int16_t add(int16_t sum, int16_t step) {
    const int32_t v = (int32_t)sum + step;
    return v > ACC_MAX ? ACC_MAX : v < -ACC_MAX ? -ACC_MAX : v;
}

// Sleep until the pad has data. False: no sign of it in time.
static bool wait_ready(uint32_t ms) {
#    ifdef TRACKPAD_RDY_PIN
    chSysLock(); // or the edge could fall between looking and waiting
    const bool ready = palReadLine(TRACKPAD_RDY_PIN) == PAL_HIGH || palWaitLineTimeoutS(TRACKPAD_RDY_PIN, TIME_MS2I(ms)) == MSG_OK;
    chSysUnlock();
    return ready;
#    else
    (void)ms;
    chThdSleepMilliseconds(TRACKPAD_REST_MS); // 10 ms with the one after each read
    return true;
#    endif
}

// One reading, and whether a finger is on the pad. False: the pad didn't answer.
static bool read_pad(report_mouse_t *r, bool *touching) {
#    ifdef POINTING_DEVICE_DRIVER_azoteq_iqs5xx
    // As azoteq_iqs5xx_get_report() does it, but that keeps the number of fingers
    // to itself, and leaves the button down after a tap. Swipes and zooming, off
    // by default (AZOTEQ_IQS5XX_*_ENABLE), aren't passed on.
    azoteq_iqs5xx_base_data_t d = {0};
    if (azoteq_iqs5xx_get_base_data(&d) != I2C_STATUS_SUCCESS) return false;
    const int16_t x = AZOTEQ_IQS5XX_COMBINE_H_L_BYTES(d.x.h, d.x.l), y = AZOTEQ_IQS5XX_COMBINE_H_L_BYTES(d.y.h, d.y.l);
    if (d.gesture_events_0.single_tap || d.gesture_events_0.press_and_hold) {
        r->buttons = MOUSE_BTN1;
    } else if (d.gesture_events_1.two_finger_tap) {
        r->buttons = MOUSE_BTN2;
    } else if (d.gesture_events_1.scroll) {
        r->h = CONSTRAIN_HID(x);
        r->v = CONSTRAIN_HID(y);
    }
    if (d.number_of_fingers == 1) {
        r->x = CONSTRAIN_HID_XY(x);
        r->y = CONSTRAIN_HID_XY(y);
    }
    *touching = d.number_of_fingers > 0 || r->buttons;
#    else
    *r        = pad->get_report((report_mouse_t){0});
    *touching = r->x || r->y || r->h || r->v || r->buttons;
#    endif
    return true;
}

// Is this touch a hand brushing the pad while typing? Decided for as long as it lasts:
// until there has been no sign of it for ``lift`` ms.
static bool brushed(bool touching, uint32_t lift) {
    static bool     touched, ignored;
    static uint32_t began, seen;
    const uint32_t  now = timer_read32();
    if (touching) {
        if (!touched) began = now;
        touched = true;
        seen    = now;
    } else if (now - seen >= lift) {
        touched = ignored = false;
    }
    const uint32_t typed = typed_at;
    const uint32_t apart = MIN(typed - began, began - typed); // whichever came first
    if (touched && apart < TRACKPAD_TYPING_MS) ignored = true;
    return ignored;
}

// Add a reading to what the main loop collects. ``buttons``: whether to take those too.
static void add_up(const report_mouse_t *r, bool buttons) {
    pending.x = add(pending.x, r->x);
    pending.y = add(pending.y, r->y);
    pending.h = add(pending.h, r->h);
    pending.v = add(pending.v, r->v);
    if (buttons) pending.buttons = r->buttons;
    pending.tapped |= r->buttons;
}

// ---------------------------------------------------------------------------
// The trackpad
// ---------------------------------------------------------------------------

// RDY is the trackball's select line, which must stay high while there is traffic for
// anything else. So it is pulled up as long as it isn't sure that a trackpad is there.
// With one, it is pulled down, so that a broken wire doesn't look like data.
static void expect_pad(bool sure) {
#    ifdef TRACKPAD_RDY_PIN
    if (sure) {
        gpio_set_pin_input_low(TRACKPAD_RDY_PIN);
        return;
    }
#    endif
#    ifdef TRACKBALL_NCS_PIN
    gpio_set_pin_input_high(TRACKBALL_NCS_PIN);
#    endif
    (void)sure;
}

// One reading: wait for it, make it, add it up.
static void pad_step(void) {
    static uint8_t failures; // in a row
    const bool     ready = wait_ready(TRACKPAD_READY_MS);
    const uint16_t want  = wanted_cpi;
    if (want) {
        pad->set_cpi(want);
        cpi = want;
        if (wanted_cpi == want) wanted_cpi = 0; // else changed meanwhile: next time
    }
    report_mouse_t r        = {0};
    bool           touching = false;
    const bool     answered = read_pad(&r, &touching);
    if (answered && brushed(touching, TRACKPAD_LIFT_MS)) r = (report_mouse_t){0};
    if (!tap_clicks) r.buttons = 0; // neither pad has real buttons
    if (answered != !failures) expect_pad(answered); // the first refusal, or the first answer after some
    failures        = answered ? 0 : failures + 1;
    const bool gone = failures >= TRACKPAD_FAILURES;
    chSysLock();
    add_up(&r, answered || gone); // one refused read doesn't let go of a drag; a pad that is gone does
    stats.reads++;
    stats.unready += !ready;
    stats.failed += !answered;
    if (gone) stats.found = TRACKPAD_NONE;
    chSysUnlock();
    if (gone) failures = 0;
    rest(gone ? 1000 : TRACKPAD_REST_MS);
}

// ---------------------------------------------------------------------------
// The trackball
// ---------------------------------------------------------------------------

#    ifdef TRACKBALL_NCS_PIN
// Nothing drives RDY, neither high nor low? A trackpad always does. The trackball's
// module only pulls it up, more weakly than the MCU's own pull-down (R1 on its board).
static bool select_is_free(void) {
    gpio_set_pin_input_low(TRACKBALL_NCS_PIN);
    wait_us(50);
    const bool low = !gpio_read_pin(TRACKBALL_NCS_PIN);
    gpio_set_pin_input_high(TRACKBALL_NCS_PIN);
    wait_us(50);
    return low && gpio_read_pin(TRACKBALL_NCS_PIN);
}

static bool find_ball(void) {
    if (!select_is_free()) return false;
#        ifdef TRACKPAD_RDY_PIN
    palDisableLineEvent(TRACKPAD_RDY_PIN);
#        endif
    i2cStop(&I2C_DRIVER);
    if (pmw3610_start(ball_cpi)) return true;
    bus_to_i2c();
    return false;
}

static void ball_step(void) {
    static int16_t part_x, part_y; // hundredths of a count, for the next time
    const uint16_t want = wanted_cpi;
    if (want) {
        cpi = ball_cpi = pmw3610_set_cpi(want);
        if (wanted_cpi == want) wanted_cpi = 0;
    }
    pmw3610_motion_t m;
    if (!pmw3610_read(&m)) {
        bus_to_i2c();
        expect_pad(false);
        chSysLock();
        stats.failed++;
        stats.found = TRACKPAD_NONE;
        chSysUnlock();
        return; // look for what has come instead
    }
    const bool still = !m.x && !m.y;
    if (brushed(!still, TRACKBALL_LIFT_MS)) m.x = m.y = 0;
#        ifdef TRACKBALL_SWAP_XY
    const int16_t side = m.y, forward = m.x;
#        else
    const int16_t side = m.x, forward = m.y;
#        endif
#        ifdef TRACKBALL_INVERT_X
    const int32_t x = part_x - side * 100;
#        else
    const int32_t x = part_x + side * 100;
#        endif
#        ifdef TRACKBALL_INVERT_Y
    const int32_t y = part_y - forward * TRACKBALL_FORWARD;
#        else
    const int32_t y = part_y + forward * TRACKBALL_FORWARD;
#        endif
    part_x = x % 100;
    part_y = y % 100;
    chSysLock();
    pending.x = add(pending.x, x / 100);
    pending.y = add(pending.y, y / 100);
    stats.reads++;
    stats.squal   = m.squal;
    stats.shutter = m.shutter;
    chSysUnlock();
    rest(TRACKBALL_REST_MS);
}
#    endif

// ---------------------------------------------------------------------------
// The thread
// ---------------------------------------------------------------------------

// Look for a trackpad, then for a trackball, then for a display.
trackpad_kind_t trackpad_thread_find(void) {
    trackpad_kind_t found = TRACKPAD_NONE;
    expect_pad(false);
#    ifdef TRACKPAD_RDY_PIN
    palDisableLineEvent(TRACKPAD_RDY_PIN); // it may be on from the last time
    palEnableLineEvent(TRACKPAD_RDY_PIN, PAL_EVENT_MODE_RISING_EDGE);
#    endif
    wait_ready(TRACKPAD_START_MS);
    if (pad->init()) {
        expect_pad(true);
        wait_ready(TRACKPAD_READY_MS);
        cpi   = pad->get_cpi();
        found = TRACKPAD_PAD;
#    ifdef TRACKBALL_NCS_PIN
    } else if (find_ball()) {
        cpi   = ball_cpi;
        found = TRACKPAD_BALL;
    } else if (display_find()) {
        found = TRACKPAD_DISPLAY;
#    endif
    }
    chSysLock();
    stats.found = found;
    chSysUnlock();
    return found;
}

void trackpad_thread_step(void) {
    if (paused && stats.found != TRACKPAD_DISPLAY) {
        rest(50); // the display in the corner goes dark
        return;
    }
    switch (stats.found) {
        case TRACKPAD_PAD:
            pad_step();
            break;
#    ifdef TRACKBALL_NCS_PIN
        case TRACKPAD_BALL:
            ball_step();
            break;
        case TRACKPAD_DISPLAY:
            if (display_step()) break;
            bus_to_i2c();
            chSysLock();
            stats.found = TRACKPAD_NONE;
            chSysUnlock();
            break;
#    endif
        default:
            if (trackpad_thread_find() == TRACKPAD_NONE) rest(1000);
    }
}

static THD_FUNCTION(trackpad_thread, arg) {
    (void)arg;
    while (true) trackpad_thread_step();
}

// ---------------------------------------------------------------------------
// What QMK sees: a driver that is always there and answers at once
// ---------------------------------------------------------------------------

static bool start(void) {
    expect_pad(false);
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

void trackpad_thread_tap_clicks(bool on) {
    tap_clicks = on;
}

void trackpad_thread_key(uint16_t keycode, const keyrecord_t *record) {
    if (!IS_KEYEVENT(record->event) || !record->event.pressed) return;
    if (IS_QK_MOD_TAP(keycode) || IS_QK_LAYER_TAP(keycode)) {
        if (!record->tap.count) return; // held: a modifier or a layer key
        keycode = keycode & 0xFF;
    } else if (IS_QK_MODS(keycode) && !(QK_MODS_GET_MODS(keycode) & (MOD_LCTL | MOD_LALT | MOD_LGUI))) {
        keycode = QK_MODS_GET_BASIC_KEYCODE(keycode); // a shifted symbol
    }
    if (!IS_BASIC_KEYCODE(keycode) || (get_mods() & ~MOD_MASK_SHIFT)) return; // the mouse keys, Ctrl+C ...
    typed_at = timer_read32();
}

trackpad_stats_t trackpad_thread_stats(void) {
    chSysLock();
    const trackpad_stats_t s = stats;
    chSysUnlock();
    return s;
}

#endif // POINTING_DEVICE_ENABLE
