// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// The keys' settings: two profiles, each with an actuation point and rapid
// trigger per key, tuned with the HE_* keycodes and kept in EEPROM. The trackpad's
// one setting lives here too.
#pragma once

#include "quantum.h"
#include "he_matrix.h"

enum { HE_PROFILE_TYPING, HE_PROFILE_GAMING, HE_PROFILE_COUNT };

// Read the settings from EEPROM (or make the defaults) and hand them to the matrix.
void he_config_load(void);
// Run it now and then: saves changes once the tuning has paused.
void he_config_task(void);
// Save now what he_config_task() would save later, e.g. before a reset.
void he_config_flush(void);
// The HE_* keycodes, TP_TAP and picking keys. False: the event was one of them and is dealt with.
bool he_config_process(uint16_t keycode, keyrecord_t *record);

uint8_t he_config_profile(void);
// Whether somebody is tuning: keys are picked, or a tuning keycode was used within the
// last HE_TUNING_MS. ``key``: the first picked one, else left alone.
bool    he_config_tuning(keypos_t *key);
bool    he_config_tap_clicks(void); // on the trackpad
