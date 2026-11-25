#!/usr/bin/env python3
# Dextend | Developed by Overev
# Copyright (c) 2026 Overev | https://overev.com/

"""Exercise opaque config preservation and refusal of ambiguous audio edits."""

import json
import shutil
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "src/native/receiver-native.c"


class ConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.binary = Path(cls.temporary.name) / "config-test"
        cls.settings = Path(cls.temporary.name) / "aa-video.conf"
        subprocess.run(
            [
                "cc",
                "-std=c11",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-DDEXTEND_CONFIG_TEST",
                f'-DAA_SETTINGS="{cls.settings}"',
                str(SOURCE),
                "-o",
                str(cls.binary),
            ],
            check=True,
        )

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def run_config(self, data):
        return subprocess.run([str(self.binary)], input=data, capture_output=True)

    def test_aa_edits_only_top_level_geometry_and_input_profile(self):
        before = b'{"AndroidAutoWidth":800,"KnobMode":1,"ScreenDPI":160,"nested":{"AndroidAutoHeight":12,"KnobMode":1},"BtAudio":0}'
        run = subprocess.run([str(self.binary), "aa"], input=before, capture_output=True)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(
            json.loads(run.stdout),
            {
                "AndroidAutoWidth": 624,
                "AndroidAutoHeight": 352,
                "KnobMode": 0,
                "ScreenDPI": 120,
                "nested": {"AndroidAutoHeight": 12, "KnobMode": 1},
                "BtAudio": 0,
            },
        )
        again = subprocess.run([str(self.binary), "aa"], input=run.stdout, capture_output=True)
        self.assertEqual(again.returncode, 0)
        self.assertEqual(again.stdout, run.stdout)

    def test_aa_inserts_missing_input_profile(self):
        run = subprocess.run([str(self.binary), "aa"], input=b"{}", capture_output=True)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(json.loads(run.stdout)["KnobMode"], 0)
        self.assertEqual(json.loads(run.stdout)["ScreenDPI"], 120)

    def test_custom_aa_profile_reaches_receiver_config(self):
        self.settings.write_text("[656,368,80,60,48,56]")
        self.addCleanup(self.settings.unlink)
        run = subprocess.run([self.binary, "aa"], input=b"{}", capture_output=True, check=True)
        self.assertEqual(json.loads(run.stdout), {
            "AndroidAutoWidth": 656, "AndroidAutoHeight": 368, "KnobMode": 0, "ScreenDPI": 120
        })
        self.assertEqual(json.loads(self.run_config(b"{}").stdout), {"BtAudio": 1})

    def test_auto_radio_only_changes_android_mode(self):
        before = b'{"AndroidWorkMode":4,"DevList":[],"BtAudio":0,"AndroidAutoWidth":1457}'
        run = subprocess.run([str(self.binary), "auto"], input=before, capture_output=True)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(run.stdout, before.replace(b'"AndroidWorkMode":4', b'"AndroidWorkMode":1'))

    def test_preserves_every_other_byte(self):
        before = b' {"nested":{"BtAudio":0}, "BtAudio" : 0, "opaque":"synthetic\\"value"}\n'
        run = self.run_config(before)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(run.stdout, before.replace(b'"BtAudio" : 0', b'"BtAudio" : 1'))

    def test_each_subset_of_android_fields_and_unrelated_oem_values(self):
        from itertools import combinations

        patched = {"AndroidAutoWidth": 624, "AndroidAutoHeight": 352,
                   "KnobMode": 0, "ScreenDPI": 120}
        for length in range(len(patched) + 1):
            for keys in combinations(patched, length):
                with self.subTest(keys=keys):
                    source = {"BtAudio": 0, "AndroidWorkMode": 4, "nested": dict.fromkeys(patched, 7)}
                    source.update(dict.fromkeys(keys, 1234))
                    run = subprocess.run([self.binary, "aa"], input=json.dumps(source).encode(),
                                         capture_output=True, check=True)
                    self.assertEqual(json.loads(run.stdout), {**source, **patched})
                    again = subprocess.run([self.binary, "aa"], input=run.stdout,
                                           capture_output=True, check=True)
                    self.assertEqual(again.stdout, run.stdout)

    def test_each_mode_refuses_partial_edits_on_bad_field_types(self):
        modes = {"aa": ["AndroidAutoWidth", "AndroidAutoHeight", "KnobMode", "ScreenDPI"],
                 "auto": ["AndroidWorkMode"], "": ["BtAudio"]}
        for mode, keys in modes.items():
            args = [self.binary, mode] if mode else [self.binary]
            for key in keys:
                for value in (None, True, {}, [], "640", -1, 1.5):
                    with self.subTest(mode=mode, key=key, value=value):
                        run = subprocess.run(args, input=json.dumps({key: value}).encode(),
                                             capture_output=True)
                        self.assertEqual((run.returncode, run.stdout), (2, b""))

    def test_exact_input_size_limit_preserves_whitespace(self):
        base = b'{"BtAudio":0}'
        for size in (65535, 65536, 65537):
            with self.subTest(size=size):
                data = base.ljust(size)
                run = self.run_config(data)
                self.assertEqual(run.returncode, 0 if size <= 65536 else 2)
                self.assertEqual(run.stdout, data.replace(b":0", b":1") if size <= 65536 else b"")

    def test_insert_and_idempotence(self):
        for data in [b"{}", b'{ "nested":{"BtAudio":0} }\n', b'{"BtAudio":1}']:
            first = self.run_config(data)
            self.assertEqual(first.returncode, 0)
            self.assertEqual(json.loads(first.stdout)["BtAudio"], 1)
            self.assertEqual(self.run_config(first.stdout).stdout, first.stdout)

    def test_refuses_ambiguous_types_duplicates_and_extra_documents(self):
        for data in [
            b'{"BtAudio":0,"BtAudio":1}',
            b'{"BtAudio":"0"}',
            b'{"BtAudio":false}',
            b'{"BtAudio":2}',
            b"[]",
            b"{} {}",
            b'{"\\u0042tAudio":0}',
            b"{",
            b'{"BtAudio":0}\0',
        ]:
            run = self.run_config(data)
            self.assertNotEqual(run.returncode, 0, data)
            self.assertEqual(run.stdout, b"")


class CarPlayWakeTests(unittest.TestCase):
    def test_pending_and_new_grant_wake_the_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary = root / "receiver-native"
            subprocess.run(["cc", "-Os", str(SOURCE), "-o", binary], check=True)
            wake = root / "carplay-wakeup"
            wake.mkdir()
            pending = wake / "pending"
            cmd = [binary, "--wait-carplay"]
            pending.touch()
            subprocess.run(cmd, cwd=root, timeout=1, check=True)
            self.assertFalse(pending.exists())
            with subprocess.Popen(cmd, cwd=root) as worker:
                time.sleep(0.1)
                self.assertIsNone(worker.poll())
                pending.touch()
                self.assertEqual(worker.wait(timeout=1), 0)
            self.assertFalse(pending.exists())
            start = time.monotonic()
            subprocess.run(cmd, cwd=root, timeout=5, check=True)
            self.assertGreaterEqual(time.monotonic() - start, 1.9)


class WirelessLifecycleTests(unittest.TestCase):
    def test_recover_only_stuck_page_with_matching_kernel_timeout(self):
        import os

        pending = "< ACL 02:00:00:00:00:12 handle 0 state 5 lm MASTER"
        connected = pending.replace("state 5", "state 1")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = (SOURCE.parents[1] / "runtime/wireless-step.sh").read_text()
            for name in ("/tmp/yamaha-sdl", "/sys/class/net/wlan0", "/sys/class/bluetooth/hci0"):
                source = source.replace(name, tmp)
            source = source.replace("/proc/uptime", str(root / "uptime")).replace("/tmp/rfcomm_", tmp + "/rfcomm_")
            (root / "step").write_text(source)
            (root / "debug-log.sh").write_text('debug() { echo "$*" >>events; }')
            (root / "iap2-wifi-test-step.sh").write_text("exit 0")
            (root / "phone-selected").write_text("carplay")
            (root / "phone-state").write_text("waiting")
            (root / "fault").write_text("[   98.25] Bluetooth: hci0 command 0x0408 tx timeout\n")
            for cmd, body in {
                "pidof": 'test "$1" != ARMiPhoneIAP2',
                "hcitool": 'cat links',
                "hciconfig": 'echo "$*" >>commands',
                "dmesg": '[ ! -f connected-during-check ] || mv connected-during-check links; cat fault',
            }.items():
                file = root / cmd
                file.write_text("#!/bin/sh\n" + body + "\n")
                file.chmod(0o700)
            env = dict(os.environ, PATH=tmp + ":" + os.environ["PATH"], YAMAHA_PHONE_AUTO="1",
                       YAMAHA_BT_AUTOCONNECT="0")

            def tick(now, links):
                (root / "uptime").write_text(f"{now}.0 0\n")
                (root / "links").write_text("Connections:\n" + links + "\n")
                subprocess.run(["sh", root / "step"], check=True, env=env, timeout=5)
                return (root / "commands").read_text().splitlines().count("hci0 reset")

            for t, links in [(100, pending), (115, pending), (130, connected),
                             (145, pending), (160, pending + "\n" + connected),
                             (175, ""), (190, pending), (205, pending), (220, pending),
                             (235, pending)]:
                self.assertEqual(tick(t, links), 0)
            # The historical timeout belongs to the earlier, interrupted episode.
            (root / "fault").write_text("[  240.123456] Bluetooth: hci0 command 0x0408 tx timeout\n")
            (root / "rfcomm_AAP").touch()
            self.assertEqual(tick(250, pending), 0)
            (root / "rfcomm_AAP").unlink()
            self.assertEqual(tick(265, pending), 0)
            for t in (280, 295):
                self.assertEqual(tick(t, pending), 0)
            (root / "fault").write_text("[  302.5] Bluetooth: hci0 command 0x0408 tx timeout\n")
            self.assertEqual(tick(310, pending), 1)
            for t in (325, 340, 355, 370):
                self.assertEqual(tick(t, pending), 1)
            (root / "phone-state").write_text("ready")
            (root / "fault").write_text("[  330.0] Bluetooth: hci0 command 0x0408 tx timeout\n")
            self.assertEqual(tick(385, pending), 1)
            (root / "phone-state").write_text("waiting")
            (root / "fault").write_text("[  400.5] Bluetooth: hci0 command 0x0408 tx timeout\n")
            for t in (400, 415, 430):
                self.assertEqual(tick(t, pending), 1)
            (root / "connected-during-check").write_text("Connections:\n" + connected + "\n")
            self.assertEqual(tick(445, pending), 1)
            self.assertEqual(tick(460, ""), 1)
            for t in (475, 490, 505):
                self.assertEqual(tick(t, pending), 1)
            (root / "fault").write_text("[  510.0] Bluetooth: hci0 command 0x0408 tx timeout\n")
            self.assertEqual(tick(520, pending), 2)

    def test_old_wifi_iap2_is_replaced_by_bluetooth_after_receiver_exit(self):
        self.check_iap2_restart(None, True)

    def test_wireless_priority_filters_bluetooth_iap2_peer(self):
        for allowed, expected in [("pending", False), ("any", False), ("02:00:00:00:00:BB", False),
                                  ("02:00:00:00:00:AA 112-1", True)]:
            with self.subTest(allowed=allowed):
                self.check_iap2_restart(allowed, expected)

    def test_receiver_replacement_resumes_the_same_iphone_only_once(self):
        self.check_iap2_restart("02:00:00:00:00:AA 112-1", True, replace_receiver=True)

    def check_iap2_restart(self, allowed, expected, replace_receiver=False):
        import os

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            commands = root / "bin"
            commands.mkdir()
            runtime = SOURCE.parents[1] / "runtime"
            script = (runtime / "wireless-step.sh").read_text()
            for original in [
                "/tmp/yamaha-sdl",
                "/sys/class/net/wlan0",
                "/sys/class/bluetooth/hci0",
            ]:
                script = script.replace(original, tmp)
            script = script.replace("/tmp/rfcomm_IAP2", str(root / "rfcomm"))
            script = script.replace("/sys/class/tty/", str(root / "tty") + "/")
            (root / "step.sh").write_text(script)
            (root / "debug-log.sh").write_text(
                "debug() { :; }; debug_receiver() { cat >/dev/null; }\n"
            )
            (root / "iap2-wifi-test-step.sh").write_text("exit 0\n")
            (root / "old-iap2").touch()
            (root / "rfcomm").touch()
            (root / "iap2-wifi-active").touch()
            (root / "wireless-attempt").write_text("0")
            programs = {
                "pidof": '#!/bin/sh\ncase "$1" in AppleCarPlay) test -f "$FIXTURE/apple-alive";; ARMiPhoneIAP2) test -f "$FIXTURE/old-iap2";; *) exit 0;; esac\n',
                "killall": '#!/bin/sh\ncase "$*" in *ARMiPhoneIAP2*) rm -f "$FIXTURE/old-iap2"; echo stopped >> "$FIXTURE/events";; esac\n',
                "ps": "#!/bin/sh\nexit 0\n",
                "receiver-native": '#!/bin/sh\n[ ! -f "$FIXTURE/old-iap2" ] || exit 9\necho "$*" >> "$FIXTURE/events"\n',
            }
            if allowed is not None:
                tty = root / "tty/rfcomm1"
                tty.mkdir(parents=True)
                (tty / "address").write_text("02:00:00:00:00:aa\n")
                programs["readlink"] = "#!/bin/sh\necho /dev/rfcomm1\n"
                (root / "priority-carplay").write_text(allowed + "\n")
            for name, body in programs.items():
                target = (root if name == "receiver-native" else commands) / name
                target.write_text(body)
                target.chmod(0o755)
            env = dict(
                os.environ,
                PATH=str(commands) + ":" + os.environ["PATH"],
                FIXTURE=tmp,
                YAMAHA_PHONE_AUTO="1" if allowed is not None else "0",
                YAMAHA_BT_AUTOCONNECT="0",
            )
            result = subprocess.run(
                ["sh", str(root / "step.sh")], env=env, capture_output=True, timeout=5
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            events = (root / "events").read_text().splitlines()
            self.assertEqual(events[0], "stopped")
            self.assertTrue(any("AppleCarPlay" in line for line in events), events)
            self.assertEqual(any("ARMiPhoneIAP2 640 360 20 1" in line for line in events), expected, events)
            self.assertFalse((root / "iap2-wifi-active").exists())
            if expected:
                self.assertGreater(int((root / "wireless-attempt").read_text()), 0)

            if allowed and expected:
                def tick():
                    subprocess.run(["sh", str(root / "step.sh")], env=env, check=True,
                                   capture_output=True, timeout=5)

                if replace_receiver:
                    tick()  # The receiver exited after BT iAP2 started.
                    self.assertEqual((root / "priority-iap2-rearmed").read_text().strip(), allowed)
                    self.assertFalse((root / "priority-iap2-failed").exists())
                    self.assertFalse((root / "priority-iap2-started").exists())
                    (root / "apple-alive").touch()
                    tick()  # Resume after the replacement is running.
                    self.assertEqual((root / "priority-iap2-started").read_text().strip(), allowed)
                    (root / "apple-alive").unlink()  # A second receiver loss ends the turn.
                else:
                    (root / "apple-alive").touch()  # Only the BT helper exited.
                tick()
                self.assertEqual((root / "priority-iap2-failed").read_text().strip(), allowed)
                new_grant = allowed.rsplit("-", 1)[0] + "-2"
                (root / "priority-carplay").write_text(new_grant + "\n")
                tick()
                launches = (root / "events").read_text().count("ARMiPhoneIAP2 640 360 20 1")
                self.assertEqual(launches, 3 if replace_receiver else 2)
                self.assertEqual((root / "priority-iap2-started").read_text().strip(), new_grant)


@unittest.skipUnless(shutil.which("bwrap"), "needs user-namespace mount fixtures")
class NamespaceTests(unittest.TestCase):
    def test_child_receiver_can_override_auto_runtime_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary = root / "receiver"
            subprocess.run(
                [
                    "cc",
                    "-std=c11",
                    "-Os",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    str(SOURCE),
                    "-o",
                    str(binary),
                ],
                check=True,
            )
            (root / "etc").mkdir()
            (root / "ram/yamaha-sdl").mkdir(parents=True)
            (root / "etc/riddle.conf").write_text('{"AndroidWorkMode":4,"BtAudio":0}')
            (root / "etc/android_work_mode").write_bytes(bytes([4, 0, 0, 0]))
            (root / "ram/.riddle.conf").write_text('{"AndroidWorkMode":4,"BtAudio":0}')
            probe = root / "riddleBoxCfg"
            probe.write_text(
                "#!/bin/sh\ngrep -q '\"BtAudio\":1' /etc/riddle.conf || exit 2\necho 1\nexit 1\n"
            )
            probe.chmod(0o755)
            boot = root / "ram/yamaha-sdl/boot-live.sh"
            boot.write_text(
                '#!/bin/sh\n[ "$YAMAHA_PHONE_AUTO" = 1 ] || exit 2\n/receiver --probe-phone-audio\n[ "$?" = 1 ]\n'
            )
            run = subprocess.run(
                [
                    "bwrap",
                    "--unshare-user",
                    "--uid",
                    "0",
                    "--gid",
                    "0",
                    "--cap-add",
                    "CAP_SYS_ADMIN",
                    "--ro-bind",
                    "/usr",
                    "/usr",
                    "--symlink",
                    "usr/bin",
                    "/bin",
                    "--symlink",
                    "usr/lib",
                    "/lib",
                    "--symlink",
                    "usr/lib64",
                    "/lib64",
                    "--proc",
                    "/proc",
                    "--dev",
                    "/dev",
                    "--bind",
                    str(root / "etc"),
                    "/etc",
                    "--bind",
                    str(root / "ram"),
                    "/tmp",
                    "--ro-bind",
                    str(binary),
                    "/receiver",
                    "--tmpfs",
                    "/usr/sbin",
                    "--ro-bind",
                    str(probe),
                    "/usr/sbin/riddleBoxCfg",
                    "--chdir",
                    "/tmp/yamaha-sdl",
                    "/bin/sh",
                    "-c",
                    "unshare -m true || exit 77; exec /receiver --auto-runtime",
                ],
                capture_output=True,
            )
            if run.returncode == 77 or b"No permissions to create new namespace" in run.stderr:
                self.skipTest("host disables unprivileged mount namespace")
            self.assertEqual(run.returncode, 0, run.stderr.decode())
            self.assertEqual(
                (root / "etc/riddle.conf").read_text(), '{"AndroidWorkMode":4,"BtAudio":0}'
            )


if __name__ == "__main__":
    unittest.main()
