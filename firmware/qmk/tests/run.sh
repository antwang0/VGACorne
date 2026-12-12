#!/bin/sh
# Host test of the hall-effect matrix logic (no hardware or ARM toolchain needed).
set -e
here=$(cd "$(dirname "$0")" && pwd)
kb="$here/../keyboards/vgacorne"
out=$(mktemp -d)
cc -std=gnu11 -Wall -Wextra -O1 -I"$here/stubs" -I"$kb" \
    "$here/test_he_matrix.c" "$kb/he_matrix.c" -o "$out/test_he_matrix" -lm
"$out/test_he_matrix"
# The other sensor (DRV5055A3 <-> MT9102ET in circuits.py): readings mirrored, pulls swapped,
# and its filter and setting floors (as circuits.SENSOR would generate them).
mkdir "$out/kb" && cp "$kb"/*.c "$kb"/*.h "$out/kb/"  # a quoted include looks beside the .c first
if grep -q '^#define HE_INVERT_ADC 1' "$kb/he_wiring.h"; then
    echo "--- as the MT9102ET"; set -- 0 3 32 13
else
    echo "--- as the DRV5055A3"; set -- 1 2 19 6
fi
sed -i -e "s/^#define HE_INVERT_ADC .*/#define HE_INVERT_ADC $1/" -e "s/^#define HE_FILTER_SHIFT .*/#define HE_FILTER_SHIFT $2/" \
    -e "s/^#define HE_MIN_ACTUATION .*/#define HE_MIN_ACTUATION $3/" \
    -e "s/^#define HE_MIN_RT_SENSITIVITY .*/#define HE_MIN_RT_SENSITIVITY $4/" "$out/kb/he_wiring.h"
grep -q "^#define HE_FILTER_SHIFT $2" "$out/kb/he_wiring.h" || { echo "he_wiring.h has no HE_FILTER_SHIFT"; exit 1; }
cc -std=gnu11 -Wall -Wextra -O1 -I"$here/stubs" -I"$out/kb" \
    "$here/test_he_matrix.c" "$out/kb/he_matrix.c" -o "$out/test_he_matrix" -lm
"$out/test_he_matrix" > "$out/log" || { cat "$out/log"; exit 1; }
tail -1 "$out/log"
rm -rf "$out"
