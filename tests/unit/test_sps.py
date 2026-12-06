# Dextend | Developed by Overev
"""Generate tiny legal H.264 headers and compare exact cropped RBSP bytes."""
import ctypes
from pathlib import Path
import subprocess
import tempfile
import unittest

from fixtures import ROOT

HIGH = (100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135)
PROFILES = (66, 77, 88, *HIGH)


def golomb(value):
    digits = f"{value + 1:b}"
    return "0" * (len(digits) - 1) + digits


def sps(profile=66, level=31, poc=0, chroma=1, depth=0, width=49,
        height=29, progressive=1, crop=None, scaling=False):
    # Width and height are macroblocks minus one. Crop is in chroma units.
    bits = f"{profile:08b}00000000{level:08b}" + golomb(0)
    if profile in HIGH:
        bits += golomb(chroma) + golomb(depth) * 2 + "0" + str(int(scaling))
        if scaling:
            bits += "1" + golomb(0) * 16 + "0" * 7
    bits += golomb(0) + golomb(poc)
    if poc == 0:
        bits += golomb(0)
    elif poc == 1:
        bits += "1" + golomb(0) * 2 + golomb(2) + golomb(1) + golomb(2)
    bits += golomb(1) + "0" + golomb(width) + golomb(height) + str(progressive)
    bits += "1" + ("0" if crop is None else "1" + "".join(map(golomb, crop)))
    bits += "01"  # no VUI, rbsp_stop_one_bit
    bits += "0" * (-len(bits) % 8)
    nal = bytearray(b"\x67")
    for pos in range(0, len(bits), 8):
        octet = int(bits[pos:pos + 8], 2)
        if nal[-2:] == b"\0\0" and octet <= 3:
            nal.append(3)
        nal.append(octet)
    return bytes(nal)


class CropTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        library = Path(tmp.name) / "sps.so"
        wrapper = b'''#include "aa-sps.h"
int crop(const unsigned char *p, size_t n, unsigned char *out, const unsigned *v) {
    struct aa_geometry g = {640, 360, v[0], v[1], v[2], v[3]};
    return aa_crop_sps(p, n, out, &g);
}
'''
        subprocess.run(["cc", "-shared", "-fPIC", "-Wall", "-Wextra", "-Werror",
                        "-I", str(ROOT / "src/native"), "-x", "c", "-", "-o", library],
                       input=wrapper, check=True)
        cls.lib = ctypes.CDLL(str(library))
        cls.lib.crop.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p,
                                 ctypes.POINTER(ctypes.c_uint)]
        cls.lib.crop.restype = ctypes.c_int

    def crop(self, data, margins=(44, 76, 32, 40)):
        output = ctypes.create_string_buffer(1024)
        n = self.lib.crop(data, len(data), output, (ctypes.c_uint * 4)(*margins))
        return output.raw[:n]

    def test_profiles_and_picture_order_modes_preserve_unrelated_bits(self):
        for profile in PROFILES:
            for poc in (0, 1, 2):
                for margins in ((0, 0, 0, 0), (44, 76, 32, 40), (798, 0, 0, 478)):
                    with self.subTest(profile=profile, poc=poc, margins=margins):
                        offsets = tuple(v // 2 for v in margins)
                        self.assertEqual(self.crop(sps(profile, poc=poc), margins),
                                         sps(profile, poc=poc, crop=offsets))

    def test_existing_zero_crop_and_scaling_matrix_are_preserved(self):
        for profile in HIGH:
            with self.subTest(profile=profile):
                header = sps(profile, scaling=True, crop=(0, 0, 0, 0))
                self.assertEqual(self.crop(header), sps(profile, scaling=True, crop=(22, 38, 16, 20)))

    def test_unsupported_streams_are_left_to_the_receiver_fallback(self):
        cases = [dict(profile=99), dict(level=32), dict(poc=3), dict(progressive=0),
                 dict(width=48), dict(width=50), dict(height=28), dict(height=30),
                 dict(profile=100, chroma=2), dict(profile=100, depth=1)]
        cases += [dict(crop=tuple(int(i == j) for j in range(4))) for i in range(4)]
        for case in cases:
            with self.subTest(case=case):
                self.assertEqual(self.crop(sps(**case)), b"")

    def test_incomplete_or_non_sps_nals_never_emit_a_replacement(self):
        header = sps()
        for n in range(len(header)):
            with self.subTest(length=n):
                self.assertEqual(self.crop(header[:n]), b"")
        for data in (b"\x68" + header[1:], header + b"\x00\x00\x03",
                     header + b"\x00\x00\x03\x04", header.ljust(513, b"\x80")):
            with self.subTest(data=data[:16], length=len(data)):
                self.assertEqual(self.crop(data), b"")
