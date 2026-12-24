// Host-side stand-ins for the bits of ChibiOS/HAL that trackpad_thread.c and corner.c use.
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "ch.h"
#include "quantum.h"
#define PAL_HIGH 1
#define PAL_EVENT_MODE_RISING_EDGE 1
int   palReadLine(pin_t line);
msg_t palWaitLineTimeoutS(pin_t line, sysinterval_t timeout);
void  palEnableLineEvent(pin_t line, int mode);
void  palDisableLineEvent(pin_t line);
#define PAL_OUTPUT_TYPE_OPENDRAIN 0x400
typedef struct { int dummy; } I2CDriver;
extern I2CDriver I2CD1;
void i2cStop(I2CDriver *d);
// The SPI driver, for corner.c
#define PAL_STM32_OSPEED_MID1 0x800
#define SPI_CR1_CPHA 1u
#define SPI_CR1_CPOL 2u
#define SPI_CR1_BR_0 8u
#define SPI_CR1_BR_1 16u
#define SPI_CR1_BR_2 32u
#define SPI_CR1_LSBFIRST 128u
typedef struct { int dummy; } SPIDriver;
typedef struct { uint32_t cr1, cr2; } SPIConfig;
extern SPIDriver SPID2;
void spiStart(SPIDriver *d, const SPIConfig *c);
void spiStop(SPIDriver *d);
void spiSend(SPIDriver *d, size_t n, const void *data);
