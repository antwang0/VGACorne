// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// PixArt PMW3610, the trackball module's sensor, on the trackpad's three wires.
//
// The sensor speaks a 3-wire SPI: clock, one data line for both ways, and a select
// line. The bay's cable has just three signals, the trackpad's, so they do for both:
// SCL is the clock, SDA the data and RDY the select line. The pins can't be handed to
// an SPI peripheral, so this moves the bits by hand: 0.15 ms for a reading.
//
// Registers and pin timing: PMW3610DM-SUDU datasheet, and the notes of the Rust driver
// edrv-pmw3610 on the parts of it that PixArt doesn't publish.
//
// Somebody may swap the module at any moment, and a trackpad drives RDY and holds SCL.
// So between two transfers all three pins are inputs, pulled up, and within one RDY is
// only ever driven low.

#include "quantum.h"

#ifdef POINTING_DEVICE_ENABLE

#    include "pmw3610.h"

#    define CLOCK_PIN I2C1_SCL_PIN
#    define DATA_PIN I2C1_SDA_PIN
#    define SELECT_PIN TRACKBALL_NCS_PIN

enum {
    PROD_ID         = 0x00,
    MOTION          = 0x02, // ... to DELTA_XY_H, 0x05
    PERFORMANCE     = 0x11,
    BURST_READ      = 0x12,
    RUN_DOWNSHIFT   = 0x1B,
    REST1_RATE      = 0x1C,
    REST1_DOWNSHIFT = 0x1D,
    OBSERVATION1    = 0x2D,
    POWER_UP_RESET  = 0x3A,
    NOT_PROD_ID     = 0x3F,
    SPI_CLK_ON_REQ  = 0x41,
    SPI_PAGE        = 0x7F,
    RES_STEP        = 0x05, // on page 1
};
#    define PMW3610_ID 0x3E
#    define PERFORMANCE_SET 0x0D // as recommended; not what it wakes up with
#    define CLK_ON 0xBA
#    define CLK_OFF 0xB5
#    define CHECK_EVERY 250 // readings: about once a second, see that it still has its settings

static uint8_t performance; // what that register reads once it is set up

static void begin(void) {
    gpio_write_pin_high(CLOCK_PIN); // the clock rests high: SPI mode 3
    gpio_set_pin_output(CLOCK_PIN);
    gpio_write_pin_low(SELECT_PIN);
    gpio_set_pin_output(SELECT_PIN);
    wait_us(1);
}

static void end(void) {
    gpio_set_pin_input_high(SELECT_PIN); // rises within a few microseconds: each caller waits longer
    gpio_set_pin_input_high(DATA_PIN);
    gpio_set_pin_input_high(CLOCK_PIN);
}

static void put(uint8_t byte) {
    gpio_write_pin(DATA_PIN, byte >> 7);
    gpio_set_pin_output(DATA_PIN);
    for (uint8_t i = 0; i < 8; i++, byte <<= 1) {
        gpio_write_pin_low(CLOCK_PIN);
        gpio_write_pin(DATA_PIN, byte >> 7);
        wait_us(1);
        gpio_write_pin_high(CLOCK_PIN); // the sensor takes the bit here
        wait_us(1);
    }
}

static uint8_t get(void) {
    uint8_t byte = 0;
    for (uint8_t i = 0; i < 8; i++) {
        gpio_write_pin_low(CLOCK_PIN); // the sensor puts out the bit here
        wait_us(1);
        byte = byte << 1 | (gpio_read_pin(DATA_PIN) ? 1 : 0);
        gpio_write_pin_high(CLOCK_PIN);
        wait_us(1);
    }
    return byte;
}

static void read_regs(uint8_t reg, uint8_t *data, uint8_t count) {
    begin();
    put(reg);
    gpio_set_pin_input_high(DATA_PIN);
    wait_us(5); // tSRAD: 4
    while (count--) *data++ = get();
    end();
    wait_us(20); // before the next select
}

static uint8_t read_reg(uint8_t reg) {
    uint8_t value;
    read_regs(reg, &value, 1);
    return value;
}

static void write_reg(uint8_t reg, uint8_t value) {
    begin();
    put(reg | 0x80);
    put(value);
    wait_us(20); // before it is let go of
    end();
    wait_us(30); // tSWW, before anything else
}

// The sensor's own clock sleeps between readings, and it takes no settings then.
static void clock_on(bool on) {
    write_reg(SPI_CLK_ON_REQ, on ? CLK_ON : CLK_OFF);
    if (on) wait_us(300);
}

static uint16_t set_resolution(uint16_t cpi) {
    const uint8_t step = cpi < 200 ? 1 : cpi > 3200 ? 16 : cpi / 200;
    write_reg(SPI_PAGE, 0xFF);
    write_reg(RES_STEP, step);
    write_reg(SPI_PAGE, 0x00);
    return step * 200;
}

bool pmw3610_start(uint16_t cpi) {
    write_reg(POWER_UP_RESET, 0x5A);
    wait_ms(10);
    // Both: lines that nothing drives read all ones
    if (read_reg(PROD_ID) != PMW3610_ID || read_reg(NOT_PROD_ID) != (uint8_t)~PMW3610_ID) return false;
    clock_on(true);
    write_reg(OBSERVATION1, 0x00);
    wait_ms(10);
    if ((read_reg(OBSERVATION1) & 0x0F) != 0x0F) return false; // it doesn't count frames
    for (uint8_t i = 0; i < 4; i++) read_reg(MOTION + i);
    write_reg(PERFORMANCE, PERFORMANCE_SET);
    performance = read_reg(PERFORMANCE); // not taken for granted: some sensors keep bits of their own there
    write_reg(RUN_DOWNSHIFT, 0x04);
    write_reg(REST1_RATE, 0x04);
    write_reg(REST1_DOWNSHIFT, 0x0F);
    set_resolution(cpi);
    clock_on(false);
    return true;
}

uint16_t pmw3610_set_cpi(uint16_t cpi) {
    clock_on(true);
    cpi = set_resolution(cpi);
    clock_on(false);
    return cpi;
}

static int16_t signed12(uint8_t high, uint8_t low) {
    return (int16_t)((high & 0x0F) << 12 | low << 4) / 16;
}

bool pmw3610_read(pmw3610_motion_t *m) {
    static uint8_t readings;
    uint8_t        b[7]; // MOTION, DELTA_X_L, DELTA_Y_L, DELTA_XY_H, SQUAL, SHUTTER high and low
    read_regs(BURST_READ, b, sizeof(b));
    bool there = false; // with the sensor gone, the pull-ups make every bit a one
    for (uint8_t i = 0; i < sizeof(b); i++) there |= b[i] != 0xFF;
    if (!there) return false;
    if (++readings >= CHECK_EVERY) {
        readings = 0;
        if (read_reg(PERFORMANCE) != performance) return false; // swapped, or reset by a spark
    }
    *m = (pmw3610_motion_t){.squal = b[4], .shutter = (uint16_t)b[5] << 8 | b[6]};
    if (b[0] & 0x80) {
        m->x = signed12(b[3] >> 4, b[1]);
        m->y = signed12(b[3], b[2]);
    }
    return true;
}

#endif // POINTING_DEVICE_ENABLE
