#!/bin/sh
# Dextend | Developed by Overev
# Copyright (c) 2026 Overev | https://overev.com/

# Called from the runtime directory after a daemon start or controller reset.
set -eu
. ./debug-log.sh
expected_pid=$1
factory=$(cat /etc/bluetooth/eir_info 2>/dev/null) || { debug 'RECOVERY BLUETOOTH factory EIR unavailable'; exit 1; }

# Extract the UUIDs at AD field boundaries. Reject truncated fields and bad padding.
uuids() {
    LC_ALL=C awk -v hex="$1" 'BEGIN {
        hex=toupper(hex); digits="0123456789ABCDEF"
        if (!length(hex) || length(hex)>480 || length(hex)%2 || hex ~ /[^0-9A-F]/) exit 1
        for (i=1; i<=length(hex); i=end) {
            size=16*(index(digits,substr(hex,i,1))-1)+index(digits,substr(hex,i+1,1))-1
            if (!size) { if (substr(hex,i) ~ /[^0]/) exit 1; break }
            end=i+2+2*size
            if (end>length(hex)+1) exit 1
            type=substr(hex,i+2,2)
            if (type=="06" || type=="07") {
                if ((size-1)%16) exit 1
                for (j=i+4; j<end; j+=32) print substr(hex,j,32)
            }
        }
    }'
}
required=$(uuids "$factory") && [ -n "$required" ] || { debug 'RECOVERY BLUETOOTH invalid factory EIR'; exit 1; }
read_eir() {
    reply=$(timeout 3 hcitool cmd 03 0051) || return 1
    printf '%s\n' "$reply" | awk '/^> HCI Event:/ {bytes=""; next}
        /^  / {for (i=1;i<=NF;i++) bytes=bytes toupper($i)}
        END {if (length(bytes)!=490 || substr(bytes,3,6)!="510C00") exit 1
             print substr(bytes,9)}'
}
has_required() {
    present=$(uuids "$1") || return 1
    for uuid in $required; do
        printf '%s\n' "$present" | grep -Fxq "$uuid" || return 1
    done
}
recover() (
    flock -w 8 9 || return 1
    [ "$(pidof bluetoothDaemon || :)" = "$expected_pid" ] || return 1
    packet=$(read_eir) || return 1
    data=$(printf '%s' "$packet" | cut -c3-)
    has_required "$data" && return 0
    # The factory file omits trailing padding. Preserve the controller's FEC byte.
    bytes=$(LC_ALL=C awk -v hex="$factory" 'BEGIN {
        for (i=1;i<=480;i+=2) printf "%s ", i<=length(hex) ? substr(hex,i,2) : "00"
    }')
    [ "$(pidof bluetoothDaemon || :)" = "$expected_pid" ] || return 1
    timeout 3 hcitool cmd 03 0052 "$(printf '%s' "$packet" | cut -c1-2)" $bytes >/dev/null || return 1
    packet=$(read_eir) && has_required "$(printf '%s' "$packet" | cut -c3-)" || return 1
    debug 'RECOVERY BLUETOOTH factory EIR restored'
) 9>radio-eir.lock
if [ "${2:-}" = pairing ]; then
    recover || { debug 'RECOVERY BLUETOOTH pairing EIR verification failed'; exit 1; }
    exit 0
fi
# OEM registration can overwrite a correct initial EIR several seconds after launch.
settled=0
for delay in 10 10 5; do
    sleep "$delay"
    [ "$(pidof bluetoothDaemon || :)" = "$expected_pid" ] || exit 0
    if recover; then
        [ "$settled" = 0 ] || exit 0
    fi
    settled=1
done
debug 'RECOVERY BLUETOOTH factory EIR verification failed'
exit 1
