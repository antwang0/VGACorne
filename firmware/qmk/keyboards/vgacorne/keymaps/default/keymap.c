// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later

#include QMK_KEYBOARD_H

enum layers { _BASE, _LOWER, _RAISE, _ADJUST };

// clang-format off
const uint16_t PROGMEM keymaps[][MATRIX_ROWS][MATRIX_COLS] = {
    [_BASE] = LAYOUT(
        KC_TAB,  KC_Q,    KC_W,    KC_E,    KC_R,    KC_T,         KC_Y,    KC_U,    KC_I,    KC_O,    KC_P,    KC_BSPC,
        KC_LCTL, KC_A,    KC_S,    KC_D,    KC_F,    KC_G,         KC_H,    KC_J,    KC_K,    KC_L,    KC_SCLN, KC_QUOT,
        KC_LSFT, KC_Z,    KC_X,    KC_C,    KC_V,    KC_B,         KC_N,    KC_M,    KC_COMM, KC_DOT,  KC_SLSH, KC_ESC,
                                   KC_LGUI, MO(_LOWER), KC_SPC,    KC_ENT,  MO(_RAISE), KC_LALT,
        // Left half's mouse column: left click beside G, right click beside T.
        MS_BTN1, MS_BTN2
    ),
    // Left home row: mouse buttons, for the trackpad on the right half (a tap clicks too).
    // The mouse column's right-click key becomes the middle button.
    [_LOWER] = LAYOUT(
        KC_GRV,  KC_1,    KC_2,    KC_3,    KC_4,    KC_5,         KC_6,    KC_7,    KC_8,    KC_9,    KC_0,    _______,
        _______, XXXXXXX, MS_BTN3, MS_BTN2, MS_BTN1, XXXXXXX,      KC_LEFT, KC_DOWN, KC_UP,   KC_RGHT, XXXXXXX, XXXXXXX,
        _______, XXXXXXX, XXXXXXX, XXXXXXX, XXXXXXX, XXXXXXX,      KC_HOME, KC_PGDN, KC_PGUP, KC_END,  XXXXXXX, XXXXXXX,
                                   _______, _______, _______,      _______, _______, _______,
        _______, MS_BTN3
    ),
    // Raise + the key beside it turns lower on too, so adjust is reachable from
    // the right half alone (with the cable out).
    [_RAISE] = LAYOUT(
        KC_TILD, KC_EXLM, KC_AT,   KC_HASH, KC_DLR,  KC_PERC,      KC_CIRC, KC_AMPR, KC_ASTR, KC_LPRN, KC_RPRN, KC_DEL,
        _______, XXXXXXX, XXXXXXX, XXXXXXX, XXXXXXX, XXXXXXX,      KC_MINS, KC_EQL,  KC_LBRC, KC_RBRC, KC_BSLS, KC_GRV,
        _______, XXXXXXX, XXXXXXX, XXXXXXX, XXXXXXX, XXXXXXX,      KC_UNDS, KC_PLUS, KC_LCBR, KC_RCBR, KC_PIPE, KC_TILD,
                                   _______, _______, _______,      _______, _______, MO(_LOWER),
        _______, _______
    ),
    // Hold both layer keys (or raise and the key beside it). Left: hall-effect
    // tuning, the profile switch (HE_PROF) and picking single keys to tune
    // (HE_KEY). Right: media, Caps Lock (lights the module's LED), whether a
    // trackpad tap clicks (TP_TAP), the profile switch and console output again,
    // and a bootloader key of its own.
    [_ADJUST] = LAYOUT(
        QK_BOOT, KC_F1,   KC_F2,   KC_F3,   KC_F4,   KC_F5,        KC_F6,   KC_F7,   KC_F8,   KC_F9,   KC_F10,  KC_F11,
        HE_CALB, HE_ACTD, HE_ACTU, HE_RTTG, HE_RTSD, HE_RTSU,      KC_MPRV, KC_VOLD, KC_VOLU, KC_MNXT, KC_CAPS, KC_F12,
        HE_DBG,  HE_PROF, HE_KEY,  HE_DFLT, XXXXXXX, XXXXXXX,      KC_MPLY, KC_MUTE, TP_TAP,  HE_PROF, HE_DBG,  QK_BOOT,
                                   _______, _______, _______,      _______, _______, _______,
        _______, _______
    ),
};

#ifdef ENCODER_MAP_ENABLE
// The left half's rotary encoder, the knob below left click. If it turns the
// wrong way, add #define ENCODER_DIRECTION_FLIP to config.h.
const uint16_t PROGMEM encoder_map[][NUM_ENCODERS][NUM_DIRECTIONS] = {
    [_BASE]   = { ENCODER_CCW_CW(MS_WHLD, MS_WHLU) },
    [_LOWER]  = { ENCODER_CCW_CW(MS_WHLL, MS_WHLR) }, // sideways
    [_RAISE]  = { ENCODER_CCW_CW(KC_VOLD, KC_VOLU) },
    [_ADJUST] = { ENCODER_CCW_CW(_______, _______) },
};
#endif
// clang-format on

// For the display in the compact right case
const char *display_layer_name_user(uint8_t layer) {
    static const char *const names[] = {[_BASE] = "BASE", [_LOWER] = "LOWER", [_RAISE] = "RAISE", [_ADJUST] = "ADJUST"};
    return layer < ARRAY_SIZE(names) ? names[layer] : NULL;
}

layer_state_t layer_state_set_user(layer_state_t state) {
    return update_tri_layer_state(state, _LOWER, _RAISE, _ADJUST);
}
