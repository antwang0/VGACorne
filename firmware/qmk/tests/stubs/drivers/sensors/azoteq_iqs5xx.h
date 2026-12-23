// Host-side stand-ins for the bits of QMK's azoteq_iqs5xx.h that trackpad_thread.c uses.
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <stdbool.h>
#include <stdint.h>
typedef int i2c_status_t;
#define I2C_STATUS_SUCCESS 0
#define I2C_STATUS_TIMEOUT -2
typedef struct { bool single_tap, press_and_hold; } azoteq_iqs5xx_gesture_events_0_t;
typedef struct { bool two_finger_tap, scroll; } azoteq_iqs5xx_gesture_events_1_t;
typedef struct { uint8_t h, l; } azoteq_iqs5xx_relative_xy_t;
typedef struct {
    azoteq_iqs5xx_gesture_events_0_t gesture_events_0;
    azoteq_iqs5xx_gesture_events_1_t gesture_events_1;
    uint8_t                          number_of_fingers;
    azoteq_iqs5xx_relative_xy_t      x, y;
} azoteq_iqs5xx_base_data_t;
#define AZOTEQ_IQS5XX_COMBINE_H_L_BYTES(h, l) ((int16_t)(h << 8) | l)
i2c_status_t azoteq_iqs5xx_get_base_data(azoteq_iqs5xx_base_data_t *base_data);
