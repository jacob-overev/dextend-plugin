# Dextend | Developed by Overev
"""One update worker, a fixture decoder and a transaction with a controlled result."""
import hashlib
import io
import tarfile

from fixtures import HostCase


class UpdateWorkerTests(HostCase):
    def setUp(self):
        super().setUp()
        self.work = self.root / "tmp/dextend-updater"
        self.work.mkdir(parents=True)
        self.image = b"fixture image"
        self.version = "1.4-beta\n202611210001\n"
        (self.work / "image.img").write_bytes(self.image)
        (self.work / "manifest").write_text(
            "DEXTEND-IMG-1\n" + self.version + f"{len(self.image)}\n"
            + hashlib.sha256(self.image).hexdigest() + "\n")
        (self.work / "state").write_text("checking\n")
        self.verifier = self.work / "updater-http"
        self.script(self.verifier, 'test "$1" = --verify && test "$2" = /tmp/dextend-updater/manifest')
        self.decoder = self.root / "decoder"
        self.script(self.decoder, 'test "$1" = ./image.img && cp fixture.tar.gz update.tar.gz')

    def script(self, path, body):
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o700)

    def bundle(self, files):
        with tarfile.open(self.work / "fixture.tar.gz", "w:gz") as tar:
            for name, data in files.items():
                item = tarfile.TarInfo("tmp/dextend/" + name)
                item.size = len(data)
                tar.addfile(item, io.BytesIO(data))

    def transaction(self, result="FILES_COMMITTED", detail="OK", rc=0, version=None):
        body = ('test "$1" = ota || exit 9\ntouch /tmp/transaction-ran\n'
                f"printf 'result={result}\\ndetail={detail}\\n' > /tmp/dextend-updater/DEXTEND-RESULT.txt\n"
                f"exit {rc}\n").encode()
        entries = {"transaction.sh": body, "release/version.txt": (version or self.version).encode()}
        entries["BUNDLE.sha256"] = "".join(
            f"{hashlib.sha256(data).hexdigest()}  {name}\n"
            for name, data in entries.items()).encode()
        self.bundle(entries)

    def check(self, rc, state, detail, ran=False, retained=False):
        result = self.shell("src/runtime/updater-worker.sh", commands={
            "ARMimg_maker": self.decoder, "sync": "/usr/bin/true"})
        self.assertEqual(result.returncode, rc, result.stderr)
        self.assertEqual((self.work / "state").read_text().strip(), state)
        self.assertEqual((self.work / "detail").read_text().strip(), detail)
        self.assertEqual((self.root / "tmp/transaction-ran").exists(), ran)
        self.assertEqual((self.work / "extracted").exists(), retained)
        last_event = (self.work / "events.log").read_text().splitlines()[-1].split()[1]
        self.assertEqual(last_event, "FILES_COMMITTED" if state == "ready" else detail)

    def test_worker_rechecks_signature(self):
        self.script(self.verifier, "exit 1")
        self.check(1, "rejected", "SIGNATURE")

    def test_changed_image_never_reaches_decoder(self):
        (self.work / "image.img").write_bytes(b"incomplete")
        self.check(1, "rejected", "CHECKSUM")

    def test_busy_usb_installer_owns_its_lock(self):
        lock = self.root / "tmp/dextend-usb-lock"
        lock.mkdir()
        self.check(1, "rejected", "ANOTHER_INSTALLER")
        self.assertTrue(lock.is_dir())

    def test_foreign_staging_directory_is_preserved(self):
        stage = self.work / "extracted"
        stage.mkdir()
        (stage / "prior").write_bytes(b"evidence")
        self.check(1, "rejected", "STAGING_EXISTS", retained=True)
        self.assertEqual((stage / "prior").read_bytes(), b"evidence")

    def test_decoder_failure_and_absent_output_clean_only_owned_stage(self):
        for status in (0, 1):
            with self.subTest(status=status):
                self.script(self.decoder, f"exit {status}")
                self.check(1, "rejected", "DECODE_FAILED")

    def test_damaged_decoder_output_is_rejected(self):
        (self.work / "fixture.tar.gz").write_bytes(b"not an archive")
        self.check(1, "rejected", "UNPACK_FAILED")

    def test_absent_transaction_is_rejected(self):
        self.bundle({})
        self.check(1, "rejected", "INVALID_IMG")

    def test_bundle_manifest_must_cover_the_transaction_with_the_right_digest(self):
        self.bundle({"transaction.sh": b"exit 0", "BUNDLE.sha256": b"0" * 64 + b"  transaction.sh\n"})
        self.check(1, "rejected", "BUNDLE_CHECKSUM")

    def test_version_and_sequence_must_each_match_manifest(self):
        for version in ("1.3-beta\n202611210001\n", "1.4-beta\n202611210002\n"):
            with self.subTest(version=version):
                self.transaction(version=version)
                self.check(1, "rejected", "VERSION_MISMATCH")

    def test_preflight_refusal_records_reason_and_releases_staging(self):
        self.transaction("REJECTED", "LOW_FLASH", 1)
        self.check(1, "rejected", "LOW_FLASH", ran=True)

    def test_write_failure_keeps_transaction_evidence(self):
        self.transaction("ERROR_AFTER_WRITE", "COPY_FAILED", 1)
        self.check(1, "error", "COPY_FAILED", ran=True, retained=True)

    def test_unstructured_result_records_generic_failure(self):
        self.transaction("ERROR", "unexpected detail", 1)
        self.check(1, "error", "INSTALL_FAILED", ran=True, retained=True)

    def test_zero_exit_without_commit_report_is_unconfirmed(self):
        self.transaction("WRITING")
        self.check(1, "error", "INSTALL_UNCONFIRMED", ran=True, retained=True)

    def test_committed_transaction_is_ready_to_restart(self):
        self.transaction()
        self.check(0, "ready", "READY_TO_RESTART", ran=True, retained=True)
        self.assertEqual((self.work / "stage").read_text().strip(), "ready")
