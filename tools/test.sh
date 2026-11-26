#!/bin/sh
# Dextend | Developed by Overev
# Copyright (c) 2026 Overev | https://overev.com/

set -eu
src=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
sh "$src/tools/test-unit.sh"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cc -O2 -std=c11 -Wall -Wextra -Werror -DDEXTEND_CARD_TEST "$src/src/native/probe.c" -o "$tmp/bridge"
export YAMAHA_PROBE_CMD="$tmp/bridge"
python3 "$src/tools/build-waiting.py" "$tmp/waiting" >/dev/null
export YAMAHA_WAITING_FRAME="$tmp/waiting/waiting.h264"
YAMAHA_PROBE_SAMPLE="$YAMAHA_WAITING_FRAME" python3 "$src/tests/test_probe.py"
python3 "$src/tests/test_live.py"
python3 "$src/tests/test_android_auto.py"
python3 "$src/tests/test_auto_phone.py"
python3 "$src/tests/test_recovery.py"
mkdir "$tmp/card"
cc -O2 -std=c11 -Wall -Wextra -Werror -DDEXTEND_CARD_TEST "$src/src/native/card-paint.c" -o "$tmp/card/card-paint"
cp "$src/src/assets/card.font" "$src/src/assets/card.yuv" "$tmp/card/"
cp -R "$src/src/assets/locales" "$tmp/card/card-locales"
cp -R "$src/src/assets/headings" "$tmp/card/card-headings"
export CARD_TEST_ASSETS="$tmp/card"
python3 "$src/tests/test_card_transport.py"
cc -O2 -std=c11 -Wall -Wextra -Werror "$src/tests/fixtures/pairing_bridge.c" -o "$tmp/pairing-bridge"
YAMAHA_PROBE_CMD="$tmp/pairing-bridge" python3 "$src/tests/test_pairing_card.py"
python3 "$src/tests/test_card_codec.py"
python3 "$src/tests/test_receiver_native.py"
python3 "$src/tests/test_usb_logging.py"
python3 "$src/tests/test_updater.py"
python3 "$src/tests/test_usb_packages.py"
python3 "$src/tests/test_diagnostic_usb.py"
python3 "$src/tests/test_service.py"
python3 "$src/tests/test_service_recovery.py"
python3 "$src/tests/test_diagnostics.py"
for file in "$src"/src/runtime/*.sh "$src"/packaging/*.in "$src"/tools/*.sh "$src"/src/usb/*.sh "$src"/src/diagnostics/runtime/*.sh; do sh -n "$file"; done
