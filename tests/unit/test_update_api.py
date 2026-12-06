# Dextend | Developed by Overev
"""Exercise the local update state machine without a socket, worker or reboot."""
import json
from fixtures import HostCase


class UpdateStateTests(HostCase):
    states = ("idle", "receiving", "checking", "installing", "ready",
              "restarting", "rejected", "error")

    def setUp(self):
        super().setUp()
        self.work = self.root / "tmp/dextend-updater"
        self.work.mkdir(parents=True)
        (self.work / "token").write_text("a" * 64)
        self.state = self.work / "state"
        self.image = self.work / "image.img"
        self.launch = self.root / "setsid"
        self.launch.write_text("#!/bin/sh\nexit 0\n")
        self.launch.chmod(0o700)

    def request(self, path, code, data=b"", declared=None):
        run = self.shell("src/runtime/updater-api.sh", commands={"setsid": self.launch}, body=data,
                         env={"REQUEST_URI": path, "REQUEST_METHOD": "POST", "HTTP_HOST": "localhost:8765",
                              "HTTP_ORIGIN": "http://localhost", "HTTP_X_DEXTEND_TOKEN": "a"*64,
                              "CONTENT_LENGTH": str(len(data) if declared is None else declared)})
        self.assertEqual(run.returncode, 0, run.stderr)
        headers, body = run.stdout.split(b"\r\n\r\n")
        self.assertEqual(headers.split()[1], str(code).encode(), body)
        self.assertFalse((self.work / "api-lock").exists())
        return json.loads(body)

    def test_debug_preference_is_independent_of_the_current_boot(self):
        store = self.root / "etc/yamaha-sdl/service"
        store.mkdir(parents=True)
        (store / "format").write_text("dextend-service-v1")
        self.state.write_text("idle")
        self.request("/v1/debug-on", 200)
        self.assertFalse((store / "debug-disabled").exists())
        self.assertFalse((self.root / "tmp/dextend-service/diagnostics.sh").exists())
        self.request("/v1/debug-off", 200)
        self.assertTrue((store / "debug-disabled").is_file())
        self.request("/v1/settings-reboot", 409)
        self.state.write_text("receiving")
        self.request("/v1/debug-on", 409)

    def test_clear_oem_log_checks_state_and_rejects_symlink(self):
        log = self.root / "var/log/box_last_reboot.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("OEM boot log")
        self.state.write_text("installing")
        self.request("/v1/clear-oem-log", 409)
        self.assertTrue(log.is_file())
        self.state.write_text("idle")
        self.request("/v1/clear-oem-log", 200)
        self.assertFalse(log.exists())
        log.symlink_to("/tmp/dextend-updater/token")
        self.request("/v1/clear-oem-log", 409)
        self.assertTrue(log.is_symlink())

    def test_cancel_discards_only_an_uncommitted_transfer(self):
        manifest = self.work / "manifest"
        for state in self.states:
            with self.subTest(state=state):
                self.state.write_text(state)
                self.image.write_bytes(b"partial")
                manifest.write_bytes(b"manifest")
                if state in ("idle", "receiving", "rejected"):
                    self.assertEqual(self.request("/v1/cancel", 200), {"state": "idle"})
                    self.assertEqual(self.state.read_text().strip(), "idle")
                    self.assertFalse(self.image.exists() or manifest.exists())
                else:
                    self.assertEqual(self.request("/v1/cancel", 409), {"error": "busy"})
                    self.assertEqual(self.state.read_text(), state)
                    self.assertEqual(self.image.read_bytes(), b"partial")
                    self.assertEqual(manifest.read_bytes(), b"manifest")

    def test_only_a_ready_transaction_can_request_restart(self):
        for state in self.states:
            with self.subTest(state=state):
                self.state.write_text(state)
                if state == "ready":
                    self.assertEqual(self.request("/v1/reboot", 202), {"state": "restarting"})
                    self.assertEqual(self.state.read_text().strip(), "restarting")
                else:
                    self.assertEqual(self.request("/v1/reboot", 409), {"error": "state"})
                    self.assertEqual(self.state.read_text(), state)

    def test_install_and_chunks_require_a_receiving_transaction(self):
        for state in self.states:
            if state == "receiving":
                continue
            self.state.write_text(state)
            for path in ("/v1/install", "/v1/chunk?offset=0"):
                with self.subTest(state=state, path=path):
                    self.assertEqual(self.request(path, 409), {"error": "state"})
                    self.assertEqual(self.state.read_text(), state)
                    self.assertFalse(self.image.exists())

    def test_begin_rejects_replacement_during_active_installation_or_reboot(self):
        self.image.write_bytes(b"previous")
        for state in ("checking", "installing", "ready", "restarting", "error"):
            with self.subTest(state=state):
                self.state.write_text(state)
                self.assertEqual(self.request("/v1/begin", 409), {"error": "busy"})
                self.assertEqual(self.state.read_text(), state)
                self.assertEqual(self.image.read_bytes(), b"previous")

    def test_retry_after_partial_or_out_of_order_chunk_appends_at_committed_offset(self):
        self.state.write_text("receiving\n")
        self.image.write_bytes(b"AB")
        (self.work / "manifest").write_text("DEXTEND-IMG-1\n1.4-beta\n1\n5\n")
        for offset, body, declared, code, reason in [
                ("1", b"CD", 2, 409, "offset"), ("3", b"CD", 2, 409, "offset"),
                ("2", b"CD", 3, 400, "truncated"), ("2", b"ABCD", 4, 400, "size"),
                ("2", b"", 0, 400, "size")]:
            with self.subTest(offset=offset, length=declared):
                self.assertEqual(self.request("/v1/chunk?offset="+offset, code, body, declared),
                                 {"error": reason})
                self.assertEqual(self.image.read_bytes(), b"AB")
        self.assertEqual(self.request("/v1/chunk?offset=2", 200, b"CDE"), {"received": 5})
        self.assertEqual(self.image.read_bytes(), b"ABCDE")
        self.assertEqual(self.request("/v1/chunk?offset=2", 409, b"CDE"), {"error": "offset"})
        self.assertEqual(self.image.read_bytes(), b"ABCDE")
