// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// PixArt PMW3610, the trackball module's sensor, on the trackpad's three wires.
#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    int16_t  x, y;    // counts since the last reading
    uint8_t  squal;   // how much of the surface it makes out: the higher the better
    uint16_t shutter; // how long it exposes: goes up when it is too far from the ball
} pmw3610_motion_t;

// Reset the sensor and set it up. False: there is none, or it doesn't work. Takes
// 20 ms, asleep but for a millisecond. The I2C driver must be stopped.
bool pmw3610_start(uint16_t cpi);
// One reading. False: the sensor is gone, or has lost its settings.
bool pmw3610_read(pmw3610_motion_t *motion);
// 200 to 3200, in steps of 200. Returns what it is set to.
uint16_t pmw3610_set_cpi(uint16_t cpi);
