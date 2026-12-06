# Dextend | Developed by Overev
"""Host-only helpers. Firmware scripts see a disposable /etc, /tmp and /dev."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class HostCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def shell(self, source, *args, env=None, body=b"", commands=None, driver=None):
        # Use production absolute paths. Only the fixture tree is writable.
        cmd = ["bwrap", "--die-with-parent", "--unshare-all", "--tmpfs", "/",
               "--ro-bind", "/usr", "/usr", "--tmpfs", "/usr/sbin", "--symlink", "usr/bin", "/bin",
               "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
               "--ro-bind", "/etc/alternatives", "/etc/alternatives",
               "--dev", "/dev", "--proc", "/proc", "--ro-bind", str(ROOT), "/source"]
        for name in ("tmp", "etc/yamaha-sdl", "sys", "var/log"):
            directory = self.root / name
            directory.mkdir(parents=True, exist_ok=True)
            cmd += ["--bind", str(directory), "/" + name]
        for name, binary in (commands or {}).items():
            cmd += ["--ro-bind", str(binary), "/usr/sbin/" + name]
        cmd += ["sh"]
        if driver is not None:
            cmd += ["-c", driver]
        cmd += ["/source/" + source, *args]
        return subprocess.run(cmd, input=body, capture_output=True, timeout=10,
                              env={"PATH": "/usr/sbin:/usr/bin:/bin", "LC_ALL": "C", **(env or {})})
