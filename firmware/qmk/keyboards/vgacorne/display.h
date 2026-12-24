// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// The display in the compact right case, on the trackpad's connector: a nice!view or a
// 0.91" OLED, whichever is there. Driven from the trackpad's thread (trackpad_thread.c).
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "screen.h"

typedef enum { DISPLAY_NONE, DISPLAY_OLED, DISPLAY_SHARP } display_kind_t;

#ifdef POINTING_DEVICE_ENABLE
// What it shows from now on. Call it from the main loop: it only takes a copy.
void display_show(const screen_t *screen);
// Which one is there.
display_kind_t display_found(void);

// For the thread. Look for one, with the I2C driver running, the data-ready line pulled
// up, and nothing else found. For the nice!view it stops the driver and takes the pins.
bool display_find(void);
// One piece of the picture, or a rest. False: the display is gone.
bool display_step(void);
#else // no trackpad thread, so nothing on its connector
static inline void display_show(const screen_t *screen) { (void)screen; }
static inline display_kind_t display_found(void) { return DISPLAY_NONE; }
#endif
