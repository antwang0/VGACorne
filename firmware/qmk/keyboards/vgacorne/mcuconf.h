// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include_next <mcuconf.h>

// Hall-effect matrix: all six mux outputs are read by ADC1 in one sequence.
#undef STM32_ADC_USE_ADC1
#define STM32_ADC_USE_ADC1 TRUE

// Display behind the trackpad on SPI2.
#undef STM32_SPI_USE_SPI2
#define STM32_SPI_USE_SPI2 TRUE

// Trackpad on I2C1.
#undef STM32_I2C_USE_I2C1
#define STM32_I2C_USE_I2C1 TRUE
// How long a transfer waits for a bus that something holds down, after one was cut
// short, say. ChibiOS spins meanwhile, in the trackpad's thread and so above the
// key scan: 50 ms by default. One cycle of the pad is enough.
#undef STM32_I2C_BUSY_TIMEOUT
#define STM32_I2C_BUSY_TIMEOUT 10
