// Host-side stand-ins for QMK's pointing_device.h.
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <stdbool.h>
#include <stdint.h>
typedef struct {
    uint8_t buttons;
    int8_t  x, y, v, h;
} report_mouse_t;
enum mouse_buttons { MOUSE_BTN1 = 1, MOUSE_BTN2 = 2 };
typedef struct {
    bool (*init)(void);
    report_mouse_t (*get_report)(report_mouse_t);
    void (*set_cpi)(uint16_t);
    uint16_t (*get_cpi)(void);
} pointing_device_driver_t;
#define CONSTRAIN_HID(amt) ((amt) < INT8_MIN ? INT8_MIN : ((amt) > INT8_MAX ? INT8_MAX : (amt)))
#define CONSTRAIN_HID_XY(amt) CONSTRAIN_HID(amt)
