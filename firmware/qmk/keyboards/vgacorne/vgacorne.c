// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Keyboard-level glue: hall-effect settings and learned bottom-out spans in
// EEPROM, the HE_* keycodes, and early pin setup.

#include <string.h>

#include QMK_KEYBOARD_H
#include "he_matrix.h"

#define STEP HE_UNITS_PER_TENTH_MM

#ifndef HE_SPAN_SAVE_MS
#    define HE_SPAN_SAVE_MS 30000 // how often to look for grown bottom-out spans to save
#endif

typedef struct {
    he_settings_t he;
    uint8_t       span[HE_SPAN_COUNT]; // learned bottom-out spans, see he_matrix.h
} kb_config_t;

_Static_assert(sizeof(kb_config_t) <= EECONFIG_KB_DATA_SIZE, "raise EECONFIG_KB_DATA_SIZE");

static kb_config_t config;
static bool        debug_values;
static bool        print_all; // the next print lists every key

// The generic F446 board is ST's Nucleo-64, whose board file drives PA5 (its
// LED) low and gives PA2/PA3 to USART2 until the matrix starts. Here those are
// mux outputs: make every ADC input analog as soon as the clocks are up.
void early_hardware_init_post(void) {
    static const pin_t adc_pins[] = HE_ADC_PINS;
    for (uint8_t i = 0; i < sizeof(adc_pins) / sizeof(adc_pins[0]); i++) {
        palSetLineMode(adc_pins[i], PAL_MODE_INPUT_ANALOG);
    }
}

static void save(void) {
    eeconfig_update_kb_datablock(&config, 0, sizeof(config));
}

void eeconfig_init_kb_datablock(void) {
    config = (kb_config_t){.he = HE_DEFAULT_SETTINGS};
    save();
}

void keyboard_post_init_kb(void) {
    if (!eeconfig_is_kb_datablock_valid()) {
        eeconfig_init_kb_datablock();
    }
    eeconfig_read_kb_datablock(&config, 0, sizeof(config));
    // Settings from EEPROM are clamped to the sensor's limits; store the result.
    he_set_settings(&config.he);
    if (memcmp(&config.he, he_get_settings(), sizeof(config.he)) != 0) {
        config.he = *he_get_settings();
        save();
    }
    he_set_spans(config.span);
    keyboard_post_init_user();
}

// Save the learned bottom-out spans once any key's has grown by two units (16
// counts). Spans settle after a few presses of each key, so this writes a
// handful of times in a keyboard's first sessions and rarely after that.
static void save_grown_spans(void) {
    static uint16_t last;
    if (timer_elapsed(last) < HE_SPAN_SAVE_MS) return;
    last = timer_read();
    uint8_t now[HE_SPAN_COUNT];
    he_get_spans(now);
    bool grown = false;
    for (uint8_t i = 0; i < HE_SPAN_COUNT; i++) {
        grown |= now[i] >= config.span[i] + 2;
    }
    if (!grown) return;
    memcpy(config.span, now, sizeof(config.span));
    save();
}

static uint8_t clamp_step(uint8_t value, int8_t delta, uint8_t lo, uint8_t hi) {
    const int v = value + delta;
    return v < lo ? lo : v > hi ? hi : v;
}

bool process_record_kb(uint16_t keycode, keyrecord_t *record) {
    if (!process_record_user(keycode, record)) return false;
    if (keycode < HE_ACTU || keycode > HE_DBG) return true;
    if (keycode == HE_CALB) {
        // On release, so this key isn't held while the keys calibrate. The layer
        // keys may still be: an input calibrates once its keys keep still, and
        // a key held through it is corrected when it comes up.
        if (!record->event.pressed) {
            he_forget_spans();
            he_recalibrate(0xFF);
            memset(config.span, 0, sizeof(config.span));
            save();
        }
        return false;
    }
    if (!record->event.pressed) return false;

    he_settings_t s = *he_get_settings();
    switch (keycode) {
        case HE_ACTU:
            s.actuation = clamp_step(s.actuation, STEP, HE_MIN_ACTUATION, HE_MAX_ACTUATION);
            break;
        case HE_ACTD:
            s.actuation = clamp_step(s.actuation, -STEP, HE_MIN_ACTUATION, HE_MAX_ACTUATION);
            break;
        case HE_RTTG:
            s.flags ^= HE_FLAG_RAPID_TRIGGER;
            break;
        case HE_RTSU:
            s.rt_sensitivity = clamp_step(s.rt_sensitivity, STEP / 2, HE_MIN_RT_SENSITIVITY, HE_MAX_RT_SENSITIVITY);
            break;
        case HE_RTSD:
            s.rt_sensitivity = clamp_step(s.rt_sensitivity, -(STEP / 2), HE_MIN_RT_SENSITIVITY, HE_MAX_RT_SENSITIVITY);
            break;
        case HE_DBG:
            debug_values = !debug_values;
            print_all    = debug_values;
            return false;
    }
    he_set_settings(&s);
    config.he = *he_get_settings();
    save();
#ifdef CONSOLE_ENABLE
    uprintf("HE: actuation %u, rapid trigger %s, sensitivity %u\n", s.actuation,
            (s.flags & HE_FLAG_RAPID_TRIGGER) ? "on" : "off", s.rt_sensitivity);
#endif
    return false;
}

#ifdef CONSOLE_ENABLE
// With HE_DBG on, print every key once, then those off their rest value 4x a second.
// Use it at bring-up to check polarity (invert_adc), calibration and the spread of
// the rest values (docs/bring-up.md).
static void print_values(void) {
    static uint16_t last;
    if (!debug_values || timer_elapsed(last) < 250) return;
    last = timer_read();
    static const char *const faults[] = {"never", "no cable or supply", "silent", "analog line stuck",
                                         "select line stuck", "supply sag"};
    uprintf("HE: other half %s, last dropped: %s\n", he_remote_connected() ? "connected" : "absent",
            faults[he_link_fault()]);
    for (uint8_t row = 0; row < MATRIX_ROWS; row++) {
        for (uint8_t col = 0; col < MATRIX_COLS; col++) {
            he_key_info_t k;
            if (he_key_info(row, col, &k) && (print_all || k.distance || k.calibrating)) {
                uprintf("  [%u,%u] value %4u rest %4u bottom %4u distance %3u%s\n", row, col, k.value, k.rest,
                        k.bottom, k.distance, k.calibrating ? " (calibrating)" : "");
            }
        }
    }
    print_all = false;
}
#endif

void housekeeping_task_kb(void) {
    save_grown_spans();
#ifdef CONSOLE_ENABLE
    print_values();
#endif
}
