// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Profiles, per-key tuning and their storage, see he_config.h.
//
// The tuning keycodes change the active profile, on every key at once or on the
// keys picked: hold HE_KEY and tap them (what they would type is held back).
// Tapping HE_KEY alone goes back to every key, and so does HE_PICK_MS without
// any tuning, so that a forgotten pick doesn't surprise anyone later.

#include <stddef.h>
#include <string.h>

#include QMK_KEYBOARD_H
#include "he_config.h"
#include "status_led.h"

#ifndef HE_GAMING_ACTUATION
#    define HE_GAMING_ACTUATION 64 // 1.0 mm
#endif
#ifndef HE_SAVE_MS
#    define HE_SAVE_MS 2000 // save this long after the last change, not at every step of one
#endif
#ifndef HE_SPAN_SAVE_MS
#    define HE_SPAN_SAVE_MS 30000 // how often to look for grown bottom-out spans to save
#endif
#ifndef HE_PICK_MS
#    define HE_PICK_MS 30000
#endif
#ifndef HE_TUNING_MS
#    define HE_TUNING_MS 10000 // the display shows how deep a key is for this long after a change
#endif
#ifndef HE_RESET_MS
#    define HE_RESET_MS 1000 // how long to hold HE_DFLT to reset every key
#endif

#define STEP HE_UNITS_PER_TENTH_MM

// Bytes only, so there is no padding. A key's settings lie on a multiple of four,
// which save() counts on.
typedef struct {
    he_settings_t keys[HE_PROFILE_COUNT][MATRIX_ROWS][MATRIX_COLS];
    uint8_t       span[HE_SPAN_COUNT]; // learned bottom-out spans, see he_matrix.h
    uint8_t       tap_off;             // the trackpad: a tap doesn't click
    uint8_t       profile;
} kb_config_t;

_Static_assert(sizeof(kb_config_t) == EECONFIG_KB_DATA_SIZE, "set EECONFIG_KB_DATA_SIZE to the size of kb_config_t");
_Static_assert(sizeof(he_settings_t) == 4, "save() writes one key's settings at a time");

static kb_config_t config;
static bool        unsaved;
static uint32_t    changed_at;

// Keys picked for tuning (none: all of them), and those whose release is still to be held back.
static bool         picking; // HE_KEY is down
static matrix_row_t picked[MATRIX_ROWS], held_back[MATRIX_ROWS];
static uint32_t     used_at; // when the pick was last made or used
static bool         tuned;   // ever: then used_at says when

static he_settings_t default_settings(uint8_t profile, uint8_t row, uint8_t col) {
    he_settings_t s = HE_DEFAULT_SETTINGS;
    if (profile == HE_PROFILE_GAMING) {
        // Rapid trigger on the keys that are struck. Those held down for what they
        // do to the others keep the fixed point: easing off a little must not let
        // go of Shift or of a layer.
        const uint16_t kc = keymap_key_to_keycode(0, (keypos_t){.row = row, .col = col});
        if (!IS_MODIFIER_KEYCODE(kc) && !IS_QK_MOMENTARY(kc) && !IS_QK_MOD_TAP(kc) && !IS_QK_LAYER_TAP(kc)) {
            s.actuation = HE_GAMING_ACTUATION;
            s.flags |= HE_FLAG_RAPID_TRIGGER;
        }
    }
    return s;
}

// Four bytes at a time: the storage skips those that haven't changed, but logs
// the whole of a block that has, and a full log means a pause to erase the flash.
static void save(void) {
    const uint8_t *bytes = (const uint8_t *)&config;
    for (uint16_t at = 0; at < sizeof(config); at += 4) {
        eeconfig_update_kb_datablock(bytes + at, at, MIN(4u, sizeof(config) - at));
    }
    unsaved = false;
}

static void changed(void) {
    unsaved    = true;
    changed_at = timer_read32();
}

// Hand the active profile to the matrix, and keep what it made of it: settings
// are clamped to the sensor's limits.
static void apply(void) {
    for (uint8_t row = 0; row < MATRIX_ROWS; row++) {
        for (uint8_t col = 0; col < MATRIX_COLS; col++) {
            he_settings_t *s = &config.keys[config.profile][row][col];
            he_set_key_settings(row, col, s);
            *s = he_get_key_settings(row, col);
        }
    }
}

void eeconfig_init_kb_datablock(void) {
    memset(&config, 0, sizeof(config));
    for (uint8_t p = 0; p < HE_PROFILE_COUNT; p++) {
        for (uint8_t row = 0; row < MATRIX_ROWS; row++) {
            for (uint8_t col = 0; col < MATRIX_COLS; col++) config.keys[p][row][col] = default_settings(p, row, col);
        }
    }
    save();
}

void he_config_load(void) {
    if (!eeconfig_is_kb_datablock_valid()) {
        eeconfig_init_kb_datablock();
    }
    eeconfig_read_kb_datablock(&config, 0, sizeof(config));
    if (config.profile >= HE_PROFILE_COUNT) config.profile = HE_PROFILE_TYPING;
    apply();
    he_set_spans(config.span);
}

// Save the learned bottom-out spans once any key's has grown by two units (16
// counts). A span grows only when several presses agree (he_matrix.h) and settles
// soon after, so this writes a handful of times in a keyboard's first sessions
// and rarely after that.
static void save_grown_spans(void) {
    static uint32_t last;
    if (timer_elapsed32(last) < HE_SPAN_SAVE_MS) return;
    last = timer_read32();
    uint8_t now[HE_SPAN_COUNT];
    he_get_spans(now);
    bool grown = false;
    for (uint8_t i = 0; i < HE_SPAN_COUNT; i++) {
        grown |= now[i] >= config.span[i] + 2;
    }
    if (!grown) return;
    memcpy(config.span, now, sizeof(config.span));
    changed();
}

static bool any_picked(void) {
    for (uint8_t row = 0; row < MATRIX_ROWS; row++) {
        if (picked[row]) return true;
    }
    return false;
}

void he_config_task(void) {
    save_grown_spans();
    if (unsaved && timer_elapsed32(changed_at) >= HE_SAVE_MS) save();
    if (!picking && any_picked() && timer_elapsed32(used_at) >= HE_PICK_MS) memset(picked, 0, sizeof(picked));
}

void he_config_flush(void) {
    if (unsaved) save();
}

bool he_config_tuning(keypos_t *key) {
    for (uint8_t row = 0; row < MATRIX_ROWS; row++) {
        for (uint8_t col = 0; col < MATRIX_COLS; col++) {
            if (!((picked[row] >> col) & 1)) continue;
            *key = (keypos_t){.row = row, .col = col};
            return true;
        }
    }
    if (tuned && timer_elapsed32(used_at) >= HE_TUNING_MS) tuned = false;
    return tuned;
}

uint8_t he_config_profile(void) {
    return config.profile;
}

bool he_config_tap_clicks(void) {
    return !config.tap_off;
}

static uint8_t clamp_step(uint8_t value, int8_t delta, uint8_t lo, uint8_t hi) {
    const int v = value + delta;
    return v < lo ? lo : v > hi ? hi : v;
}

// One tuning keycode on the picked keys, or on all of them. Each key steps from
// its own setting, so that keys set apart stay apart.
static void tune(uint16_t keycode) {
    const bool all = !any_picked();
    he_settings_t(*keys)[MATRIX_COLS] = config.keys[config.profile];

    // Rapid trigger on some of the keys: off for all of them first.
    bool rapid = false;
    for (uint8_t row = 0; row < MATRIX_ROWS; row++) {
        for (uint8_t col = 0; col < MATRIX_COLS; col++) {
            if (all || (picked[row] >> col) & 1) rapid |= keys[row][col].flags & HE_FLAG_RAPID_TRIGGER;
        }
    }
    for (uint8_t row = 0; row < MATRIX_ROWS; row++) {
        for (uint8_t col = 0; col < MATRIX_COLS; col++) {
            if (!all && !((picked[row] >> col) & 1)) continue;
            he_settings_t *s = &keys[row][col];
            switch (keycode) {
                case HE_ACTU:
                    s->actuation = clamp_step(s->actuation, STEP, HE_MIN_ACTUATION, HE_MAX_ACTUATION);
                    break;
                case HE_ACTD:
                    s->actuation = clamp_step(s->actuation, -STEP, HE_MIN_ACTUATION, HE_MAX_ACTUATION);
                    break;
                case HE_RTTG:
                    s->flags = rapid ? s->flags & ~HE_FLAG_RAPID_TRIGGER : s->flags | HE_FLAG_RAPID_TRIGGER;
                    break;
                case HE_RTSU:
                    s->rt_sensitivity = clamp_step(s->rt_sensitivity, STEP / 2, HE_MIN_RT_SENSITIVITY, HE_MAX_RT_SENSITIVITY);
                    break;
                case HE_RTSD:
                    s->rt_sensitivity = clamp_step(s->rt_sensitivity, -(STEP / 2), HE_MIN_RT_SENSITIVITY, HE_MAX_RT_SENSITIVITY);
                    break;
                case HE_DFLT:
                    *s = default_settings(config.profile, row, col);
                    break;
            }
#ifdef CONSOLE_ENABLE
            if (!all) {
                uprintf("HE: [%u,%u] actuation %u, rapid trigger %s, sensitivity %u\n", row, col, s->actuation,
                        (s->flags & HE_FLAG_RAPID_TRIGGER) ? "on" : "off", s->rt_sensitivity);
            }
#endif
        }
    }
    apply();
    changed();
    used_at = timer_read32();
    tuned   = true;
#ifdef CONSOLE_ENABLE
    if (all) uprintf("HE: profile %u changed on every key\n", config.profile + 1);
#endif
}

bool he_config_process(uint16_t keycode, keyrecord_t *record) {
    static uint32_t reset_pressed;
    const bool      pressed = record->event.pressed;

    if (keycode == HE_KEY) {
        picking = pressed;
        if (pressed) memset(picked, 0, sizeof(picked));
        used_at = timer_read32();
        return false;
    }
    if (IS_KEYEVENT(record->event)) {
        const uint8_t      row = record->event.key.row;
        const matrix_row_t bit = (matrix_row_t)1 << record->event.key.col;
        if (pressed && picking) {
            picked[row] ^= bit; // tapped twice: picked after all not
            held_back[row] |= bit;
            return false;
        }
        if (!pressed && (held_back[row] & bit)) { // HE_KEY may be up again by now
            held_back[row] &= ~bit;
            return false;
        }
    }

    switch (keycode) {
        case HE_CALB:
            // On release, so this key isn't held while the keys calibrate. The layer
            // keys may still be: an input calibrates once its keys keep still, and
            // a key held through it is corrected when it comes up.
            if (!pressed) {
                he_forget_spans();
                he_recalibrate(0xFF);
                memset(config.span, 0, sizeof(config.span));
                changed();
            }
            return false;
        case HE_DFLT:
            // Every key's tuning at once isn't lost to a stray tap: hold it for that.
            if (pressed) {
                reset_pressed = timer_read32();
            } else if (any_picked() || timer_elapsed32(reset_pressed) >= HE_RESET_MS) {
                tune(keycode);
            }
            return false;
        case HE_PROF:
            if (pressed) {
                config.profile = (config.profile + 1) % HE_PROFILE_COUNT;
                apply();
                changed();
                status_led_profile(config.profile, timer_read32());
#ifdef CONSOLE_ENABLE
                uprintf("HE: profile %u, %s\n", config.profile + 1, config.profile == HE_PROFILE_GAMING ? "gaming" : "typing");
#endif
            }
            return false;
        case TP_TAP:
            if (pressed) {
                config.tap_off = !config.tap_off;
                changed();
#ifdef CONSOLE_ENABLE
                uprintf("trackpad: a tap %s\n", config.tap_off ? "does nothing" : "clicks");
#endif
            }
            return false;
        case HE_ACTU:
        case HE_ACTD:
        case HE_RTTG:
        case HE_RTSU:
        case HE_RTSD:
            if (pressed) tune(keycode);
            return false;
    }
    return true;
}
