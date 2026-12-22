// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include "he_wiring.h" // generated from the schematics, incl. the trackpad settings

// The keyboard datablock (he_config.c) holds the actuation and rapid-trigger
// settings of each matrix position (4 bytes) in two profiles, its learned
// bottom-out span (1), and which profile is active: 2 x 4 x 48 + 48 + 1.
#define EECONFIG_KB_DATA_SIZE 433

// The trackpad has a thread of its own (trackpad_thread.c). Collecting what it
// has read costs next to nothing, so look every millisecond.
#define POINTING_DEVICE_TASK_THROTTLE_MS 1

// EEPROM emulation in flash sector 1 (16 KB at 0x08004000). QMK's STM32F4
// linker script keeps that sector free; its legacy wear-leveling driver only
// has presets for the F401/F411, which share the F446's sector layout.
#define WEAR_LEVELING_LEGACY_EMULATION_PAGE_SIZE 16384
#define WEAR_LEVELING_LEGACY_EMULATION_PAGE_COUNT 1
#define WEAR_LEVELING_LEGACY_EMULATION_BASE_PAGE_ADDRESS 0x08004000

// Overridable scan/calibration tuning, see he_matrix.c:
// #define HE_SETTLE_US 10
// #define HE_ADC_SAMPLE ADC_SAMPLE_112
// #define HE_DEAD_SPREAD 24
// #define HE_SAME_SPREAD 8
// #define HE_SAG_MIN 40
// #define HE_LINK_DEBOUNCE_MS 3
// #define HE_CALIBRATION_MS 500
// #define HE_CALIBRATION_NOISE 24
// #define HE_REST_BAND 8
// #define HE_REST_TRACK_MS 250
// #define HE_HYSTERESIS 8
// #define HE_ODD_REST 120
// The gaming profile's default actuation point, see he_config.c:
// #define HE_GAMING_ACTUATION 64
// he_wiring.h sets HE_FILTER_SHIFT and the setting floors for the fitted sensor.
