// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Keyboard-level glue: early pin setup, the status LED, the console output for
// bring-up, and QMK's hooks into the other files.

#include QMK_KEYBOARD_H
#include "he_config.h"
#include "he_matrix.h"
#include "status_led.h"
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
    keyboard_pre_init_user();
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
#    ifdef POINTING_DEVICE_ENABLE
    const trackpad_stats_t pad = trackpad_thread_stats();
    if (pad.found == TRACKPAD_BALL) {
        uprintf("trackball: %lu reads, surface quality %u, shutter %u\n", (unsigned long)pad.reads, pad.squal, pad.shutter);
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
    he_config_task();
#ifdef STATUS_LED_PIN
    update_status_led();
#endif
#ifdef CONSOLE_ENABLE
    print_values();
#endif
}
