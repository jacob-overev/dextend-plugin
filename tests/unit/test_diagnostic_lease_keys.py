# Dextend | Developed by Overev
"""The diagnostic lease owns only the detected interface; undo owns only its key."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from fixtures import HostCase, ROOT


class LeaseTests(HostCase):
    def setUp(self):
        super().setUp()
        service = self.root / "tmp/dextend-service"
        service.mkdir(parents=True)
        api = service / "debug-api"
        api.write_text('#!/bin/sh\ntest "$1" = --iface && echo wlan2\n')
        api.chmod(0o700)
        self.ifconfig = self.root / "ifconfig"
        self.ifconfig.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >> /tmp/call\n')
        self.ifconfig.chmod(0o700)

    def check(self, action, expected, rc=0, **settings):
        call = self.root / "tmp/call"
        call.unlink(missing_ok=True)
        run = self.shell("src/diagnostics/runtime/dhcp.sh", action,
                         env={"interface": "wlan2", "ip": "10.0.1.10", **settings},
                         commands={"ifconfig": self.ifconfig})
        self.assertEqual(run.returncode, rc, run.stderr)
        self.assertEqual(call.read_text().splitlines() if call.exists() else [], expected)

    def test_lease_actions_and_default_netmask(self):
        for action in ("bound", "renew"):
            for mask in ("", "255.255.0.0"):
                with self.subTest(action=action, mask=mask):
                    self.check(action, ["wlan2", "10.0.1.10", "netmask",
                                        mask or "255.255.255.0", "up"], subnet=mask,
                               router="10.0.1.1", dns="10.0.1.2")
        self.check("deconfig", ["wlan2", "0.0.0.0", "up"])
        self.check("unknown", [])

    def test_rejects_wrong_interface_and_invalid_lease(self):
        for action in ("bound", "renew", "deconfig"):
            for interface in ("", "wlan0", "wlan1"):
                with self.subTest(action=action, interface=interface):
                    self.check(action, [], 1, interface=interface)
        for field in ("subnet", "ip"):
            for value in ("256.0.0.1", "10.0.1", "10.0.0.1.", "10.a.0.1", "-1.0.0.0"):
                with self.subTest(field=field, value=value):
                    self.check("bound", [], 1, **{field: value})


class ServiceKeyTests(HostCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.program = Path(tmp.name) / "key"
        subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", ROOT / "src/native/service-key.c",
                        "-o", cls.program], check=True)

    def undo(self, original, installed, current, expected, rc=0):
        args = []
        for name, data in (("before", original), ("installed", installed), ("now", current)):
            path = self.root / name
            path.write_bytes(data)
            args.append(path)
        run = subprocess.run([self.program, *args], capture_output=True, timeout=2)
        self.assertEqual((run.returncode, run.stdout), (rc, expected))
        self.assertEqual(args[-1].read_bytes(), current)

    def test_unique_insertion_is_removed_and_every_other_byte_is_retained(self):
        for original in (b"", b"owner\n", b"owner"):
            separator = b"\n" if original and not original.endswith(b"\n") else b""
            owned = separator + b"ssh-ed25519 fixture service\n"
            for before in (b"", b"earlier\n"):
                for after in (b"", b"later\n", b"later without newline"):
                    with self.subTest(original=original, before=before, after=after):
                        installed = original + owned
                        self.undo(original, installed, before + installed + after,
                                  before + original + after)

    def test_already_restored_or_ambiguous_journal(self):
        before = b"owner\n"
        key = b"ssh-ed25519 fixture service\n"
        self.undo(before, before + key, before, before)
        for current in (b"edited\n", before + key + key, before + key.replace(b"service", b"user")):
            with self.subTest(current=current):
                self.undo(before, before + key, current, b"", 3)
        for entry in (b"", b"other\n", key.rstrip(), key + b"second\n", b"ssh-ed25519 x\0y\n"):
            with self.subTest(entry=entry):
                self.undo(before, before + entry, before + entry, b"", 2)

    def test_exact_file_size_limit(self):
        key = b"ssh-ed25519 fixture\n"
        for size in (65535, 65536, 65537):
            with self.subTest(size=size):
                before = b"x" * (size - len(key) - 1) + b"\n"
                installed = before + key
                self.undo(before, installed, installed, before if size <= 65536 else b"",
                          0 if size <= 65536 else 2)
