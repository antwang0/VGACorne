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
static uint16_t encoder = 4095;   // the remote encoder's slot, both contacts open: the same for either sensor
static int      stuck_bits, stuck_level; // select bits (mask) that don't switch over there, and their level
static int      stuck_line;              // a remote multiplexer (1-3) that has lost its wire: its pull alone sets it
static double   remote_rail = 1;         // the part's supply relative to nominal
#define FIRST_REMOTE 4
// Where a remote key (or the encoder's slot) sits: multiplexer 1-3, channel 0-7.
#define MUX(key) (1 + ((key) - FIRST_REMOTE) / 8)
#define CHANNEL(key) (((key) - FIRST_REMOTE) % 8)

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
    if (key < FIRST_REMOTE) return sagged(POLARITY(raw[key]));
    if (!cable_plugged) return POLARITY(0);
    // No power over there: each multiplexer's line sits at one level, with a little noise.
    if (!remote_powered) return POLARITY((uint16_t)(480 + 30 * MUX(key) + (now_ms + key) % 4));
    if (MUX(key) == stuck_line) return POLARITY(0);
    // Pins still mating: uneven readings (so not "silent") beyond "released",
    // which a running minimum would take for the rest values.
    if (now_ms < transient_until) return POLARITY((uint16_t)(3900 - 150 * (key % 8)));
    key = (uint8_t)(FIRST_REMOTE + 8 * (MUX(key) - 1) + ((CHANNEL(key) & ~stuck_bits) | (stuck_level & stuck_bits)));
    const double v = remote_rail * (key == NUM_KEYS ? encoder : POLARITY(raw[key]));
    return sagged((uint16_t)(v > 4095 ? 4095 : v));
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
        for (int k = FIRST_REMOTE; k < NUM_KEYS; k++) presses_seen += key_matrix[k].is_pressed;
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
static int  pressed_count(void) {
    int n = 0;
    for (int k = 0; k < NUM_KEYS; k++) n += down(k);
    return n;
}
static int most_pressed(int ms) { // over that time, of all keys
    int most = 0;
    for (int i = 0; i < ms; i++) {
        run(1);
        most = M_MAX(most, pressed_count());
    }
    return most;
}
// Press each remote key in turn: the most keys down at any time.
static int most_pressed_by_one(void) {
    int most = 0;
    for (int k = FIRST_REMOTE; k < NUM_KEYS; k++) {
        press(k, 1.0);
        const int during = most_pressed(60);
        release(k);
        const int after = most_pressed(60);
        most = M_MAX(most, M_MAX(during, after));
    }
    return most;
}

int main(void) {
    config.calibration = (eeconfig_calibration_t)DEFAULT_CALIBRATION;
    for (int k = 0; k < NUM_KEYS; k++) {
        config.profiles[0].actuation_map[k].actuation_point = 128; // fixed actuation, no rapid trigger
        const int mux = k < FIRST_REMOTE ? 0 : MUX(k), ch = k < FIRST_REMOTE ? k : CHANNEL(k);
        rest[k] = (uint16_t)(2400 + 13 * ((5 * mux + 3 * ch) % 8)); // sensors rest tens of counts apart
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
    for (int k = FIRST_REMOTE; k < NUM_KEYS; k++) rest[k] = (uint16_t)(rest[k] - 60);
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
    for (int k = FIRST_REMOTE; k < NUM_KEYS; k++) press(k, 1.0);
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

    // --- Faults on the remote part: they may silence it, never press its keys. ---
    matrix_init();
    run(50);
    CHECK(most_pressed_by_one() == 1, "one remote key at a time: one press each");

    // A select line that no longer switches over there: two keys would share a sensor.
    int doubled = 0, idle_presses = 0, local_lost = 0, unrecovered = 0;
    for (int boot = 0; boot < 2; boot++) {
        for (int bit = 1; bit < 8; bit <<= 1) {
            for (int high = 0; high < 2; high++) {
                for (int knob = 0; knob < 2; knob++) { // both contacts closed, or both open
                    encoder = knob ? 4095 : 0;
                    stuck_bits = bit;
                    stuck_level = high ? bit : 0;
                    if (boot) matrix_init();
                    idle_presses += most_pressed(20);
                    doubled += most_pressed_by_one();
                    press(1, 1.0);
                    run(50);
                    local_lost += !down(1) || pressed_count() != 1;
                    release(1);
                    stuck_bits = 0;
                    idle_presses += most_pressed(1) > 1;
                    run(MATRIX_CALIBRATION_DURATION + 50);
                    press(5, 1.0);
                    run(50);
                    unrecovered += !down(5) || pressed_count() != 1;
                    release(5);
                    run(50);
                }
            }
        }
    }
    CHECK(!idle_presses && !doubled, "select line stuck: no remote key pressed or doubled");
    CHECK(!local_lost && !unrecovered, "select line stuck: local keys work, and remote ones once it switches again");

    // An analog line without its wire, during calibration and in use.
    int stray = 0;
    unrecovered = 0;
    for (int boot = 0; boot < 2; boot++) {
        for (int mux = 1; mux <= 3; mux++) {
            stuck_line = mux;
            if (boot) matrix_init();
            stray += most_pressed(700);
            stuck_line = 0;
            stray += most_pressed(700);
            const int k = FIRST_REMOTE + 8 * (mux - 1) + 1;
            press(k, 1.0);
            run(50);
            unrecovered += !down(k) || pressed_count() != 1;
            release(k);
            run(50);
        }
    }
    CHECK(!stray && !unrecovered, "analog line lost and restored: no presses, then its keys work");

    // Its supply sags or jumps for 100 ms (this filter needs a while to show it).
    for (int k = 0; k < NUM_KEYS; k++) config.profiles[0].actuation_map[k].actuation_point = 96;
    stray = unrecovered = 0;
    for (int percent = -10; percent <= 10; percent++) {
        remote_rail = 1 + percent / 100.0;
        stray += most_pressed(100);
        remote_rail = 1;
        stray += most_pressed(700);
        press(20, 1.0);
        run(50);
        unrecovered += !down(20) || pressed_count() != 1;
        release(20);
        run(50);
    }
    CHECK(!stray && !unrecovered, "supply steps of up to 10 % over there press nothing");

    // Three keys of each remote multiplexer moving together, slowly: no fault.
    int missed = 0, dropped = 0;
    for (int step = 0; step <= 160; step++) {
        for (int mux = 0; mux < 3; mux++)
            for (int ch = 0; ch < 3; ch++) press(FIRST_REMOTE + 8 * mux + ch, step <= 80 ? step / 80.0 : 1.0);
        run(1);
    }
    missed += pressed_count() != 9;
    for (int step = 80; step >= 0; step--) {
        for (int mux = 0; mux < 3; mux++)
            for (int ch = 0; ch < 3; ch++) press(FIRST_REMOTE + 8 * mux + ch, step / 80.0);
        run(1);
        dropped += step > 60 && pressed_count() != 9;
    }
    run(100);
    CHECK(!missed && !dropped && pressed_count() == 0, "nine remote keys moving together are nine presses, no fault");

    // Remote sensors resting closer together than the silent spread: the
    // encoder's level on the same multiplexer keeps the part from reading flat.
    for (int k = FIRST_REMOTE; k < NUM_KEYS; k++) rest[k] = (uint16_t)(2500 + 3 * (3 * CHANNEL(k) % 8));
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
