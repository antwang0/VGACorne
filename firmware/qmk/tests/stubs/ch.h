// Host-side stand-ins for the bits of ChibiOS/RT that trackpad_thread.c uses.
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <stdint.h>
#include <stddef.h>
typedef int      msg_t;
typedef uint32_t sysinterval_t;
#define MSG_OK 0
#define MSG_TIMEOUT -1
#define NORMALPRIO 128
#define TIME_MS2I(ms) (ms)
#define THD_WORKING_AREA(name, size) uint8_t name[size]
#define THD_FUNCTION(name, arg) void name(void *arg)
void chThdCreateStatic(void *stack, size_t size, int priority, void (*f)(void *), void *arg);
void chThdSleepMilliseconds(uint32_t ms);
#define CPU_CLOCK 180000000
void chSysPolledDelayX(uint32_t cycles);
void chSysLock(void);
void chSysUnlock(void);
