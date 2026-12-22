// Host test for status_led.c: reads the rhythms back as someone watching would.
// SPDX-License-Identifier: GPL-2.0-or-later
#include <stdio.h>
#include <string.h>

#include "status_led.h"

#define CHECK(cond, msg)                                    \
    do {                                                    \
        if (!(cond)) {                                      \
            printf("FAIL: %s (line %d)\n", msg, __LINE__);  \
            return 1;                                       \
        }                                                   \
        printf("ok   %s\n", msg);                           \
    } while (0)

static uint32_t now = 123456;

// Watch for `ms` and describe the light, one letter per change of it: how long it
// was lit (capitals) or dark: f/F under 100 ms, s/S to 300, l/L to 700, v/V longer.
// The first and last stretches are cut off by the watching, so they don't count.
static const char *watch(const status_led_state_t *state, int ms) {
    static char seen[512];
    int         n = 0, stretch = 0, changes = 0;
    bool        lit = status_led_lit(state, now);
    for (int i = 0; i < ms; i++, now++) {
        const bool on = status_led_lit(state, now);
        if (on != lit) {
            const char c = stretch < 100 ? 'f' : stretch < 300 ? 's' : stretch < 700 ? 'l' : 'v';
            if (changes++) seen[n++] = lit ? c - 'a' + 'A' : c;
            stretch = 0;
            lit     = on;
        }
        stretch++;
    }
    seen[n] = 0;
    return seen;
}

static bool repeats(const char *seen, const char *unit) { // from anywhere in the unit
    const size_t n = strlen(unit), len = strlen(seen);
    if (len < 2 * n) return false;
    for (size_t shift = 0; shift < n; shift++) {
        size_t i = 0;
        while (i < len && seen[i] == unit[(i + shift) % n]) i++;
        if (i == len) return true;
    }
    return false;
}

int main(void) {
    status_led_state_t s = {0};
    CHECK(!status_led_lit(&s, now) && !*watch(&s, 5000), "all well: dark");
    s.caps_lock = true;
    CHECK(status_led_lit(&s, now) && !*watch(&s, 5000), "caps lock: steady light");

    // Each state alone, then with caps lock on: the same rhythm, inverted.
    const char *const blinks[] = {"Sv", "SsSv", "SsSsSv", "SsSsSsSv", "SsSsSsSsSv"};
    const char *const gaps[]   = {"sV", "sSsV", "sSsSsV", "sSsSsSsV", "sSsSsSsSsV"};
    bool              ok = true, inverted = true;
    for (int code = 1; code <= 5; code++) {
        s = (status_led_state_t){.link_fault = code};
        ok &= repeats(watch(&s, 12000), blinks[code - 1]);
        s.caps_lock = true;
        inverted &= repeats(watch(&s, 12000), gaps[code - 1]);
    }
    CHECK(ok, "left half missing: one to five short blinks and a pause, by reason");
    CHECK(inverted, "with caps lock: as many gaps in the light");
    s = (status_led_state_t){.calibrating = true};
    CHECK(repeats(watch(&s, 3000), "Ff"), "calibrating: fast flicker");
    s = (status_led_state_t){.key_problem = true};
    CHECK(repeats(watch(&s, 9000), "Vv"), "a key's problem: slow, even blinking");

    // The most pressing one shows.
    s = (status_led_state_t){.calibrating = true, .link_fault = 2, .key_problem = true};
    CHECK(repeats(watch(&s, 3000), "Ff"), "calibrating comes before faults");
    s.calibrating = false;
    CHECK(repeats(watch(&s, 9000), "SsSv"), "a missing half comes before a key's problem");

    // Profile switches show once, whatever else is going on, then that returns.
    now += 1000;
    s = (status_led_state_t){0};
    status_led_profile(0, now);
    CHECK(!strcmp(watch(&s, 5000), "L"), "first profile: one long flash, then dark");
    status_led_profile(1, now);
    CHECK(!strcmp(watch(&s, 5000), "LlL"), "second profile: two long flashes, then dark");
    s = (status_led_state_t){.caps_lock = true};
    status_led_profile(1, now);
    CHECK(!strcmp(watch(&s, 5000), "lLl"), "second profile with caps lock: two long gaps, then lit");
    s  = (status_led_state_t){.link_fault = 3};
    ok = true;
    for (int phase = 0; phase < 2400; phase += 110) { // wherever the count is just then
        watch(&s, 2400 + 110);
        status_led_profile(1, now);
        ok &= !status_led_lit(&s, now) && strstr(watch(&s, 7000), "LlLlSsSsSv") != NULL;
    }
    CHECK(ok, "over a fault: the flashes, then its count from the first blink");
    ok = true;
    for (int phase = 0; phase < 2400; phase += 110) {
        s.calibrating = true;
        watch(&s, 2400 + 110);
        s.calibrating = false;
        ok &= status_led_lit(&s, now) && !strncmp(watch(&s, 5000), "sSsSv", 5);
    }
    CHECK(ok, "after calibrating: a count from the first blink too");

    // A changed count starts afresh instead of finishing the old one.
    s.link_fault = 5;
    watch(&s, 700);
    s.link_fault = 1;
    CHECK(repeats(watch(&s, 5000), "Sv"), "a new count starts from its first blink");
    // The clock wraps after 49 days: a flash asked for long ago doesn't come back.
    now = UINT32_MAX - 3000;
    s   = (status_led_state_t){0};
    status_led_profile(1, now);
    CHECK(!strcmp(watch(&s, 9000), "LlL"), "over the clock's wrap: still two flashes");

    printf("all passed\n");
    return 0;
}
