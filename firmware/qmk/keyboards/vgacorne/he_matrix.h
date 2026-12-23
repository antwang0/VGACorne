// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "he_wiring.h" // generated: the sensor's noise floors come first

// Travel is expressed in distance units: 0 = at rest, 255 = bottomed out.
// With ~4 mm switches one unit is ~16 um, so 0.1 mm is about 6 units.
#define HE_UNITS_PER_TENTH_MM 6
// The last 0.2 mm all read as this: bottomed out. A key held down wobbles there,
// and seldom goes quite as deep as its deepest press, which rapid trigger with a
// small step would take for lifting and pressing. Reported distances stop here
// rather than jump to 255, or noise at the edge would do the same.
#define HE_FULL_TRAVEL 243

// Limits on the settings (the keycodes and anything read back from EEPROM).
// Actuation points and rapid-trigger steps shallower than the floors fall
// inside the sensor's noise; he_wiring.h sets them for the fitted sensor.
#ifndef HE_DEFAULT_ACTUATION
#    define HE_DEFAULT_ACTUATION 96 // 1.5 mm
#endif
#ifndef HE_MIN_ACTUATION
#    define HE_MIN_ACTUATION 19 // 0.3 mm
#endif
#ifndef HE_MIN_RT_SENSITIVITY
#    define HE_MIN_RT_SENSITIVITY 6 // 0.1 mm
#endif
#define HE_MAX_ACTUATION 240 // 3.8 mm
#define HE_MAX_RT_SENSITIVITY 120

enum {
    HE_FLAG_RAPID_TRIGGER = 0x01, // enable rapid trigger
    HE_FLAG_RT_CONTINUOUS = 0x02, // stay in rapid trigger until the key is fully up
};

typedef struct {
    uint8_t actuation;      // press point (and rapid trigger's arming point)
    uint8_t rt_sensitivity; // rapid trigger: travel needed to re-press / release
    uint8_t rt_release;     // rapid trigger: separate release travel, 0 = same as sensitivity
    uint8_t flags;          // HE_FLAG_*
} he_settings_t;

#define HE_DEFAULT_SETTINGS \
    { .actuation = HE_DEFAULT_ACTUATION, .rt_sensitivity = 19, .rt_release = 0, .flags = 0 } // 0.3 mm

// What looks wrong with a calibrated key (HE_DBG prints it, the status LED shows
// that there is one). It judges the readings, so it comes and goes with them.
typedef enum {
    HE_KEY_OK,
    HE_KEY_RAIL,     // it rests against a supply rail: no sensor there, or a short
    HE_KEY_ODD_REST, // it rests far from the other keys: no magnet, one the wrong way up, or held down
    HE_KEY_UNSTEADY, // it never kept still long enough to calibrate, and hasn't since
} he_key_problem_t;

typedef struct {
    uint16_t         value;  // filtered reading, oriented so pressing increases it
    uint16_t         rest;   // learned once the key is still, then tracked while it is idle
    uint16_t         bottom; // learned while typing
    uint8_t          distance; // 0 to HE_FULL_TRAVEL
    bool             calibrating;
    he_key_problem_t problem;
} he_key_info_t;

// Every key has settings of its own. They are taken clamped to the limits above
// (unknown flags dropped), and `row`, `col` must be a matrix position.
he_settings_t he_get_key_settings(uint8_t row, uint8_t col);
void          he_set_key_settings(uint8_t row, uint8_t col, const he_settings_t *settings);
void          he_set_settings(const he_settings_t *settings); // the same for every key

// Relearn rest values for the given ADC inputs (matrix rows): each input
// calibrates once its keys have been still for HE_CALIBRATION_MS. 0xFF
// recalibrates everything.
void he_recalibrate(uint8_t input_mask);

// Learned bottom-out spans (bottom - rest), one byte per matrix position in
// units of HE_SPAN_UNIT counts, kept across power cycles so a strong switch
// actuates at the right depth from the first press. A span grows once
// HE_SPAN_PRESSES presses have gone deeper, to what all of them reached: a single
// odd reading changes nothing. It never shrinks; he_forget_spans() starts afresh,
// for other switches, say.
#define HE_SPAN_UNIT 8
#define HE_SPAN_COUNT (MATRIX_ROWS * MATRIX_COLS)
#define HE_SPAN_PRESSES 3
void he_set_spans(const uint8_t spans[]); // from the last session, used as each key calibrates
void he_get_spans(uint8_t spans[]);       // as learned so far
void he_forget_spans(void);

// The other half's cable is in and its readings make sense. If not, its keys are
// held released, and calibrate afresh once it is back.
bool he_remote_connected(void);

// Why the other half is gone or, if it is there, was last dropped (HE_LINK_OK: it
// hasn't been). The status LED blinks the number.
typedef enum {
    HE_LINK_OK,
    HE_LINK_NO_CABLE, // the detect line is high: no cable, or no (or low) supply over there
    HE_LINK_SILENT,   // the detect line is low, but no channel reads unlike the others
    HE_LINK_LINE,     // an analog line is stuck at one level
    HE_LINK_SELECT,   // a mux select line isn't switching over there
    HE_LINK_SAG,      // its supply sagged: all of its keys moved together
} he_link_t;
he_link_t he_link_fault(void);

// The computer sleeps: call he_sleep() again and again while it does (it may still be
// calibrating the first time) and he_wake() after. In between the sensors are off
// but for a few milliseconds at every third scan, and the matrix shows a key only
// in the scan that finds it newly pressed.
void he_sleep(void);
void he_wake(void);

// Any key still learning its rest value.
bool he_calibrating(void);
// How many keys have a problem. Takes tens of microseconds: call it a few times a second.
uint8_t he_problem_count(void);
// False for a matrix position without a key.
bool he_key_info(uint8_t row, uint8_t col, he_key_info_t *out);
