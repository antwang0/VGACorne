// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// What the little display shows, on any of the three it may be: a nice!view (68 x 160
// upright) or a 0.91" OLED (32 x 128) in the compact right case, or a 1.09" OLED behind the
// trackpad (128 x 64: lying down).
//
//   layer, profile      always
//   CAPS                while Caps Lock is on
//   a key's travel      a bar 4 mm deep: the line is its actuation point, the numbers
//                       that depth and rapid trigger's step. It is the picked key's (HE_KEY),
//                       else that of the last one pressed. While tuning, the bar
//                       fills with how deep the key is right now
//   a fault, in words   in place of the bar: what the status LED blinks as a number.
//                       Lying down, in place of all but the layer
//
// No QMK in here: vgacorne.c gathers the state, display.c asks for the picture one
// column at a time and sends it, and the host test draws it into a file.
#pragma once

#include <stdbool.h>
#include <stdint.h>

#define SCREEN_MAX_H 160

typedef struct {
    bool    blank; // nothing at all: the computer sleeps, or nobody has typed for a while
    char    layer[7];
    uint8_t profile; // 0: typing, 1: gaming
    bool    caps_lock;
    bool    calibrating;
    uint8_t link_fault; // he_link_t while the left half is missing, else 0
    uint8_t problem;    // he_key_problem_t of a key, else 0 ...
    char    problem_key[4]; // ... and which one
    char    key[4]; // whose settings these are; empty for none yet
    uint8_t actuation, step; // in distance units (he_matrix.h)
    bool    rapid; // rapid trigger is on
    bool    live;  // being tuned: show ``depth``
    uint8_t depth;
} screen_t;

// One column of the picture, ``w`` x ``h`` pixels as you look at it, from the left: bit 0 of the
// first byte is its top pixel. A set bit is ink: dark on the nice!view, lit on an OLED.
void screen_column(const screen_t *s, uint8_t w, uint8_t h, uint8_t x, uint8_t *bits);
