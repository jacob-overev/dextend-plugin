# Dextend | Developed by Overev
"""Exercise the restore CGI without launching an installer."""
import json
from fixtures import HostCase


class RestorePanelTests(HostCase):
    def setUp(self):
        super().setUp()
        self.work = self.root / "tmp/boa/dextend-restore"
        self.work.mkdir(parents=True)
        self.token = "0123456789abcdef" * 4
        (self.work / "token").write_text(self.token + "\n")

    def request(self, code, method="GET", body=b"", **env):
        run = self.shell("src/runtime/restore-cgi.sh", body=body, env={
            "REQUEST_METHOD": method, "HTTP_HOST": "autobox.com", **env})
        self.assertEqual(run.returncode, 0, run.stderr)
        headers, response = run.stdout.split(b"\r\n\r\n")
        self.assertEqual(headers.split()[1], str(code).encode(), response)
        self.assertIn(b"Cache-Control: no-store", headers)
        return json.loads(response)

    def test_idle_issues_token_for_each_supported_host_form(self):
        for host in ("localhost", "autobox.com", "www.autobox.com", "192.168.50.2",
                     "localhost:8000", "192.168.50.2:80"):
            with self.subTest(host=host):
                self.assertEqual(self.request(200, HTTP_HOST=host),
                                 {"state": "idle", "token": self.token})

    def test_claimed_operation_reports_only_its_state(self):
        (self.work / "claimed").mkdir()
        cases = [(None, "checking"), ("CHECKING", "checking"), ("WRITING", "writing"),
                 ("REJECTED", "rejected"), ("OEM_RESTORED_RESTART_REQUIRED", "restored"),
                 ("", "error"), ("FILES_COMMITTED", "error"), ("UNKNOWN", "error")]
        for report, expected in cases:
            with self.subTest(report=report):
                if report is not None:
                    (self.work / "result").write_text(f"detail=fixture\nresult={report}\n")
                self.assertEqual(self.request(200), {"state": expected})

    def test_unavailable_or_invalid_session_does_not_disclose_token(self):
        for token in ("", "0" * 63, "0" * 65, "Z" * 64, None):
            with self.subTest(token=token):
                path = self.work / "token"
                if token is None:
                    path.unlink()
                else:
                    path.write_text(token)
                self.assertEqual(set(self.request(503)), {"error"})

    def test_no_worker_or_existing_claim_cannot_start_restore(self):
        env = dict(HTTP_ORIGIN="http://autobox.com", HTTP_X_DEXTEND_TOKEN=self.token,
                   CONTENT_TYPE="text/plain;charset=UTF-8", CONTENT_LENGTH="10")
        body = "PRZYWRÓĆ".encode()
        self.request(503, "POST", body, **env)
        self.assertFalse((self.work / "claimed").exists())
        (self.work / "transaction.sh").write_text("exit 0\n")
        (self.work / "claimed").mkdir()
        self.request(409, "POST", body, **env)

    def test_only_exact_confirmation_can_claim_a_ready_worker(self):
        env = dict(HTTP_ORIGIN="http://autobox.com", HTTP_X_DEXTEND_TOKEN=self.token,
                   CONTENT_TYPE="text/plain;charset=UTF-8", CONTENT_LENGTH="10")
        (self.work / "transaction.sh").write_text("exit 0\n")
        for body in ("RESTORE", "Przywróć", "PRZYWROC", "", " PRZYWRÓĆ"):
            with self.subTest(body=body):
                self.request(400, "POST", body.encode(), **env)
                self.assertFalse((self.work / "claimed").exists())
        self.assertEqual(self.request(202, "POST", "PRZYWRÓĆ".encode(), **env),
                         {"state": "checking"})
        self.assertTrue((self.work / "claimed").is_dir())
