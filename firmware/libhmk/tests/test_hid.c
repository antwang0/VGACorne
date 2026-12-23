// Host test of libhmk's hid.c with detachable.patch: what a host that only reads
// the first eight bytes of the keyboard report sees (a BIOS, some KVM switches).
// SPDX-License-Identifier: GPL-3.0-or-later
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "hid.h"
#include "keycodes.h"
#include "tusb.h"
#include "usb_descriptors.h"

static hid_nkro_kb_report_t sent;

// The letters' HID codes, for keycodes.c's table, which needs all of TinyUSB.
const uint16_t keycode_to_hid[256] = {
    [KC_A] = 0x04, [KC_B] = 0x05, [KC_C] = 0x06, [KC_D] = 0x07, [KC_E] = 0x08, [KC_F] = 0x09, [KC_G] = 0x0A, [KC_H] = 0x0B,
};

bool tud_hid_n_report(uint8_t instance, uint8_t report_id, const void *report, uint16_t len) {
    (void)report_id;
    if (instance == USB_ITF_KEYBOARD && len == sizeof(sent)) memcpy(&sent, report, len);
    return true;
}
bool tud_hid_n_ready(uint8_t instance) { return (void)instance, true; }
bool tud_suspended(void) { return false; }
bool tud_remote_wakeup(void) { return true; }
void tud_task(void) {}
void command_enqueue(const uint8_t *buf, uint16_t len) { (void)buf, (void)len; }

static int listed(uint8_t keycode) { // how often the six slots name it
    int n = 0;
    for (int i = 0; i < 6; i++) n += sent.keycodes[i] == keycode_to_hid[keycode];
    return n;
}
static int others(void) { // slots in use
    int n = 0;
    for (int i = 0; i < 6; i++) n += sent.keycodes[i] != 0;
    return n;
}
static bool in_bitmap(uint8_t keycode) {
    const uint16_t code = keycode_to_hid[keycode];
    return (sent.bitmap[code / 8] >> (code & 7)) & 1;
}
static void press(uint8_t keycode) { hid_keycode_add(keycode), hid_send_reports(); }
static void release(uint8_t keycode) { hid_keycode_remove(keycode), hid_send_reports(); }

#define CHECK(cond, msg)                                    \
    do {                                                    \
        if (!(cond)) {                                      \
            printf("FAIL: %s (line %d)\n", msg, __LINE__);  \
            return 1;                                       \
        }                                                   \
        printf("ok   %s\n", msg);                           \
    } while (0)

int main(void) {
    press(KC_A);
    CHECK(listed(KC_A) == 1 && in_bitmap(KC_A), "a key pressed is in both parts of the report");
    release(KC_A);
    CHECK(others() == 0 && !in_bitmap(KC_A), "and released, in neither");

    press(KC_A), press(KC_B), press(KC_C);
    release(KC_A);
    CHECK(listed(KC_A) == 0 && listed(KC_B) == 1 && listed(KC_C) == 1 && others() == 2, "the first of three released: the other two, once each");
    release(KC_C), release(KC_B);
    CHECK(others() == 0, "all released: no key left");

    // Any keys in any order, never more than six at once: both parts agree.
    bool held[8] = {false};
    int  down = 0, wrong = 0;
    for (int i = 0; i < 20000; i++) {
        const int k = rand() % 8;
        if (!held[k] && down == 6) continue;
        held[k] = !held[k];
        down += held[k] ? 1 : -1;
        held[k] ? press(KC_A + k) : release(KC_A + k);
        wrong += others() != down;
        for (int j = 0; j < 8; j++) wrong += listed(KC_A + j) != held[j] || in_bitmap(KC_A + j) != held[j];
    }
    CHECK(!wrong, "typing at random: the six slots always show the keys that are down");

    printf("all passed\n");
    return 0;
}
