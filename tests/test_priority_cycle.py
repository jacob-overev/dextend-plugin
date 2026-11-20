# Dextend | Developed by Overev
# Copyright (c) 2026 Overev | https://overev.com/

"""Run the phone supervisor with an isolated radio, receiver processes and uptime."""

from pathlib import Path
import json
import shutil
import socket
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
IPHONE = "02:00:00:00:00:11"
ANDROID = "02:00:00:00:00:22"
SECOND_ANDROID = "02:00:00:00:00:33"
AAP = "ln -sf /dev/rfcomm1 /tmp/rfcomm_AAP"
IAP2 = "ln -sf /dev/rfcomm0 /tmp/rfcomm_IAP2"


def script(path, body):
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(0o700)


class PriorityCycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.build.cleanup)
        cls.policy = Path(cls.build.name) / "phone-policy"
        subprocess.run(["cc", "-O2", str(ROOT / "src/native/phone-policy.c"), "-o", cls.policy],
                       check=True)

    def replay(self, phones, steps, ticks, preference="carplay", timed=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "tmp/yamaha-sdl"
            conf = root / "etc/yamaha-sdl"
            bonds = root / "tmp/bluetooth/02:00:00:00:AA:01"
            for path in [work, conf, bonds, root / "run", root / "bin", root / "sys"]:
                path.mkdir(parents=True)
            (conf / "enabled").touch()
            (conf / "phone-policy.json").write_text(json.dumps(
                dict(schema=1, preferred=preference, order=[peer for peer, _ in phones])))
            (bonds / "linkkeys").write_text("".join(f"{p} fixture\n" for p, _ in phones))
            (bonds.parent / "services").write_text("".join(f"{p} {s}\n" for p, s in phones))
            shutil.copy(ROOT / "src/runtime/supervise-auto.sh", work)
            shutil.copy(self.policy, work)
            script(work / "debug-log.sh", 'debug() { echo "$*" >>/tmp/events; echo "$(cat /tmp/tick) $*" >>/tmp/timed; }')
            script(work / "bluetooth-autoconnect", 'echo "bt $*" >>/tmp/events')
            script(work / "receiver-native", 'echo $$ >/tmp/aa-pid; exec /bin/sleep 300')
            script(work / "supervise-phone.sh", "exec /bin/sleep 300")
            for name in ["hciconfig", "killall"]:
                script(root / "bin" / name, "exit 0")
            (root / "bin/awk").symlink_to(Path(shutil.which("awk")).resolve())
            script(root / "bin/pidof", "echo 31")
            script(root / "bin/hcitool", 'echo Connections:; cat /tmp/acl 2>/dev/null; exit 0')
            (root / "tmp/clock").write_text("100.00 0\n")
            (root / "tmp/node").touch()
            cases = "\n".join(f"{tick}) {action} ;;" for tick, action in steps.items())
            script(root / "bin/sleep", f"""
n=$(cat /tmp/tick 2>/dev/null || echo 0)
n=$((n+1))
echo "$n" >/tmp/tick
echo "$((100+n)).00 0" >/tmp/clock
[ ! -f phone-selection ] || head -1 phone-selection >phone-selected
case "$n" in
{cases}
esac
[ "$n" -lt {ticks} ] || rm -f /etc/yamaha-sdl/enabled
""")
            cmd = ["bwrap", "--die-with-parent", "--unshare-pid", "--unshare-net", "--ro-bind",
                   "/", "/", "--proc", "/proc", "--dev", "/dev"]
            for host, guest in [("tmp", "/tmp"), ("etc", "/etc"), ("sys", "/sys"),
                                ("run", "/run"), ("bin", "/opt"), ("tmp/clock", "/proc/uptime")]:
                cmd.extend(["--bind", str(root / host), guest])
            for i, peer in enumerate([IPHONE, ANDROID, SECOND_ANDROID]):
                tty = root / f"sys/class/tty/rfcomm{i}"
                tty.mkdir(parents=True)
                (tty / "address").write_text(peer.lower() + "\n")
                cmd.extend(["--bind", str(root / "tmp/node"), f"/dev/rfcomm{i}"])
            shell = ["/bin/sh", "./supervise-auto.sh"]
            if busybox := shutil.which("busybox"):
                # Some ash builds prefer built-in applets over PATH. Mock the
                # radio and clock explicitly and source the production script.
                mocks = ("sleep", "pidof", "killall", "hcitool", "hciconfig")
                functions = "".join(f'{name}() {{ /opt/{name} "$@"; }}\n' for name in mocks)
                shell = [busybox, "ash", "-c", functions + ". ./supervise-auto.sh"]
            with socket.socket(socket.AF_UNIX) as sock:
                sock.bind(str(root / "run/adb-driver"))
                subprocess.run(cmd + ["--setenv", "PATH", "/opt:/usr/bin:/bin", "--chdir",
                                      "/tmp/yamaha-sdl"] + shell,
                               check=True, timeout=90)
            return (root / ("tmp/timed" if timed else "tmp/events")).read_text().splitlines()

    def cold_replay(self, phones, steps, ticks):
        steps = dict(steps)
        steps[1] = 'echo 101 >wireless-receiver-at; ' + steps.get(1, ':')
        return self.replay(phones, steps, ticks, timed=True)

    def test_unanswered_history_then_phone_returns(self):
        for profile, channel in [('AAP', AAP), ('IAP2', IAP2)]:
            with self.subTest(profile=profile):
                events = self.cold_replay([], {220:channel, 224:'echo ready >phone-state'}, 260)
                calls = [x.split() for x in events if ' history_autoconnect ' in x]
                self.assertEqual([x[-1] for x in calls[:7]],
                                 ['quiet=5','quiet=10','quiet=15','quiet=20','quiet=20','quiet=30','quiet=30'])
                self.assertGreaterEqual(len(calls), 8)
                self.assertLess(int(calls[-1][0]), 220)
                for call, following in zip(calls, calls[1:]):
                    gap = int(following[0]) - int(call[0])
                    self.assertIn(gap - 10 - int(call[-1].split('=')[1]), range(3))
                self.assertIn('220 priority_incoming service=' + profile, events)

    def test_late_registry_resumes_priority_loop(self):
        phones = [(ANDROID,'AAP'), (IPHONE,'IAP2')]
        events = self.cold_replay(phones, {
            1:'mv /tmp/bluetooth/services /tmp/cache',
            80:'mv /tmp/cache /tmp/bluetooth/services',
        }, 145)
        self.assertGreater(sum(' history_autoconnect ' in e for e in events), 1)
        self.assertFalse(any(' history_autoconnect ' in e and int(e.split()[0]) >= 80 for e in events))
        turns = [e.split()[-1] for e in events if ' priority_attempt ' in e]
        self.assertEqual(turns[:4], ['service=IAP2','service=AAP'] * 2)

    def test_no_generic_during_manual_or_active_radio(self):
        for guard in ['touch manual-pairing','touch iap2-wifi-request',
                      "echo '> ACL 02:00:00:00:00:11 handle 1' >/tmp/acl"]:
            with self.subTest(guard=guard):
                events = self.cold_replay([], {2:guard}, 55)
                self.assertFalse(any(' history_autoconnect ' in e for e in events))

    def test_quiet_period_after_each_failure(self):
        events = self.replay([(IPHONE, "IAP2")], {}, 222, timed=True)
        calls = [int(line.split()[0]) for line in events if " priority_attempt " in line]
        ends = [int(line.split()[0]) for line in events if " priority_backoff " in line]
        delays = [int(line.split("seconds=")[1]) for line in events if " priority_backoff " in line]
        expected = [5, 10, 15, 20, 20, 30, 30]
        self.assertEqual(delays[:7], expected)
        self.assertEqual([start - end for start, end in zip(calls[1:8], ends)], expected)

    def test_iphone_initiates_during_cooldown_and_success_resets_delay(self):
        events = self.replay([(IPHONE, "IAP2")], {
            31: IAP2, 33: "echo ready >phone-state",
            38: "rm /tmp/rfcomm_IAP2; echo waiting >phone-state",
        }, 54, timed=True)
        self.assertIn("30 priority_backoff service=IAP2 failures=2 seconds=10", events)
        self.assertIn("31 priority_incoming service=IAP2", events)
        self.assertIn("31 priority_negotiating candidate=incoming service=IAP2", events)
        delays = [line.split("seconds=")[1] for line in events if " priority_backoff " in line]
        self.assertEqual(delays, ["5", "10", "5"])

    def test_incoming_android_during_unanswered_iphone_dial(self):
        events = self.replay([(IPHONE, "IAP2"), (ANDROID, "AAP")], {
            7: AAP, 11: "echo ready >phone-state", 15: IAP2,
        }, 30)
        self.assertIn("priority_incoming service=AAP", events)
        self.assertIn("STAGE AUTO_SELECT platform=aa-wireless", events)
        self.assertEqual(events.count(f"bt --connect {IPHONE} IAP2"), 1)
        self.assertNotIn("priority_incoming service=IAP2", events)

    def test_incoming_iphone_waits_for_android_negotiation(self):
        events = self.replay([(ANDROID, "AAP"), (IPHONE, "IAP2")], {
            1: AAP, 15: IAP2, 19: "touch phone-restart", 25: "echo ready >phone-state",
        }, 35, preference="android-auto")
        self.assertLess(events.index("priority_finished candidate=1 service=AAP reason=receiver_failed"),
                        events.index("priority_incoming service=IAP2"))

    def test_old_profile_cannot_bypass_cooldown_after_iap2_exit(self):
        events = self.replay([(IPHONE, "IAP2")], {
            1: IAP2, 8: "cp priority-carplay priority-iap2-failed",
        }, 20, timed=True)
        self.assertIn("8 priority_finished candidate=1 service=IAP2 reason=iap2_exit", events)
        self.assertEqual([int(line.split()[0]) for line in events if " priority_attempt " in line],
                         [5, 13])
        self.assertFalse(any(" priority_incoming " in line for line in events))

    def test_three_absent_phones_repeat_in_configured_order(self):
        phones = [(SECOND_ANDROID, "AAP"), (IPHONE, "IAP2"), (ANDROID, "AAP")]
        events = self.replay(phones, {}, 59)
        calls = [line.split()[2] for line in events if line.startswith("bt --connect ")]
        self.assertEqual(calls, [IPHONE, SECOND_ANDROID, ANDROID] * 2)

    def test_persistent_android_loses_turn_then_returning_iphone_connects(self):
        events = self.replay([(IPHONE, "IAP2"), (ANDROID, "AAP")], {
            1: AAP,
            3: f"echo '> ACL {ANDROID} handle 1' >/tmp/acl",
            68: IAP2,
            72: "echo ready >phone-state",
        }, 119)
        turns = [line.split()[-1] for line in events if line.startswith("priority_attempt ")]
        self.assertEqual(turns, ["service=IAP2", "service=AAP", "service=IAP2"])
        self.assertEqual(events.count(f"bt --connect {IPHONE} IAP2"), 2)
        self.assertIn("priority_negotiating candidate=1 service=IAP2", events)

    def test_receiver_exit_and_session_end(self):
        events = self.replay([(IPHONE, "IAP2"), (ANDROID, "AAP")], {
            1: AAP, 22: 'kill -PIPE "$(cat /tmp/aa-pid)"', 31: IAP2,
            34: "echo ready >phone-state", 60: "echo waiting >phone-state",
        }, 66)
        turns = [line.split()[-1] for line in events if line.startswith("priority_attempt ")]
        self.assertEqual(turns, ["service=IAP2", "service=AAP", "service=IAP2", "service=IAP2"])
        self.assertIn("auto_receiver_exit platform=aa-wireless exit=141", events)
        self.assertIn("priority_restart reason=session_ended", events)

    def test_failed_start_marker_advances_turn(self):
        events = self.replay([(IPHONE, "IAP2"), (ANDROID, "AAP")], {
            1: AAP, 21: "touch phone-restart",
        }, 33)
        self.assertIn("priority_finished candidate=2 service=AAP reason=receiver_failed", events)
        self.assertEqual(events.count(f"bt --connect {IPHONE} IAP2"), 2)
        self.assertEqual(events.count("auto_receiver_start platform=aa-wireless"), 1)

    def test_one_handset_exposing_two_profiles_has_one_turn(self):
        events = self.replay([(IPHONE, "IAP2"), (ANDROID, "AAP")], {
            1: "ln -sf /dev/rfcomm1 /tmp/rfcomm_IAP2; " + AAP,
        }, 20)
        self.assertEqual([event for event in events if event.startswith("priority_attempt")],
                         ["priority_attempt candidate=1 total=2 service=IAP2",
                          "priority_attempt candidate=2 total=2 service=AAP"])

    def test_first_pairing_with_empty_list(self):
        events = self.replay([], {3: AAP, 12: "echo ready >phone-state"}, 25)
        self.assertIn("STAGE AUTO_SELECT platform=aa-wireless", events)
        self.assertFalse(any(event.startswith("bt --connect") for event in events))

    def test_android_preference_and_no_competing_attempts_while_ready(self):
        events = self.replay([(IPHONE, "IAP2"), (ANDROID, "AAP")], {
            1: AAP + "; " + IAP2, 12: "echo ready >phone-state",
        }, 65, preference="android-auto")
        self.assertEqual([line for line in events if line.startswith("priority_attempt ")],
                         ["priority_attempt candidate=1 total=2 service=AAP"])
        self.assertIn("STAGE AUTO_SELECT platform=aa-wireless", events)


if __name__ == "__main__":
    unittest.main()
