// Host-side stand-ins for the bits of TinyUSB that libhmk's hid.c uses.
// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <stdbool.h>
#include <stdint.h>
typedef struct __attribute__((packed)) {
    uint8_t buttons;
    int8_t  x, y, wheel, pan;
} hid_mouse_report_t;
typedef enum { HID_REPORT_TYPE_OUTPUT = 2 } hid_report_type_t;
bool tud_hid_n_report(uint8_t instance, uint8_t report_id, const void *report, uint16_t len);
bool tud_hid_n_ready(uint8_t instance);
bool tud_suspended(void);
bool tud_remote_wakeup(void);
void tud_task(void);
