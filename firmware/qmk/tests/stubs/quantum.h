// Host-side stand-ins for the bits of QMK/ChibiOS that the keyboard's files use.
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include "config.h" // the keyboard's; QMK includes it everywhere

#define MATRIX_ROWS 6
#define MATRIX_COLS 8
typedef uint8_t  matrix_row_t;
typedef uint32_t pin_t;
typedef uint16_t adcsample_t;
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))

// Pin names used by he_wiring.h: port letter * 16 + number.
#define A0 0
#define A1 1
#define A2 2
#define A3 3
#define A4 4
#define A5 5
#define C1 33
#define C2 34
#define C3 35
#define C4 36
#define B8 24

typedef struct { int dummy; } ADCConfig;
typedef struct { int dummy; } ADCDriver;
typedef struct {
    bool     circular;
    uint32_t num_channels;
    void    *end_cb, *error_cb;
    uint32_t cr1, cr2, smpr1, smpr2;
    uint16_t htr, ltr;
    uint32_t sqr1, sqr2, sqr3;
} ADCConversionGroup;
#define ADC_CR2_SWSTART (1u << 30)
#define ADC_SAMPLE_56 3u
#define ADC_SAMPLE_112 5u
#define ADC_SQR1_NUM_CH(n) (((n) - 1) << 20)
#define PAL_MODE_INPUT_ANALOG 3
extern ADCDriver ADCD1;

void     adcStart(ADCDriver *d, const ADCConfig *c);
void     adcConvert(ADCDriver *d, const ADCConversionGroup *g, adcsample_t *buf, int depth);
void     palSetLineMode(pin_t pin, int mode);
void     gpio_set_pin_output(pin_t pin);
void     gpio_set_pin_input(pin_t pin);
void     gpio_write_pin(pin_t pin, int level);
void     gpio_write_pin_low(pin_t pin);
int      gpio_read_pin(pin_t pin);
void     wait_us(uint32_t us);
uint16_t timer_read(void);
uint16_t timer_elapsed(uint16_t since);
uint32_t timer_read32(void);
uint32_t timer_elapsed32(uint32_t since);
void     gpio_set_pin_input_low(pin_t pin);

// Keycodes and key events. The HE_* ones come in keyboard.json's order.
enum {
    KC_NO = 0,
    KC_A  = 4,
    KC_LEFT_CTRL = 0xE0,
    KC_LEFT_SHIFT,
    KC_RIGHT_GUI = 0xE7,
    QK_MOD_TAP = 0x2000, QK_MOD_TAP_MAX = 0x3FFF,
    QK_LAYER_TAP = 0x4000, QK_LAYER_TAP_MAX = 0x4FFF,
    QK_MOMENTARY = 0x5220, QK_MOMENTARY_MAX = 0x523F,
    HE_ACTU = 0x7E00, HE_ACTD, HE_RTTG, HE_RTSU, HE_RTSD, HE_CALB, HE_DBG, HE_PROF, HE_KEY, HE_DFLT,
};
#define IS_MODIFIER_KEYCODE(code) ((code) >= KC_LEFT_CTRL && (code) <= KC_RIGHT_GUI)
#define IS_QK_MOMENTARY(code) ((code) >= QK_MOMENTARY && (code) <= QK_MOMENTARY_MAX)
#define IS_QK_MOD_TAP(code) ((code) >= QK_MOD_TAP && (code) <= QK_MOD_TAP_MAX)
#define IS_QK_LAYER_TAP(code) ((code) >= QK_LAYER_TAP && (code) <= QK_LAYER_TAP_MAX)

typedef struct { uint8_t col, row; } keypos_t;
typedef struct {
    struct {
        keypos_t key;
        bool     pressed;
        bool     is_key; // else an encoder's or a combo's
    } event;
} keyrecord_t;
#define IS_KEYEVENT(event) ((event).is_key)
uint16_t keymap_key_to_keycode(uint8_t layer, keypos_t key);

bool     eeconfig_is_kb_datablock_valid(void);
uint32_t eeconfig_read_kb_datablock(void *data, uint32_t offset, uint32_t length);
uint32_t eeconfig_update_kb_datablock(const void *data, uint32_t offset, uint32_t length);
