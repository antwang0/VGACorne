// Host test for libhmk's matrix.c with detachable.patch: simulated sensors and
// cable-detect line, the real matrix code. Build and run with ./run.sh.
// SPDX-License-Identifier: GPL-3.0-or-later
#include <stdio.h>

#include "eeconfig.h"
#include "hardware/hardware.h"
#include "matrix.h"

// --- simulated hardware ------------------------------------------------------
static uint32_t now_ms;
static bool     cable_plugged = true;
static bool     remote_powered = true; // false: cable in, but nothing drives its lines
static uint16_t raw[NUM_KEYS];  // sensor output in ADC counts
static uint16_t rest[NUM_KEYS]; // this key's sensor output at rest
static uint32_t det_glitch_until; // the detect pin reads "detached" until then, cable in
static uint32_t transient_until;  // the remote lines read near a rail until then (pins still mating)
static int      sag;              // supply sag: every sensor reads this many counts lower
#define ENCODER_LEVEL 4095        // the remote encoder's slot, both contacts open: the same for either sensor

// A DRV5055 reads ~2400 at rest and falls towards ~1500 as the magnet comes
// down. With the cable out the remote inputs read whatever they float to: use
// 0, which looks like every remote key bottomed out.
// Without MATRIX_INVERT_ADC_VALUES (the MT9102ET) every reading is mirrored.
#ifdef MATRIX_INVERT_ADC_VALUES
#define POLARITY(v) (v)
#else
#define POLARITY(v) (4095 - (v))
#endif
static void press(int k, double travel) { raw[k] = (uint16_t)(rest[k] - 900 * travel); }
static void release(int k) { raw[k] = rest[k]; }

void     analog_init(void) {}
void     analog_task(void) { now_ms++; } // one call per main-loop pass, ~1 ms
static uint16_t sagged(uint16_t v) { return (uint16_t)(v > sag ? v - sag : 0); }
uint16_t analog_read(uint8_t key) {
    if (key < 4) return sagged(POLARITY(raw[key]));
    if (!cable_plugged) return POLARITY(0);
    // No power over there: each multiplexer's line sits at one level, with a little noise.
    if (!remote_powered) return POLARITY((uint16_t)(480 + 30 * (key / 6) + (now_ms + key) % 4));
    // Pins still mating: uneven readings (so not "silent") beyond "released",
    // which a running minimum would take for the rest values.
    if (now_ms < transient_until) return POLARITY((uint16_t)(3900 - 150 * (key % 4)));
    if (key == NUM_KEYS) return ENCODER_LEVEL;          // detachable signal 0
    return sagged(POLARITY(raw[key]));
}
bool     analog_detachable_attached(void) { return cable_plugged && now_ms >= det_glitch_until; }
uint32_t timer_read(void) { return now_ms; }
bool     wear_leveling_write(uint32_t addr, const void *buf, uint32_t len) {
    (void)addr; (void)buf; (void)len;
    return true;
}

static eeconfig_t      config;
const eeconfig_t      *eeconfig = &config;

// --- helpers -----------------------------------------------------------------
static int failures;
#define CHECK(cond, msg)                                                       \
    do {                                                                       \
        printf("%s  %s\n", (cond) ? "ok  " : "FAIL", msg);                     \
        failures += !(cond);                                                   \
    } while (0)

static int presses_seen; // presses of remote keys over a run() while they should be held
static void run(int ms) {
    for (int i = 0; i < ms; i++) {
        analog_task();
        matrix_scan();
        for (int k = 4; k < NUM_KEYS; k++) presses_seen += key_matrix[k].is_pressed;
    }
}
static bool down(int k) { return key_matrix[k].is_pressed; }
// The learned rest value (in pressing-raises counts) is within the calibration epsilon of the true one.
static bool near_rest(int k) {
    const int want = 4095 - rest[k], got = key_matrix[k].adc_rest_value;
    return got >= want && got <= want + MATRIX_CALIBRATION_EPSILON;
}
static void plug(bool in) { cable_plugged = in; }
static void settle(void) { for (int k = 0; k < NUM_KEYS; k++) release(k); }

int main(void) {
    config.calibration = (eeconfig_calibration_t)DEFAULT_CALIBRATION;
    for (int k = 0; k < NUM_KEYS; k++) {
        config.profiles[0].actuation_map[k].actuation_point = 128; // fixed actuation, no rapid trigger
        rest[k] = (uint16_t)(2400 + 40 * k); // sensors rest tens of counts apart
    }
    settle();

    // Boot with the cable in: every key calibrates as before.
    matrix_init();
    run(50);
    CHECK(near_rest(5), "boot, cable in: remote rest value learned");
    press(5, 1.0);
    run(50);
    CHECK(down(5), "boot, cable in: remote key presses");

    // Unplug mid-press: released once the detect pin has said so for the
    // debounce time (frozen until then), and the floating inputs press nothing.
    plug(false);
    run(DETACHABLE_DEBOUNCE_MS + 1);
    CHECK(!down(5), "unplugged: held remote key released after the debounce");
    presses_seen = 0;
    run(2000);
    CHECK(presses_seen == 0, "unplugged: no phantom presses in 2 s of garbage readings");
    CHECK(key_matrix[5].adc_bottom_out_value < 3000, "unplugged: garbage doesn't raise the bottom-out value");
    press(1, 1.0);
    run(50);
    CHECK(down(1), "unplugged: local keys still work");
    release(1);
    run(50);

    // Plug back in with the remote rest values shifted by the cable path.
    for (int k = 4; k < NUM_KEYS; k++) rest[k] = (uint16_t)(rest[k] - 60);
    settle();
    plug(true);
    presses_seen = 0;
    press(6, 1.0); // a hand already on the key
    run(MATRIX_CALIBRATION_DURATION - 50);
    CHECK(presses_seen == 0, "re-plugged: remote keys held while they calibrate");
    press(2, 1.0);
    run(20);
    CHECK(down(2), "re-plugged: local keys work during the remote calibration");
    release(2);
    release(6); // the hand moves: the calibration starts over once the reading settles
    run(MATRIX_CALIBRATION_DURATION + 100);
    CHECK(presses_seen == 0, "re-plugged: still held while the calibration starts over");
    CHECK(near_rest(4) && near_rest(6), "re-plugged: new remote rest values learned once the keys were still");
    press(4, 1.0);
    run(50);
    CHECK(down(4), "re-plugged: remote key works after calibration");
    release(4);
    run(50);
    CHECK(!down(4), "re-plugged: and releases");

    // Contact bounce while plugging in restarts the calibration.
    plug(false);
    run(10);
    for (int i = 0; i < 5; i++) {
        plug(true);
        run(3);
        plug(false);
        run(2);
    }
    plug(true);
    settle();
    presses_seen = 0;
    run(MATRIX_CALIBRATION_DURATION - 10);
    CHECK(presses_seen == 0, "bounce: remote keys held until the cable has been in for the full calibration");
    run(50);
    press(7, 1.0);
    run(50);
    CHECK(down(7), "bounce: remote key works once settled");
    release(7);
    run(50);

    // Boot with the cable out, then plug in.
    plug(false);
    matrix_init();
    presses_seen = 0;
    run(1000);
    CHECK(presses_seen == 0, "boot, cable out: remote keys held");
    settle();
    plug(true);
    run(MATRIX_CALIBRATION_DURATION + 20);
    press(5, 1.0);
    run(50);
    CHECK(down(5), "boot, cable out: remote keys work once plugged in");
    release(5);
    run(50);

    // Recalibrating from the configurator with the cable out keeps them held.
    plug(false);
    run(10);
    matrix_recalibrate(false);
    presses_seen = 0;
    run(500);
    CHECK(presses_seen == 0, "recalibrated with the cable out: remote keys still held");

    // The remote part loses power with the cable still in: the detect pin
    // says attached, but its lines read one level each, deep in the pressed range.
    plug(true);
    settle();
    run(MATRIX_CALIBRATION_DURATION + 20);
    for (int k = 4; k < NUM_KEYS; k++) press(k, 1.0);
    run(50);
    CHECK(down(4) && down(7), "powered: every remote key pressed at once still registers");
    settle();
    press(6, 1.0);
    run(50);
    CHECK(down(6), "powered: remote key held before the power goes");
    remote_powered = false;
    run(DETACHABLE_DEBOUNCE_MS + 1);
    CHECK(!down(6), "no power over there: released after the debounce");
    presses_seen = 0;
    run(2000);
    CHECK(presses_seen == 0, "no power over there: nothing pressed in 2 s");
    press(1, 1.0);
    run(50);
    CHECK(down(1), "no power over there: local keys still work");
    release(1);
    settle();
    remote_powered = true;
    presses_seen = 0;
    run(MATRIX_CALIBRATION_DURATION - 10);
    CHECK(presses_seen == 0, "power back: remote keys held while they calibrate");
    run(50);
    press(5, 1.0);
    run(50);
    CHECK(down(5), "power back: remote key works again");
    release(5);
    run(50);

    // A detect-pin glitch while a remote key is held: it stays held, no recalibration.
    press(5, 1.0);
    run(50);
    const uint16_t rest5 = key_matrix[5].adc_rest_value;
    bool held = true;
    det_glitch_until = now_ms + 2;
    for (int i = 0; i < 20; i++) {
        run(1);
        held &= down(5);
    }
    CHECK(held && key_matrix[5].adc_rest_value == rest5, "detect glitch: remote key stays held, no recalibration");
    release(5);
    run(50);

    // Plugging in, the lines read a rail for a while before the pins have all mated.
    plug(false);
    run(10);
    plug(true);
    transient_until = now_ms + 40;
    presses_seen = 0;
    run(MATRIX_CALIBRATION_DURATION + 100);
    CHECK(presses_seen == 0 && near_rest(4) && near_rest(7), "plug-in transient: not taken for the rest values");
    press(4, 1.0);
    run(50);
    CHECK(down(4), "plug-in transient: remote key works");
    release(4);
    run(50);

    // Supply sag with a key held at the bottom: its bottom-out doesn't ratchet
    // up with it. (libhmk's 1/16 filter truncates: a rising reading settles up
    // to 15 counts short, so a 60-count sag shows as ~45.)
    press(1, 1.0);
    run(100);
    const int full1 = 4095 - (rest[1] - 900); // key 1's true reading at the bottom, either sensor
    sag = 60;                                 // ~3 % of the supply
    run(100);
    sag = 0;
    run(100);
    CHECK(key_matrix[1].adc_bottom_out_value <= full1 + MATRIX_CALIBRATION_EPSILON,
          "supply sag: a held key's bottom-out doesn't follow it");
    release(1);
    run(50);

    // Remote sensors resting closer together than the silent spread: the
    // encoder's level on the same multiplexer keeps the part from reading flat.
    for (int k = 4; k < NUM_KEYS; k++) rest[k] = (uint16_t)(2500 + 2 * k);
    settle();
    matrix_init();
    run(100);
    press(6, 1.0);
    run(50);
    CHECK(down(6), "tight rest values: the encoder slot keeps the part present");
    release(6);
    run(50);

    printf(failures ? "%d FAILED\n" : "all passed\n", failures);
    return failures != 0;
}
