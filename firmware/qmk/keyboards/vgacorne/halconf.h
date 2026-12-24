// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#define HAL_USE_ADC TRUE
#define HAL_USE_I2C TRUE // trackpad
#define PAL_USE_WAIT TRUE // its thread sleeps until the data-ready line rises
#define HAL_USE_SPI TRUE // display behind the trackpad
#define SPI_SELECT_MODE SPI_SELECT_MODE_NONE // corner.c moves its select line

#include_next <halconf.h>
