// Host test for trackpad_thread.c: a simulated pad that has news every 10 ms and
// can only be read while it says so, with its data-ready line working and with
// that wire broken. run.sh builds it twice: with the Azoteq, whose readings the
// thread fetches itself, and with any other pad, read by QMK's driver.
// SPDX-License-Identifier: GPL-2.0-or-later
#include <stdio.h>
#include <string.h>

#include "quantum.h"
#include "hal.h"
#include "pointing_device.h"
#ifdef POINTING_DEVICE_DRIVER_azoteq_iqs5xx
#    include "drivers/sensors/azoteq_iqs5xx.h"
#endif
#include "pmw3610.h"
#include "display.h"
#include "trackpad_thread.h"

// No display here: test_display.c has those.
bool display_find(void) { return false; }
bool display_step(void) { return false; }
// But one in the corner may want the bus after every reading, for 3 ms.
static bool corner_wants;
static int  corner_turns, corner_clashes;
void        display_corner_step(void);
bool        display_corner_due(void) { return corner_wants; }

void trackpad_thread_step(void);
trackpad_kind_t trackpad_thread_find(void);

// --- the pad, and ChibiOS around it ------------------------------------------
#define CYCLE 10 // ms between readings
#define WINDOW 6 // ms it waits to be read
static uint32_t now, slept;
static bool     locked, rdy_works = true, rdy_stuck, rdy_enabled, fitted = true, dead_pad;
static uint32_t taken = UINT32_MAX;   // the cycle that was read last
static int      failures, refused, inits;
static uint8_t  finger_buttons;       // what the pad reports ...
static int8_t   finger_x, finger_y;
#ifdef POINTING_DEVICE_DRIVER_azoteq_iqs5xx
static bool     resting;              // a finger that lies still
#endif
static int8_t   scroll_v;             // two fingers that move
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
void palDisableLineEvent(pin_t line) { rdy_enabled &= line != TRACKPAD_RDY_PIN; }
static bool pulled_down; // the data-ready line
void     gpio_set_pin_input_low(pin_t pin) { pulled_down |= pin == TRACKPAD_RDY_PIN; }
void     gpio_set_pin_input_high(pin_t pin) { pulled_down &= pin != TRACKPAD_RDY_PIN; }
uint32_t timer_read32(void) { return now; }
// No trackball here: test_trackball.c has one.
I2CDriver I2CD1;
void     i2cStop(I2CDriver *d) { (void)d, failures++; }
void     palSetLineMode(pin_t pin, int mode) { (void)pin, (void)mode; }
int      gpio_read_pin(pin_t pin) { return pin == TRACKPAD_RDY_PIN && fitted; } // the pad drives it, whichever way it is pulled
void     wait_us(uint32_t us) { (void)us; }
bool     pmw3610_start(uint16_t cpi) { (void)cpi; return failures++, false; }
bool     pmw3610_read(pmw3610_motion_t *m) { (void)m; return failures++, false; }
uint16_t pmw3610_set_cpi(uint16_t cpi) { return failures++, cpi; }
static uint8_t mods;
uint8_t        get_mods(void) { return mods; }

// QMK's driver, as azoteq_iqs5xx.c behaves: it starts from the buttons it is
// given and only ever adds to them. A refused read reports nothing.
static int            init_outside; // the pad asked while it wasn't listening
static bool           stock_init(void) {
    init_outside += fitted && rdy_works && !window_open();
    return inits++, fitted && !dead_pad;
}
static report_mouse_t stock_report(report_mouse_t old) {
    report_mouse_t r = {.buttons = old.buttons};
    if (!window_open()) return refused++, r;
    taken = now / CYCLE;
    r.buttons |= finger_buttons;
    r.x = finger_x, r.y = finger_y, r.v = scroll_v;
    return r;
}
#ifdef POINTING_DEVICE_DRIVER_azoteq_iqs5xx
static bool  refuse;
i2c_status_t azoteq_iqs5xx_get_base_data(azoteq_iqs5xx_base_data_t *d) {
    if (refuse || !window_open()) return refused++, I2C_STATUS_TIMEOUT;
    taken                               = now / CYCLE;
    const int16_t x                     = scroll_v ? 0 : finger_x, y = scroll_v ? scroll_v : finger_y;
    d->gesture_events_0.single_tap      = finger_buttons == 1;
    d->gesture_events_1.two_finger_tap  = finger_buttons == 2;
    d->gesture_events_1.scroll          = scroll_v != 0;
    d->number_of_fingers                = scroll_v ? 2 : (x || y || resting) ? 1 : 0; // gone once a tap is reported
    d->x.h = (uint8_t)((uint16_t)x >> 8), d->x.l = (uint8_t)x;
    d->y.h = (uint8_t)((uint16_t)y >> 8), d->y.l = (uint8_t)y;
    return I2C_STATUS_SUCCESS;
}
#endif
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
void                                  display_corner_step(void) {
    corner_turns++;
    failures += locked;
    for (int i = 0; i < 3; i++, now++) corner_clashes += rdy_works && fitted && window_open(); // the pad waits to be read
}
static const pointing_device_driver_t stock = {stock_init, stock_report, stock_set_cpi, stock_get_cpi};
const pointing_device_driver_t *pointing_device_driver = &stock;

// QMK's main loop: whatever buttons it last had come back in with the next call.
static report_mouse_t last;
static report_mouse_t main_loop(void) { return last = pointing_device_driver->get_report((report_mouse_t){.buttons = last.buttons}); }

static void steps(int ms) { // and drop what they bring
    for (const uint32_t end = now + ms; now < end;) trackpad_thread_step();
    main_loop();
}
static void key(uint16_t keycode) {
    const keyrecord_t r = {.event = {.pressed = true, .is_key = true}};
    trackpad_thread_key(keycode, &r);
}
static int moved(int ms) { // over that time, with the finger moving
    int x = 0;
    for (const uint32_t end = now + ms; now < end;) {
        finger_x = 5;
        trackpad_thread_step();
        x += main_loop().x;
    }
    finger_x = 0;
    return x;
}
static bool tap(void) { // does it click?
    finger_buttons = 1;
    trackpad_thread_step();
    finger_buttons    = 0;
    const bool clicks = main_loop().buttons == 1;
    trackpad_thread_step();
    return clicks && main_loop().buttons == 0;
}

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
    CHECK(!pulled_down, "the trackball's select line isn't pulled low before it is known that a pad is there");
    CHECK(main_loop().x == 0 && !trackpad_thread_stats().found, "before the pad is found: nothing moves");

    now = 1008; // not listening just now
    CHECK(trackpad_thread_find() == TRACKPAD_PAD && trackpad_thread_stats().found == TRACKPAD_PAD && pulled_down && inits == 1 && !init_outside, "the pad is found, asked while it listens");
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

    corner_wants = true, x = 0, finger_x = 5;
    for (const uint32_t from = now; now - from < 1000;) trackpad_thread_step(), x += main_loop().x;
    corner_wants = false, finger_x = 0;
    CHECK(refused == 0 && corner_clashes == 0 && x >= 98 * 5 && x <= 102 * 5, "a display on the same bus costs the pad not one reading");
    CHECK(corner_turns >= 98, "and gets a turn after each");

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

    // Typing: a hand that brushes the pad doesn't move the pointer or click.
    steps(500);
    key(KC_A);
    steps(30);
    CHECK(moved(600) == 0, "a touch that starts just after a key press is ignored for as long as it lasts");
    steps(300);
    CHECK(moved(300) > 0, "the next one, once that has lifted, counts");
    CHECK((key(KC_A), moved(100)) > 0 && (steps(20), moved(100)) > 0, "a finger that was pointing already goes on pointing");
    steps(500);
    moved(60);
    key(KC_A);
    CHECK(moved(400) == 0, "a touch that began just before the key press is a brush too");
    steps(500);
    CHECK(tap(), "a tap on its own clicks");
    steps(300);
    key(KC_A);
    steps(150);
    CHECK(!tap(), "a tap while typing doesn't");
    steps(300);
    key(KC_A);
    steps(230);
    CHECK(tap(), "one a moment later does");
#ifdef POINTING_DEVICE_DRIVER_azoteq_iqs5xx
    steps(300);
    key(KC_A);
    resting = true; // a palm lies on it, still, long after the last key
    steps(1000);
    const int palm = moved(200);
    resting        = false;
    CHECK(palm == 0 && !tap(), "a palm resting on it, and the tap it ends in, are ignored whenever it moves");
    steps(100);
    CHECK(moved(100) > 0, "and once it is gone the pad works");
    scroll_v = 3;
    trackpad_thread_step();
    scroll_v               = 0;
    const report_mouse_t s = main_loop();
    CHECK(s.v == 3 && s.x == 0 && s.y == 0, "two fingers scroll, and don't move the pointer");
#endif
    // Which keys count as typing.
    const uint16_t types[] = {KC_A, KC_1, MOD_LSFT << 8 | KC_1};
    const uint16_t others[] = {MS_BTN1, KC_LEFT_SHIFT, KC_LEFT_CTRL, QK_MOMENTARY + 1, KC_AUDIO_MUTE,
                               MOD_LCTL << 8 | KC_C, QK_MOD_TAP | MOD_LCTL << 8 | KC_A, QK_LAYER_TAP | KC_A};
    int            wrong    = 0;
    for (unsigned i = 0; i < sizeof types / sizeof types[0]; i++) steps(500), key(types[i]), wrong += moved(100) != 0;
    CHECK(!wrong, "letters, digits and shifted symbols are typing");
    for (unsigned i = 0; i < sizeof others / sizeof others[0]; i++) steps(500), key(others[i]), wrong += moved(100) == 0;
    CHECK(!wrong, "mouse buttons, modifiers, layers, media keys and shortcuts aren't");
    steps(500);
    mods = MOD_LCTL;
    key(KC_C);
    CHECK(moved(100) > 0, "nor is a letter with Ctrl held");
    steps(500);
    mods = MOD_LSFT;
    key(KC_C);
    CHECK(moved(100) == 0, "with Shift it is");
    mods = 0;
    steps(500);
    keyrecord_t r = {.event = {.pressed = true, .is_key = true}, .tap = {.count = 1}};
    trackpad_thread_key(QK_MOD_TAP | MOD_LCTL << 8 | KC_A, &r);
    CHECK(moved(100) == 0, "a mod-tap key tapped for its letter is");
    steps(500);
    r.event.pressed = false;
    trackpad_thread_key(KC_A, &r);
    r.event.pressed = true, r.event.is_key = false;
    trackpad_thread_key(KC_A, &r);
    CHECK(moved(100) > 0, "letting go of a key isn't, nor is the knob");
    steps(500);

    // Tapping switched off.
    trackpad_thread_tap_clicks(false);
    CHECK(!tap() && moved(100) > 0, "tapping off: a tap does nothing, the pointer still moves");
    trackpad_thread_tap_clicks(true);
    steps(200);
    CHECK(tap(), "and on again");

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
#ifdef POINTING_DEVICE_DRIVER_azoteq_iqs5xx
    // The pad dies: it is asked only now and then, and found again when it is back.
    steps(100);
    finger_buttons = 1;
    trackpad_thread_step();
    main_loop();
    refuse = true;
    trackpad_thread_step();
    refuse = false;
    CHECK(main_loop().buttons == 1, "one refused read doesn't let go of a drag");
    taken               = UINT32_MAX;
    const uint32_t dead = trackpad_thread_stats().reads, t0 = now;
    finger_buttons      = 0;
    for (rdy_stuck = dead_pad = true; now - t0 < 30000;) {
        while (window_open()) now++; // never a moment it would answer
        trackpad_thread_step();
    }
    CHECK(main_loop().buttons == 0, "a pad that is gone lets go of the button");
    CHECK(trackpad_thread_stats().reads - dead < 50, "a pad that stopped answering is looked for once a second");
    CHECK(!trackpad_thread_stats().found && !pulled_down, "and counts as gone");
    CHECK(trackpad_thread_stats().failed == (uint32_t)refused && refused > 10, "and those reads are counted, for HE_DBG");
    rdy_stuck = dead_pad = false, rdy_works = true;
    steps(3000);
    CHECK(moved(200) >= 5 * 15, "and works again when it does");
#endif
    CHECK(failures == 0, "locks, the right pin, and no bus traffic outside the thread's turn");

    // No pad fitted.
    fitted = false;
    inits  = 0;
    CHECK(!trackpad_thread_find() && !trackpad_thread_stats().found, "no pad: none is found");
    const uint32_t start = now;
    while (now - start < 10000) trackpad_thread_step();
    CHECK(inits >= 7 && inits <= 11, "and it is looked for once a second");
    fitted = true;
    steps(2500);
    CHECK(trackpad_thread_stats().found == TRACKPAD_PAD && moved(200) > 0, "one that is plugged in later works");

    printf("all passed\n");
    return 0;
}
