// Build settings for the host test (stand-ins for what libhmk's make.py defines).
// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#define NUM_PROFILES 1
#define NUM_LAYERS 1
#define NUM_KEYS 27
#define NUM_ADVANCED_KEYS 1
#define NUM_DYNAMIC_KEYSTROKE_MAX_BINDINGS 4
#define NUM_MACRO_NODES 1
#define DEFAULT_CALIBRATION {.initial_rest_value = 2400, .initial_bottom_out_threshold = 400}
#define DEFAULT_KEYMAPS {{{0}}}

#define FLASH_SIZE 524288
#define WL_VIRTUAL_SIZE 8192
#define WL_WRITE_LOG_SIZE 65536

#define F_CPU 180000000
#define ADC_RESOLUTION 12
#define ADC_NUM_CHANNELS 16
// Four multiplexers: keys 0-3 are local, on the first one; keys 4-26 come over the cable on the
// other three, whose last slot carries a rotary encoder's level (NUM_KEYS + 1). [channel][input]
#define ADC_NUM_MUX_INPUTS 4
#define ADC_MUX_INPUT_CHANNELS {0, 1, 2, 3}
#define ADC_NUM_MUX_SELECT_PINS 3
#define ADC_MUX_SELECT_PORTS {0, 0, 0}
#define ADC_MUX_SELECT_PINS {0, 1, 2}
#define ADC_MUX_INPUT_MATRIX { \
    {1, 5, 13, 21}, {2, 6, 14, 22}, {3, 7, 15, 23}, {4, 8, 16, 24}, \
    {0, 9, 17, 25}, {0, 10, 18, 26}, {0, 11, 19, 27}, {0, 12, 20, 28}}
#define ADC_NUM_SIGNALS 1
#ifndef TEST_SENSOR_RISES // run.sh builds both: the DRV5055 falls as a key is pressed, the MT9102ET rises
#define MATRIX_INVERT_ADC_VALUES
#endif

#define MATRIX_KEY_GROUPS {0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 3, 3}
#define MATRIX_NUM_KEY_GROUPS 4
#define MATRIX_KEY_GROUP_SIZE 8
#define DETACHABLE_KEYS {4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26}
#define DETACHABLE_MUX_INPUTS {1, 2, 3}
#define DETACHABLE_SILENT_SPREAD 24
#define DETACHABLE_SAME_SPREAD 8
#define DETACHABLE_DEBOUNCE_MS 3
#define DETACHABLE_DETECT_ACTIVE_LOW
