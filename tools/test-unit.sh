#!/bin/sh
# Dextend | Developed by Overev
# Mandatory host gate. All generated programs and run state live in a fresh directory.
set -eu
src=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
cd "$tmp"
unset DEXTEND_OEM_TEST_ROOT DEXTEND_SERVICE_BUILD DEXTEND_LEGACY_IMG_DIR PYTHONOPTIMIZE
export PYTHONDONTWRITEBYTECODE=1
python3 "$src/tests/run_units.py"
for source in "$src"/tests/unit/*.c; do
    name=$(basename "$source" .c)
    cc -std=gnu11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined \
        -fno-sanitize-recover=all "$source" -o "$tmp/$name"
    mkdir "$tmp/$name-state"
    if ! (cd "$tmp/$name-state" && "$tmp/$name") >"$tmp/$name.log" 2>&1; then
        cat "$tmp/$name.log" >&2
        exit 1
    fi
    echo "PASS: $name"
done
cc -Os -Wall -Wextra -Werror "$src/src/native/bluetooth-autoconnect.c" -o "$tmp/bluetooth-autoconnect"
YAMAHA_BT_CONTROL_CMD="$tmp/bluetooth-autoconnect" python3 "$src/tests/test_bluetooth_autoconnect.py"
if ! node --test --test-reporter=tap "$src"/tests/unit/*.test.cjs >"$tmp/panel.tap"; then
    cat "$tmp/panel.tap" >&2
    exit 1
fi
cat "$tmp/panel.tap"
awk '/^# tests / { tests = $3 } /^# pass / { passed = $3 }
     END { exit !(tests > 0 && tests == passed) }' "$tmp/panel.tap"
sh "$src/src/aoa/test.sh"
