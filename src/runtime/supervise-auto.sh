#!/bin/sh
# Dextend | Developed by Overev
# Copyright (c) 2026 Overev | https://overev.com/

# Switch phone receivers while keeping the CCU bridge alive.
set -eu
cd /tmp/yamaha-sdl
. ./debug-log.sh
child= mode= selected= retry=0 next_listen=0 bt_pid= pid=
candidate=0 last_peer= peer= service= deadline=0 negotiating=0 was_ready=0 next_slot=0
last_cp= last_aa= incoming_cp= incoming_aa= grant= generation=0
wireless_owner= directed_peer= directed_until=0
handover_due=0 last_woken=
acl_before=skip profile_grace=0 pairing_until=0
# Only the owner of the phone queue publishes its decisions. All files live in RAM.
card_name= card_profile=AUTO card_count=-1 card_index=0 card_registry=0
card_error=0 card_earliest=0 card_radio_error=0 card_radio_due=0 card_silent=0
publish_card() {
    [ -n "${DEXTEND_CARD_DIR:-}" ] || return 0
    state=idle due=0 code=0
    if [ "${was_ready:-0}" = 1 ]; then
        state=image
    elif [ -n "${usb:-}" ]; then
        state=usb
        if [ "$usb" = carplay ] && [ -f card-wired ] && read -r wired_due wired_code <card-wired; then
            due=$wired_due state=wired
            if [ "$wired_code" = 303 ]; then state=failure code=303; fi
        fi
    elif [ "${pairing_busy:-0}" = 1 ]; then
        state=pair due=$incoming_until
    elif [ -n "$peer" ]; then
        state=dial due=$deadline
        [ "$slot_label" != incoming ] || state=incoming
        if [ "$negotiating" = 1 ]; then state=negotiate; fi
        if [ "$profile_grace" = 1 ]; then state=channel; fi
        if [ "$handover_due" -gt 0 ]; then
            state=wifi
            [ "$handover_due" -ge "$due" ] || due=$handover_due
        fi
    elif [ "$pairing_until" -gt "$now" ]; then
        state=pair due=$pairing_until
        if [ "$card_radio_error" = 102 ]; then state=failure due=0 code=102; fi
    elif [ "$card_radio_error" -ne 0 ]; then
        state=failure code=$card_radio_error due=$card_radio_due
    elif [ -z "$child" ] && [ "$retry" -gt "$now" ]; then
        state=receiver due=$retry
        [ "${card_geometry:-0}" = 0 ] || state=geometry
    elif [ "$card_registry" = 2 ]; then
        state=failure code=101
    elif [ "$card_count" = 0 ]; then
        state=empty
    elif [ "$card_error" -ne 0 ]; then
        state=failure code=$card_error due=$card_earliest
        if [ "$card_silent" = 1 ] && [ "$card_count" -gt 1 ]; then state=silent code=0; fi
    elif [ "$card_count" -lt 0 ]; then
        state=start
        if [ "$next_slot" -gt "$now" ] && [ -n "${pid:-}" ] && [ -n "$child" ]; then state=first due=$next_slot; fi
    fi
    if [ -z "${usb:-}" ] && [ -f card-radio ] && read -r radio_due radio_code <card-radio &&
        [ "$radio_due" -ge "$now" ] && [ "$was_ready" = 0 ]; then
        state=failure code=$radio_code due=$radio_due
    elif [ "$service" = IAP2 ] && [ -f iap2-wifi-request ] && [ ! -f iap2-wifi-active ] &&
        [ -f iap2-wifi-retry ] && read -r wifi_due <iap2-wifi-retry && [ "$wifi_due" -gt "$now" ]; then
        state=wifi_retry due=$wifi_due code=0
    fi
    sys=$card_profile name=$card_name idx=$card_index
    case "$state" in
        dial|incoming|channel|wifi|wifi_retry|negotiate) sys=$service ;;
        image) if [ -n "${usb:-}" ]; then
                     name="Telefon przez USB" idx=0
                     case "$usb" in carplay) sys=IAP2 ;; *) sys=AAP ;; esac
                 elif [ -n "$service" ]; then sys=$service; fi ;;
        usb|wired) name= idx=0
             case "$usb" in carplay) sys=IAP2 ;; *) sys=AAP ;; esac ;;
        failure) if [ "$code" -lt 110 ]; then name= idx=0 sys=NONE
                 elif [ "$code" = 303 ]; then name="Telefon przez USB" idx=0 sys=IAP2; fi ;;
        *) name= idx=0 sys=NONE ;;
    esac
    read -r beat rest </proc/uptime || return 0
    (umask 077; printf '%s %s %s %s %s %s %s\n%s\n' "${beat%%.*}" "$state" "$sys" "$due" "$idx" "$card_count" "$code" "$name" >card-state.new &&
        mv -f card-state.new card-state) || :
}
mkdir -p carplay-wakeup || true
stop_receiver() {
    if [ -n "$child" ]; then
        kill -TERM "-$child" 2>/dev/null || true
        sleep 1
        kill -KILL "-$child" 2>/dev/null || true
        wait "$child" 2>/dev/null || true
        child=
    fi
    killall -KILL AppleCarPlay ARMiPhoneIAP2 ARMAndroidAuto 2>/dev/null || true
}
trap stop_receiver EXIT
trap 'exit 0' INT TERM
rfcomm_peer() {
    link=$(readlink "$1" 2>/dev/null || true)
    case "$link" in /dev/rfcomm[0-9]*) ;; *) return 1 ;; esac
    node=${link#/dev/}
    case "$node" in *[!a-z0-9]*) return 1 ;; esac
    value=$(cat "/sys/class/tty/$node/address" 2>/dev/null || true)
    [ "${#value}" = 17 ] || return 1
    case "$value" in *[!0-9a-fA-F:]*) return 1 ;; esac
    printf '%s\n' "$value" | tr a-f A-F
}
# A removed bond can leave its old profile node visible. A new bond
# authorizes that address again, including when the phone pairs a second time.
forgotten_peer() {
    [ -n "$1" ] && [ -f "forgotten-$1" ] || return 1
    if ./phone-policy --candidates | grep -q "^$1 "; then
        rm -f "forgotten-$1"
        return 1
    fi
    return 0
}
usb_kind() {
    [ "$(cat /sys/class/android_usb/android0/state 2>/dev/null || true)" != CONFIGURED ] || {
        echo carplay
        return
    }
    android=0
    for d in /sys/bus/usb/devices/1-*; do
        [ -f "$d/idVendor" ] || continue
        vendor=$(cat "$d/idVendor")
        product=$(cat "$d/idProduct")
        [ "$vendor" != 05ac ] || {
            echo carplay
            return
        }
        case "$vendor:$product" in 18d1:2d0[0-5]) android=1 ;; esac
        # MTP or ADB identifies a phone interface. Network adapters are ignored.
        for i in "$d"/*/bInterfaceClass; do
            [ -f "$i" ] || continue
            case "$(cat "$i")" in
                06) android=1 ;;
                ff) [ "$(cat "${i%/*}/bInterfaceSubClass" 2>/dev/null || true)" != 42 ] || android=1 ;;
            esac
        done
    done
    [ "$android" = 0 ] || echo aa-usb
}
# Select the active projection path from USB state and saved preferences.
select_mode() {
    stop_receiver
    rm -f priority-iap2-started
    mode=$1
    selected=$2
    rm -f phone-selected phone-state phone-restart phone-trigger iap2-wifi-request iap2-wifi-active \
        wireless-attempt wireless-retry wireless-acl-at wireless-good-since wireless-backoff
    printf '%s\n' "$mode" >phone-selection.new
    [ "$mode" != aa-wireless ] || printf '%s\n' "$selected" >>phone-selection.new
    mv phone-selection.new phone-selection
    retry=0
    debug "STAGE AUTO_SELECT platform=$mode"
}
# The CarPlay worker also listens for incoming iAP2. Publish its permitted
# peer before starting a slot so a stale link cannot steal another turn.
allow_carplay() {
    printf '%s\n' "$1" >priority-carplay.new
    mv -f priority-carplay.new priority-carplay
}
clear_slot() {
    peer= service= negotiating=0 deadline=0 grant= profile_grace=0
    allow_carplay pending
}
start_slot() {
    if [ -n "${DEXTEND_CARD_DIR:-}" ]; then
        if ./phone-policy --card-candidates >phone-candidates.new; then card_registry=1
        else card_registry=2; fi
    else
        ./phone-policy --candidates >phone-candidates.new || return 0
    fi
    card_earliest=0
    # Append live peers missing from the OEM service cache.
    for entry in "$cp_peer IAP2" "$aa_peer AAP"; do
        case "$entry" in ' '*) continue ;; esac
        # One turn per handset, even if it exposes both profiles.
        grep -q "^${entry% *} " phone-candidates.new || printf '%s\n' "$entry" >>phone-candidates.new
    done
    total=$(wc -l <phone-candidates.new)
    card_count=$total
    if ! cmp -s phone-candidates.new phone-candidates; then
        card_error=0 card_silent=0
        card_missed=" "
        mv -f phone-candidates.new phone-candidates
        # Keep our place if a later candidate appeared or disappeared.
        candidate=$(awk -v addr="$last_peer" '$1==addr {print NR; exit}' phone-candidates)
        candidate=${candidate:-0}
    fi
    [ "$total" -gt 0 ] && [ ! -f manual-pairing ] && [ "$now" -ge "$pairing_until" ] || { allow_carplay any; return 0; }
    checked=0
    index=$candidate
    while [ "$checked" -lt "$total" ]; do
        index=$((index % total + 1))
        checked=$((checked + 1))
        pair=$(sed -n "${index}p" phone-candidates)
        address=${pair% *}
        next_profile=
        if [ -f "priority-retry-$address" ] &&
            read -r failures until_time next_profile <"priority-retry-$address" && [ "$now" -lt "$until_time" ]; then
            if [ "$card_earliest" = 0 ] || [ "$until_time" -lt "$card_earliest" ]; then card_earliest=$until_time; fi
            [ "$until_time" -ge "$next_slot" ] || next_slot=$until_time
            continue
        fi
        candidate=$index
        last_peer=$address
        profile=${pair##* }
        if [ "$profile" = AUTO ]; then
            if [ "$address" = "$cp_peer" ]; then profile=IAP2
            elif [ "$address" = "$aa_peer" ]; then profile=AAP; fi
        fi
        begin_slot "$address" "$profile" "$candidate"
        debug "priority_attempt candidate=$candidate total=$total service=$service"
        break
    done
    [ -n "$peer" ] || return 0
    if { [ "$service" = IAP2 ] && [ "$peer" = "$cp_peer" ]; } ||
        { [ "$service" = AAP ] && [ "$peer" = "$aa_peer" ]; }; then
        return 0
    fi
    # Known iPhones use OEM discovery. For an unknown bond, the requested
    # profile is only a probe; the channel that opens selects the receiver.
    profile=AUTO
    case "$service" in
        AAP) profile=AAP ;;
        AUTO) case "$next_profile" in
            AAP|IAP2) profile=$next_profile; debug "priority_probe candidate=$candidate profile=$profile" ;;
        esac ;;
    esac
    acl_before=$(peer_acl_handle) || acl_before=skip
    rm -f outgoing-auth-failed
    directed_peer=$peer directed_until=$deadline
    if timeout 8 ./bluetooth-autoconnect --connect "$peer" "$profile" >/dev/null 2>&1; then
        debug "bluetooth_connect_accepted service=$service"
    else
        rc=$?
        debug "bluetooth_connect_failed service=$service exit=$rc"
        # If the method was sent but its reply was lost, keep listening
        # for this phone until the original deadline.
        case "$rc" in 2|3|4|5) finish_slot request_failed ;; esac
    fi
}
begin_slot() {
    peer=$1 service=$2 slot_label=$3 negotiating=0 handover_due=0
    acl_before=skip profile_grace=0
    generation=$((generation + 1))
    grant="$peer $$-$generation"
    if [ "$service" = IAP2 ]; then allow_carplay "$grant"; else allow_carplay pending; fi
    deadline=$((now + 10))
    next_slot=$deadline
    card_error=0 card_silent=0 card_radio_error=0 card_profile=$service
    case "$3" in incoming) card_index=0 ;; *) card_index=$3 ;; esac
    if [ -n "${DEXTEND_CARD_DIR:-}" ]; then
        card_name=$(./phone-policy --card-name "$peer") || card_name=
        publish_card
    fi
}
peer_acl_handle() {
    links=$(timeout 3 hcitool con 2>/dev/null) || return 1
    printf '%s\n' "$links" | awk -v peer="${1:-$peer}" '$2=="ACL" && toupper($3)==peer {
        print ($4=="handle" && $5 ~ /^[0-9]+$/) ? $5 : "present"; exit
    }'
}
extend_profile_slot() {
    case "$service" in AAP|IAP2|AUTO) ;; *) return 1 ;; esac
    [ "$negotiating" = 0 ] && [ "$profile_grace" = 0 ] &&
        [ "$acl_before" != skip ] && [ "$now" -lt "$((deadline + 10))" ] || return 1
    acl_now=$(peer_acl_handle) || return 1
    [ -n "$acl_now" ] && [ "$acl_now" != "$acl_before" ] || return 1
    # A fresh Bluetooth link to this phone can precede its CarPlay or Android Auto channel.
    profile_grace=1
    deadline=$((deadline + 10))
    debug "priority_waiting_for_profile candidate=$slot_label seconds=10"
}
slot_link_present() {
    case "$service" in
        AAP) [ "$peer" = "$aa_peer" ] ;;
        IAP2) [ "$peer" = "$cp_peer" ] || [ -f iap2-wifi-request ] || [ -f iap2-wifi-active ] ;;
        *) return 1 ;;
    esac
}
retry_delay() {
    case "$1" in
        1) echo 5 ;; 2) echo 10 ;; 3) echo 15 ;; 4|5) echo 20 ;; *) echo 30 ;;
    esac
}
# Cooldowns apply only to scheduled calls. Incoming RFCOMM bypasses the queue.
defer_phone() {
    [ -n "$1" ] || return 0
    printf '%s %s AUTO\n' "$3" "$((now + $2))" >priority-retry.new
    mv -f priority-retry.new "priority-retry-$1"
}
delay_retry() {
    failures=0
    if [ -f "priority-retry-$peer" ]; then read -r failures unused <"priority-retry-$peer" || failures=0; fi
    [ "$failures" -ge 6 ] || failures=$((failures + 1))
    delay=$(retry_delay "$failures")
    next_profile=AUTO
    case "$service:$profile" in
        AUTO:AUTO) next_profile=AAP ;;
        AUTO:AAP) next_profile=IAP2 ;;
    esac
    printf '%s %s %s\n' "$failures" "$((now + delay))" "$next_profile" >priority-retry.new
    mv -f priority-retry.new "priority-retry-$peer"
    debug "priority_backoff service=$service failures=$failures seconds=$delay"
}
finish_slot() {
    if [ "$(cat phone-state 2>/dev/null || true)" = ready ] && [ -n "$child" ]; then
        rm -f "priority-retry-$peer"
        was_ready=1
        return 0
    fi
    case "$1" in
        timeout) if [ "$negotiating" = 1 ]; then card_error=202; else card_error=201; fi ;;
        request_failed) case "${rc:-}" in 3) card_error=111 ;; 4) card_error=112 ;; 5) card_error=113 ;; *) card_error=110 ;; esac ;;
        iap2_exit) if [ "$handover_due" -gt 0 ]; then card_error=211; else card_error=212; fi ;;
        receiver_exit) card_error=301 ;;
        receiver_failed) case "$(cat phone-restart 2>/dev/null || :)" in
            keyframe_timeout) card_error=401 ;; wireless_video_unresponsive) card_error=402 ;;
            unsupported_h264_configuration) card_error=403 ;; *) card_error=302 ;; esac ;;
        *) card_error=900 ;;
    esac
    card_profile=$service
    if [ -n "${DEXTEND_CARD_DIR:-}" ]; then
        debug "card_error dx=DX-$card_error reason=$1 attempt=$generation"
    fi
    delay_retry
    if [ "$card_count" = 1 ]; then card_earliest=$((now + delay)); else card_earliest=0; fi
    next_slot=$now
    debug "priority_finished candidate=$slot_label service=$service reason=$1"
    allow_carplay pending
    # Release only the failed peer so the next phone can connect.
    acl_now=unknown
    if [ "$1" != request_failed ]; then
        acl_now=$(peer_acl_handle) || acl_now=unknown
        if [ -n "$acl_now" ] && [ "$acl_now" != unknown ]; then
            timeout 3 hcitool dc "$peer" >/dev/null 2>&1 || true
        fi
    fi
    if [ "$card_error" = 201 ] && [ "$profile_grace" = 0 ] &&
        [ -z "${cp_peer:-}${aa_peer:-}" ] && [ "$slot_label" != incoming ] &&
        [ "$acl_now" = "" ]; then
        case "${card_missed:- }" in *" $peer "*) ;; *) card_missed="${card_missed:- }$peer " ;; esac
        missed=0
        for item in $card_missed; do missed=$((missed+1)); done
        if [ "$missed" = "$card_count" ]; then card_silent=1; card_missed=" "; fi
    else card_missed=" "; fi
    if [ "$mode" = aa-wireless ] || [ "$negotiating" = 1 ]; then select_mode carplay ''; fi
    clear_slot
}
# Read the advertised name without holding the phone control lock. Only the verified
# default unlocks the named pairing instruction; other names need no further probes.
card_read_radio_name() {
    local_name=$(timeout 2 hciconfig hci0 name 2>/dev/null |
        sed -n "s/^[[:space:]]*Name: '\(.*\)'[[:space:]]*$/\1/p")
    case "$local_name" in
        '') return ;;
        Dextend) label=Dextend ;;
        *[!a-zA-Z0-9._+-]*) label=other ;;
        *) label=$local_name ;;
    esac
    (umask 077; printf '%s\n' "$label" >card-bluetooth-name.new &&
        mv -f card-bluetooth-name.new card-bluetooth-name)
}
verify_aap() {
    [ -n "$pid" ] && [ "$now" -ge "$aap_due" ] || return 0
    aap_due=$((now + 5))
    if timeout 2 ./bluetooth-autoconnect --aap-sdp; then
        [ "$aap_ready" = 1 ] || debug 'bluetooth_aap_ready'
        aap_ready=1
        aap_due=$((now + 120)) aap_missing=0 aap_restarts=0
        return 0
    else
        [ "$?" = 1 ] || { aap_missing=0; return 0; }
    fi
    aap_ready=0 aap_missing=$((aap_missing + 1))
    [ "$aap_missing" -ge 2 ] || return 0
    if [ "$aap_restarts" -ge 2 ]; then
        debug 'bluetooth_aap_unavailable'
        aap_due=$((now + 60))
        return 0
    fi
    # Leave an active or incoming session alone, including Wi-Fi handover.
    [ -z "$peer$(usb_kind)" ] && [ "$was_ready" = 0 ] &&
        [ "$(cat phone-state 2>/dev/null || :)" != ready ] &&
        [ ! -e /tmp/rfcomm_AAP ] && [ ! -e /tmp/rfcomm_IAP2 ] &&
        [ ! -f iap2-wifi-request ] && [ ! -f iap2-wifi-active ] &&
        [ ! -f manual-pairing ] || return 0
    for marker in pairing-until incoming-pair-until; do
        if [ -f "$marker" ] && read -r until <"$marker" &&
            [ "$now" -lt "$until" ] 2>/dev/null; then return 0; fi
    done
    # Recovery is only safe if the replacement will inherit our RAM override.
    awk '$4 ~ /^\/yamaha-sdl\/android-mode-/ && $5 == "/etc/android_work_mode" {found=1}
         END {exit !found}' /proc/self/mountinfo || return 0
    case "$(readlink "/proc/$pid/exe" 2>/dev/null || :)" in
        /usr/sbin/bluetoothDaemon) ;;
        /tmp/bin/bluetoothDaemon) cmp -s /tmp/bin/bluetoothDaemon /usr/sbin/bluetoothDaemon || return 0 ;;
        *) return 0 ;;
    esac
    links=$(timeout 2 hcitool con) || return 0
    [ "$(printf '%s' "$links" | tr -d '[:space:]')" = Connections: ] &&
        [ "$(pidof bluetoothDaemon 2>/dev/null || :)" = "$pid" ] || return 0
    # The OEM process ignores TERM. The supervisor starts its replacement
    # inside the auto runtime, which already binds AndroidWorkMode=1 in RAM.
    if kill -KILL "$pid" 2>/dev/null; then
        aap_restarts=$((aap_restarts + 1))
        pid= next_listen=0 next_slot=$((now + 5))
        debug 'bluetooth_aap_restart'
    fi
}
prepare_bluetooth() {
    pid=$(pidof bluetoothDaemon 2>/dev/null || true)
    if [ -z "$pid" ]; then
        rm -f /tmp/bluetoothdaemon_running
        bluetoothDaemon -n >/dev/null 2>&1 </dev/null &
        bt_pid=
        next_listen=0
    elif [ "$pid" != "$bt_pid" ]; then
        bt_pid=$pid
        aap_due=$((now + 3)) aap_missing=0 aap_ready=0
        touch radio-eir-check
        next_listen=0
        card_name_attempts=0 card_name_due=0
        rm -f card-bluetooth-name
    fi
    if [ -n "$pid" ] && [ -f radio-eir-check ]; then
        idle_eir_due=$((now + 120))
        rm -f radio-eir-check
        sh ./restore-radio-eir.sh "$pid" </dev/null >/dev/null 2>&1 &
    fi
    if [ -n "${DEXTEND_CARD_DIR:-}" ] && [ -n "$pid" ] && [ "$card_name_attempts" -lt 5 ] &&
        [ "$now" -ge "$card_name_due" ] && [ ! -f card-bluetooth-name ]; then
        card_name_attempts=$((card_name_attempts + 1))
        card_name_due=$((now + 3 * card_name_attempts))
        card_read_radio_name &
    fi
}
discover_phones() {
    if [ -f pairing-until ] && read -r requested <pairing-until; then
        case "$requested" in ''|*[!0-9]*) requested=0 ;; esac
        if [ "$requested" != "$pairing_until" ]; then
            pairing_until=$requested
            if [ "$now" -lt "$pairing_until" ]; then
                next_listen=0
                if [ -n "$pid" ]; then
                    sh ./restore-radio-eir.sh "$pid" pairing 8>&- </dev/null >/dev/null 2>&1 &
                fi
                # An ACL can already exist during pairing. Enable inquiry scan
                # without interrupting that link.
                if ! timeout 3 hciconfig hci0 piscan >/dev/null 2>&1; then
                    card_radio_error=102 card_radio_due=0
                    debug 'pairing_scan_failed'
                else card_radio_error=0; fi
                debug 'pairing_window_requested'
            fi
        fi
    fi
    # Listen must run after the factory daemon is ready. Success is acceptance,
    # not a connected phone. Retry errors; never disturb an active session.
    if [ "$was_ready" = 0 ] && [ -n "$pid" ] && [ "$now" -ge "$next_listen" ]; then
        if [ "$(cat phone-state 2>/dev/null || true)" != ready ] &&
            [ ! -e /tmp/rfcomm_IAP2 ] && [ ! -e /tmp/rfcomm_AAP ] &&
            [ ! -f iap2-wifi-request ] && [ ! -f iap2-wifi-active ] &&
            ! timeout 3 hcitool con 2>/dev/null | grep -q ACL; then
            if [ "$now" -ge "$idle_eir_due" ] && [ "$negotiating" = 0 ] &&
                [ "$(cat phone-state 2>/dev/null || :)" = waiting ]; then
                idle_eir_due=$((now + 120))
                sh ./restore-radio-eir.sh "$pid" idle 8>&- </dev/null >/dev/null 2>&1 &
            fi
            debug 'bluetooth_listen_start'
            if timeout 8 ./bluetooth-autoconnect --listen >/dev/null 2>&1; then
                [ "$card_radio_error" != 103 ] || card_radio_error=0
                next_listen=$((now + 30))
                debug 'bluetooth_listen_accepted'
            else
                debug "bluetooth_listen_failed exit=$?"
                next_listen=$((now + 5))
                card_radio_error=103 card_radio_due=$next_listen
            fi
            if [ "$(cat phone-state 2>/dev/null || :)" != ready ]; then
                timeout 3 hciconfig hci0 piscan >/dev/null 2>&1 || true
            fi
        fi
    fi
    aa_peer=$(rfcomm_peer /tmp/rfcomm_AAP || true)
    cp_peer=$(rfcomm_peer /tmp/rfcomm_IAP2 || true)
    if forgotten_peer "$cp_peer"; then cp_peer=; fi
    if forgotten_peer "$aa_peer"; then aa_peer=; fi
}
allow_carplay pending
card_name_attempts=0 card_name_due=0 idle_eir_due=0
aap_due=0 aap_missing=0 aap_restarts=0 aap_ready=0
rm -f card-state card-radio card-wired card-bluetooth-name
while [ -f /etc/yamaha-sdl/enabled ]; do
    exec 8>&-
    sleep 1
    [ -S /var/run/adb-driver ] || continue
    read -r uptime rest </proc/uptime
    now=${uptime%%.*}
    ready=$(cat phone-state 2>/dev/null || true)
    finding=1
    if [ "$ready" = ready ] || { [ -z "$ready" ] && [ "$was_ready" = 1 ]; }; then
        finding=0
    fi
    if [ "$finding" = 1 ]; then prepare_bluetooth; fi
    # Serialize Bluetooth control with explicit forgetting in the panel.
    exec 8>phone-control.lock
    flock -n 8 || continue
    registry_changed=0
    if [ -f phone-list-changed ]; then
        if ./phone-policy --card-candidates >phone-candidates.new; then
            card_count=$(wc -l <phone-candidates.new)
            card_registry=1
            card_name= card_index=0 card_error=0 card_silent=0
            rm -f phone-list-changed
        else
            card_count=-1 card_registry=2
        fi
        registry_changed=1
    fi
    if [ "$finding" = 1 ]; then
        verify_aap
        discover_phones
    else
        aa_peer= cp_peer=
    fi
    usb=
    if [ "$finding" = 1 ]; then usb=$(usb_kind); fi
    ready=$(cat phone-state 2>/dev/null || true)
    # Wi-Fi projection can outlive its RFCOMM node. Use the address that
    # actually started the receiver, even if a different phone is now dialled.
    if [ -z "$usb" ] && { [ "$ready" = ready ] || [ "$was_ready" = 1 ]; }; then
        owner=
        case "$mode" in
            aa-wireless) owner=$selected ;;
            carplay)
                read -r owner attempt 2>/dev/null <priority-iap2-started || owner=
                if [ -z "$owner" ]; then
                    owner=$wireless_owner
                    if [ -z "$owner" ] && [ "$negotiating" = 1 ]; then owner=$peer; fi
                fi ;;
        esac
    fi
    if [ "$was_ready" = 0 ] && [ "$ready" != ready ] && forgotten_peer "$peer"; then
        if [ "$mode" = aa-wireless ]; then select_mode carplay ''; fi
        card_error=0 card_silent=0 card_name= card_index=0 card_profile=NONE
        clear_slot
        next_slot=$now
    fi
    # The OEM stack can retry authentication on one ACL hundreds of times
    # after a single Connect. Release only our outstanding, rejected call.
    if [ -n "$directed_peer" ] && [ -z "$usb" ] && [ "$ready" != ready ] &&
        [ "$now" -le "$directed_until" ] && [ -f outgoing-auth-failed ] &&
        read -r refused handle <outgoing-auth-failed && [ "$refused" = "$directed_peer" ] &&
        [ "$refused" != "$cp_peer" ] && [ "$refused" != "$aa_peer" ] &&
        [ ! -f iap2-wifi-request ] && [ ! -f iap2-wifi-active ]; then
        defer_phone "$refused" 30 6
        live_handle=$(peer_acl_handle "$refused") || live_handle=
        if [ -n "$handle" ] && [ "$live_handle" = "$handle" ]; then
            timeout 3 hcitool dc "$refused" >/dev/null 2>&1 || debug 'priority_release_failed'
        fi
        [ "$peer" != "$refused" ] || clear_slot
        directed_peer=
        debug 'priority_auth_refused cooldown=30'
    fi
    incoming_until=0
    [ -f incoming-pair-until ] && read -r incoming_until <incoming-pair-until || incoming_until=0
    case "$incoming_until" in ''|*[!0-9]*) incoming_until=0 ;; esac
    pairing_busy=0
    if [ "$finding" = 1 ] && [ "$incoming_until" -gt "$now" ] && [ "$was_ready" = 0 ] &&
        [ -z "$usb$cp_peer$aa_peer" ] && [ "$negotiating" = 0 ] &&
        [ "$profile_grace" = 0 ] && ! slot_link_present; then
        pairing_busy=1
        if [ -n "$peer" ]; then clear_slot; fi
        allow_carplay any
    fi
    # A fresh profile link is observable even while directed calls are on hold.
    # A link already present at startup, or still present after failure, is not
    # another incoming request. Keep a new edge only while its link survives.
    if [ "$was_ready" = 0 ] && [ "$cp_peer" != "$last_cp" ] && [ -n "$mode" ]; then incoming_cp=$cp_peer; fi
    if [ "$was_ready" = 0 ] && [ "$aa_peer" != "$last_aa" ] && [ -n "$mode" ]; then incoming_aa=$aa_peer; fi
    last_cp=$cp_peer last_aa=$aa_peer
    if [ -z "$mode" ]; then
        select_mode carplay ''
        next_slot=$((now + 4))
    fi
    exited=0
    if [ -n "$child" ] && ! kill -0 "$child" 2>/dev/null; then
        rc=0
        wait "$child" 2>/dev/null || rc=$?
        debug "auto_receiver_exit platform=$mode exit=$rc"
        child=
        exited=1
        retry=$((now + 3))
    fi
    if [ "$ready" = ready ] && [ "$exited" = 0 ]; then
        if [ "$was_ready" = 0 ] && [ -n "$peer" ]; then rm -f "priority-retry-$peer"; fi
        if [ -n "$usb" ]; then wireless_owner=
        elif [ -n "${owner:-}" ]; then wireless_owner=$owner
        elif [ "$negotiating" = 1 ] && [ -n "$peer" ]; then wireless_owner=$peer; fi
        directed_peer=
        was_ready=1
        incoming_cp= incoming_aa=
    elif [ -z "$ready" ] && [ "$was_ready" = 1 ] && [ "$exited" = 0 ]; then
        : # The bridge refreshes this marker. Wait for an explicit state.
    else
        if [ "$was_ready" = 1 ]; then
            card_error=0 card_silent=0 card_name= card_index=0 card_profile=NONE
            defer_phone "$wireless_owner" 15 0
            wireless_owner=
            clear_slot
            candidate=0 last_peer=
            next_slot=$now
            select_mode carplay ''
            was_ready=0
            debug 'priority_restart reason=session_ended'
        fi
        # Prefer the phone already answering our current attempt. Otherwise a
        # fresh incoming link may take an idle receiver or interrupt a dial
        # that has not begun negotiation. Never displace wired/active work.
        if [ "$service" = AUTO ]; then
            if [ "$peer" = "$cp_peer" ]; then
                service=IAP2
                allow_carplay "$grant"
            elif [ "$peer" = "$aa_peer" ]; then
                service=AAP
            fi
        fi
        if [ "$now" -ge "$deadline" ] && [ -z "$usb" ] && [ "$exited" = 0 ] && ! slot_link_present; then
            extend_profile_slot || :
        fi
        if [ -z "$usb" ] && [ "$mode" = carplay ] && [ "$negotiating" = 0 ] &&
            [ "$profile_grace" = 0 ] && [ -n "$incoming_cp$incoming_aa" ] &&
            ! slot_link_present; then
            directed_peer=
            choice=carplay
            if [ -z "$incoming_cp" ]; then choice=aa-wireless
            elif [ -n "$incoming_aa" ]; then choice=$(./phone-policy --choose "$incoming_aa" "$incoming_cp"); fi
            if [ "$choice" = aa-wireless ]; then
                begin_slot "$incoming_aa" AAP incoming
            else
                rm -f wireless-retry wireless-attempt
                begin_slot "$incoming_cp" IAP2 incoming
            fi
            debug "priority_incoming service=$service"
            exited=0
        fi
        if [ "$service" = IAP2 ] && [ "$peer" = "$incoming_cp" ]; then incoming_cp=; fi
        if [ "$service" = AAP ] && [ "$peer" = "$incoming_aa" ]; then incoming_aa=; fi
        if [ -n "$peer" ]; then
            if [ "$exited" = 1 ]; then
                finish_slot receiver_exit
            elif [ "$service" = IAP2 ] && [ "$(cat priority-iap2-ended 2>/dev/null || true)" = "$grant" ] &&
                [ ! -f iap2-wifi-request ] && [ ! -f iap2-wifi-active ]; then
                # Bluetooth can finish between two ticks, before Wi-Fi starts.
                if [ "$handover_due" = 0 ]; then
                    handover_due=$((now + 15))
                    if [ "$negotiating" = 0 ]; then negotiating=1; deadline=$((now + 45)); fi
                    debug 'priority_waiting_for_wifi'
                fi
                if [ "$now" -ge "$handover_due" ] || [ "$now" -ge "$deadline" ]; then finish_slot iap2_exit; fi
            elif [ "$service" = IAP2 ] && [ "$(cat priority-iap2-failed 2>/dev/null || true)" = "$grant" ] &&
                [ ! -f iap2-wifi-request ] && [ ! -f iap2-wifi-active ]; then
                finish_slot iap2_exit
            elif [ "$negotiating" = 0 ] && slot_link_present; then
                if [ "$service" = AAP ]; then select_mode aa-wireless "$peer"; fi
                negotiating=1
                deadline=$((now + 45))
                debug "priority_negotiating candidate=$slot_label service=$service"
            elif [ "$now" -ge "$deadline" ]; then
                finish_slot timeout
            fi
        fi
        if [ -n "$usb" ] && [ "$negotiating" = 0 ]; then
            if [ -n "$peer" ]; then clear_slot; fi
            candidate=0 last_peer=
            if [ "$mode" != "$usb" ]; then select_mode "$usb" ''; fi
        elif [ -z "$usb" ] && [ -z "$peer" ]; then
            if [ "$mode" = aa-usb ]; then select_mode carplay ''; fi
            if [ "$finding" = 1 ] && [ -n "$pid" ] && [ -n "$child" ] && [ "$pairing_busy" = 0 ] && [ -z "$incoming_cp$incoming_aa" ] && [ "$now" -ge "$next_slot" ] &&
                [ "$aap_missing" -ne 1 ]; then
                next_slot=$((now + 3))
                start_slot
            fi
        fi
    fi
    if [ "$(cat phone-selected 2>/dev/null || true)" = "$mode" ] && [ -z "$child" ] &&
        [ "$now" -ge "$retry" ] && { [ "$mode" != aa-wireless ] || [ "$(rfcomm_peer /tmp/rfcomm_AAP || :)" = "$selected" ]; }; then
        if [ "$mode" = carplay ]; then
            setsid sh ./supervise-phone.sh 8>&- &
        else
            setsid ./receiver-native --android-auto 8>&- >/dev/null 2>&1 &
        fi
        child=$!
        card_geometry=0
        rm -f phone-restart
        debug "auto_receiver_start platform=$mode"
    fi
    # Wake the serialized worker once both the grant and its matching channel
    # exist. It still checks the grant and USB state before launching iAP2.
    if [ "$mode" = carplay ] && [ -z "$usb" ] && [ "$was_ready" = 0 ] &&
        [ "$service" = IAP2 ] && [ "$peer" = "$cp_peer" ] && [ "$grant" != "$last_woken" ] &&
        touch carplay-wakeup/pending; then
        last_woken=$grant
    fi
    # A panel save explicitly requests another negotiation with this phone.
    reconfigure=0
    if [ -f aa-video-reload ]; then
        rm -f aa-video-reload
        if [ -n "$child" ] && [ "$mode" != carplay ] &&
            ! cmp -s aa-video-session /etc/yamaha-sdl/aa-video.conf; then
            reconfigure=1
            : >phone-restart
        fi
    fi
    if [ -n "$child" ] && [ "$mode" != carplay ] && [ -f phone-restart ]; then
        if [ "$(cat phone-restart)" = display_geometry_changed ]; then reconfigure=1; fi
        if [ "$reconfigure" = 0 ] && [ "$mode" = aa-wireless ] &&
            [ "$was_ready" = 0 ] && [ -n "$peer" ]; then
            finish_slot receiver_failed
        else
            debug "auto_receiver_retry platform=$mode"
            stop_receiver
            rm -f phone-restart
            retry=$((now + 2))
            card_geometry=$reconfigure
        fi
    fi
    # Release the shared open-file lock explicitly, including when an ash
    # applet keeps a duplicate descriptor while launching the receiver.
    flock -u 8
    if [ "$was_ready" = 0 ] || [ "${card_was_ready:-0}" != 1 ] || [ "$registry_changed" = 1 ]; then publish_card; fi
    card_was_ready=$was_ready
done
