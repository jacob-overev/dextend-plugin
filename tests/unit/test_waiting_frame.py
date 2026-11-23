# Dextend | Developed by Overev
"""Check overlay placement and fallback for missing or out-of-range device readings."""
from pathlib import Path
import hashlib
import sys
import subprocess
import tempfile
from fixtures import HostCase, ROOT


def idr_slice(first_mb, prefix=b"\0\0\1"):
    digits = f"{first_mb + 1:b}"
    bits = "0" * (len(digits) - 1) + digits + "1" * 24
    bits += "1" * (-len(bits) % 8)
    return prefix + b"\x65" + int(bits, 2).to_bytes(len(bits) // 8, "big")


class PackagedCardTests(HostCase):
    def stage(self, output, version):
        return subprocess.run([sys.executable, ROOT / "tools/build-waiting.py", output,
                               "--version", version], capture_output=True)

    def test_release_version_changes_metadata_only(self):
        for version in ("1.7-beta", "next-build"):
            with self.subTest(version=version):
                output = self.root / version
                run = self.stage(output, version)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual({p.name for p in output.iterdir()}, {"waiting.h264", "waiting-version"})
                self.assertEqual((output / "waiting-version").read_text(), version + "\n")
                card = (output / "waiting.h264").read_bytes()
                self.assertEqual(hashlib.sha256(card).hexdigest(),
                                 "8cfcef72d744ec49d94c4de744e42e4163712fd216ac2c062516b3c15c4da616")

    def test_boot_uses_renderer_even_with_legacy_static_override(self):
        run_dir = self.root / "tmp/yamaha-sdl"
        run_dir.mkdir(parents=True)
        store = self.root / "etc/yamaha-sdl"
        store.mkdir(parents=True)
        (store / "static-waiting").touch()
        (run_dir / "debug-log.sh").write_text("debug() { :; }\n")
        for worker in ("supervise-ccu.sh", "supervise-phone.sh", "supervise-aa.sh", "supervise-auto.sh"):
            (run_dir / worker).write_text("exec /bin/sleep 5\n")
        (run_dir / "prepare-auto-radio.sh").write_text("exit 0\n")
        bridge = run_dir / "yamaha-sdl-live"
        bridge.write_text('#!/bin/sh\nprintf "%s\\n" "$DEXTEND_CARD_DIR" "$YAMAHA_WAITING_FRAME" >/tmp/selected\n'
                          'rm /etc/yamaha-sdl/enabled\n')
        bridge.chmod(0o700)
        clock = self.root / "sleep"
        clock.write_text("#!/bin/sh\nexec /bin/sleep 0.01\n")
        clock.chmod(0o700)
        aa = {"YAMAHA_AOA_DRIVER": "independent", "YAMAHA_CARPLAY_SOCKET": "/var/run/adb-driver"}
        selected = self.root / "tmp/selected"
        for mode in ({}, {"YAMAHA_INPLACE_TRANSITIONS": "1"}, {"YAMAHA_PHONE_AUTO": "1"},
                     {**aa, "YAMAHA_AA_MODE": "usb"}, {**aa, "YAMAHA_AA_MODE": "wireless"},
                     {"YAMAHA_WAITING_FRAME": "/tmp/explicit.h264"}):
            with self.subTest(mode=mode):
                (store / "enabled").touch()
                selected.unlink(missing_ok=True)
                run = self.shell("src/runtime/boot-live.sh", env={"YAMAHA_INIT_DELAY": "0", **mode},
                                 commands={"sleep": clock})
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(selected.read_text().strip(),
                                 "/tmp/dextend-service")

    def test_invalid_version_and_existing_output_fail_before_writing(self):
        output = self.root / "card"
        for version in ("", "invalid version", "v" * 17):
            with self.subTest(version=version):
                self.assertNotEqual(self.stage(output, version).returncode, 0)
                self.assertFalse(output.exists())
        output.mkdir()
        (output / "waiting.h264").write_bytes(b"untouched")
        self.assertNotEqual(self.stage(output, "1.7-beta").returncode, 0)
        self.assertEqual((output / "waiting.h264").read_bytes(), b"untouched")


class WaitingFrameTests(HostCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.program = Path(tmp.name) / "waiting"
        subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", ROOT / "src/native/waiting-frame.c",
                        "-o", cls.program], check=True)

    def setUp(self):
        super().setUp()
        self.header = b"\0\0\0\1\x67\x64\0\x1f" + idr_slice(0)
        self.rows = [idr_slice(mb) for mb in range(630, 831, 40)]
        self.base, self.strip, self.font = [self.root / n for n in ("base", "strip", "font")]
        self.base.write_bytes(self.header + b"".join(self.rows))
        self.strip.write_bytes(b"\x10" * (160 * 96 * 3 // 2))
        self.font.write_bytes(b"".join(bytes([code]) * (7 * 12) for code in range(32, 127)))

    def frame(self, fields=("1.4-beta", "2026.07.31.1733", "YMA0-WN16-0003"), rc=0):
        run = subprocess.run([self.program, self.base, self.strip, self.font, *fields],
                             capture_output=True, timeout=2)
        self.assertEqual(run.returncode, rc, run.stderr)
        if rc:
            self.assertEqual(run.stdout, b"")
        return run.stdout

    def test_only_the_six_overlay_slices_are_replaced(self):
        out = self.frame()
        self.assertTrue(out.startswith(self.header))
        slices = out[len(self.header):].split(b"\0\0\0\1\x65")
        self.assertEqual(slices[0], b"")
        self.assertEqual(len(slices[1:]), 6)
        self.assertTrue(all(len(s) >= 3840 for s in slices[1:]))
        self.assertEqual(out, self.frame())

    def test_each_unavailable_reading_uses_the_dash_glyph(self):
        valid = ("1.4-beta", "OEM.02", "PCB_04")
        for index in range(3):
            fields = list(valid)
            fields[index] = "-"
            fallback = self.frame(fields)
            self.assertNotEqual(fallback, self.frame(valid))
            for value in ("", "OEM 02", "x" * 17, "zażółć", "line\nbreak"):
                with self.subTest(field=index, value=value):
                    fields[index] = value
                    self.assertEqual(self.frame(fields), fallback)
            fields[index] = "x" * 16
            self.assertNotEqual(self.frame(fields), fallback)

    def test_missing_replacement_row_or_partial_final_nal_yields_no_output(self):
        for index in range(6):
            with self.subTest(index=index):
                self.base.write_bytes(self.header + b"".join(self.rows[:index] + self.rows[index+1:]))
                self.frame(rc=2)
        self.base.write_bytes(self.header + b"".join(self.rows) + b"\0\0\1")
        self.frame(rc=2)

    def test_one_duplicated_row_cannot_substitute_for_a_missing_row(self):
        for missing in range(6):
            with self.subTest(missing=missing):
                rows = self.rows.copy()
                rows[missing] = rows[(missing + 1) % 6]
                self.base.write_bytes(self.header + b"".join(rows))
                self.frame(rc=2)

    def test_required_input_lengths(self):
        for path in (self.strip, self.font):
            original = path.read_bytes()
            for data in (b"", original[:-1], original + b"x"):
                with self.subTest(path=path.name, size=len(data)):
                    path.write_bytes(data)
                    self.frame(rc=2)
            path.write_bytes(original)
        self.base.write_bytes(bytes(131073))
        self.frame(rc=2)
