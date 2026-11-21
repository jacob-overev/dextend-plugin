# Dextend | Developed by Overev
"""Check overlay placement and fallback for missing or out-of-range device readings."""
from pathlib import Path
import subprocess
import tempfile
from fixtures import HostCase, ROOT


def idr_slice(first_mb, prefix=b"\0\0\1"):
    digits = f"{first_mb + 1:b}"
    bits = "0" * (len(digits) - 1) + digits + "1" * 24
    bits += "1" * (-len(bits) % 8)
    return prefix + b"\x65" + int(bits, 2).to_bytes(len(bits) // 8, "big")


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
