// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#define HAL_USE_ADC TRUE
#define HAL_USE_I2C TRUE // trackpad
#define PAL_USE_WAIT TRUE // its thread sleeps until the data-ready line rises

#include_next <halconf.h>
