# Dextend | Developed by Overev
"""Run the public build entry point with an observable gate and ARM compiler."""
import shutil
import subprocess
from fixtures import HostCase, ROOT


class BuildGateTests(HostCase):
    def setUp(self):
        super().setUp()
        self.script = self.root / "build-release.sh"
        shutil.copyfile(ROOT / "build-release.sh", self.script)
        (self.root / "VERSION").write_text("1.4-beta\n")
        (self.root / "tools").mkdir()
        (self.root / "src/aoa").mkdir(parents=True)
        self.gate = self.root / "tools/test-unit.sh"
        module = self.root / "src/aoa/build-module.sh"
        module.write_text('echo module >> "$TRACE"\nexit 43\n')
        self.out = self.root / "release"
        self.trace = self.root / "calls"

    def build(self, unit_status):
        self.gate.write_text(f'echo unit >> "$TRACE"\nexit {unit_status}\n')
        return subprocess.run(["sh", self.script, self.out], capture_output=True,
                              env={"PATH": "/usr/bin:/bin", "TRACE": str(self.trace)})

    def test_failing_units_stop_before_arm_or_output_creation(self):
        run = self.build(42)
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(self.trace.read_text().splitlines(), ["unit"])
        self.assertFalse(self.out.exists())

    def test_passing_units_reach_compiler_once(self):
        run = self.build(0)
        self.assertEqual(run.returncode, 43, run.stderr)
        self.assertEqual(self.trace.read_text().splitlines(), ["unit", "module"])

    def test_preexisting_output_is_preserved(self):
        self.out.mkdir()
        sentinel = self.out / "previous.img"
        sentinel.write_bytes(b"preserved")
        self.assertNotEqual(self.build(0).returncode, 0)
        self.assertEqual(sentinel.read_bytes(), b"preserved")
        self.assertFalse(self.trace.exists())
