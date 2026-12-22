// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include "he_wiring.h" // generated from the schematics, incl. the trackpad settings

// The keyboard datablock holds the hall-effect settings (actuation, rapid
// trigger; 4 bytes) and each matrix position's learned bottom-out span (48).
#define EECONFIG_KB_DATA_SIZE 52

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
// he_wiring.h sets HE_FILTER_SHIFT and the setting floors for the fitted sensor.
