// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// The status LED's rhythms, see status_led.h. No QMK in here: vgacorne.c gathers
// the state and drives the pin, and the host test reads the rhythms back.

#include "status_led.h"

// Milliseconds.
#define FLICKER 50
#define BLINK 150
#define BLINK_GAP 250
#define BLINK_PAUSE 1200
#define SLOW 1000
#define FLASH 500
#define FLASH_GAP 400

static uint8_t  flashes;       // long flashes to show, 0 = none
static uint32_t flashes_since;

static uint32_t blinks_ms(uint8_t count) {
    return count * (uint32_t)(BLINK + BLINK_GAP) + BLINK_PAUSE;
}

void status_led_profile(uint8_t profile, uint32_t now) {
    flashes       = profile + 1;
    flashes_since = now;
}

bool status_led_lit(const status_led_state_t *state, uint32_t now) {
    static uint8_t  code;
    static uint32_t code_since;
    bool            on = false;

    // A gap before the flashes and after them, to set them off from what else shows.
    const uint32_t at = now - flashes_since;
    if (flashes && at >= flashes * (uint32_t)(FLASH + FLASH_GAP) + FLASH_GAP) flashes = 0;
    // A count starts from its first blink, or it could be read wrong.
    if (state->link_fault != code || state->calibrating || flashes) {
        code       = state->link_fault;
        code_since = now;
    }

    if (flashes) {
        on = at % (FLASH + FLASH_GAP) >= FLASH_GAP;
    } else if (state->calibrating) {
        on = now / FLICKER % 2;
    } else if (code) {
        const uint32_t t = (now - code_since) % blinks_ms(code);
        on               = t < code * (uint32_t)(BLINK + BLINK_GAP) && t % (BLINK + BLINK_GAP) < BLINK;
    } else if (state->key_problem) {
        on = now / SLOW % 2;
    }
    return on != state->caps_lock;
}
