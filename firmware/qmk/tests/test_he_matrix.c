// Host test for he_matrix.c: simulated sensors behind the real mux/ADC scan.
// Build and run with ./run.sh.
// SPDX-License-Identifier: GPL-2.0-or-later
#include <assert.h>
#include <math.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>

#include "quantum.h"
#include "he_matrix.h"
#include "he_wiring.h"

bool matrix_scan_custom(matrix_row_t current_matrix[]);
void matrix_init_custom(void);
#ifdef HE_ENCODER_INPUT
uint8_t encoder_quadrature_read_pin(uint8_t index, bool pad_b);
#endif

// --- simulated hardware ------------------------------------------------------
ADCDriver       ADCD1;
static uint64_t now_us;
static int      select_state[64];
static bool     cable_plugged = true;
static bool     satellite_powered = true;         // false: cable in, but nothing drives its lines
static double   travel[MATRIX_ROWS][MATRIX_COLS]; // 0 = rest, 1 = bottomed out
static int      enc_ab = 3;                       // rotary encoder contacts, A | B << 1, 1 = open
static int      enc_offset;                       // ADC counts of supply mismatch between the halves
static int      offset[MATRIX_ROWS][MATRIX_COLS]; // a key's reading drifting: counts, + is less pressed
static int      sag;                              // supply sag: every sensor reads this many counts lower
static int      spike_row = -1, spike_col, spikes; // the next `spikes` reads of one key are wild
static int      det_glitches;                     // the next reads of the detect pin see it high
static int      stuck_bits, stuck_level;          // select bits (mask) that don't switch over there, and their level
static int      stuck_line = -1;                  // a remote input that has lost its wire: its pull alone sets it
static bool     pulled_down;                      // the pulls go to GND (R14-R16) rather than +3.3VA (R11-R13)
static double   remote_rail = 1;                  // the other half's supply relative to nominal
CoreDebug_t     core_debug;                       // a debugger is attached or not
// The sensors' supplies, switched by one pin (high, as the MCU's pull-up leaves it, is on).
static bool     sensors_on = true;
static uint64_t switched_us, on_us;               // when last switched, and how long they were on until then
static double   supply_slow = 1;                  // how long the supplies take to come up, times the typical
static double   det_late_ms = 240;                // the supervisor's delay (140-560 ms) before DET says "here"
static bool     held_back;                        // the other half's power hasn't been off: no such delay yet
static int      tap_row = -1, tap_col;            // one key down for a while, whatever the code is doing then
static uint64_t tap_from, tap_to;
static bool     fed_when_off;                     // a select line was high while the muxes had no power

// A DRV5055 reading as the magnet approaches: rest ~2400, bottom-out ~1500.
// Pressing lowers the raw value (HE_INVERT_ADC = 1). The field grows faster as
// the magnet gets closer; model it as the inverse of the firmware's travel
// curve, so a correct matrix reports distance == travel.
static double field(double t) {
    const double a = 0.0082, n = HE_LUT_SIZE - 1;
    return (exp(t * log1p(a * n)) - 1) / (a * n);
}
// Hall readings are written for a sensor whose output falls as the key is
// pressed (HE_INVERT_ADC = 1); the other kind (the MT9102ET) mirrors them.
static adcsample_t polarity(double v) { return (adcsample_t)(HE_INVERT_ADC ? v : 4095 - v); }
static adcsample_t sensor_at(int row, int col) {
    const bool    remote = (HE_REMOTE_INPUTS >> row) & 1;
    const uint8_t used[] = HE_USED_MASK;
    if (remote && (!cable_plugged || row == stuck_line)) return pulled_down ? 0 : 4095; // whichever way the sensor reads
    // No power over there: each pull sinks into a dead buffer, whatever the selects say.
    if (remote && !satellite_powered) return polarity(480 + 30 * row + (now_us / 7) % 5);
#ifdef HE_ENCODER_INPUT
    if (row == HE_ENCODER_INPUT && col == HE_ENCODER_CHANNEL) { // a resistor ladder, same either way
        const uint16_t levels[] = HE_ENCODER_LEVELS;
        const int      v        = levels[enc_ab] + enc_offset;
        return (adcsample_t)(v < 0 ? 0 : v > 4095 ? 4095 : v);
    }
#endif
    if (!((used[row] >> col) & 1)) return 0; // unused mux channels are tied to GND
    if (row == spike_row && col == spike_col && spikes > 0) {
        spikes--;
        return polarity(0); // as deep as it goes, whichever way the sensor reads
    }
    // Sensors rest tens of counts apart (offset and magnet tolerances).
    const bool   tapped = row == tap_row && col == tap_col && now_us >= tap_from && now_us < tap_to;
    const double depth  = tapped ? 0.45 : travel[row][col];
    const int    v = polarity(2400 + 13 * ((5 * row + 3 * col) % 8) + offset[row][col] - 900.0 * field(depth)) - sag;
    return (adcsample_t)(v < 0 ? 0 : v);
}

static bool cable_live(void) { return cable_plugged && satellite_powered; }
// A half's supply, 0 to 1, since the switch: the enable's RC, then the regulator's ramp;
// on the other half after the supply switch's own delay. Off again just as slowly.
static double rail(bool remote) {
    if (!switched_us) return 1;
    const double ms = (double)(now_us - switched_us) / 1000, start = (remote ? 1.9 : 0.2) * supply_slow, ramp = 0.6 * supply_slow;
    const double up = ms <= start ? 0 : ms >= start + ramp ? 1 : (ms - start) / ramp;
    return sensors_on ? up : ms < 0.5 ? 1 : 0;
}
static bool sensors_ready(bool remote) { // and the sensors' own start, 0.33 ms
    return !switched_us || (sensors_on && (double)(now_us - switched_us) / 1000 >= (remote ? 2.5 : 0.8) * supply_slow + 0.33);
}

static adcsample_t sensor(int row, int col) {
    const bool remote = (HE_REMOTE_INPUTS >> row) & 1;
    const bool live = remote && cable_live() && row != stuck_line;
    if ((live || !remote) && !sensors_ready(remote)) { // ratiometric: everything reads low until the rail is up
        const double v = sensor_at(row, col) * rail(remote) * 0.9;
        return live && rail(true) == 0 ? 600 : (adcsample_t)v; // the pulls into a dead half
    }
    if (!live) return sensor_at(row, col);
    const double v = sensor_at(row, (col & ~stuck_bits) | (stuck_level & stuck_bits)) * remote_rail;
    return (adcsample_t)(v > 4095 ? 4095 : v);
}

void adcStart(ADCDriver *d, const ADCConfig *c) { (void)d; (void)c; }
void adcConvert(ADCDriver *d, const ADCConversionGroup *g, adcsample_t *buf, int depth) {
    (void)d; (void)depth;
    const pin_t sel[] = HE_SELECT_PINS;
    int ch = 0;
    assert(d == &ADCD1);
    for (int b = 0; b < HE_SELECT_COUNT; b++) ch |= select_state[sel[b]] << b;
    // Decode the programmed sequence so a wrong SQR/SMPR setup shows up here.
    const uint8_t expect[] = HE_ADC_CHANNELS;
    for (uint32_t i = 0; i < g->num_channels; i++) {
        const uint32_t adc_ch = (g->sqr3 >> (5 * i)) & 0x1F;
        assert(adc_ch == expect[i]);
        buf[i] = sensor((int)i, ch);
    }
    now_us += 33; // 6 x (112 + 12) clocks at 22.5 MHz
}
static void switch_sensors(bool on) {
    if (on == sensors_on) return;
    if (sensors_on) on_us += now_us - switched_us;
    if (on) held_back = true;
    sensors_on  = on;
    switched_us = now_us;
}
static int power_mode = PAL_MODE_ALTERNATE(0) | PAL_STM32_PUPDR_PULLUP, power_level = 1;
static void power_pin(void) { switch_sensors(power_mode == 1 ? power_level : (power_mode & PAL_STM32_PUPDR_PULLUP) != 0); }
void     palSetLineMode(pin_t pin, int mode) {
    if (pin == HE_SENSOR_POWER_PIN) power_mode = mode, power_pin();
}
void     gpio_set_pin_output(pin_t pin) {
    if (pin == HE_SENSOR_POWER_PIN) power_mode = 1, power_pin();
}
void     gpio_set_pin_input(pin_t pin) { (void)pin; }
void     gpio_write_pin(pin_t pin, int level) {
    if (pin == HE_SENSOR_POWER_PIN) {
        power_level = level != 0;
        power_pin();
        return;
    }
    select_state[pin] = level ? 1 : 0;
}
void     gpio_write_pin_low(pin_t pin) { select_state[pin] = 0; }
int      gpio_read_pin(pin_t pin) {
    if (pin != HE_DET_PIN) return 0;
    if (det_glitches > 0) return det_glitches--, 1;
    if (!sensors_on) return 0; // pulled into the clamp of the other half's dead supply, cable or not
    if (held_back && now_us - switched_us < det_late_ms * 1000) return 1;
    return !cable_plugged;
}
void     wait_us(uint32_t us) { now_us += us; }
void     wait_ms(uint32_t ms) { now_us += 1000 * (uint64_t)ms; }
uint16_t timer_read(void) { return (uint16_t)(now_us / 1000); }
uint16_t timer_elapsed(uint16_t since) { return (uint16_t)(timer_read() - since); }

// --- helpers -------------------------------------------------------------------
static matrix_row_t matrix[MATRIX_ROWS];

static void scan_ms(int ms) {
    const uint64_t end = now_us + (uint64_t)ms * 1000;
    while (now_us < end) matrix_scan_custom(matrix);
}
static bool down(int row, int col) { return (matrix[row] >> col) & 1; }
static int  pressed_count(void) {
    int n = 0;
    for (int r = 0; r < MATRIX_ROWS; r++) n += __builtin_popcount(matrix[r]);
    return n;
}
static void press_to(int row, int col, double t) { // and hold it there for 15 ms
    travel[row][col] = t;
    scan_ms(15);
}
static void teach(int row, int col) { // its bottom-out: presses that agree
    for (int i = 0; i < 3; i++) {
        press_to(row, col, 1.0);
        press_to(row, col, 0.0);
    }
}
static int most_pressed(int ms) { // over that time, of all keys
    const uint64_t end  = now_us + (uint64_t)ms * 1000;
    int            most = 0;
    while (now_us < end) {
        matrix_scan_custom(matrix);
        const int n = pressed_count();
        most        = MAX(most, n);
    }
    return most;
}
// Press each of the other half's keys in turn: the most keys down at any time.
static int most_pressed_by_one(void) {
    const uint8_t used[] = HE_USED_MASK;
    int           most   = 0;
    for (int r = 0; r < MATRIX_ROWS; r++) {
        for (int c = 0; c < MATRIX_COLS; c++) {
            if (!((HE_REMOTE_INPUTS >> r) & 1) || !((used[r] >> c) & 1)) continue;
            for (int press = 1; press >= 0; press--) {
                travel[r][c] = press;
                const int n  = most_pressed(12);
                most         = MAX(most, n);
            }
        }
    }
    return most;
}
static he_key_info_t info(int row, int col) {
    he_key_info_t k;
    he_key_info(row, col, &k);
    return k;
}

// QMK's loop while the computer sleeps: the keyboard's hook, 17 ms, one scan. Any key in
// the matrix then wakes the computer. Runs for `ms`, or until that; true if it did.
static bool sleeping(int ms) {
    const pin_t    sel[] = HE_SELECT_PINS;
    const uint64_t end   = now_us + (uint64_t)ms * 1000;
    while (now_us < end) {
        he_sleep();
        wait_ms(17);
        for (int b = 0; b < HE_SELECT_COUNT; b++) fed_when_off |= !sensors_on && select_state[sel[b]];
        matrix_scan_custom(matrix);
        if (pressed_count()) return true;
    }
    return false;
}
static double share_on(void (*run)(void)) { // of the time that takes, the sensors' share
    const uint64_t from = now_us, was = on_us + (sensors_on ? from - switched_us : 0);
    run();
    return (double)(on_us + (sensors_on ? now_us - switched_us : 0) - was) / (now_us - from);
}
static void sleep_10s(void) { sleeping(10000); }

#define LINK_DEBOUNCE_MS 3 // he_matrix.c's HE_LINK_DEBOUNCE_MS

#define CHECK(cond, msg)                                    \
    do {                                                    \
        if (!(cond)) {                                      \
            printf("FAIL: %s (line %d)\n", msg, __LINE__);  \
            return 1;                                       \
        }                                                   \
        printf("ok   %s\n", msg);                           \
    } while (0)

// The computer sleeps: sensors off, a short look at the keys now and then.
static int test_sleep(void) {
    uint8_t learned[HE_SPAN_COUNT]; // by typing: every key's full travel
    memset(learned, 900 / HE_SPAN_UNIT, sizeof(learned));
    he_set_spans(learned);
    he_recalibrate(0xFF);
    scan_ms(700);
    he_wake(); // called all the time while awake
    CHECK(sensors_on && !switched_us, "awake: the sensors' supplies are left alone");
    uint16_t rest_before[MATRIX_ROWS][MATRIX_COLS];
    const uint8_t mask[] = HE_USED_MASK;
#define EACH_KEY(r, c)                     \
    for (int r = 0; r < MATRIX_ROWS; r++)  \
        for (int c = 0; c < MATRIX_COLS; c++) \
            if ((mask[r] >> c) & 1)
    EACH_KEY(r, c) rest_before[r][c] = info(r, c).rest;
    double share = share_on(sleep_10s);
    printf("     asleep, the sensors are on for %.1f%% of the time\n", 100 * share);
    CHECK(!pressed_count() && share < 0.09, "asleep: nothing wakes it, sensors off over 91% of the time");
    CHECK(!fed_when_off, "asleep: the selects stay low while the muxes are off");
    supply_slow = 1.8;
    CHECK(!sleeping(10000), "asleep: supplies that come up slowly wake nothing either");
    supply_slow = 1;
    for (int i = 0; i < 300; i++) { // one wild reading, in every look
        spike_row = i % MATRIX_ROWS, spike_col = i % 5, spikes = 1;
        if (sleeping(60)) share = 1;
    }
    spike_row = -1;
    CHECK(share < 1, "asleep: nor does a single wild reading");

    // Any key, pressed at any moment for 60 ms, wakes it; a touch or a bump doesn't.
    int missed = 0, wrong = 0, bumps = 0;
    EACH_KEY(r, c) {
        for (int phase = 0; phase < 60; phase += 2) {
            sleeping(120);
            tap_row = r, tap_col = c;
            tap_from = now_us + 1000 * (uint64_t)phase, tap_to = tap_from + 60000;
            if (sleeping(200)) {
                wrong += !down(r, c) || pressed_count() != 1;
            } else {
                missed++;
            }
            tap_row = -1;
        }
        travel[r][c] = 0.25; // 1 mm
        sleeping(80);
        bumps += sleeping(200);
        travel[r][c] = 0;
    }
    CHECK(missed == 0 && wrong == 0, "asleep: each key wakes it, held 60 ms at 1.8 mm, whenever pressed");
    CHECK(bumps == 0, "asleep: a key 1 mm down doesn't");
    // A flat hand on one half, or on both.
    for (int hand = 1; hand <= 3; hand++) {
        EACH_KEY(r, c) travel[r][c] = (hand >> ((HE_REMOTE_INPUTS >> r) & 1)) & 1;
        const bool woke = sleeping(150);
        EACH_KEY(r, c) travel[r][c] = 0;
        CHECK(woke && !sleeping(1000), "asleep: a hand flat on the keys wakes it, once");
    }

    // Woken by a key on each half: its press comes through, everything works at once,
    // and nothing recalibrates although the detect line lags by up to 560 ms.
    det_late_ms = 560;
    for (int remote = 0; remote < 2; remote++) {
        const int r = remote ? 4 : 1, c = 2;
        sleeping(300);
        travel[r][c] = 1;
        CHECK(sleeping(200) && down(r, c), remote ? "left key: wakes it" : "right key: wakes it");
        matrix_scan_custom(matrix); // QMK scans once more before the keyboard's hook
        he_wake();
        CHECK(power_mode == (PAL_MODE_ALTERNATE(0) | PAL_STM32_PUPDR_PULLUP) && sensors_on, "awake: the pin is SWDIO again, the sensors on");
        scan_ms(12);
        CHECK(down(r, c) && pressed_count() == 1, "awake: the key that woke it is down, alone");
        travel[r][c] = 0;
        int lost = 0, extra = 0;
        for (int ms = 0; ms < 900; ms += 20) {
            const int side = ms / 20 % 2 ? 3 : 0;
            travel[side][3] = 1;
            scan_ms(12);
            lost += !down(side, 3) || !he_remote_connected() || he_calibrating();
            travel[side][3] = 0;
            scan_ms(8);
            extra += pressed_count();
        }
        CHECK(!lost && !extra, "awake: both halves type from the first millisecond, without recalibrating");
        det_glitches = 1000000; // low supply over there: the supervisor lets go of the line
        scan_ms(10);
        CHECK(!he_remote_connected() && he_link_fault() == HE_LINK_NO_CABLE, "awake for a second: the detect line counts again");
        det_glitches = 0;
        scan_ms(700);
    }
    int moved = 0;
    EACH_KEY(r, c) moved = MAX(moved, abs((int)info(r, c).rest - (int)rest_before[r][c]));
    CHECK(moved <= 4 && he_problem_count() == 0, "awake: the rest values are those from before");

    // Something on a key as the sleep begins (a lid, a book) doesn't wake it, nor does
    // taking it off; the other keys still do, and so does that one after.
    travel[2][1] = travel[5][2] = 1;
    scan_ms(50);
    CHECK(!sleeping(5000) && pressed_count() == 0, "held into the sleep: doesn't wake it");
    travel[0][0] = 1;
    CHECK(sleeping(100) && down(0, 0) && pressed_count() == 1, "held into the sleep: another key does");
    travel[0][0] = 0;
    CHECK(!sleeping(500), "held into the sleep: still not");
    travel[2][1] = travel[5][2] = 0;
    CHECK(!sleeping(1000), "held into the sleep: nor when let go");
    he_wake();
    scan_ms(1);
    CHECK(most_pressed(700) == 0 && !he_calibrating(), "held into the sleep, let go in it: no press on waking");
    sleeping(300);
    travel[2][1] = 1;
    CHECK(sleeping(100) && down(2, 1), "pressed again in a later sleep: wakes it");
    travel[2][1] = 0;
    he_wake();
    scan_ms(100);

    // The cable goes, or comes, while the computer sleeps.
    sleeping(1000);
    cable_plugged = false;
    CHECK(!sleeping(3000), "cable pulled in its sleep: doesn't wake it");
    travel[0][1] = 1;
    CHECK(sleeping(100) && down(0, 1), "cable out: this half's keys still wake it");
    travel[0][1] = 0;
    he_wake();
    CHECK(most_pressed(1000) == 0 && !he_remote_connected(), "cable pulled in its sleep: gone on waking, no key pressed");
    sleeping(1000);
    cable_plugged = true;
    CHECK(!sleeping(3000), "cable put in during its sleep: doesn't wake it");
    he_wake();
    CHECK(most_pressed(1500) == 0 && he_remote_connected() && !he_calibrating(), "... and that half is learned on waking");
    press_to(4, 1, 1);
    CHECK(down(4, 1), "... and works");
    press_to(4, 1, 0);
    // Out and in again within one sleep: as if nothing had happened.
    sleeping(500);
    cable_plugged = false;
    sleeping(500);
    cable_plugged = true;
    sleeping(500);
    he_wake();
    scan_ms(20);
    CHECK(he_remote_connected() && !he_calibrating() && pressed_count() == 0, "cable out and in during one sleep: back at once");
    sleeping(500);
    satellite_powered = false; // its supply dies in the sleep
    CHECK(!sleeping(3000), "other half's supply lost in its sleep: doesn't wake it");
    satellite_powered = true;
    he_wake();
    scan_ms(1500);
    CHECK(he_remote_connected() && !he_calibrating(), "... and all is well once it is back");

    // Asleep before the keys are calibrated: that comes first, then the sensors go off.
    he_recalibrate(0xFF);
    sleeping(200);
    CHECK(sensors_on && he_calibrating(), "asleep while calibrating: the sensors stay on for it");
    sleeping(6000);
    CHECK(!he_calibrating() && share_on(sleep_10s) < 0.09, "... and go off once it is done");
    he_wake();
    core_debug.DHCSR = CoreDebug_DHCSR_C_DEBUGEN_Msk;
    CHECK(!sleeping(2000) && sensors_on && !(power_mode == 1), "a debugger is attached: SWDIO is left alone");
    travel[3][1] = 1;
    CHECK(sleeping(400) && down(3, 1), "... and the keys wake the computer all the same");
    travel[3][1]     = 0;
    core_debug.DHCSR = 0;
    det_late_ms      = 240;
    scan_ms(200);
    CHECK(!fed_when_off, "at no time was a select line high with the muxes off");
    return 0;
}

int main(void) {
    he_settings_t s = HE_DEFAULT_SETTINGS;
    he_set_settings(&s);
    matrix_init_custom();

    scan_ms(100);
    CHECK(pressed_count() == 0, "no presses while calibrating");
    scan_ms(500);
    he_key_info_t k;
    he_key_info(0, 0, &k);
    CHECK(!k.calibrating && k.rest > 1600 && k.rest < 1720, "rest value learned from idle readings");

    // Teach the bottom-out, as the first keystrokes would.
    teach(0, 0);
    he_key_info(0, 0, &k);
    CHECK(k.bottom >= k.rest + 880 && k.bottom <= k.rest + 910, "bottom-out learned from full presses");

    press_to(0, 0, 0.50);
    he_key_info(0, 0, &k);
    CHECK(k.distance > 118 && k.distance < 138, "distance tracks travel (50% -> ~128)");
    press_to(0, 0, 0.30);
    CHECK(!down(0, 0), "not pressed above the actuation point (1.5 mm of 4)");
    press_to(0, 0, 0.60);
    CHECK(down(0, 0) && pressed_count() == 1, "pressed past the actuation point, only that key");
    press_to(0, 0, 0.50);
    CHECK(down(0, 0), "held inside the hysteresis band");
    press_to(0, 0, 0.0);
    CHECK(!down(0, 0), "released at rest");

    // Unused mux channels (tied to GND: read as fully pressed with this sensor
    // polarity) never register.
    CHECK(pressed_count() == 0, "unused channels stay quiet");

    // Left half: row 3 comes over the cable. Full press, then rapid trigger.
    teach(3, 0);
    s.flags |= HE_FLAG_RAPID_TRIGGER;
    he_set_settings(&s);
    press_to(3, 0, 0.70);
    CHECK(down(3, 0), "rapid trigger: pressed past actuation");
    press_to(3, 0, 0.60);
    CHECK(!down(3, 0), "rapid trigger: released by a short lift while still past the actuation point");
    press_to(3, 0, 0.70);
    CHECK(down(3, 0), "rapid trigger: re-pressed by a short push");
    press_to(3, 0, 0.0);
    CHECK(!down(3, 0), "rapid trigger: fully released at rest");

    // Cable unplugged mid-press: the remote half releases and stays quiet.
    s.flags = 0;
    he_set_settings(&s);
    press_to(4, 1, 1.0);
    press_to(4, 1, 0.8);
    CHECK(down(4, 1), "remote key held before unplugging");
    cable_plugged = false;
    scan_ms(2000);
    CHECK(!down(4, 1) && pressed_count() == 0, "unplugged: remote keys released, no phantom presses");
    travel[4][1] = 0.0;
    cable_plugged = true;
    scan_ms(100);
    he_key_info(4, 1, &k);
    CHECK(k.calibrating && pressed_count() == 0, "re-plugged: remote rows recalibrate");
    scan_ms(600);
    press_to(4, 1, 1.0);
    CHECK(down(4, 1), "re-plugged: remote key works again");
    press_to(4, 1, 0.0);

    // Local keys are unaffected by the remote half's calibration.
    press_to(1, 2, 1.0);
    CHECK(down(1, 2), "local key works throughout");
    press_to(1, 2, 0.0);

#ifdef HE_ENCODER_INPUT
    // Rotary encoder: one detent walks the contacts through a Gray-code cycle.
    // Each state must decode, even with the two halves' supplies ~100 mV apart.
    const int cycle[] = {3, 1, 0, 2, 3, 2, 0, 1, 3};
    bool      decoded = true;
    for (int off = -120; off <= 120; off += 120) {
        enc_offset = off;
        for (unsigned i = 0; i < sizeof cycle / sizeof cycle[0]; i++) {
            enc_ab = cycle[i];
            scan_ms(1);
            const int got = encoder_quadrature_read_pin(0, false) | encoder_quadrature_read_pin(0, true) << 1;
            decoded &= got == cycle[i];
        }
    }
    CHECK(decoded, "encoder: every contact state decodes from its summed level");
    // A single scan caught mid-ramp on another state's level is ignored.
    enc_offset = 0;
    enc_ab     = 1;
    scan_ms(1);
    enc_ab = 2; // one scan's worth of a wrong level ...
    matrix_scan_custom(matrix);
    enc_ab = 0; // ... then the real next state
    const int mid = encoder_quadrature_read_pin(0, false) | encoder_quadrature_read_pin(0, true) << 1;
    scan_ms(1);
    const int end = encoder_quadrature_read_pin(0, false) | encoder_quadrature_read_pin(0, true) << 1;
    CHECK(mid == 1 && end == 0, "encoder: a one-scan transient level is not taken as a state");
    CHECK(pressed_count() == 0, "encoder: its channel never registers as a key");
    enc_ab        = 0;
    cable_plugged = false;
    scan_ms(10);
    CHECK((encoder_quadrature_read_pin(0, false) | encoder_quadrature_read_pin(0, true) << 1) == 3,
          "encoder: cable out reads as a resting encoder");
    cable_plugged = true;
#endif

    // The other half loses power with the cable still in: DET says connected,
    // but its inputs sit on the pull resistors. No key over there may register.
    press_to(4, 1, 0.0);
    press_to(1, 2, 0.0);
    scan_ms(600);
    CHECK(he_remote_connected() && pressed_count() == 0, "powered and idle: the other half counts as connected");
    for (int r = 3; r < 6; r++)
        for (int c = 0; c < 8; c++) travel[r][c] = 1.0;
    scan_ms(15);
    CHECK(he_remote_connected() && down(3, 0) && down(4, 5), "every remote key pressed at once is not mistaken for a dead half");
    for (int r = 3; r < 6; r++)
        for (int c = 0; c < 8; c++) travel[r][c] = 0.0;
    travel[4][1] = 1.0;
    scan_ms(15);
    CHECK(down(4, 1), "remote key held before the power goes");
    // The held key is frozen as it was until the silence has lasted
    // HE_LINK_DEBOUNCE_MS (a single flat scan must not release it), then released.
    satellite_powered    = false;
    const uint64_t died  = now_us;
    uint64_t       freed = 0;
    int            phantom = 0;
    for (int i = 0; i < 3000; i++) {
        matrix_scan_custom(matrix);
        phantom += pressed_count() - down(4, 1);
        if (!freed && !down(4, 1)) freed = now_us;
    }
    CHECK(phantom == 0 && !he_remote_connected(), "no power over there: nothing else pressed in 1 s");
    CHECK(freed && freed - died <= (LINK_DEBOUNCE_MS + 2) * 1000, "no power over there: the held key released within the debounce");
    press_to(1, 2, 0.60);
    CHECK(down(1, 2) && pressed_count() == 1, "no power over there: local keys still work");
    press_to(1, 2, 0.0);
    satellite_powered = true;
    scan_ms(100);
    he_key_info(4, 1, &k);
    CHECK(he_remote_connected() && k.calibrating && pressed_count() == 0, "power back: remote rows recalibrate");
    travel[4][1] = 0.0;
    scan_ms(600);
    press_to(4, 1, 0.60);
    CHECK(down(4, 1), "power back: remote key works again");
    press_to(4, 1, 0.0);

    // --- Faults on the other half: they may silence it, never press its keys. ---
    CHECK(most_pressed_by_one() == 1, "one remote key at a time: one press each");

    // A select line that no longer switches over there: two keys would share a sensor.
    int  doubled = 0, idle_presses = 0, undetected = 0, local_lost = 0, unrecovered = 0;
    for (int boot = 0; boot < 2; boot++) {
        for (int bit = 1; bit < 1 << HE_SELECT_COUNT; bit <<= 1) {
            for (int high = 0; high < 2; high++) {
                for (int knob = 0; knob < 4; knob++) { // wherever the encoder rests
                    enc_ab      = knob;
                    stuck_bits  = bit;
                    stuck_level = high ? bit : 0;
                    if (boot) matrix_init_custom();
                    idle_presses += most_pressed(boot ? 700 : 20);
                    undetected += he_remote_connected() || he_link_fault() != HE_LINK_SELECT;
                    doubled += most_pressed_by_one();
                    press_to(1, 2, 1.0);
                    local_lost += !down(1, 2) || pressed_count() != 1;
                    press_to(1, 2, 0.0);
                    travel[4][1] = 1.0; // a key already held when the line comes back
                    stuck_bits   = 0;
                    idle_presses += most_pressed(700);
                    press_to(4, 1, 0.0);
                    scan_ms(100);
                    press_to(4, 1, 1.0);
                    unrecovered += !he_remote_connected() || !down(4, 1) || pressed_count() != 1;
                    press_to(4, 1, 0.0);
                }
            }
        }
    }
    enc_ab = 3;
    CHECK(!undetected && !idle_presses && !doubled, "select line stuck: noticed, and no key pressed or doubled");
    CHECK(!local_lost && !unrecovered, "select line stuck: local keys work, and remote ones once it switches again");

    // The same while a key is down: it is released, not left pressed.
    press_to(4, 1, 1.0);
    stuck_bits = 1;
    scan_ms(10);
    CHECK(!down(4, 1) && pressed_count() == 0, "select line stuck: a held key is released");
    stuck_bits   = 0;
    travel[4][1] = 0.0;
    scan_ms(700);

    // An analog line without its wire, during calibration and in use; the pulls
    // hold it at either rail. Its keys must not all register when it comes back.
    int stray = 0;
    undetected = unrecovered = 0;
    for (int boot = 0; boot < 2; boot++) {
        for (int down_ = 0; down_ < 2; down_++) {
            for (int row = 3; row < 6; row++) {
                pulled_down = down_;
                stuck_line  = row;
                if (boot) matrix_init_custom();
                stray += most_pressed(700);
                undetected += he_remote_connected() || he_link_fault() != HE_LINK_LINE;
                stuck_line = -1;
                stray += most_pressed(700);
                press_to(row, 1, 1.0);
                unrecovered += !down(row, 1) || pressed_count() != 1;
                press_to(row, 1, 0.0);
            }
        }
    }
    CHECK(!undetected && !stray && !unrecovered, "analog line lost and restored: no presses, then its keys work");
    // With the cable out the detect line decides, and either set of pulls will do.
    pulled_down = true;
    press_to(4, 1, 1.0);
    cable_plugged = false;
    scan_ms(10);
    stray         = most_pressed(1000);
    travel[4][1]  = 0.0;
    cable_plugged = true;
    stray += most_pressed(700);
    press_to(4, 1, 1.0);
    CHECK(!stray && down(4, 1) && he_link_fault() == HE_LINK_NO_CABLE, "pulls to the other rail: cable out and in presses nothing");
    press_to(4, 1, 0.0);
    pulled_down = false;

    // Its supply sags or jumps for 15 ms: every key over there reads deeper (or
    // shallower) by the same share.
    stray = undetected = unrecovered = 0;
    for (int percent = -10; percent <= 10; percent++) {
        for (int knob = 0; knob < 4; knob += 3) {
            enc_ab      = knob;
            remote_rail = 1 + percent / 100.0;
            stray += most_pressed(15);
            // DRV5055 readings fall as a key is pressed, the MT9102ET's rise.
            // Dropped and back by now, relearning its rest values.
            undetected += (HE_INVERT_ADC ? -percent : percent) >= 3 && !info(5, 2).calibrating;
            remote_rail = 1;
            stray += most_pressed(700);
            press_to(5, 2, 1.0);
            unrecovered += !down(5, 2) || pressed_count() != 1;
            press_to(5, 2, 0.0);
        }
    }
    enc_ab = 3;
    CHECK(!undetected && !stray && !unrecovered, "supply steps of up to 10 % over there press nothing");

    // Chords and rolls aren't taken for any of that: three keys of each input
    // moving together, slowly, stopping part-way.
    bool dropped = false, missed = false;
    for (int first = 0; first < 5; first++) {
        for (int step = 0; step <= 60; step++) {
            for (int r = 3; r < 6; r++) {
                for (int c = first; c < first + 3; c++) travel[r][c] = step <= 40 ? step / 40.0 : 1.0;
            }
            scan_ms(1);
            dropped |= !he_remote_connected() || info(3, first).calibrating;
        }
        missed |= pressed_count() != 9;
        for (int step = 40; step >= 0; step--) {
            for (int r = 3; r < 6; r++) {
                for (int c = first; c < first + 3; c++) travel[r][c] = step / 40.0;
            }
            scan_ms(1);
            dropped |= !he_remote_connected() || info(3, first).calibrating;
        }
    }
    scan_ms(20);
    CHECK(!dropped && !missed && pressed_count() == 0, "nine remote keys moving together are nine presses, no fault");
    CHECK(info(0, 0).bottom >= info(0, 0).rest + 880, "calibrating again keeps the spans learned since the start");

    // --- Settings floors: nothing shallower than the sensor's noise allows. ---
    s       = he_get_key_settings(0, 0);
    s.actuation      = 6;
    s.rt_sensitivity = 1;
    s.flags          = 0xFF;
    he_set_settings(&s);
    const he_settings_t floored = he_get_key_settings(4, 1);
    CHECK(floored.actuation == HE_MIN_ACTUATION && floored.rt_sensitivity == HE_MIN_RT_SENSITIVITY
              && floored.flags == (HE_FLAG_RAPID_TRIGGER | HE_FLAG_RT_CONTINUOUS),
          "settings below the floors (or unknown flags) are clamped");
    s = (he_settings_t)HE_DEFAULT_SETTINGS;
    s.actuation = HE_MIN_ACTUATION;
    he_set_settings(&s);
    teach(1, 3);
    press_to(1, 3, 0.15);
    CHECK(down(1, 3), "shallowest actuation: pressed");
    press_to(1, 3, 0.0);
    CHECK(!down(1, 3), "shallowest actuation: released at rest");
    s = (he_settings_t)HE_DEFAULT_SETTINGS;
    he_set_settings(&s);

    // --- One wild sample presses nothing and teaches nothing. ---
    const he_key_info_t before = info(1, 4);
    spike_row = 1, spike_col = 4, spikes = 1;
    int spiked = 0;
    for (int i = 0; i < 20; i++) {
        matrix_scan_custom(matrix);
        spiked += pressed_count();
    }
    CHECK(spiked == 0 && info(1, 4).bottom == before.bottom, "a single wild sample neither presses nor moves bottom-out");
    // Three in a row get through the median (and may press the key), but are
    // over before bottom-out learning would take them.
    spikes = 3;
    scan_ms(15);
    CHECK(info(1, 4).bottom == before.bottom, "a three-sample glitch doesn't move bottom-out");
    spike_row = -1;

    // --- Supply sag with a key held at the bottom: bottom-out doesn't ratchet. ---
    press_to(1, 2, 1.0);
    scan_ms(20);
    const he_key_info_t held = info(1, 2), idle = info(1, 1);
    sag = 30; // ~1.5 % of the supply
    scan_ms(100);
    sag = 0;
    scan_ms(50);
    CHECK(info(1, 2).bottom == held.bottom, "supply sag: a held key's bottom-out doesn't grow");
    CHECK(abs((int)info(1, 1).rest - (int)idle.rest) <= 2 && abs((int)info(1, 1).bottom - (int)idle.bottom) <= 2,
          "supply sag: idle keys keep their rest and bottom-out");
    CHECK(pressed_count() == 1, "supply sag: nothing else pressed");
    press_to(1, 2, 0.0);

    // --- A detect-line glitch doesn't release a held remote key or recalibrate. ---
    press_to(3, 1, 1.0);
    bool held_through = true;
    det_glitches      = 2;
    for (int i = 0; i < 20; i++) {
        matrix_scan_custom(matrix);
        held_through &= down(3, 1);
    }
    CHECK(held_through && he_remote_connected() && !info(3, 1).calibrating, "detect glitch: remote key stays held, no recalibration");
    press_to(3, 1, 0.0);

    // --- Slow drift of a key's rest reading is followed. ---
    offset[2][0] = -7; // 7 counts deeper, within the rest band
    scan_ms(3000);
    CHECK(abs((int)info(2, 0).rest - (int)info(2, 0).value) <= 1, "drift: rest follows a slow shift");
    offset[2][0] = 0;
    scan_ms(3000);

    // --- Held keys' magnets pull at the readings of those beside them, towards
    // less pressed. For as long as that lasts, and no longer. ---
    s           = (he_settings_t)HE_DEFAULT_SETTINGS;
    s.actuation = HE_MIN_ACTUATION; // where a few counts matter most
    he_set_settings(&s);
    teach(2, 1);
    const int pulls[] = {6, 9, 12, 20, 40, 60};
    int       off = 0, wrong = 0;
    for (unsigned i = 0; i < sizeof pulls / sizeof pulls[0]; i++) {
        for (int ms = 50; ms <= 3200; ms *= 4) {
            const int rest = info(2, 1).rest;
            travel[2][0] = travel[1][2] = 1.0; // on another input too: what counts is that they are on this half
            offset[2][1] = pulls[i];
            scan_ms(ms);
            travel[2][0] = travel[1][2] = 0.0;
            offset[2][1] = 0;
            scan_ms(50);
            off += abs((int)info(2, 1).rest - rest) > 1;
            press_to(2, 1, 0.15);
            wrong += !down(2, 1);
            press_to(2, 1, 0.0);
            wrong += pressed_count() != 0;
        }
    }
    CHECK(!off && !wrong, "held neighbours: a key's rest value stays put, and it presses and releases as before");
    // Nor do they hide a real correction: held through its calibration, and let
    // go of while another key stays down. All but what could be a pull is put
    // right at once, so that it works, and the rest once they are up.
    travel[2][1] = 1.0;
    he_recalibrate(1u << 2);
    scan_ms(700);
    travel[1][2] = 1.0;
    scan_ms(20);
    travel[2][1] = 0.0;
    scan_ms(100);
    CHECK((int)info(2, 1).rest - (int)info(2, 1).value <= 64, "held neighbours: a key far off its rest value is still put right");
    press_to(2, 1, 0.60);
    CHECK(down(2, 1), "held neighbours: and works");
    press_to(2, 1, 0.0);
    travel[1][2] = 0.0;
    scan_ms(100);
    CHECK((int)info(2, 1).rest - (int)info(2, 1).value <= 10, "held neighbours: exactly, once they are up");
    // Held a little way down through it: that could be a pull, so it waits for them.
    travel[2][1] = 0.25;
    he_recalibrate(1u << 2);
    scan_ms(700);
    travel[1][2] = 1.0;
    scan_ms(20);
    travel[2][1] = 0.0;
    scan_ms(100);
    const int waits = (int)info(2, 1).rest - (int)info(2, 1).value;
    travel[1][2]    = 0.0;
    scan_ms(100);
    CHECK(waits > 20 && (int)info(2, 1).rest - (int)info(2, 1).value <= 10, "held neighbours: one slightly off is, once they are up");
    // The other half's keys are too far away to pull.
    travel[2][1] = 0.25;
    he_recalibrate(1u << 2);
    scan_ms(700);
    travel[4][1] = 1.0;
    travel[2][1] = 0.0;
    scan_ms(100);
    CHECK((int)info(2, 1).rest - (int)info(2, 1).value <= 10, "a key held on the other half doesn't hold it up");
    travel[4][1] = 0.0;
    s = (he_settings_t)HE_DEFAULT_SETTINGS;
    he_set_settings(&s);
    // A supply step moves every key of an input, which no magnet does.
    travel[1][2] = 1.0;
    for (int ch = 0; ch < MATRIX_COLS; ch++) offset[2][ch] = -40;
    scan_ms(11000);
    CHECK(info(2, 1).value - info(2, 1).rest <= 8, "a supply step is followed while a key is held");
    for (int ch = 0; ch < MATRIX_COLS; ch++) offset[2][ch] = 0;
    travel[1][2] = 0.0;
    scan_ms(100);
    CHECK(pressed_count() == 0, "and nothing is left pressed");

    // --- The last bit of travel counts as fully down. ---
    s                = (he_settings_t)HE_DEFAULT_SETTINGS;
    s.flags          = HE_FLAG_RAPID_TRIGGER;
    s.rt_sensitivity = HE_MIN_RT_SENSITIVITY;
    he_set_settings(&s);
    teach(1, 0);
    press_to(1, 0, 1.0);
    CHECK(info(1, 0).distance == HE_FULL_TRAVEL, "bottomed out: the full distance");
    int let_go = 0;
    for (int i = 0; i < 100; i++) { // wobbling at the bottom, up to 0.2 mm
        press_to(1, 0, 1.0 - 0.05 * (i % 6) / 5);
        let_go += !down(1, 0);
    }
    CHECK(!let_go, "the finest rapid trigger: wobbling at the bottom lets go of nothing");
    press_to(1, 0, 0.95 - (HE_MIN_RT_SENSITIVITY + 2) / 255.0);
    CHECK(!down(1, 0), "and a lift out of there does, after the set travel");
    // On the edge of it, noise mustn't press and release: no jump in the distance there.
    int           changes = 0;
    matrix_row_t  was     = matrix[1];
    for (int i = 0; i < 400; i++) {
        press_to(1, 0, 243 / 255.0 + (i % 2 ? 1.5 : -1.5) / 255);
        changes += matrix[1] != was;
        was = matrix[1];
    }
    CHECK(changes <= 1, "at the edge of it, noise doesn't chatter");
    press_to(1, 0, 0.0);
    s           = (he_settings_t)HE_DEFAULT_SETTINGS;
    s.actuation = 255;
    he_set_settings(&s);
    press_to(1, 0, 0.97);
    CHECK(down(1, 0), "the deepest actuation point can be reached");
    press_to(1, 0, 0.0);
    s = (he_settings_t)HE_DEFAULT_SETTINGS;
    he_set_settings(&s);

    // --- A deeper bottom-out has to be seen three times before it stays. ---
    uint8_t known[HE_SPAN_COUNT], after[HE_SPAN_COUNT];
    he_get_spans(known);
    const int at = 0 * MATRIX_COLS + 0;
    press_to(0, 0, 1.1); // once: something heavy on the key, a magnet passing by
    CHECK(info(0, 0).bottom > info(0, 0).rest + 1000, "a deeper press counts while it lasts");
    press_to(0, 0, 0.0);
    he_get_spans(after);
    CHECK(after[at] == known[at] && info(0, 0).bottom <= info(0, 0).rest + 910, "but one alone teaches nothing");
    for (int i = 0; i < 20; i++) press_to(0, 0, i % 2 ? 1.08 : 1.1); // all in one press
    press_to(0, 0, 0.0);
    he_get_spans(after);
    CHECK(after[at] == known[at], "and wobbling down there is still one press");
    for (int i = 0; i < 50; i++) press_to(0, 0, i % 2 ? 0.0 : 0.9);
    he_get_spans(after);
    CHECK(after[at] == known[at], "lighter presses change nothing");
    press_to(0, 0, 1.05);
    press_to(0, 0, 0.0);
    he_get_spans(after);
    const int third = (int)((info(0, 0).bottom - info(0, 0).rest) / HE_SPAN_UNIT);
    CHECK(after[at] > known[at] && after[at] < 900 * 1.1 * 1.2 / HE_SPAN_UNIT && third == after[at], "the third does, and only as deep as all three went");
    he_forget_spans();
    he_recalibrate(1u << 0);
    scan_ms(700);
    press_to(0, 0, 1.0);
    press_to(0, 0, 0.0);
    he_get_spans(after);
    CHECK(after[at] == 0 && info(0, 0).bottom == info(0, 0).rest + HE_INITIAL_BOTTOM_OUT, "forgotten: earlier presses no longer count");
    he_set_spans(known);
    he_recalibrate(1u << 0);
    scan_ms(700);
    for (int i = 1; i <= 2; i++) {
        press_to(0, 0, 1.1);
        press_to(0, 0, 0.0);
        he_get_spans(after);
        CHECK(after[at] == known[at], "a saved one stands until three presses since have gone deeper");
    }

    // --- A key moving while its input calibrates restarts the wait. ---
    he_recalibrate(1u << 2);
    scan_ms(200);
    press_to(2, 1, 0.5);
    scan_ms(100);
    press_to(2, 1, 0.0);
    scan_ms(300);
    CHECK(info(2, 1).calibrating, "calibration: a key pressed meanwhile restarts the 500 ms");
    scan_ms(300);
    CHECK(!info(2, 1).calibrating && pressed_count() == 0, "calibration: done 500 ms after the keys came to rest");

    // --- Learned spans survive a restart; a key held through calibration comes back. ---
    uint8_t spans[HE_SPAN_COUNT];
    he_get_spans(spans);
    CHECK(spans[0 * MATRIX_COLS + 0] * HE_SPAN_UNIT >= 880, "spans: a bottomed-out key reports its learned span");
    he_set_spans(spans);
    travel[0][5] = 1.0; // held down through the restart
    matrix_init_custom();
    scan_ms(700);
    he_key_info(0, 0, &k);
    CHECK(!k.calibrating && k.bottom - k.rest >= 880, "spans: restored when the key calibrates");
    CHECK(!info(0, 5).calibrating && !down(0, 5), "held through calibration: calibrated, reads as up while held");
    travel[0][5] = 0.0;
    scan_ms(100);
    he_key_info(0, 5, &k);
    CHECK(k.rest + 10 >= k.value && k.rest <= k.value + 10, "held through calibration: rest corrected after release");
    press_to(0, 5, 0.60);
    CHECK(down(0, 5), "held through calibration: the key works");
    press_to(0, 5, 0.0);
    CHECK(pressed_count() == 0, "and nothing is left pressed");

    // --- Every key has settings of its own. ---
    s                = (he_settings_t)HE_DEFAULT_SETTINGS;
    s.actuation      = 160;
    he_set_key_settings(1, 2, &s); // deeper than the others
    s.actuation = 64;
    s.flags     = HE_FLAG_RAPID_TRIGGER;
    he_set_key_settings(1, 3, &s); // shallower, with rapid trigger
    for (int c = 2; c <= 4; c++) { // teach all three their bottom-out
        teach(1, c);
    }
    for (int c = 2; c <= 4; c++) travel[1][c] = 0.30;
    scan_ms(15);
    CHECK(!down(1, 2) && down(1, 3) && !down(1, 4), "per key: only the shallow one presses at 1.2 mm");
    for (int c = 2; c <= 4; c++) travel[1][c] = 0.50;
    scan_ms(15);
    CHECK(!down(1, 2) && down(1, 3) && down(1, 4), "per key: then the default one, not the deep one");
    for (int c = 2; c <= 4; c++) travel[1][c] = 0.80;
    scan_ms(15);
    CHECK(down(1, 2) && down(1, 3) && down(1, 4), "per key: then all three");
    for (int c = 2; c <= 4; c++) travel[1][c] = 0.66;
    scan_ms(15);
    CHECK(down(1, 2) && !down(1, 3) && down(1, 4), "per key: a short lift releases the one with rapid trigger only");

    // --- The settings change under held keys (a profile switch). ---
    s = (he_settings_t)HE_DEFAULT_SETTINGS;
    he_set_settings(&s);
    scan_ms(15);
    CHECK(!down(1, 3) && down(1, 4), "profile switch: a key that rapid trigger released isn't pressed again");
    s.flags = HE_FLAG_RAPID_TRIGGER;
    he_set_settings(&s);
    scan_ms(15);
    // Key 4 went to 0.80 and back to 0.66 with a fixed point: that lift is over.
    CHECK(down(1, 4), "profile switch: a key held through it stays down when rapid trigger comes on");
    for (int c = 2; c <= 4; c++) travel[1][c] = 0.0;
    scan_ms(15);
    press_to(1, 3, 0.60);
    CHECK(down(1, 3) && pressed_count() == 1, "profile switch: the key released before works once it has been up");
    press_to(1, 3, 0.0);
    s.flags = 0;
    he_set_settings(&s);

    s.flags = HE_FLAG_RAPID_TRIGGER;
    he_set_settings(&s);
    press_to(1, 4, 1.0); // rapid trigger notes the deepest point ...
    s.flags = 0;
    he_set_settings(&s);
    press_to(1, 4, 0.66); // ... the key eases off while its point is fixed ...
    s.flags = HE_FLAG_RAPID_TRIGGER;
    he_set_settings(&s);
    scan_ms(15);
    CHECK(down(1, 4), "profile switch: ... and that doesn't count as a lift afterwards");
    press_to(1, 4, 0.0);
    s.flags = 0;
    he_set_settings(&s);

    // --- What the status LED and HE_DBG report. ---
    CHECK(he_problem_count() == 0 && !he_calibrating(), "sound keys: no problems reported");
    const he_key_info_t sound = info(2, 1);
    offset[2][1]              = HE_INVERT_ADC ? -200 : 200; // no magnet: nearer mid-supply; here, deeper
    he_recalibrate(1u << 2);
    CHECK(he_calibrating(), "calibrating is reported");
    scan_ms(700);
    CHECK(!he_calibrating() && info(2, 1).problem == HE_KEY_ODD_REST && he_problem_count() == 1,
          "a rest value far from the others is reported, on that key alone");
    offset[2][1] = HE_INVERT_ADC ? -2400 : 1500; // the sensor's output shorted to a rail
    he_recalibrate(1u << 2);
    scan_ms(700);
    CHECK(info(2, 1).problem == HE_KEY_RAIL && he_problem_count() == 1, "a key at a supply rail is reported");
    offset[2][1] = 0;
    he_recalibrate(1u << 2);
    scan_ms(700);
    CHECK(info(2, 1).problem == HE_KEY_OK && abs((int)info(2, 1).rest - (int)sound.rest) <= 2, "repaired: no longer reported");
    travel[2][1] = 1.0; // held down through calibration
    he_recalibrate(1u << 2);
    scan_ms(700);
    CHECK(info(2, 1).problem == HE_KEY_ODD_REST, "held through calibration: reported");
    travel[2][1] = 0.0;
    scan_ms(200);
    CHECK(he_problem_count() == 0, "held through calibration: no longer once it is let go");
    // Never still: 3 s of trembling, then the calibration runs out of time and
    // takes the least pressed reading. With the finger gone the key is back there.
    he_recalibrate(1u << 2);
    for (int i = 0; i < 320; i++) {
        offset[2][1] = i % 2 ? -50 : 0; // deeper, whichever way the sensor reads
        scan_ms(10);
    }
    offset[2][1] = 0;
    scan_ms(300);
    CHECK(!he_calibrating() && info(2, 1).problem == HE_KEY_UNSTEADY && he_problem_count() == 1, "a key that never kept still is reported");
    scan_ms(3000);
    CHECK(he_problem_count() == 0, "never kept still: no longer once it has kept near rest");
    // The same, but that reading was no true rest: it stays reported until recalibrated.
    he_recalibrate(1u << 2);
    for (int i = 0; i < 320; i++) {
        offset[2][1] = i % 2 ? 50 : 0;
        scan_ms(10);
    }
    offset[2][1] = 0;
    scan_ms(5000);
    CHECK(info(2, 1).problem == HE_KEY_UNSTEADY, "never kept still, rest value off: reported for as long as it is");
    he_recalibrate(1u << 2);
    scan_ms(700);
    CHECK(he_problem_count() == 0, "recalibrated: no longer");

    // Why the other half is missing: right from the start, and as it changes.
    cable_plugged = false;
    matrix_init_custom();
    scan_ms(20);
    CHECK(!he_remote_connected() && he_link_fault() == HE_LINK_NO_CABLE, "started without the cable: says so");
    scan_ms(700);
    CHECK(!he_calibrating() && he_problem_count() == 0, "no cable: its keys are neither calibrating nor a problem");
    satellite_powered = false;
    cable_plugged     = true;
    scan_ms(20);
    CHECK(!he_remote_connected() && he_link_fault() == HE_LINK_SILENT, "cable in but no power: the reason follows");
    satellite_powered = true;
    scan_ms(20);
    CHECK(he_remote_connected() && he_calibrating(), "power there: calibrating");
    scan_ms(700);
    CHECK(!he_calibrating() && he_problem_count() == 0 && pressed_count() == 0, "and done");

    if (test_sleep()) return 1;

    printf("all passed\n");
    return 0;
}
