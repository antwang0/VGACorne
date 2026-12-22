// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// What the module's one LED shows, each state with a rhythm of its own:
//
//   Caps Lock          steady light
//   calibrating        fast flicker: hands off the keys
//   left half missing  1-5 short blinks, then a pause: how many says why (he_link_t)
//   a key's problem    slow, even blinking, a second on and a second off
//   profile switched   once: 1 (typing) or 2 (gaming) long flashes
//
// With Caps Lock on, a rhythm shows as gaps in the light instead of flashes, so
// neither hides the other. Of several rhythms the most pressing one shows: the
// profile just chosen, then calibrating, then the left half, then the keys.
#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    bool    caps_lock;
    bool    calibrating;
    uint8_t link_fault;  // he_link_t while the left half is missing, else 0
    bool    key_problem; // see he_key_problem_t
} status_led_state_t;

// Flash the number of the profile just switched to (0 = the first), from `now`.
void status_led_profile(uint8_t profile, uint32_t now);

// Whether the LED is lit at `now` (milliseconds; wraps harmlessly).
bool status_led_lit(const status_led_state_t *state, uint32_t now);
