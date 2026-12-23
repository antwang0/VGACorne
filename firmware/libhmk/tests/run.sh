#!/bin/sh
# Host tests of libhmk's matrix.c and hid.c with detachable.patch (no hardware or ARM toolchain needed).
#   LIBHMK=/path/to/libhmk ./run.sh
# The repo's patch is always applied to the checkout's pristine HEAD files (not
# its working tree, which may carry the patch already, or edits to it).
set -e
here=$(cd "$(dirname "$0")" && pwd)
patch="$here/../detachable.patch"
: "${LIBHMK:?set LIBHMK to a libhmk checkout}"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
git -C "$LIBHMK" archive HEAD include src/matrix.c src/hid.c | tar -x -C "$out"
(cd "$out" && git apply --include='include/*' --include='src/matrix.c' --include='src/hid.c' "$patch") || {
    echo "detachable.patch does not apply to $LIBHMK HEAD"; exit 1; }
build() {
    cc -std=gnu11 -Wall -Wextra -Wno-unused-function -O1 "$@" -I"$here" -I"$out/include" \
        "$here/test_detachable.c" "$out/src/matrix.c" -o "$out/test_detachable"
}
build
"$out/test_detachable"
echo "--- with the sensor polarity flipped (MT9102ET)"
build -DTEST_SENSOR_RISES
"$out/test_detachable" > "$out/log" || { cat "$out/log"; exit 1; }
tail -1 "$out/log"
echo "--- the keyboard report"
cc -std=gnu11 -Wall -Wextra -Wno-unused-parameter -O1 -DCFG_TUSB_MCU=0 -DBOARD_USB_FS -I"$here/stubs" -I"$here" -I"$out/include" \
    "$here/test_hid.c" "$out/src/hid.c" -o "$out/test_hid"
"$out/test_hid"
