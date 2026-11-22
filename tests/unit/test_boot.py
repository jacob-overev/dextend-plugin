# Dextend | Developed by Overev
"""Boot selection, first-attempt journal and independent diagnostic startup."""
from hashlib import sha256
from fixtures import HostCase


class BootTests(HostCase):
    def setUp(self):
        super().setUp()
        self.conf = self.root / "etc/yamaha-sdl"
        self.state = self.conf / "usb-v1"
        (self.state / "releases").mkdir(parents=True)
        (self.conf / "enabled").touch()
        self.old = self.release("previous")
        self.new = self.release("candidate")
        self.put("previous", self.old)
        self.put("active", self.new)

    def release(self, label):
        files = {
            "native-boot.sh": f"echo {label} >> /tmp/starts\n[ ! -f /tmp/factory-not-ready ] || exit 75\ntest ! -f /tmp/fail-{label}\n",
            "native-runtime.tar.lzma": "fixture-" + label,
            "version.txt": label + "\n",
            "service-runtime.tar.lzma": "service-" + label,
            "service-boot.sh": f"echo {label} >> /tmp/service\n",
        }
        sums = "".join(f"{sha256(data.encode()).hexdigest()}  {name}\n"
                       for name, data in sorted(files.items()))
        digest = sha256(sums.encode()).hexdigest()
        directory = self.state / "releases" / digest
        directory.mkdir()
        for name, data in dict(files, SHA256SUMS=sums).items():
            (directory / name).write_text(data)
        return digest

    def put(self, key, value):
        (self.state / key).write_text(value + "\n")

    def boot(self, rc=0):
        run = self.shell("src/usb/boot.sh", commands={"sync": "/usr/bin/true"})
        self.assertEqual(run.returncode, rc, run.stderr)

    def lines(self, log):
        path = self.root / "tmp" / log
        return path.read_text().splitlines() if path.exists() else []

    def selection(self, active, status):
        self.assertEqual((self.state / "active").read_text().strip(), active)
        self.assertEqual((self.state / "status").read_text().strip(), status)
        for key in ("pending", "attempted"):
            self.assertFalse((self.state / key).exists(), key)

    def test_first_boot_confirms_and_second_invocation_is_inert(self):
        self.put("pending", self.new)
        self.put("service-release", self.new)
        self.boot()
        self.boot()
        self.selection(self.new, "ACTIVE")
        self.assertEqual((self.state / "confirmed").read_text().strip(), self.new)
        self.assertEqual(self.lines("starts"), ["candidate"])
        self.assertEqual(self.lines("service"), ["candidate"])

    def test_confirmed_candidate_survives_leftover_attempt_journal(self):
        for key in ("pending", "attempted", "confirmed"):
            self.put(key, self.new)
        self.boot()
        self.selection(self.new, "ACTIVE")
        self.assertEqual(self.lines("starts"), ["candidate"])

    def test_confirmed_factory_timeout_retries_without_losing_selection(self):
        self.put("previous", "none")
        self.put("confirmed", self.new)
        staging = self.root / "tmp"
        staging.mkdir()
        (staging / "factory-not-ready").touch()
        self.boot(1)
        self.selection(self.new, "RETRY_ON_NEXT_BOOT")
        (staging / "factory-not-ready").unlink()
        (staging / "dextend-usb-started").rmdir()
        self.boot()
        self.selection(self.new, "ACTIVE")
        self.assertEqual((self.state / "last-boot-failure").read_text(), "factory_not_ready rc=75\n")

    def test_unconfirmed_factory_timeout_still_rolls_back(self):
        self.put("pending", self.new)
        (self.root / "tmp").mkdir()
        (self.root / "tmp/factory-not-ready").touch()
        self.boot(1)
        self.selection(self.old, "ROLLED_BACK_RESTART_REQUIRED")

    def test_interrupted_first_attempt_starts_previous_release_once(self):
        for key in ("pending", "attempted"):
            self.put(key, self.new)
        self.boot()
        self.selection(self.old, "ACTIVE")
        self.assertEqual(self.lines("starts"), ["previous"])

    def test_failed_native_selects_previous_for_next_boot(self):
        self.put("pending", self.new)
        self.put("service-release", self.new)
        (self.root / "tmp").mkdir()
        (self.root / "tmp/fail-candidate").touch()
        self.boot(1)
        self.selection(self.old, "ROLLED_BACK_RESTART_REQUIRED")
        self.assertEqual(self.lines("starts"), ["candidate"])
        (self.root / "tmp/dextend-usb-started").rmdir()
        self.boot()
        self.selection(self.old, "ACTIVE")
        self.assertEqual(self.lines("starts"), ["candidate", "previous"])
        self.assertEqual(self.lines("service"), ["candidate", "candidate"])

    def test_corrupt_active_and_previous_disable_native_but_keep_service(self):
        self.put("service-release", self.new)
        for version in (self.old, self.new):
            (self.state / "releases" / version / "native-runtime.tar.lzma").write_text("damaged")
        self.boot(1)
        self.selection("none", "ROLLED_BACK_RESTART_REQUIRED")
        self.assertEqual(self.lines("service"), ["candidate"])
        self.assertEqual(self.lines("starts"), [])

    def test_damaged_service_never_executes_its_launcher(self):
        self.put("active", "none")
        self.put("service-release", self.new)
        (self.state / "releases" / self.new / "service-runtime.tar.lzma").unlink()
        self.boot()
        self.assertEqual(self.lines("dextend-service-status"), ["SERVICE_START_FAILED"])
        self.assertEqual(self.lines("service"), [])
        self.assertEqual(self.lines("starts"), [])

    def test_disabled_install_leaves_pending_candidate_and_starts_nothing(self):
        self.put("pending", self.new)
        self.put("service-release", self.new)
        (self.conf / "enabled").unlink()
        self.boot()
        self.assertEqual((self.state / "pending").read_text().strip(), self.new)
        self.assertEqual(self.lines("starts") + self.lines("service"), [])
        self.assertFalse((self.root / "tmp/dextend-usb-started").exists())
