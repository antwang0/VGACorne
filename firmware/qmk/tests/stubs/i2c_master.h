// Host-side stand-ins for the bits of QMK's i2c_master.h that the keyboard's files use.
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <stdint.h>
typedef int i2c_status_t;
#define I2C_STATUS_SUCCESS 0
#define I2C_STATUS_TIMEOUT -2
i2c_status_t i2c_transmit(uint8_t address, const uint8_t *data, uint16_t length, uint16_t timeout);
