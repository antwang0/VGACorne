// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// The trackpad, read in a thread of its own when its data-ready line says so, or the
// trackball module in its place, or the display (display.h). Any may come and go while
// the keyboard runs.
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "quantum.h"

typedef enum { TRACKPAD_NONE, TRACKPAD_PAD, TRACKPAD_BALL, TRACKPAD_DISPLAY } trackpad_kind_t;

typedef struct {
    trackpad_kind_t found; // what is there now
    uint32_t        reads;
    uint32_t        unready; // of those, made without a sign from the data-ready line
    uint32_t        failed;  // ... and not answered
    uint8_t         squal;   // the trackball's sensor: see pmw3610.h
    uint16_t        shutter;
} trackpad_stats_t;

// Put the thread in front of QMK's driver. Call before pointing_device_init().
void trackpad_thread_setup(void);
// Stop reading while the computer sleeps. A display goes on: it is told to go blank.
void trackpad_thread_pause(bool pause);
// Whether a tap clicks.
void trackpad_thread_tap_clicks(bool on);
// Every key event goes here. A key that types keeps the pad from taking a hand
// that brushes it for a pointing one; those used along with it (modifiers and
// shortcuts, layers, mouse buttons) don't, and nor does the knob.
void trackpad_thread_key(uint16_t keycode, const keyrecord_t *record);

trackpad_stats_t trackpad_thread_stats(void);
