// Host test for he_config.c, on the real he_matrix.c: profiles, picking keys to
// tune, and what ends up in EEPROM.
// SPDX-License-Identifier: GPL-2.0-or-later
#include <stdio.h>
#include <string.h>

#include "quantum.h"
#include "he_config.h"
#include "status_led.h"

// --- QMK ---------------------------------------------------------------------
ADCDriver       ADCD1;
static uint32_t now_ms;
static uint8_t  eeprom[EECONFIG_KB_DATA_SIZE];
static bool     eeprom_valid;
static int      written; // bytes that changed in EEPROM

void     adcStart(ADCDriver *d, const ADCConfig *c) { (void)d; (void)c; }
void     adcConvert(ADCDriver *d, const ADCConversionGroup *g, adcsample_t *buf, int depth) { (void)d; (void)g; (void)buf; (void)depth; }
void     palSetLineMode(pin_t pin, int mode) { (void)pin; (void)mode; }
void     gpio_set_pin_output(pin_t pin) { (void)pin; }
void     gpio_set_pin_input(pin_t pin) { (void)pin; }
void     gpio_write_pin(pin_t pin, int level) { (void)pin; (void)level; }
void     gpio_write_pin_low(pin_t pin) { (void)pin; }
int      gpio_read_pin(pin_t pin) { (void)pin; return 0; }
void     wait_us(uint32_t us) { (void)us; }
void     wait_ms(uint32_t ms) { (void)ms; }
CoreDebug_t core_debug;
uint32_t timer_read32(void) { return now_ms; }
uint32_t timer_elapsed32(uint32_t since) { return now_ms - since; }
uint16_t timer_read(void) { return (uint16_t)now_ms; }
uint16_t timer_elapsed(uint16_t since) { return (uint16_t)(timer_read() - since); }

bool     eeconfig_is_kb_datablock_valid(void) { return eeprom_valid; }
uint32_t eeconfig_read_kb_datablock(void *data, uint32_t offset, uint32_t length) {
    memcpy(data, eeprom + offset, length);
    return length;
}
uint32_t eeconfig_update_kb_datablock(const void *data, uint32_t offset, uint32_t length) {
    if (offset + length > sizeof(eeprom)) {
        printf("FAIL: write past the end of the datablock\n");
        __builtin_trap();
    }
    if (memcmp(eeprom + offset, data, length)) written += length; // as QMK's storage: all of the block or none
    memcpy(eeprom + offset, data, length);
    eeprom_valid = true;
    return length;
}

// The base layer: a modifier, a layer key, a mod-tap, letters elsewhere.
#define SHIFT 3, 2
#define LAYER 2, 4
#define MODTAP 0, 3
#define W 1, 1
#define A 3, 4
uint16_t keymap_key_to_keycode(uint8_t layer, keypos_t key) {
    static const uint16_t special[MATRIX_ROWS][MATRIX_COLS] = {
        [3][2] = KC_LEFT_SHIFT, [2][4] = QK_MOMENTARY + 2, [0][3] = QK_MOD_TAP + 0x204,
    };
    return layer ? KC_NO : special[key.row][key.col] ? special[key.row][key.col] : KC_A;
}

// --- helpers -----------------------------------------------------------------
#define TUNE_ROW 5 // where the tuning keys sit; one column each

static bool event(uint16_t keycode, int row, int col, bool pressed) {
    keyrecord_t r = {.event = {.key = {.row = row, .col = col}, .pressed = pressed, .is_key = true}};
    now_ms += 20;
    return he_config_process(keycode, &r);
}
static void tap(uint16_t keycode) {
    event(keycode, TUNE_ROW, keycode % 8, true);
    event(keycode, TUNE_ROW, keycode % 8, false);
}
static void hold(uint16_t keycode, int ms) {
    event(keycode, TUNE_ROW, keycode % 8, true);
    now_ms += ms;
    event(keycode, TUNE_ROW, keycode % 8, false);
}
static bool tap_key(int row, int col) { // does it get through to QMK?
    const bool down = event(KC_A, row, col, true), up = event(KC_A, row, col, false);
    return down || up;
}
static void pass_ms(int ms) {
    for (int i = 0; i < ms; i++, now_ms++) he_config_task();
}
static uint8_t act(int row, int col) { return he_get_key_settings(row, col).actuation; }
static uint8_t sens(int row, int col) { return he_get_key_settings(row, col).rt_sensitivity; }
static bool    rapid(int row, int col) { return he_get_key_settings(row, col).flags & HE_FLAG_RAPID_TRIGGER; }
static int     rapid_keys(void) {
    int n = 0;
    for (int r = 0; r < MATRIX_ROWS; r++)
        for (int c = 0; c < MATRIX_COLS; c++) n += rapid(r, c);
    return n;
}

#define ALL (MATRIX_ROWS * MATRIX_COLS)
#define CHECK(cond, msg)                                    \
    do {                                                    \
        if (!(cond)) {                                      \
            printf("FAIL: %s (line %d)\n", msg, __LINE__);  \
            return 1;                                       \
        }                                                   \
        printf("ok   %s\n", msg);                           \
    } while (0)

static bool is(keypos_t k, uint8_t row, uint8_t col) { return k.row == row && k.col == col; }

int main(void) {
    keypos_t shown = {.row = 9}; // the key whose travel the display would show
    memset(eeprom, 0xFF, sizeof(eeprom));
    he_config_load();
    CHECK(eeprom_valid && he_config_profile() == HE_PROFILE_TYPING, "first start: defaults saved, typing");
    CHECK(act(W) == HE_DEFAULT_ACTUATION && act(SHIFT) == HE_DEFAULT_ACTUATION && rapid_keys() == 0, "typing: one fixed point on every key");

    CHECK(!he_config_tuning(&shown), "nobody is tuning yet");

    const status_led_state_t none = {0};
    tap(HE_PROF);
    int flashes = 0;
    for (bool was = false; now_ms < 4000; now_ms++) {
        const bool lit = status_led_lit(&none, now_ms);
        flashes += lit && !was;
        was = lit;
    }
    CHECK(he_config_profile() == HE_PROFILE_GAMING && flashes == 2, "HE_PROF: gaming, and the LED flashes twice");
    CHECK(rapid(W) && act(W) == 64 && sens(W) == 19, "gaming: rapid trigger, 1.0 mm, on the keys that are struck");
    CHECK(!rapid(SHIFT) && !rapid(LAYER) && !rapid(MODTAP) && act(SHIFT) == HE_DEFAULT_ACTUATION && rapid_keys() == ALL - 3,
          "gaming: a fixed point on Shift, layer and mod-tap keys");

    // Tune two keys of the gaming profile.
    CHECK(!event(HE_KEY, TUNE_ROW, 0, true), "HE_KEY is dealt with");
    const bool through = tap_key(W) || tap_key(A);
    event(HE_KEY, TUNE_ROW, 0, false);
    CHECK(!through, "picking: the keys tapped type nothing");
    CHECK(tap_key(W), "picking over: they type again");
    tap(HE_ACTD);
    tap(HE_RTSD);
    tap(HE_RTSD);
    CHECK(act(W) == 58 && act(A) == 58 && sens(W) == 13 && act(1, 2) == 64 && sens(1, 2) == 19, "tuning changes the picked keys only");
    CHECK(he_config_tuning(&shown) && (is(shown, W) || is(shown, A)), "the display shows one of the picked keys");
    tap(HE_RTTG);
    CHECK(!rapid(W) && !rapid(A) && rapid_keys() == ALL - 5, "rapid trigger off on the picked keys only");
    tap(HE_RTTG);
    CHECK(rapid(W) && rapid(A) && rapid_keys() == ALL - 3, "and on again");

    // Tapping HE_KEY alone: every key again, and each steps from where it was.
    tap(HE_KEY);
    tap(HE_ACTU);
    CHECK(act(W) == 64 && act(1, 2) == 70 && act(SHIFT) == HE_DEFAULT_ACTUATION + 6, "HE_KEY alone: every key steps, differences kept");

    shown = (keypos_t){.row = 9};
    CHECK(he_config_tuning(&shown) && is(shown, 9, 0), "no pick: the display keeps to the key it had");
    pass_ms(11000);
    CHECK(!he_config_tuning(&shown), "ten seconds later the tuning is over");

    // A key held back is let go of quietly even when HE_KEY comes up first.
    event(HE_KEY, TUNE_ROW, 0, true);
    event(KC_A, 1, 1, true);
    event(HE_KEY, TUNE_ROW, 0, false);
    CHECK(!event(KC_A, 1, 1, false), "picking: a release after HE_KEY's is held back too");
    // One pressed before HE_KEY (a layer key, say) is released as usual.
    event(QK_MOMENTARY, LAYER, true);
    event(HE_KEY, TUNE_ROW, 0, true);
    CHECK(event(QK_MOMENTARY, LAYER, false), "picking: a layer key held before it still lets go");
    CHECK(!tap_key(LAYER), "picking: and can then be picked");
    tap_key(W);
    tap_key(W); // picked, and unpicked
    event(HE_KEY, TUNE_ROW, 0, false);
    tap(HE_ACTD);
    CHECK(act(LAYER) == HE_DEFAULT_ACTUATION && act(W) == 64, "picking: a second tap takes a key out again");

    // A forgotten pick lapses.
    pass_ms(31000);
    tap(HE_ACTD);
    CHECK(act(W) == 58 && act(1, 2) == 64, "a pick lapses after 30 s without tuning");

    // The other profile was left alone, and each is remembered.
    tap(HE_PROF);
    CHECK(act(W) == HE_DEFAULT_ACTUATION && act(LAYER) == HE_DEFAULT_ACTUATION && rapid_keys() == 0, "typing profile: untouched by tuning the other");
    tap(HE_RTTG);
    CHECK(rapid_keys() == ALL, "typing: rapid trigger on every key at once");
    tap(HE_PROF);
    CHECK(act(W) == 58 && rapid_keys() == ALL - 3, "gaming profile: as it was tuned");

    // Saved once the tuning pauses, only what changed, and there after a restart.
    pass_ms(3000);
    written = 0;
    for (int i = 0; i < 5; i++) tap(HE_ACTU);
    pass_ms(500);
    CHECK(written == 0, "not saved while tuning goes on");
    pass_ms(2000);
    CHECK(written == ALL * 4, "saved once it pauses, one time for all the steps");
    event(HE_KEY, TUNE_ROW, 0, true);
    tap_key(W);
    event(HE_KEY, TUNE_ROW, 0, false);
    written = 0;
    tap(HE_RTSU);
    he_config_flush();
    CHECK(written == 4, "one key tuned: only its four bytes are written, at once before a reset");
    const he_settings_t w = he_get_key_settings(W), other = he_get_key_settings(1, 2);
    const he_settings_t wrong = {.actuation = 1};
    he_set_settings(&wrong);
    he_config_load();
    const he_settings_t w2 = he_get_key_settings(W), other2 = he_get_key_settings(1, 2);
    CHECK(he_config_profile() == HE_PROFILE_GAMING && !memcmp(&w, &w2, sizeof(w)) && !memcmp(&other, &other2, sizeof(w)) && memcmp(&w, &other, sizeof(w)),
          "restart: the profile and each key's settings are back");

    // Back to the defaults: a picked key at a tap, all of them only when held.
    event(HE_KEY, TUNE_ROW, 0, true);
    tap_key(W);
    event(HE_KEY, TUNE_ROW, 0, false);
    tap(HE_DFLT);
    CHECK(act(W) == 64 && sens(W) == 19 && act(1, 2) == 94, "HE_DFLT: the picked key is back at the profile's default");
    tap(HE_KEY);
    tap(HE_DFLT);
    CHECK(act(1, 2) == 94, "HE_DFLT: a stray tap doesn't reset every key");
    hold(HE_DFLT, 1100);
    CHECK(act(1, 2) == 64 && rapid(1, 2) && !rapid(SHIFT) && act(SHIFT) == HE_DEFAULT_ACTUATION, "HE_DFLT: held, it does");

    // Settings stop at the limits, on every key.
    for (int i = 0; i < 60; i++) tap(HE_ACTD), tap(HE_RTSD);
    CHECK(act(W) == HE_MIN_ACTUATION && act(SHIFT) == HE_MIN_ACTUATION && sens(W) == HE_MIN_RT_SENSITIVITY, "stops at the sensor's floors");
    for (int i = 0; i < 60; i++) tap(HE_ACTU), tap(HE_RTSU);
    CHECK(act(W) == HE_MAX_ACTUATION && sens(W) == HE_MAX_RT_SENSITIVITY, "and at the maximums");

    // Damaged or older storage.
    pass_ms(3000);
    eeprom[sizeof(eeprom) - 1] = 7; // a profile that doesn't exist
    eeprom[0]                  = 1; // an actuation point under the floor
    he_config_load();
    CHECK(he_config_profile() == HE_PROFILE_TYPING && act(0, 0) == HE_MIN_ACTUATION, "impossible values in EEPROM are put right");
    eeprom_valid = false; // QMK's answer when the block has another size, as from older firmware
    he_config_load();
    CHECK(rapid_keys() == 0 && act(0, 0) == HE_DEFAULT_ACTUATION, "a block of another size: defaults");

    // Whether a trackpad tap clicks: one setting for both profiles, kept too.
    CHECK(he_config_tap_clicks(), "a tap on the trackpad clicks by default");
    tap(TP_TAP);
    CHECK(!he_config_tap_clicks(), "TP_TAP: it doesn't");
    pass_ms(3000);
    he_config_load();
    CHECK(!he_config_tap_clicks(), "after a restart either");
    tap(HE_PROF);
    CHECK(!he_config_tap_clicks(), "nor in the other profile");
    tap(HE_PROF);
    tap(TP_TAP);
    CHECK(he_config_tap_clicks(), "TP_TAP again: it does");

    // Everything else passes through.
    CHECK(tap_key(W) && event(HE_DBG, TUNE_ROW, 6, true), "other keycodes are left to the keyboard");
    keyrecord_t knob = {.event = {.key = {.row = 253, .col = 253}, .pressed = true, .is_key = false}};
    event(HE_KEY, TUNE_ROW, 0, true);
    CHECK(he_config_process(KC_A, &knob), "the encoder isn't a key to pick");
    event(HE_KEY, TUNE_ROW, 0, false);

    printf("all passed\n");
    return 0;
}
