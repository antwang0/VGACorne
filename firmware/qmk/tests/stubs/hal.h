// Host-side stand-ins for the bits of ChibiOS/HAL that trackpad_thread.c uses.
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
