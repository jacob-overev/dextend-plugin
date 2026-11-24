# Dextend | Developed by Overev
"""Launch the production receiver with a recording mount system call."""
import json
from pathlib import Path
import subprocess
import tempfile

from fixtures import HostCase, ROOT


WRAPPERS = r"""
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <unistd.h>

static int step(const char *name)
{
    puts(name);
    if (getenv("FAULT") && !strcmp(getenv("FAULT"), name)) {
        errno = EIO;
        return -1;
    }
    return 0;
}

int __wrap_unshare(int flags)
{
    assert(flags == CLONE_NEWNS);
    return step("unshare");
}

int __wrap_mount(const char *from, const char *to, const char *type, unsigned long flags,
                 const void *options)
{
    assert(!type && !options);
    if (!from) {
        assert(!strcmp(to, "/") && flags == (MS_REC | MS_PRIVATE));
        return step("private");
    }
    assert(flags == MS_BIND);
    assert(!strncmp(from, "/tmp/yamaha-sdl/", strlen("/tmp/yamaha-sdl/")));
    if (step(to))
        return -1;
    FILE *file = fopen(from, "rb");
    assert(file);
    printf("data=");
    int ch;
    while ((ch = fgetc(file)) != EOF)
        printf("%02x", ch);
    puts("");
    assert(!ferror(file) && !fclose(file));
    return 0;
}

int __wrap_execv(const char *path, char *const args[])
{
    assert(!getenv("LD_PRELOAD"));
    printf("exec=%s\n", path);
    for (unsigned i = 0; args[i]; i++)
        printf("arg=%s\n", args[i]);
    if (!strcmp(path, "/bin/sh")) {
        assert(getenv("YAMAHA_PHONE_AUTO") && !strcmp(getenv("YAMAHA_PHONE_AUTO"), "1"));
        assert(!getenv("YAMAHA_AA_MODE") && !getenv("YAMAHA_AA_PEER"));
    }
    exit(0);
}
"""


class ReceiverLaunchTests(HostCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        source = Path(temp.name) / "syscalls.c"
        source.write_text(WRAPPERS)
        cls.binary = Path(temp.name) / "receiver"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-Os",
                        ROOT / "src/native/receiver-native.c", source,
                        "-Wl,--wrap=unshare,--wrap=mount,--wrap=execv", "-o", cls.binary], check=True)

    def launch(self, *args, fault="", rc=0):
        driver = """
            set -eu
            mkdir -p /tmp/yamaha-sdl
            printf '{"AndroidWorkMode":4,"BtAudio":0}' >/etc/riddle.conf
            printf '{"BtAudio":0,"cached":1}' >/tmp/.riddle.conf
            printf '\\004\\000\\000\\000' >/etc/android_work_mode
            exec receiver "$@"
        """
        run = self.shell("src/native/receiver-native.c", *args, driver=driver,
                         commands={"receiver": self.binary}, env={
                             "FAULT": fault, "YAMAHA_AA_MODE": "2", "YAMAHA_AA_PEER": "fixture",
                         })
        self.assertEqual(run.returncode, rc, run.stderr)
        self.assertEqual((self.root / "tmp/.riddle.conf").read_bytes(), b'{"BtAudio":0,"cached":1}')
        return run.stdout.decode().splitlines(), run.stderr.decode()

    def test_each_entry_point_selects_its_private_files_and_program(self):
        call = ["unshare", "private"]
        self.assertEqual(self.launch("--probe")[0], call + ["DEXTEND_NATIVE_NAMESPACE_AVAILABLE"])
        for argv, program, arguments, mode in (
            (["--probe-phone-audio"], "/usr/sbin/riddleBoxCfg", ["riddleBoxCfg", "-g", "BtAudio"], "cp"),
            (["--phone-audio", "/usr/sbin/AppleCarPlay", "extra"], "/usr/sbin/AppleCarPlay",
             ["/usr/sbin/AppleCarPlay", "extra"], "cp"),
            (["--phone-audio", "/usr/sbin/ARMiPhoneIAP2"], "/usr/sbin/ARMiPhoneIAP2",
             ["/usr/sbin/ARMiPhoneIAP2"], "cp"),
            (["--android-auto"], "/usr/sbin/ARMAndroidAuto", ["/usr/sbin/ARMAndroidAuto"], "aa"),
            (["--probe-auto-runtime"], None, [], "auto"),
            (["--auto-runtime"], "/bin/sh", ["sh", "./boot-live.sh"], "auto"),
        ):
            with self.subTest(argv=argv):
                lines, _ = self.launch(*argv)
                self.assertEqual(lines[:3], call + ["/etc/riddle.conf"])
                self.assertEqual(lines[4], "/tmp/.riddle.conf")
                original = [{"AndroidWorkMode": 4, "BtAudio": 0}, {"BtAudio": 0, "cached": 1}]
                changes = {"cp": {"BtAudio": 1}, "auto": {"AndroidWorkMode": 1},
                           "aa": {"AndroidAutoWidth": 624, "AndroidAutoHeight": 352,
                                  "ScreenDPI": 120, "KnobMode": 0}}[mode]
                for index, old in zip((3, 5), original):
                    self.assertTrue(lines[index].startswith("data="))
                    self.assertEqual(json.loads(bytes.fromhex(lines[index][5:])), old | changes)
                rest = ["/etc/android_work_mode", "data=01000000"] if mode == "auto" else []
                if program:
                    rest += ["exec=" + program, *["arg=" + arg for arg in arguments]]
                self.assertEqual(lines[6:], rest)
                private = list((self.root / "tmp/yamaha-sdl").glob("bt-audio-*"))
                self.assertEqual(len(private), 2 if mode == "auto" else 0)
                for path in private:
                    path.unlink()

    def test_selected_dpi_reaches_both_aa_overlays_and_session(self):
        config = self.root / "etc/yamaha-sdl/aa-video.conf"
        config.parent.mkdir(parents=True)
        geometry = [656, 368, 80, 60, 48, 56]
        session = self.root / "tmp/yamaha-sdl/aa-video-session"
        for profile, dpi in [(geometry, 120), (geometry + [183], 183)]:
            with self.subTest(profile=profile):
                canonical = json.dumps(profile, separators=(",", ":")).encode()
                config.write_bytes(canonical)
                lines, _ = self.launch("--android-auto")
                for index in (3, 5):
                    overlay = json.loads(bytes.fromhex(lines[index][5:]))
                    self.assertEqual(
                        (overlay["AndroidAutoWidth"], overlay["AndroidAutoHeight"], overlay["ScreenDPI"]),
                        (656, 368, dpi))
                self.assertEqual(session.read_bytes(), canonical)
                self.assertEqual(config.read_bytes(), canonical)
        session.unlink()
        for mode in [("--auto-runtime",), ("--phone-audio", "/usr/sbin/AppleCarPlay")]:
            with self.subTest(mode=mode):
                lines, _ = self.launch(*mode)
                for index in (3, 5):
                    self.assertNotIn("ScreenDPI", json.loads(bytes.fromhex(lines[index][5:])))
                self.assertFalse(session.exists())

    def test_each_failed_mount_stops_before_exec_and_reports_its_stage(self):
        stages = {"unshare": "namespace", "private": "namespace",
                  "/etc/riddle.conf": "persistent_config_bind",
                  "/tmp/.riddle.conf": "cached_config_bind",
                  "/etc/android_work_mode": "android_mode_bind"}
        for fault, stage in stages.items():
            with self.subTest(fault=fault):
                lines, error = self.launch("--auto-runtime", fault=fault, rc=2)
                self.assertEqual(lines[-1], fault)
                self.assertFalse(any(line.startswith("exec=") for line in lines))
                self.assertIn("refused stage=" + stage, error)

    def test_unrecognized_mode_or_program_stops_before_isolation(self):
        for args in ([], ["--unknown"], ["--phone-audio"], ["--phone-audio", "/bin/sh"],
                     ["--android-auto", "unexpected"]):
            with self.subTest(args=args):
                self.assertEqual(self.launch(*args, rc=2)[0], [])
