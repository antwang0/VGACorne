// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// The display. In the compact right case it is on the trackpad's connector: a nice!view or
// a 0.91" OLED, whichever is there. In the full one, a 1.09" OLED in the corner behind the
// trackpad shares the I2C bus with whatever is in the bay. Driven from the trackpad's
// thread (trackpad_thread.c).
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "screen.h"

typedef enum { DISPLAY_NONE, DISPLAY_OLED, DISPLAY_SHARP, DISPLAY_CORNER } display_kind_t;

// What it shows from now on. Call it from the main loop: it only takes a copy.
void display_show(const screen_t *screen);
// Which one is there.
display_kind_t display_found(void);

// For the thread. Look for one, with the I2C driver running, the data-ready line pulled
// up, and nothing else found. For the nice!view it stops the driver and takes the pins.
bool display_find(void);
// One piece of the picture, or a rest. False: the display is gone.
bool display_step(void);

// The one in the corner. Does it want the bus? Now and then also to see whether it is there.
bool display_corner_due(void);
// Then a piece of its picture, 3 ms at most. The I2C driver has the pins, and nobody else
// wants the bus meanwhile.
void display_corner_step(void);
