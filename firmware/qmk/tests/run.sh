#!/bin/sh
# Host tests of the keyboard's own code (no hardware or ARM toolchain needed).
# "run.sh screens <file.png>" draws what the display shows instead (docs/img/display-screens.png),
# "run.sh screens <file.png> lying" what the one behind the trackpad does (docs/img/display-corner-screens.png).
set -e
here=$(cd "$(dirname "$0")" && pwd)
kb="$here/../keyboards/vgacorne"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
flags=

# build_run <keyboard dir> <test> <sources...>
build_run() {
    dir=$1 name=$2 srcs=; shift 2
    for f; do srcs="$srcs $dir/$f"; done
    # shellcheck disable=SC2086
    cc -std=gnu11 -Wall -Wextra -O1 -DQMK_KEYBOARD_H='"quantum.h"' -DPOINTING_DEVICE_ENABLE $flags \
        -I"$here/stubs" -I"$dir" "$here/$name.c" $srcs -o "$out/$name" -lm
    # shellcheck disable=SC2086
    "$out/$name" $args
}

args=
if [ "$1" = screens ]; then
    args="$out/screens.pgm $3"
    build_run "$kb" test_display trackpad_thread.c pmw3610.c display.c screen.c
    python3 - "$out/screens.pgm" "$2" <<'EOF'
import struct, sys, zlib
words = open(sys.argv[1]).read().split()
w, h, dots, n = int(words[1]), int(words[2]), [int(v) for v in words[4:]], 3  # each dot n x n pixels
rows = [b"\0" + b"".join(bytes([(16, 128, 240)[v]]) * n for v in dots[y * w:(y + 1) * w]) for y in range(h) for _ in range(n)]
chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
open(sys.argv[2], "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w * n, h * n, 8, 0, 0, 0, 0))
                              + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))
EOF
    exit
fi

echo "--- hall-effect matrix"; build_run "$kb" test_he_matrix he_matrix.c
echo "--- settings and profiles"; build_run "$kb" test_he_config he_config.c he_matrix.c status_led.c
echo "--- status LED"; build_run "$kb" test_status_led status_led.c
echo "--- trackpad thread, another pad"; build_run "$kb" test_trackpad_thread trackpad_thread.c
echo "--- trackpad thread, the Azoteq"; flags=-DPOINTING_DEVICE_DRIVER_azoteq_iqs5xx
build_run "$kb" test_trackpad_thread trackpad_thread.c
echo "--- trackball module"; build_run "$kb" test_trackball trackpad_thread.c pmw3610.c display.c screen.c
echo "--- display"; build_run "$kb" test_display trackpad_thread.c pmw3610.c display.c screen.c; flags=
echo "--- display behind the trackpad"; build_run "$kb" test_corner corner.c screen.c

# The other sensor (DRV5055A3 <-> MT9102ET in circuits.py): readings mirrored,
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
for t in "test_he_matrix he_matrix.c" "test_he_config he_config.c he_matrix.c status_led.c"; do
    # shellcheck disable=SC2086
    build_run "$out/kb" $t > "$out/log" || { cat "$out/log"; exit 1; }
    tail -1 "$out/log"
done
