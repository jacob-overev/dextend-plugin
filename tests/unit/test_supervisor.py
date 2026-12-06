# Dextend | Developed by Overev
"""Run the real selection/retry functions against a synthetic sysfs and clock."""
from itertools import product
from fixtures import HostCase


class SupervisorTests(HostCase):
    def setUp(self):
        super().setUp()
        self.work = self.root / "tmp/yamaha-sdl"
        self.work.mkdir(parents=True)
        (self.work / "debug-log.sh").write_text("debug() { :; }\n")
        self.state = self.root / "sys/class/android_usb/android0/state"
        self.state.parent.mkdir(parents=True)
        self.usb = self.root / "sys/bus/usb/devices/1-1"
        self.usb.mkdir(parents=True)

    def invoke(self, command, *args):
        # No enabled file, so sourcing stops before the polling loop.
        result = self.shell("src/runtime/supervise-auto.sh", *args,
                            driver='killall() { :; }\n. "$0"\n' + command)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.decode().splitlines()

    def test_aap_recovery_waits_for_confirmed_absence_and_idle_radio(self):
        for status, link, expected in [
            (0, "Connections:", "0 0"),
            (2, "Connections:", "0 0"),
            (1, "Connections:", "2 1"),
            (1, "Connections: ACL present", "2 0"),
        ]:
            with self.subTest(status=status, link=link):
                output = self.invoke(
                    'pid=42 now=100\n'
                    'timeout() { case "$*" in *--aap-sdp) return "$probe_status";; *) echo "$radio_links";; esac; }\n'
                    'probe_status=$1 radio_links=$2\n'
                    'awk() { return 0; }\n'
                    'readlink() { echo /usr/sbin/bluetoothDaemon; }\n'
                    'pidof() { echo 42; }\n'
                    'kill() { :; }\n'
                    'verify_aap\n'
                    'test "$aap_restarts" = 0\n'
                    'now=105\n'
                    'verify_aap\n'
                    'echo "$aap_missing $aap_restarts"',
                    str(status), link,
                )
                self.assertEqual(output, [expected])

    def test_usb_mode_from_vendor_product_interfaces_and_device_role(self):
        for vendor, pid, iface, sub, expected in [
                ("05ac", "1234", "ff", "00", "carplay"),
                *(("18d1", f"2d0{n}", "ff", "00", "aa-usb") for n in range(6)),
                ("18d1", "2d06", "ff", "00", ""),
                ("1234", "2d01", "ff", "00", ""),
                ("1234", "4000", "06", "01", "aa-usb"),
                ("1234", "4000", "ff", "42", "aa-usb"),
                ("1234", "4000", "e0", "42", ""),
                ("0cf3", "9271", "ff", "00", "")]:
            interface = self.usb / "1-1:1.0"
            interface.mkdir(exist_ok=True)
            for file, value in ((self.usb / "idVendor", vendor), (self.usb / "idProduct", pid),
                                (interface / "bInterfaceClass", iface),
                                (interface / "bInterfaceSubClass", sub)):
                file.write_text(value + "\n")
            for state in ("DISCONNECTED", "CONFIGURED"):
                with self.subTest(vendor=vendor, pid=pid, iface=iface, sub=sub, state=state):
                    self.state.write_text(state + "\n")
                    result = self.invoke("usb_kind")
                    self.assertEqual(result, ["carplay"] if state == "CONFIGURED"
                                     else ([expected] if expected else []))

    def test_retry_ladder_caps_per_peer_and_cycles_unknown_service_probes(self):
        for service, profile in product(("AAP", "IAP2", "AUTO"), ("AUTO", "AAP", "IAP2")):
            with self.subTest(service=service, profile=profile):
                peer = "02:00:00:00:00:01"
                marker = self.work / ("priority-retry-" + peer)
                marker.unlink(missing_ok=True)
                output = self.invoke('peer=$1 service=$2 profile=$3 now=100\n'
                                     'for n in 1 2 3 4 5 6 7; do\n'
                                     '  delay_retry\n  cat "priority-retry-$peer"\ndone',
                                     peer, service, profile)
                next_probe = "AUTO"
                if service == "AUTO":
                    next_probe = {"AUTO": "AAP", "AAP": "IAP2", "IAP2": "AUTO"}[profile]
                self.assertEqual(output, [f"{min(i, 6)} {100 + delay} {next_probe}"
                                          for i, delay in enumerate((5,10,15,20,20,30,30), 1)])
                self.assertFalse((self.work / "priority-retry.new").exists())

    def test_link_presence_uses_only_selected_peer_or_iphone_wifi_handover(self):
        # A ready Wi-Fi handover keeps an iPhone slot alive after RFCOMM disappears.
        for service, same_peer, wifi in product(("AAP", "IAP2", "AUTO"), (False, True),
                                               ("none", "request", "active")):
            with self.subTest(service=service, same_peer=same_peer, wifi=wifi):
                for flag in ("request", "active"):
                    (self.work / ("iap2-wifi-" + flag)).unlink(missing_ok=True)
                if wifi != "none":
                    (self.work / ("iap2-wifi-" + wifi)).touch()
                present = self.invoke('peer=peer service=$1 aa_peer=$2 cp_peer=$2\n'
                                      'if slot_link_present; then echo yes; else echo no; fi',
                                      service, "peer" if same_peer else "other")
                expected = (service == "AAP" and same_peer or
                            service == "IAP2" and (same_peer or wifi != "none"))
                self.assertEqual(present, ["yes" if expected else "no"])

    def test_bluetooth_request_result_preserves_or_releases_the_turn(self):
        peer = "02:00:00:00:00:01"
        policy = self.work / "phone-policy"
        policy.write_text(f'#!/bin/sh\necho "{peer} IAP2"\n')
        policy.chmod(0o700)
        bt = self.work / "bluetooth-autoconnect"
        for status in (0, 2, 3, 4, 5, 6, 124):
            with self.subTest(status=status):
                bt.write_text(f'#!/bin/sh\necho "$*" > /tmp/call\nexit {status}\n')
                bt.chmod(0o700)
                retry = self.work / ("priority-retry-" + peer)
                retry.unlink(missing_ok=True)
                lines = self.invoke('now=100 aa_peer= cp_peer=\nstart_slot\n'
                                    'echo "$peer" "$deadline"\ncat priority-carplay /tmp/call')
                self.assertEqual(lines[-1], "--connect " + peer + " AUTO")
                if status in (2, 3, 4, 5):
                    self.assertEqual(lines[:2], [" 0", "pending"])
                    self.assertEqual(retry.read_text(), "1 105 AUTO\n")
                else:
                    self.assertEqual(lines[0], peer + " 110")
                    self.assertRegex(lines[1], "^" + peer + r" [0-9]+-1$")
                    self.assertFalse(retry.exists())

    def test_profile_grace_requires_new_matching_acl_and_can_be_used_once(self):
        cases = [
            ("AAP", "old", "new", 0, 0, 100, True),
            ("AUTO", "", "new", 0, 0, 104, True),
            ("IAP2", "", "new", 0, 0, 100, True),
            ("AAP", "same", "same", 0, 0, 100, False),
            ("AAP", "", "", 0, 0, 100, False),
            ("AAP", "skip", "new", 0, 0, 100, False),
            ("AAP", "", "new", 1, 0, 100, False),
            ("AAP", "", "new", 0, 1, 100, False),
            ("AAP", "", "new", 0, 0, 110, False),
        ]
        for svc, old, new, negotiating, used, now, expected in cases:
            with self.subTest(svc=svc, old=old, new=new, negotiating=negotiating, used=used, now=now):
                lines = self.invoke('service=$1 acl_before=$2 observed=$3 negotiating=$4 '
                                    'profile_grace=$5 now=$6 deadline=100 slot_label=1\n'
                                    'peer_acl_handle() { echo "$observed"; }\n'
                                    'for tick in 1 2; do\n'
                                    '  if extend_profile_slot; then echo extended; else echo kept; fi\n'
                                    'done\necho "$deadline"', svc, old, new, str(negotiating),
                                    str(used), str(now))
                self.assertEqual(lines, ["extended", "kept", "110"] if expected else
                                 ["kept", "kept", "100"])
