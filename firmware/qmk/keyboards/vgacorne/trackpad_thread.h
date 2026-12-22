// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// The trackpad, read in a thread of its own when its data-ready line says so.
#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    bool     found;    // it answered at start-up
    uint32_t reads;
    uint32_t unready;  // of those, made without a sign from the data-ready line
} trackpad_stats_t;

// Put the thread in front of QMK's driver. Call before pointing_device_init().
void trackpad_thread_setup(void);
// Stop reading while the computer sleeps.
void trackpad_thread_pause(bool pause);

trackpad_stats_t trackpad_thread_stats(void);
