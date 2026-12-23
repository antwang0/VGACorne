// Copyright 2026 VGACorne contributors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Hall-effect analog matrix (QMK custom matrix "lite").
//
// Each scan step sets the three mux select lines -- switching all six 8:1 muxes
// at once, three on this half and three on the other half over the VGA cable --
// waits for the outputs to settle, then converts every ADC input in one ADC
// sequence. Eight steps read the whole keyboard. Matrix row = ADC input,
// column = mux channel (see he_wiring.h, generated from the schematics).
//
// Per key: the median of the last three samples (one bad sample can't press a
// key), an exponential filter, a rest value learned once the key has been still
// for HE_CALIBRATION_MS and then tracked while the key is up and none of its half
// is held, a bottom-out value learned from presses that agree, a log-curve map to
// 0..255 of travel, and then a fixed actuation point or rapid trigger, each key
// with settings of its own.
//
// One mux channel of the other half carries a rotary encoder instead of a key:
// its two contacts summed into one of four levels. The scan keeps that reading,
// and QMK's quadrature driver reads the contacts back through
// encoder_quadrature_read_pin() below.
//
// While the computer sleeps the sensors, which draw 2 to 6 mA each, are off but for a
// few milliseconds at a time to see whether a key is down: see "Sleep" below.

#include "quantum.h"
#include "he_matrix.h"
#include "he_wiring.h"

#ifndef HE_SETTLE_US
#    define HE_SETTLE_US 10 // after changing the selects; the buffered cable path settles in ~1 us
#endif
#ifndef HE_CALIBRATION_MS
#    define HE_CALIBRATION_MS 500
#endif
#ifndef HE_CALIBRATION_NOISE
// A key counts as still while its filtered reading stays within this many
// counts. Any key on an input moving further restarts that input's calibration,
// so a key pressed or released meanwhile (or a hot-plug transient) can't be
// taken for its rest value.
#    define HE_CALIBRATION_NOISE 24
#endif
#ifndef HE_CALIBRATION_MAX_MS
// An input whose keys never keep still (typing straight through start-up, a
// noisy line) calibrates anyway after this long, from the least pressed
// readings; rest tracking then corrects any key that was held.
#    define HE_CALIBRATION_MAX_MS 3000
#endif
#ifndef HE_ADC_SAMPLE
// Sampling time per input, in ADC clocks (22.5 MHz: 112 is 5 us). The ADC's
// sampling capacitor arrives holding the previous input's level and pulls this
// one's 4.7 nF towards it, a step the sensor makes good through its 1 k
// (4.7 us): at 56 clocks under half of it was gone when sampling ended.
#    define HE_ADC_SAMPLE ADC_SAMPLE_112
#endif
#ifndef HE_FILTER_SHIFT
// Filter weight 1/4 per scan. One scan is ~0.34 ms (8 x (settle + 6 conversions
// of 5.5 us)), so the time constant is ~1.4 ms: enough to smooth sensor noise
// without adding noticeable latency (1/16 would be ~5 ms). he_wiring.h sets it
// for the fitted sensor.
#    define HE_FILTER_SHIFT 2
#endif
// Fractional bits of the filter's accumulator (4095 << 4 still fits 16 bits),
// so the filtered value settles on the reading instead of up to 3 counts short.
#define HE_FILTER_FRAC 4
#ifndef HE_DEAD_SPREAD
// The other half is taken as silent when, on each of its inputs, all eight mux
// channels read within this many ADC counts of each other: nothing there is
// switching. That is a half with the cable in but no power (its supply switch
// tripped, a broken +5 V wire), where the pull resistors alone set the inputs
// and every key would read pressed or released together. Working sensors rest
// tens of counts apart, and the encoder's level is far from any key's.
#    define HE_DEAD_SPREAD 24
#endif
#ifndef HE_SAME_SPREAD
// Two mux channels reading within this many counts of each other may be one and
// the same: see select_stuck() and check_lines().
#    define HE_SAME_SPREAD 8
#endif
#ifndef HE_SAG_MIN
// When most keys on every input of the other half read this many counts deeper
// than rest at once, up to HE_SAG_MAX, its supply sagged: see sagging(). The
// least that presses a key at the default actuation point is about 80; more than
// 300 its supply supervisor catches, which lets go of the detect line.
#    define HE_SAG_MIN 40
#endif
#ifndef HE_SAG_MAX
#    define HE_SAG_MAX 300
#endif
#ifndef HE_LINK_DEBOUNCE_MS
// The cable-detect line and the checks of the other half's readings must hold
// for this long before it counts as gone (or back). Until then a glitch only
// freezes its keys as they are: no recalibration, no release and re-press of a
// held key.
#    define HE_LINK_DEBOUNCE_MS 3
#endif
#ifndef HE_BOTTOM_EPSILON
#    define HE_BOTTOM_EPSILON 5 // ADC counts of noise ignored when learning bottom-out
#endif
#ifndef HE_BOTTOM_SCANS
// Bottom-out is extended only after a key has read past it for this many scans
// in a row (~3 ms): a keystroke bottoms out for tens of milliseconds, a glitch
// doesn't.
#    define HE_BOTTOM_SCANS 8
#endif
#ifndef HE_BOTTOM_STEADY
// Counts: see track(). Below HE_BOTTOM_EPSILON, so the tail of a supply step
// can't be learned either.
#    define HE_BOTTOM_STEADY 4
#endif
#ifndef HE_COMMON_SHIFT
// When most keys on an ADC input read more than this many counts off their
// rest values in the same direction, the input moved, not the keys (a supply
// sag or step): bottom-out learning and fast rest tracking pause on that input.
// One input's keys span three columns, so a hand presses at most three of them.
#    define HE_COMMON_SHIFT 12
#endif
#ifndef HE_REST_BAND
// Rest tracking on keys that are up. Within this many counts of rest the value
// drifts (warm-up, temperature, a steel desk): follow it one count every
// HE_REST_TRACK_MS. A reading further than this on the released side of rest
// for HE_LIFT_SCANS in a row means rest is wrong (the key was held while it
// calibrated): close a sixteenth of the gap per scan. Pressed further than
// this: leave rest alone. All of this waits while a key beside it may be held,
// see HE_HELD.
#    define HE_REST_BAND 8
#endif
#ifndef HE_REST_TRACK_MS
#    define HE_REST_TRACK_MS 250
#endif
#ifndef HE_LIFT_SCANS
#    define HE_LIFT_SCANS 16 // ~5 ms: a glitch passes, a released key stays released
#endif
#ifndef HE_HELD
// Rest tracking waits while another key of the same half is this far down
// (distance units, 1 mm): its magnet pulls at the readings beside it, towards
// less pressed. Rest values that followed would be wrong once it is up again.
#    define HE_HELD 64
#endif
#ifndef HE_PULL_MAX
// More counts than held neighbours can pull (three of the strongest switches:
// about 26 by calculation). Rest is wrong by at least the difference, so correct
// that much at once all the same.
#    define HE_PULL_MAX 64
#endif
#ifndef HE_HYSTERESIS
#    define HE_HYSTERESIS 8 // distance units between press and release points
#endif
#ifndef HE_ODD_REST
// A key whose rest value is this many counts from the middle one of all the keys
// is reported as a problem (never held back). At rest the switches' magnets put
// 7-16 mT on the sensors, 130-300 counts, which a missing one leaves out and a
// reversed one doubles; good keys should differ by a standard deviation of about
// 30. Both are estimates (docs/sensors.md): raise this if sound keys are reported.
#    define HE_ODD_REST 120
#endif
#ifndef HE_STEADY_TICKS
// A key that was still moving when its calibration ran out of time counts as
// unsteady until it has read within HE_REST_BAND of rest at this many ticks of
// HE_REST_TRACK_MS in a row (2 s).
#    define HE_STEADY_TICKS 8
#endif
#ifndef HE_RELEASE_DEADZONE
#    define HE_RELEASE_DEADZONE 4 // continuous rapid trigger: "fully up" below this
#endif

#ifndef HE_WAKE_CALLS
// Asleep, QMK asks for a scan every 17 ms; look at the keys on every nth of those.
// At 3 a look comes every 55 ms and takes 4.4 of them, so a key held down for 60 ms
// can't be missed, and the sensors are on for a twelfth of the time.
#    define HE_WAKE_CALLS 3
#endif
#ifndef HE_POWER_UP_MS
// From switching the sensors on to readings that hold: 0.2 ms for the enable line's
// RC, 0.55 ms (typical) for the regulator to start and 0.33 ms for the sensors. On the
// other half, whose supply switch takes up to 1.8 ms first, about 3.2 ms.
#    define HE_POWER_UP_MS 2
#endif
#ifndef HE_POWER_UP_REMOTE_MS
#    define HE_POWER_UP_REMOTE_MS 4
#endif
#ifndef HE_WAKE_DISTANCE
// How far down a key wakes the computer (1.5 mm). Its own actuation point may be
// shallow enough for a bumped desk.
#    define HE_WAKE_DISTANCE 96
#endif
#ifndef HE_DET_LATE_MS
// The other half's supply supervisor holds the cable-detect line off for this long
// (at most 560 ms) after its power comes on. After a sleep that says nothing about
// the cable; until then its readings alone tell whether the half is there.
#    define HE_DET_LATE_MS 600
#endif

#define ADC_MAX 4095
// No sensor's output gets closer to a supply rail than this many counts.
#define HE_RAIL_MARGIN 150
#define HE_CHANNELS (1 << HE_SELECT_COUNT)

_Static_assert(HE_INPUT_COUNT == MATRIX_ROWS, "matrix rows must be the ADC inputs");
_Static_assert(HE_CHANNELS == MATRIX_COLS, "matrix columns must be the mux channels");
_Static_assert(((uint32_t)ADC_MAX << HE_FILTER_FRAC) <= UINT16_MAX, "filter accumulator overflows");

enum { KEY_IDLE, KEY_DOWN, KEY_UP };

typedef struct {
    uint16_t acc;     // filter accumulator: value << HE_FILTER_FRAC
    uint16_t value;   // filtered reading
    uint16_t rest;
    uint16_t bottom;
    uint16_t lo, hi;  // calibration: least and most pressed value in the current window
    uint16_t last[2]; // the two previous samples, for the median
    uint8_t  distance;
    uint8_t  extremum; // rapid trigger: deepest/shallowest point since the last change
    uint8_t  state;
    uint8_t  deep;     // scans in a row past bottom-out
    uint8_t  lifted;   // scans in a row well on the released side of rest
    uint8_t  unsteady; // ticks near rest still to go, see HE_STEADY_TICKS
} he_key_t;

typedef struct {
    bool     calibrating;
    bool     fresh;  // the window (re)starts at the next readings
    uint16_t window; // when the keys were last seen moving
    uint16_t began;  // when this calibration began
} he_input_t;

static const pin_t   select_pins[HE_SELECT_COUNT] = HE_SELECT_PINS;
static const pin_t   adc_pins[HE_INPUT_COUNT]     = HE_ADC_PINS;
static const uint8_t adc_channels[HE_INPUT_COUNT] = HE_ADC_CHANNELS;
static const uint8_t used_mask[HE_INPUT_COUNT]    = HE_USED_MASK;
static const uint8_t distance_lut[HE_LUT_SIZE]    = HE_DISTANCE_LUT;

static he_key_t      keys[HE_INPUT_COUNT][HE_CHANNELS];
static he_input_t    inputs[HE_INPUT_COUNT];
static uint8_t       spans[HE_INPUT_COUNT][HE_CHANNELS]; // bottom-out, HE_SPAN_UNIT counts, 0 = not learned
static uint8_t       deepest[HE_INPUT_COUNT][HE_CHANNELS][HE_SPAN_PRESSES]; // presses past that, deepest first
static he_settings_t settings[HE_INPUT_COUNT][HE_CHANNELS] = {
    [0 ... HE_INPUT_COUNT - 1] = {[0 ... HE_CHANNELS - 1] = HE_DEFAULT_SETTINGS},
};
static uint16_t      last_track; // rest tracking's slow tick

static bool         asleep;            // the sensors are off, but for a look at the keys now and then
static uint8_t      wake_calls;        // scans asked for since the last look
static matrix_row_t up[HE_INPUT_COUNT]; // keys seen up since: only those can wake the computer
static bool         det_late;          // just woken: the cable-detect line isn't to be believed yet
static uint16_t     woken_at;

// The other half. `connected` changes only once `link_ok` (cable in and
// answering sensibly) has held for HE_LINK_DEBOUNCE_MS; while the two disagree
// its keys are frozen. `link_fault` says why it was last dropped.
static he_link_t link_fault       = HE_LINK_OK;
static bool      remote_connected = true;
static bool      link_ok          = true;
static bool      link_frozen      = false;
static uint16_t  link_since;
static he_link_t last_fault = HE_LINK_OK; // the last scan's, and since when it has been the same
static uint16_t  fault_since;

static ADCConfig          adc_config;
static ADCConversionGroup adc_group;
static adcsample_t        samples[HE_CHANNELS][HE_INPUT_COUNT]; // one scan

#ifdef HE_ENCODER_INPUT
static const uint16_t encoder_levels[4] = HE_ENCODER_LEVELS;
// Contact state (A | B << 1, 1 = open): both open, as with the cable out. A new
// state counts only once two scans in a row decode it: between two levels the
// node's RC ramp can pass through a third level's band, and a scan landing
// there would otherwise read as a step backwards.
static uint8_t encoder_state     = 3;
static uint8_t encoder_candidate = 3;
static void    encoder_update(adcsample_t sample);
#endif

// ---------------------------------------------------------------------------
// Hardware
// ---------------------------------------------------------------------------

static void adc_group_init(void) {
    adc_group = (ADCConversionGroup){
        .circular     = false,
        .num_channels = HE_INPUT_COUNT,
        .cr2          = ADC_CR2_SWSTART,
        .sqr1         = ADC_SQR1_NUM_CH(HE_INPUT_COUNT),
    };
    for (uint8_t i = 0; i < HE_INPUT_COUNT; i++) {
        const uint32_t ch = adc_channels[i];
        if (ch < 10) {
            adc_group.smpr2 |= HE_ADC_SAMPLE << (3 * ch);
        } else {
            adc_group.smpr1 |= HE_ADC_SAMPLE << (3 * (ch - 10));
        }
        if (i < 6) {
            adc_group.sqr3 |= ch << (5 * i);
        } else if (i < 12) {
            adc_group.sqr2 |= ch << (5 * (i - 6));
        } else {
            adc_group.sqr1 |= ch << (5 * (i - 12));
        }
    }
}

static void select_channel(uint8_t channel) {
    for (uint8_t b = 0; b < HE_SELECT_COUNT; b++) {
        gpio_write_pin(select_pins[b], (channel >> b) & 1);
    }
}

static inline uint16_t oriented(adcsample_t sample) {
#if HE_INVERT_ADC
    return ADC_MAX - sample;
#else
    return sample;
#endif
}

static bool is_remote(uint8_t input) {
    return (HE_REMOTE_INPUTS >> input) & 1;
}

static bool is_used(uint8_t input, uint8_t channel) {
    return (used_mask[input] >> channel) & 1;
}

// ---------------------------------------------------------------------------
// Filtering
// ---------------------------------------------------------------------------

static inline uint16_t median3(uint16_t a, uint16_t b, uint16_t c) {
    return MAX(MIN(a, b), MIN(MAX(a, b), c));
}

static void filter(he_key_t *k, uint16_t sample) {
    const uint16_t m = median3(k->last[0], k->last[1], sample);
    k->last[1]       = k->last[0];
    k->last[0]       = sample;
    k->acc           = (uint16_t)(k->acc - (k->acc >> HE_FILTER_SHIFT) + (((uint32_t)m << HE_FILTER_FRAC) >> HE_FILTER_SHIFT));
    k->value         = (uint16_t)((k->acc + (1u << (HE_FILTER_FRAC - 1))) >> HE_FILTER_FRAC);
}

// ---------------------------------------------------------------------------
// Calibration, rest tracking and bottom-out
// ---------------------------------------------------------------------------

// Where a key bottoms out, by what its presses so far agree on.
static uint16_t known_bottom(uint8_t in, uint8_t ch) {
    return MIN(keys[in][ch].rest + MAX(HE_INITIAL_BOTTOM_OUT, spans[in][ch] * HE_SPAN_UNIT), ADC_MAX);
}

void he_recalibrate(uint8_t input_mask) {
    const uint16_t now = timer_read();
    for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) {
        if (!((input_mask >> in) & 1)) continue;
        inputs[in] = (he_input_t){.calibrating = true, .fresh = true, .window = now, .began = now};
        for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
            keys[in][ch].state    = KEY_IDLE;
            keys[in][ch].distance = 0;
            keys[in][ch].deep     = 0;
            keys[in][ch].lifted   = 0;
            keys[in][ch].unsteady = 0;
        }
    }
}

// One scan of a calibrating input. Its window restarts whenever a key moves;
// once every key has been still for HE_CALIBRATION_MS, each key's rest is its
// filtered reading. A key held still the whole time calibrates as if at rest,
// and rest tracking walks it back once it is released.
static void calibrate(uint8_t in) {
    he_input_t *c     = &inputs[in];
    bool        still = !c->fresh;
    for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
        if (!is_used(in, ch)) continue;
        he_key_t *k = &keys[in][ch];
        k->lo       = MIN(k->lo, k->value);
        k->hi       = MAX(k->hi, k->value);
        if (k->hi - k->lo > HE_CALIBRATION_NOISE) {
            still       = false;
            k->unsteady = HE_STEADY_TICKS;
        }
    }
    if (!still) {
        for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
            keys[in][ch].lo = keys[in][ch].hi = keys[in][ch].value;
        }
        c->fresh  = false;
        c->window = timer_read();
    }
    const bool settled = timer_elapsed(c->window) >= HE_CALIBRATION_MS;
    if (!settled && timer_elapsed(c->began) < HE_CALIBRATION_MAX_MS) return;
    for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
        if (!is_used(in, ch)) continue;
        he_key_t *k = &keys[in][ch];
        k->rest     = settled ? k->value : k->lo;
        k->bottom   = known_bottom(in, ch);
        if (settled) k->unsteady = 0;
    }
    c->calibrating = false;
}

// Move a key's rest value, and its bottom-out with it: drift shifts the whole
// reading, not the span.
static void move_rest(he_key_t *k, int16_t step) {
    k->rest   = (uint16_t)(k->rest + step);
    k->bottom = (uint16_t)MIN(k->bottom + step, ADC_MAX);
}

// A key is up again: if it went deeper than it was known to go, note how deep.
// Its span becomes what HE_SPAN_PRESSES presses have reached; one alone counts
// only for as long as it lasts.
static void note_press(uint8_t in, uint8_t ch) {
    he_key_t *k = &keys[in][ch];
    if (k->bottom <= known_bottom(in, ch)) return;
    uint8_t *top  = deepest[in][ch];
    uint8_t  span = (uint8_t)MIN((k->bottom - k->rest) / HE_SPAN_UNIT, UINT8_MAX);
    for (uint8_t i = 0; i < HE_SPAN_PRESSES; i++) {
        if (span <= top[i]) continue;
        const uint8_t next = top[i];
        top[i]             = span;
        span               = next;
    }
    spans[in][ch] = MAX(spans[in][ch], top[HE_SPAN_PRESSES - 1]);
    k->bottom     = known_bottom(in, ch);
}

// Is a key of this half held well down, by the last scan?
static bool any_held(bool remote) {
    for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) {
        if (is_remote(in) != remote) continue;
        for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
            if (is_used(in, ch) && keys[in][ch].distance >= HE_HELD) return true;
        }
    }
    return false;
}

// How far most of this input's keys read from rest: the lower and upper middle
// of their offsets (value - rest, counts), sorted.
static void input_offsets(uint8_t in, int16_t *low, int16_t *high) {
    int16_t d[HE_CHANNELS];
    uint8_t n = 0;
    for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
        if (!is_used(in, ch)) continue;
        const int16_t v = (int16_t)keys[in][ch].value - (int16_t)keys[in][ch].rest;
        uint8_t       i = n++;
        for (; i > 0 && d[i - 1] > v; i--) d[i] = d[i - 1];
        d[i] = v;
    }
    *low  = n ? d[(n - 1) / 2] : 0;
    *high = n ? d[n / 2] : 0;
}

// One scan of a calibrated input, before its keys are judged. `held`: a key on its
// half is down.
static void track(uint8_t in, bool tick, bool held) {
    int16_t low, high;
    input_offsets(in, &low, &high);
    // The input as a whole moved: most of its keys are off rest the same way.
    const bool shifted = low > HE_COMMON_SHIFT || high < -HE_COMMON_SHIFT;
    // Bottom-out learning pauses as soon as most keys read deeper than rest
    // at all: a supply step shows on every key, the one at the bottom included.
    const bool learn = low <= HE_BOTTOM_STEADY;

    for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
        if (!is_used(in, ch)) continue;
        he_key_t *k = &keys[in][ch];

        // Bottom-out: once a key has read past it for HE_BOTTOM_SCANS, follow it
        // down for as long as the key stays there.
        if (!learn || k->value + HE_BOTTOM_EPSILON < k->bottom) {
            k->deep = 0;
        } else if (k->deep >= HE_BOTTOM_SCANS) {
            k->bottom = MAX(k->bottom, k->value);
        } else if (k->value >= k->bottom + HE_BOTTOM_EPSILON) {
            if (++k->deep >= HE_BOTTOM_SCANS) k->bottom = k->value;
        } else {
            k->deep = 0;
        }

        const int16_t d = (int16_t)k->value - (int16_t)k->rest;
        if (tick && k->unsteady) {
            k->unsteady = d >= -HE_REST_BAND && d <= HE_REST_BAND ? k->unsteady - 1 : HE_STEADY_TICKS;
        }
        if (k->state == KEY_DOWN) {
            k->lifted = 0;
            continue;
        }
        if (d <= HE_REST_BAND) note_press(in, ch);
        if (held && !shifted && d >= -HE_PULL_MAX) {
            k->lifted = 0;
            continue;
        }
        if (d < -HE_REST_BAND && !shifted) {
            if (k->lifted < HE_LIFT_SCANS) {
                k->lifted++;
            } else {
                move_rest(k, -MAX(1, -d / 16));
            }
            continue;
        }
        k->lifted = 0;
        if (tick && d != 0 && (shifted || d <= HE_REST_BAND)) move_rest(k, d > 0 ? 1 : -1);
    }
}

// ---------------------------------------------------------------------------
// Key logic
// ---------------------------------------------------------------------------

static uint8_t travel(const he_key_t *k, uint16_t value) {
    if (value <= k->rest || k->bottom <= k->rest) return 0;
    if (value >= k->bottom) return HE_FULL_TRAVEL;
    const uint32_t index = (uint32_t)(value - k->rest) * (HE_LUT_SIZE - 1) / (k->bottom - k->rest);
    return MIN(distance_lut[index], HE_FULL_TRAVEL);
}

// Where a key pressed at `act` releases: HE_HYSTERESIS above it, or halfway up
// for actuation points too shallow to leave that much room.
static uint8_t release_point(uint8_t act) {
    return act > 2 * HE_HYSTERESIS ? act - HE_HYSTERESIS : act / 2;
}

static bool actuate(he_key_t *k, const he_settings_t *s) {
    const uint8_t d   = k->distance;
    const uint8_t act = s->actuation;

    if (!(s->flags & HE_FLAG_RAPID_TRIGGER)) {
        // Both this and `extremum` matter when the settings change under a held key
        // (a profile switch): one that rapid trigger had released stays released
        // until it is up, and one that is down starts rapid trigger from here.
        if (k->state != KEY_IDLE) {
            if (d < release_point(act)) k->state = KEY_IDLE;
        } else if (d >= act) {
            k->state = KEY_DOWN;
        }
        k->extremum = d;
        return k->state == KEY_DOWN;
    }

    // Rapid trigger: once past the actuation point, any upward movement of
    // rt_release releases and any downward movement of rt_sensitivity presses.
    // The key is fully reset above the release point (or near the top in
    // continuous mode).
    const uint8_t down  = s->rt_sensitivity;
    const uint8_t up    = s->rt_release ? s->rt_release : down;
    const uint8_t reset = (s->flags & HE_FLAG_RT_CONTINUOUS) ? HE_RELEASE_DEADZONE : release_point(act);
    switch (k->state) {
        case KEY_IDLE:
            if (d >= act) {
                k->state    = KEY_DOWN;
                k->extremum = d;
            }
            break;
        case KEY_DOWN:
            if (d < reset) {
                k->state = KEY_IDLE;
            } else if (d > k->extremum) {
                k->extremum = d;
            } else if (k->extremum - d >= up) {
                k->state    = KEY_UP;
                k->extremum = d;
            }
            break;
        case KEY_UP:
            if (d < reset) {
                k->state = KEY_IDLE;
            } else if (d < k->extremum) {
                k->extremum = d;
            } else if (d - k->extremum >= down) {
                k->state    = KEY_DOWN;
                k->extremum = d;
            }
            break;
    }
    return k->state == KEY_DOWN;
}

// ---------------------------------------------------------------------------
// The other half
// ---------------------------------------------------------------------------

static bool cable_in(void) {
    if (det_late && timer_elapsed(woken_at) < HE_DET_LATE_MS) return true;
    det_late = false;
#ifdef HE_DET_PIN
    return !gpio_read_pin(HE_DET_PIN);
#else
    return true;
#endif
}

static uint16_t apart(uint16_t a, uint16_t b) {
    return a > b ? a - b : b - a;
}

// The scan just read, line by line. A line on which nothing changes with the
// selects, or that sits at a rail throughout, isn't carrying its mux: a broken or
// shorted wire. If none of them switch by HE_DEAD_SPREAD the whole half is silent.
static he_link_t check_lines(void) {
    bool silent = true, dead = false;
    for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) {
        if (!is_remote(in)) continue;
        adcsample_t lo = samples[0][in], hi = lo;
        for (uint8_t ch = 1; ch < HE_CHANNELS; ch++) {
            lo = MIN(lo, samples[ch][in]);
            hi = MAX(hi, samples[ch][in]);
        }
        silent &= hi - lo <= HE_DEAD_SPREAD;
        dead |= hi - lo <= HE_SAME_SPREAD || hi < HE_RAIL_MARGIN || lo > ADC_MAX - HE_RAIL_MARGIN;
    }
    return silent ? HE_LINK_SILENT : dead ? HE_LINK_LINE : HE_LINK_OK;
}

// A select line that doesn't switch over there makes every mux read one channel
// twice, so that one keystroke presses two keys. Then the channels that differ
// only in that bit read the same, in pairs, on all the muxes; working sensors
// rest tens of counts apart. Two pairs may differ: a key can move between its
// two readings.
static bool select_stuck(void) {
    for (uint8_t b = 0; b < HE_SELECT_COUNT; b++) {
        uint8_t pairs = 0, same = 0;
        for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) {
            if (!is_remote(in)) continue;
            for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
                if ((ch >> b) & 1) continue;
                pairs++;
                same += apart(samples[ch][in], samples[ch | (1 << b)][in]) <= HE_SAME_SPREAD;
            }
        }
        if (same + 2 >= pairs) return true;
    }
    return false;
}

// The sensors are ratiometric and the ADC's reference is this half's supply, so
// a sag of the other half's moves all of its keys together. Real presses can't
// look like that: it takes most keys of all its inputs, part-way down at once.
static bool sagging(void) {
    for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) {
        if (!is_remote(in)) continue;
        if (inputs[in].calibrating) return false; // no rest values to compare with
        uint8_t used = 0, deeper = 0;
        for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
            if (!is_used(in, ch)) continue;
            const int16_t d = (int16_t)oriented(samples[ch][in]) - (int16_t)keys[in][ch].rest;
            used++;
            deeper += d >= HE_SAG_MIN && d <= HE_SAG_MAX;
        }
        if (2 * deeper <= used) return false;
    }
    return true;
}

// What is wrong with the other half, from the scan just read.
static he_link_t check_readings(void) {
    const he_link_t lines = check_lines();
    if (lines != HE_LINK_OK) return lines;
    if (select_stuck()) return HE_LINK_SELECT;
    if (sagging()) return HE_LINK_SAG;
    return HE_LINK_OK;
}

static he_link_t check_link(void) {
    if (HE_REMOTE_INPUTS == 0) return HE_LINK_OK;
    return cable_in() ? check_readings() : HE_LINK_NO_CABLE;
}

static void update_link(void) {
    const he_link_t fault = check_link();
    const bool      ok    = fault == HE_LINK_OK;
    if (ok != link_ok) {
        link_ok    = ok;
        link_since = timer_read();
    }
    link_frozen = ok != remote_connected;
    if (link_frozen && timer_elapsed(link_since) >= HE_LINK_DEBOUNCE_MS) {
        remote_connected = ok;
        link_frozen      = false;
        if (!ok) link_fault = fault;
        // Gone: hold the other half released. Back: learn fresh rest values,
        // since the cable path shifts them slightly.
        he_recalibrate(HE_REMOTE_INPUTS);
    }
    if (fault != last_fault) {
        last_fault  = fault;
        fault_since = timer_read();
    } else if (!ok && !remote_connected && timer_elapsed(fault_since) >= HE_LINK_DEBOUNCE_MS) {
        link_fault = fault; // still gone, perhaps for another reason: the cable went in, but no power came
    }
}

static void read_all(void) {
    for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
        select_channel(ch);
        wait_us(HE_SETTLE_US);
        adcConvert(&ADCD1, &adc_group, samples[ch], 1);
    }
}

// ---------------------------------------------------------------------------
// Sleep
// ---------------------------------------------------------------------------

// While the computer sleeps, QMK calls suspend_power_down_kb() and then the scan
// every 17 ms, and wakes the computer when a scan finds a key down. The sensors
// go off at the first of those calls and come on for a few milliseconds at every
// HE_WAKE_CALLS'th scan. That one reading per key is held against the rest value
// from before; the filters and calibration stand still, so waking needs none.

#ifdef HE_SENSOR_POWER_PIN
static void sensor_power(bool on) {
    // The muxes must not be fed through their select lines while they are off.
    if (!on) select_channel(0);
    gpio_write_pin(HE_SENSOR_POWER_PIN, on);
    gpio_set_pin_output(HE_SENSOR_POWER_PIN);
}

// The pin is SWDIO: with a debugger on it, leave it alone and the sensors on.
static bool debugger_attached(void) {
    return CoreDebug->DHCSR & CoreDebug_DHCSR_C_DEBUGEN_Msk;
}

void he_sleep(void) {
    // Keys can only be judged with a rest value: finish calibrating first.
    if (asleep || he_calibrating() || debugger_attached()) return;
    for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) {
        up[in] = 0;
        for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
            // The filters start from rest on waking, wherever the key is now: one held
            // as the sleep began and let go of meanwhile must not come back as a press.
            he_key_t *k = &keys[in][ch];
            k->last[0] = k->last[1] = k->value = k->rest;
            k->acc                             = (uint16_t)(k->rest << HE_FILTER_FRAC);
        }
    }
    wake_calls = 0;
    asleep     = true;
    sensor_power(false);
}

void he_wake(void) {
    if (!asleep) return;
    sensor_power(true);
    wait_ms(HE_POWER_UP_REMOTE_MS);
    palSetLineMode(HE_SENSOR_POWER_PIN, PAL_MODE_ALTERNATE(0) | PAL_STM32_PUPDR_PULLUP); // SWDIO again
    asleep   = false;
    det_late = remote_connected;
    woken_at = last_track = link_since = fault_since = timer_read();
}

// One reading of every key that has a rest value: which are down?
static bool keys_down(matrix_row_t down[]) {
    read_all();
    const bool remote = remote_connected && check_readings() == HE_LINK_OK;
    bool       any    = false;
    for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) {
        down[in] = 0;
        if (is_remote(in) && !remote) continue;
        for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
            if (!is_used(in, ch)) continue;
            const matrix_row_t bit = (matrix_row_t)1 << ch;
            if (travel(&keys[in][ch], oriented(samples[ch][in])) >= HE_WAKE_DISTANCE) {
                down[in] |= bit;
            } else {
                up[in] |= bit;
            }
        }
        // Something that lies on a key all along (a closed lid) doesn't keep waking it.
        down[in] &= up[in];
        any |= down[in] != 0;
    }
    return any;
}

// The scan while asleep: a key shows as down only in the look that finds it so.
static bool scan_asleep(matrix_row_t current_matrix[]) {
    matrix_row_t down[HE_INPUT_COUNT] = {0};
    if (++wake_calls >= HE_WAKE_CALLS) {
        wake_calls = 0;
        sensor_power(true);
        const uint8_t settle = remote_connected ? HE_POWER_UP_REMOTE_MS : HE_POWER_UP_MS;
        wait_ms(settle);
        if (keys_down(down)) {
            // Look again later before waking the computer: a supply that was slow to
            // come up moves every reading.
            matrix_row_t again[HE_INPUT_COUNT];
            wait_ms(settle);
            keys_down(again);
            for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) down[in] &= again[in];
        }
        sensor_power(false);
    }
    const bool changed = memcmp(current_matrix, down, sizeof(down)) != 0;
    memcpy(current_matrix, down, sizeof(down));
    return changed;
}
#else
void        he_sleep(void) {}
void        he_wake(void) {}
static bool scan_asleep(matrix_row_t current_matrix[]) { (void)current_matrix; return false; }
#endif

// ---------------------------------------------------------------------------
// QMK custom matrix
// ---------------------------------------------------------------------------

void matrix_init_custom(void) {
    for (uint8_t b = 0; b < HE_SELECT_COUNT; b++) {
        gpio_set_pin_output(select_pins[b]);
        gpio_write_pin_low(select_pins[b]);
    }
    for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) {
        palSetLineMode(adc_pins[in], PAL_MODE_INPUT_ANALOG);
    }
#ifdef HE_DET_PIN
    gpio_set_pin_input(HE_DET_PIN); // pulled up on the main PCB
#endif
    remote_connected = link_ok = cable_in();
    link_since                 = timer_read();
    last_track                 = timer_read();
    adc_group_init();
    adcStart(&ADCD1, &adc_config);
    he_recalibrate(0xFF);
}

bool matrix_scan_custom(matrix_row_t current_matrix[]) {
    if (asleep) return scan_asleep(current_matrix);
    bool changed = false;
    // Read everything first: whether the other half is there shows in the
    // whole scan, and has to be known before any of its keys is judged.
    read_all();
    update_link();
    const bool tick = timer_elapsed(last_track) >= HE_REST_TRACK_MS;
    if (tick) last_track = timer_read();
    const bool held[2] = {any_held(false), any_held(true)};

    for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) {
        const bool remote = is_remote(in);
        if (remote && link_frozen) continue; // a glitch, or not yet debounced: hold as is
        const bool present = !remote || remote_connected;
        if (present) {
            for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
#ifdef HE_ENCODER_INPUT
                if (in == HE_ENCODER_INPUT && ch == HE_ENCODER_CHANNEL) encoder_update(samples[ch][in]);
#endif
                if (is_used(in, ch)) filter(&keys[in][ch], oriented(samples[ch][in]));
            }
            if (inputs[in].calibrating) {
                calibrate(in);
            } else {
                track(in, tick, held[remote]);
            }
        }
#ifdef HE_ENCODER_INPUT
        else if (in == HE_ENCODER_INPUT) {
            encoder_update(ADC_MAX); // cable out: both contacts read open
        }
#endif

        for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
            if (!is_used(in, ch)) continue;
            he_key_t *k       = &keys[in][ch];
            bool      pressed = false;
            if (present && !inputs[in].calibrating) {
                k->distance = travel(k, k->value);
                pressed     = actuate(k, &settings[in][ch]);
            }
            const matrix_row_t bit = (matrix_row_t)1 << ch;
            const matrix_row_t row = current_matrix[in];
            const matrix_row_t now = pressed ? (row | bit) : (row & ~bit);
            if (now != row) {
                current_matrix[in] = now;
                changed            = true;
            }
        }
    }
    return changed;
}

// ---------------------------------------------------------------------------
// Rotary encoder
// ---------------------------------------------------------------------------

#ifdef HE_ENCODER_INPUT
// Contact state (A | B << 1, 1 = open) whose level is nearest the reading.
static uint8_t encoder_decode(adcsample_t sample) {
    uint8_t  best = 3;
    uint16_t err  = UINT16_MAX;
    for (uint8_t s = 0; s < 4; s++) {
        const uint16_t e = sample > encoder_levels[s] ? sample - encoder_levels[s] : encoder_levels[s] - sample;
        if (e < err) {
            err  = e;
            best = s;
        }
    }
    return best;
}

static void encoder_update(adcsample_t sample) {
    const uint8_t s = encoder_decode(sample);
    if (s == encoder_candidate) encoder_state = s;
    encoder_candidate = s;
}

// QMK's quadrature encoder driver (ENCODER_ENABLE, no ENCODER_A_PINS) calls this
// for each contact instead of reading GPIOs.
uint8_t encoder_quadrature_read_pin(uint8_t index, bool pad_b) {
    (void)index;
    return (encoder_state >> (pad_b ? 1 : 0)) & 1;
}
#endif

// ---------------------------------------------------------------------------
// Settings and accessors
// ---------------------------------------------------------------------------

static uint8_t clamp(uint8_t v, uint8_t lo, uint8_t hi) {
    return v < lo ? lo : v > hi ? hi : v;
}

he_settings_t he_get_key_settings(uint8_t row, uint8_t col) {
    return settings[row][col];
}

void he_set_key_settings(uint8_t row, uint8_t col, const he_settings_t *s) {
    // No state reset: held keys (e.g. the layer keys used to reach the HE
    // keycodes) simply meet the new thresholds on the next scan.
    settings[row][col] = (he_settings_t){
        .actuation      = clamp(s->actuation, HE_MIN_ACTUATION, HE_MAX_ACTUATION),
        .rt_sensitivity = clamp(s->rt_sensitivity, HE_MIN_RT_SENSITIVITY, HE_MAX_RT_SENSITIVITY),
        .rt_release     = s->rt_release ? clamp(s->rt_release, HE_MIN_RT_SENSITIVITY, HE_MAX_RT_SENSITIVITY) : 0,
        .flags          = s->flags & (HE_FLAG_RAPID_TRIGGER | HE_FLAG_RT_CONTINUOUS),
    };
}

void he_set_settings(const he_settings_t *s) {
    for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) {
        for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) he_set_key_settings(in, ch, s);
    }
}

void he_set_spans(const uint8_t saved[]) {
    memcpy(spans, saved, sizeof(spans));
}

void he_get_spans(uint8_t learned[]) {
    memcpy(learned, spans, sizeof(spans));
}

void he_forget_spans(void) {
    memset(spans, 0, sizeof(spans));
    memset(deepest, 0, sizeof(deepest));
}

bool he_remote_connected(void) {
    return remote_connected;
}

he_link_t he_link_fault(void) {
    return link_fault;
}

// Has a rest value, so it can be judged.
static bool is_calibrated(uint8_t in, uint8_t ch) {
    return is_used(in, ch) && !inputs[in].calibrating && (!is_remote(in) || remote_connected);
}

bool he_calibrating(void) {
    for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) {
        if (inputs[in].calibrating && (!is_remote(in) || remote_connected)) return true;
    }
    return false;
}

// The middle one of the calibrated keys' rest values. Few of them can be wrong at
// once, so it says what a rest value should be.
static uint16_t middle_rest(void) {
    uint16_t sorted[HE_INPUT_COUNT * HE_CHANNELS];
    uint8_t  n = 0;
    for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) {
        for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) {
            if (!is_calibrated(in, ch)) continue;
            const uint16_t rest = keys[in][ch].rest;
            uint8_t        i    = n++;
            for (; i > 0 && sorted[i - 1] > rest; i--) sorted[i] = sorted[i - 1];
            sorted[i] = rest;
        }
    }
    return n ? sorted[n / 2] : 0;
}

static he_key_problem_t key_problem(uint8_t in, uint8_t ch, uint16_t middle) {
    if (!is_calibrated(in, ch)) return HE_KEY_OK;
    const he_key_t *k = &keys[in][ch];
    if (k->rest < HE_RAIL_MARGIN || k->rest > ADC_MAX - HE_RAIL_MARGIN) return HE_KEY_RAIL;
    if (apart(k->rest, middle) > HE_ODD_REST) return HE_KEY_ODD_REST;
    return k->unsteady ? HE_KEY_UNSTEADY : HE_KEY_OK;
}

uint8_t he_problem_count(void) {
    const uint16_t middle = middle_rest();
    uint8_t        n      = 0;
    for (uint8_t in = 0; in < HE_INPUT_COUNT; in++) {
        for (uint8_t ch = 0; ch < HE_CHANNELS; ch++) n += key_problem(in, ch, middle) != HE_KEY_OK;
    }
    return n;
}

bool he_key_info(uint8_t row, uint8_t col, he_key_info_t *out) {
    if (row >= HE_INPUT_COUNT || col >= HE_CHANNELS || !is_used(row, col)) return false;
    const he_key_t *k = &keys[row][col];
    *out = (he_key_info_t){k->value, k->rest, k->bottom, k->distance, inputs[row].calibrating, key_problem(row, col, middle_rest())};
    return true;
}
