# Dextend | Developed by Overev
"""Check an independently constructed service bundle, including its OEM remover."""
import hashlib
import io
import lzma
import sys
import tarfile
import unittest

from fixtures import ROOT

sys.path.insert(0, str(ROOT / "tools"))
from build_usb import restore_inputs
from service_package import verify_service


class ServiceBundleTests(unittest.TestCase):
    version = "1.4-beta"
    binaries = ("ath.ko", "ath9k_hw.ko", "ath9k_common.ko", "ath9k_htc.ko",
                "wpa_supplicant", "dropbearmulti", "debug-api", "updater-http",
                "phone-policy", "service-key")

    @classmethod
    def setUpClass(cls):
        # The verifier reads the ELF class, endianness and target machine.
        elf = b"\x7fELF\x01\x01" + bytes(12) + b"\x28\x00"
        cls.files = dict.fromkeys(cls.binaries, elf)
        for name in ("htc_9271.fw", "service.sh", "dhcp.sh", "keys.sh", "borrow-key.sh",
                     "restore-cgi.sh", "start-updater.sh", "updater-api.sh", "updater-worker.sh",
                     "updater-events.sh", "usb-log-recorder.sh", "diagnostics.sh", "recovery.sh",
                     "web/update/index.html"):
            cls.files[name] = b"fixture"
        cls.files.update({
            "authorized_keys": b"ssh-ed25519 " + b"A" * 68 + b" dextend-service\n",
            "web/index.html": b"<i data-plugin-version>1.4-beta</i>" * 2,
            "waiting-version": b"1.4-beta\n",
        })
        cls.files.update({"restore/" + n: data for n, data in restore_inputs(cls.version).items()})

    def payload(self, files):
        files = dict(files)
        checks = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                         for name, data in sorted(files.items()))
        files.setdefault("SHA256SUMS", checks.encode())
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode="w") as archive:
            for name, data in files.items():
                member = tarfile.TarInfo(name)
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
        return lzma.compress(raw.getvalue(), format=lzma.FORMAT_ALONE, preset=0)

    def test_complete_bundle_and_optional_version_check(self):
        blob = self.payload(self.files)
        self.assertEqual(verify_service(blob, self.version), len(lzma.decompress(blob)))
        # Older bundles had no independent phone policy or recovery guard.
        old = {n: v for n, v in self.files.items() if n not in ("phone-policy", "recovery.sh")}
        self.assertGreater(verify_service(self.payload(old)), 0)
        with self.assertRaises(ValueError):
            verify_service(self.payload(old), self.version)

    def test_omitting_any_component_prevents_release(self):
        for name in self.files:
            with self.subTest(missing=name):
                rest = self.files.copy()
                del rest[name]
                with self.assertRaises(ValueError):
                    verify_service(self.payload(rest), self.version)

    def test_every_executable_requires_arm32_little_endian(self):
        for name in self.binaries:
            for field, offset in (("magic", 0), ("class", 4), ("encoding", 5), ("machine", 18)):
                with self.subTest(name=name, field=field):
                    bad = bytearray(self.files[name])
                    bad[offset] ^= 1
                    with self.assertRaisesRegex(ValueError, "ARM little-endian"):
                        verify_service(self.payload({**self.files, name: bytes(bad)}), self.version)

    def test_checksum_version_panel_restore_and_inventory_are_checked_independently(self):
        for name, data, reason in [
            ("waiting-version", b"old\n", "version differs"),
            ("web/index.html", b"<b data-plugin-version>1.4-beta</b>", "Panel version differs"),
            ("restore/transaction.sh", b"old procedure", "restore procedure differs"),
            ("extra-script.sh", b"unused", "inventory mismatch"),
            ("authorized_keys", b"", "one public Ed25519"),
            ("SHA256SUMS", b"", "checksums incomplete"),
        ]:
            with self.subTest(member=name), self.assertRaisesRegex(ValueError, reason):
                verify_service(self.payload({**self.files, name: data}), self.version)

    def test_incomplete_and_concatenated_streams_are_refused(self):
        blob = self.payload(self.files)
        for data in (blob[:-1], blob + b"\0", blob + blob):
            with self.subTest(size=len(data)), self.assertRaisesRegex(ValueError, "bounds/trailing"):
                verify_service(data, self.version)
