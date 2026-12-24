// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Keyboard-level glue: early pin setup, the status LED, the console output for
// bring-up, and QMK's hooks into the other files.

#include QMK_KEYBOARD_H
#include "he_config.h"
#include "he_matrix.h"
#include "status_led.h"
#include "corner.h"
#include "display.h"
#ifdef POINTING_DEVICE_ENABLE
#    include "trackpad_thread.h"
#endif

static bool debug_values;
static bool print_all; // the next print lists every key

// The generic F446 board is ST's Nucleo-64, whose board file drives PA5 (its
// LED) low and gives PA2/PA3 to USART2 until the matrix starts. Here those are
// mux outputs: make every ADC input analog as soon as the clocks are up.
void early_hardware_init_post(void) {
    static const pin_t adc_pins[] = HE_ADC_PINS;
    for (uint8_t i = 0; i < sizeof(adc_pins) / sizeof(adc_pins[0]); i++) {
        palSetLineMode(adc_pins[i], PAL_MODE_INPUT_ANALOG);
    }
}

void keyboard_pre_init_kb(void) {
#ifdef STATUS_LED_PIN
    gpio_set_pin_output(STATUS_LED_PIN);
    gpio_write_pin_low(STATUS_LED_PIN);
#endif
#ifdef POINTING_DEVICE_ENABLE
    trackpad_thread_setup();
#endif
    corner_setup();
    keyboard_pre_init_user();
}

// ---------------------------------------------------------------------------
// The display, if there is one (display.c, corner.c): screen.h has what it shows
// ---------------------------------------------------------------------------

#ifndef DISPLAY_OFF_MS
#    define DISPLAY_OFF_MS 60000 // an OLED's dots age while they are lit: dark this long after the last key
#endif

static keypos_t last_key = {.row = 0xFF}; // the last one pressed

// A keymap may name its layers, in up to six letters of A-Z, 0-9 and ". / : -".
__attribute__((weak)) const char *display_layer_name_user(uint8_t layer) {
    (void)layer;
    return NULL;
}

// What is on a key, in three letters at most.
static void name_key(keypos_t key, char out[4]) {
    static const struct { uint8_t code; char name[4]; } names[] = {
        {KC_ENTER, "ENT"}, {KC_ESCAPE, "ESC"}, {KC_BACKSPACE, "BSP"}, {KC_TAB, "TAB"}, {KC_SPACE, "SPC"},
        {KC_MINUS, "-"}, {KC_EQUAL, "="}, {KC_SEMICOLON, ";"}, {KC_DOT, "."}, {KC_SLASH, "/"},
        {KC_COMMA, "COM"}, {KC_QUOTE, "QUO"}, {KC_DELETE, "DEL"},
        {KC_LEFT_CTRL, "CTL"}, {KC_RIGHT_CTRL, "CTL"}, {KC_LEFT_SHIFT, "SFT"}, {KC_RIGHT_SHIFT, "SFT"},
        {KC_LEFT_ALT, "ALT"}, {KC_RIGHT_ALT, "ALT"}, {KC_LEFT_GUI, "GUI"}, {KC_RIGHT_GUI, "GUI"},
    };
    uint16_t code = keymap_key_to_keycode(0, key);
    if (IS_QK_MOD_TAP(code) || IS_QK_LAYER_TAP(code)) code &= 0xFF;
    memset(out, 0, 4);
    if (code >= KC_A && code <= KC_Z) {
        out[0] = 'A' + code - KC_A;
    } else if (code >= KC_1 && code <= KC_0) {
        out[0] = '0' + (code - KC_1 + 1) % 10;
    } else {
        for (uint8_t i = 0; i < ARRAY_SIZE(names); i++) {
            if (names[i].code == code) memcpy(out, names[i].name, 4);
        }
        // No name: its place in the matrix
        if (!out[0]) out[0] = '0' + key.row, out[1] = '/', out[2] = '0' + key.col;
    }
}

static void update_display(bool asleep) {
    static uint16_t last;
    static uint32_t looked_at;
    static keypos_t problem;
    static uint8_t  problem_kind;
    if ((display_found() == DISPLAY_NONE && !corner_found()) || (!asleep && timer_elapsed(last) < 50)) return;
    last = timer_read();

    screen_t s;
    memset(&s, 0, sizeof(s)); // the padding too: screens are compared byte by byte
    s.blank = asleep || (display_found() != DISPLAY_SHARP && last_input_activity_elapsed() >= DISPLAY_OFF_MS);
    if (!s.blank) {
        const uint8_t layer = get_highest_layer(layer_state);
        const char   *name  = display_layer_name_user(layer);
        if (name) {
            strncpy(s.layer, name, sizeof(s.layer) - 1);
        } else {
            s.layer[0] = 'L', s.layer[1] = '0' + layer / 10, s.layer[2] = '0' + layer % 10;
        }
        s.profile     = he_config_profile();
        s.caps_lock   = host_keyboard_led_state().caps_lock;
        s.calibrating = he_calibrating();
        s.link_fault  = he_remote_connected() ? HE_LINK_OK : he_link_fault();

        he_key_info_t info;
        if (timer_elapsed32(looked_at) >= 250) { // as the status LED
            looked_at    = timer_read32();
            problem_kind = HE_KEY_OK;
            if (he_problem_count()) {
                for (uint8_t i = 0; i < MATRIX_ROWS * MATRIX_COLS && !problem_kind; i++) {
                    problem = (keypos_t){.row = i / MATRIX_COLS, .col = i % MATRIX_COLS};
                    if (he_key_info(problem.row, problem.col, &info)) problem_kind = info.problem;
                }
            }
        }
        s.problem = problem_kind;
        if (problem_kind) name_key(problem, s.problem_key);

        keypos_t key = last_key;
        s.live       = he_config_tuning(&key);
        if (key.row < MATRIX_ROWS && he_key_info(key.row, key.col, &info)) {
            const he_settings_t settings = he_get_key_settings(key.row, key.col);
            name_key(key, s.key);
            s.actuation = settings.actuation;
            s.rapid     = settings.flags & HE_FLAG_RAPID_TRIGGER;
            s.step      = settings.rt_sensitivity;
            if (s.live) s.depth = info.distance;
        }
    }
    display_show(&s);
    corner_show(&s);
}

void keyboard_post_init_kb(void) {
    he_config_load();
    keyboard_post_init_user();
}

bool process_record_kb(uint16_t keycode, keyrecord_t *record) {
    // Before the keymap's own code, so that picking a key for tuning sets nothing off.
    if (!he_config_process(keycode, record)) return false;
#ifdef POINTING_DEVICE_ENABLE
    trackpad_thread_key(keycode, record);
#endif
    if (IS_KEYEVENT(record->event) && record->event.pressed) last_key = record->event.key;
    if (!process_record_user(keycode, record)) return false;
    if (keycode == HE_DBG) {
        if (record->event.pressed) {
            debug_values = !debug_values;
            print_all    = debug_values;
        }
        return false;
    }
    return true;
}

bool shutdown_kb(bool jump_to_bootloader) {
    he_config_flush();
    return shutdown_user(jump_to_bootloader);
}

// The computer sleeps: no light, no trackpad traffic, and the sensors off but for a
// look at the keys now and then. Runs over and over until it wakes.
void suspend_power_down_kb(void) {
#ifdef STATUS_LED_PIN
    gpio_write_pin_low(STATUS_LED_PIN);
#endif
#ifdef POINTING_DEVICE_ENABLE
    trackpad_thread_pause(true);
#endif
    update_display(true);
    he_sleep();
    suspend_power_down_user();
}

#ifdef STATUS_LED_PIN
static void update_status_led(void) {
    static uint32_t last_count;
    static bool     key_problem;
    if (timer_elapsed32(last_count) >= 250) {
        last_count  = timer_read32();
        key_problem = he_problem_count() > 0;
    }
    const status_led_state_t state = {
        .caps_lock   = host_keyboard_led_state().caps_lock,
        .calibrating = he_calibrating(),
        .link_fault  = he_remote_connected() ? HE_LINK_OK : he_link_fault(),
        .key_problem = key_problem,
    };
    gpio_write_pin(STATUS_LED_PIN, status_led_lit(&state, timer_read32()));
}
#endif

#ifdef CONSOLE_ENABLE
// With HE_DBG on, print every key once, then those off their rest value, or with
// a problem, 4x a second. Use it at bring-up to check polarity (invert_adc),
// calibration and the spread of the rest values (docs/bring-up.md).
static void print_values(void) {
    static uint16_t last;
    if (!debug_values || timer_elapsed(last) < 250) return;
    last = timer_read();
    static const char *const faults[]   = {"never", "no cable or supply", "silent", "analog line stuck",
                                           "select line stuck", "supply sag"};
    static const char *const problems[] = {"", " AT A SUPPLY RAIL", " REST VALUE FAR FROM THE OTHERS", " NEVER KEPT STILL"};
    uprintf("HE: other half %s, last dropped: %s\n", he_remote_connected() ? "connected" : "absent",
            faults[he_link_fault()]);
    if (corner_found()) uprintf("display: 1.09\" OLED behind the trackpad\n");
#    ifdef POINTING_DEVICE_ENABLE
    const trackpad_stats_t pad = trackpad_thread_stats();
    if (pad.found == TRACKPAD_BALL) {
        uprintf("trackball: %lu reads, surface quality %u, shutter %u\n", (unsigned long)pad.reads, pad.squal, pad.shutter);
    } else if (pad.found == TRACKPAD_DISPLAY) {
        uprintf("display: %s\n", display_found() == DISPLAY_OLED ? "OLED" : "nice!view");
    } else {
        uprintf("trackpad: %s, %lu reads, %lu without its data-ready line, %lu unanswered\n", pad.found ? "found" : "none",
                (unsigned long)pad.reads, (unsigned long)pad.unready, (unsigned long)pad.failed);
    }
#    endif
    for (uint8_t row = 0; row < MATRIX_ROWS; row++) {
        for (uint8_t col = 0; col < MATRIX_COLS; col++) {
            he_key_info_t k;
            if (he_key_info(row, col, &k) && (print_all || k.distance || k.calibrating || k.problem != HE_KEY_OK)) {
                uprintf("  [%u,%u] value %4u rest %4u bottom %4u distance %3u%s%s\n", row, col, k.value, k.rest,
                        k.bottom, k.distance, k.calibrating ? " (calibrating)" : "", problems[k.problem]);
            }
        }
    }
    print_all = false;
}
#endif

// Not run while the computer sleeps, so the first run after that is where it wakes.
void housekeeping_task_kb(void) {
    he_wake();
#ifdef POINTING_DEVICE_ENABLE
    trackpad_thread_pause(false);
    trackpad_thread_tap_clicks(he_config_tap_clicks());
#endif
    update_display(false);
    he_config_task();
#ifdef STATUS_LED_PIN
    update_status_led();
#endif
#ifdef CONSOLE_ENABLE
    print_values();
#endif
}
