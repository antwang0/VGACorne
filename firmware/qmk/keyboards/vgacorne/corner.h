// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// The display behind the trackpad in the full right case: a 1.09" OLED on an SPI port of
// its own, six wires from the MCU module (hardware/vgacorne/corner.py). It has a thread of
// its own too, and nothing to do with whatever is in the trackpad's bay.
#pragma once

#include <stdbool.h>

#include "screen.h"

// Starts the thread. The display may be there or not, and come and go.
void corner_setup(void);
// What it shows from now on. Call it from the main loop: it only takes a copy.
void corner_show(const screen_t *screen);
bool corner_found(void);
