import base64
import contextlib
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import hashlib
from http.client import IncompleteRead, RemoteDisconnected
import io
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
LIT = ROOT / "skills/wenyi-literature/scripts"
DATA = ROOT / "skills/wenyi-data/scripts"
sys.path[:0] = [str(LIT), str(DATA)]
import wenyi_auth as auth
import wenyi_data as data
import wenyi_lit as lit


class Server(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n)) if n else None
        self.server.calls.append((self.command, self.path, self.headers.get("Authorization"), body))
        reply = self.server.replies.pop(0)
        if len(reply) == 3:
            status, result, extra_headers = reply
        else:
            status, result = reply
            extra_headers = {}
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/forbidden")
        if self.command == "OPTIONS" and status == 204:
            self.send_header("Allow", "POST, OPTIONS")
        for key, value in extra_headers.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(result if isinstance(result, bytes) else json.dumps(result).encode())

    do_POST = do_GET
    do_OPTIONS = do_GET


GRANT = {"accessToken": "test-session", "tokenKind": "SKILL_OAUTH", "expiresAt": "2030-01-01"}
SUCCESS = (200, {"code": 200, "data": GRANT})


class SkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.site = "http://127.0.0.1:" + str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.auth = self.home / ".wenyi/skill-auth.json"
        self.server.calls = []
        self.server.replies = []
        p = patch.multiple(auth, SITE=self.site, AUTH=self.auth)
        p.start()
        self.addCleanup(p.stop)
        self.device = (200, {"deviceCode": "private-code", "verificationUri": self.site + "/auth/device",
                             "userCode": "WY-TEST", "interval": 2, "expiresIn": 120})

    def call(self, module, *args, interactive=False):
        self.out, self.err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.err), \
                patch.object(sys.stdin, "isatty", return_value=interactive), patch.object(sys, "argv", ["skill", *args]):
            rc = auth.main(module.parser(), module.run)
        self.assertNotIn("test-session", self.out.getvalue() + self.err.getvalue())
        self.assertNotIn("private-code", self.out.getvalue() + self.err.getvalue())
        return rc

    def test_pkce_state_and_isolation(self):
        self.server.replies = [SUCCESS, (200, {"code": 200, "data": {"id": "1"}}), (200, {})]
        seen = {}

        def browser(url):
            seen.update(parse_qs(urlsplit(url).query))
            def redirect():
                callback = seen["redirect_uri"][0]
                with self.assertRaises(HTTPError):
                    urlopen(callback + "?state=wrong&code=bad", timeout=3)
                with urlopen(callback + "?state=" + seen["state"][0] + "&code=correct", timeout=3) as response:
                    self.assertEqual(response.status, 200)
            thread = threading.Thread(target=redirect)
            thread.start()
            self.addCleanup(thread.join, 5)
            return True

        with patch.object(auth, "headless", return_value=False), patch.object(auth.webbrowser, "open", browser):
            self.assertEqual(0, self.call(lit, "login"), self.err.getvalue())
        method, path, token, body = self.server.calls[0]
        self.assertEqual((method, path, token), ("POST", "/api/auth/desktop/token", None))
        self.assertEqual(["skill"], seen["client_type"])
        self.assertEqual(["S256"], seen["code_challenge_method"])
        digest = hashlib.sha256(body["codeVerifier"].encode()).digest()
        self.assertEqual(seen["code_challenge"][0], base64.urlsafe_b64encode(digest).decode().rstrip("="))
        self.assertEqual(body["redirectUri"], seen["redirect_uri"][0])
        self.assertEqual("correct", body["code"])
        self.assertEqual("skill", body["clientType"])
        self.assertEqual([self.auth], list(self.auth.parent.iterdir()))
        if os.name == "posix":
            self.assertEqual(0o600, self.auth.stat().st_mode & 0o777)
        self.assertEqual(0, self.call(data, "whoami"))
        self.assertEqual(0, self.call(data, "logout"))
        self.assertEqual(("GET", "/api/user/info", "Bearer test-session"), self.server.calls[1][:3])
        self.assertEqual(("POST", "/api/auth/desktop/revoke", "Bearer test-session"), self.server.calls[2][:3])
        self.assertFalse(self.auth.exists())

    def test_atomic_failure(self):
        auth.save(GRANT)
        with patch.object(os, "replace", side_effect=OSError):
            with self.assertRaises(OSError):
                auth.save(dict(GRANT, accessToken="changed"))
        self.assertEqual("test-session", auth.credentials())
        self.assertEqual([self.auth], list(self.auth.parent.iterdir()))

    def test_reject_linked_auth_file(self):
        self.auth.parent.mkdir()
        outside = self.home / "unrelated"
        outside.write_text("untouched")
        self.auth.symlink_to(outside)
        with self.assertRaises(RuntimeError):
            auth.credentials()
        with self.assertRaises(RuntimeError):
            auth.save(GRANT)
        self.assertEqual("untouched", outside.read_text())

    def test_no_quota_or_permission_replay(self):
        auth.save(GRANT)
        self.server.replies = [(429, {"code": 429})]
        self.assertEqual(1, self.call(lit, "search", "test", interactive=True))
        self.assertEqual(1, len(self.server.calls))
        self.assertIn("quota", self.err.getvalue())
        self.server.replies = [(403, {"code": 40301})]
        self.assertEqual(1, self.call(data, "sync", "9"))
        self.assertEqual(2, len(self.server.calls))

    def test_device(self):
        self.server.replies = [self.device, (400, {"errorCode": "authorization_pending"}),
                               (400, {"errorCode": "slow_down"}), SUCCESS]
        with patch.object(auth.time, "sleep") as sleep:
            self.assertEqual(0, self.call(data, "login", "--device"))
        self.assertEqual([2, 2, 7], [c.args[0] for c in sleep.call_args_list])
        self.assertIn("WY-TEST", self.err.getvalue())
        self.assertIn(self.site + "/auth/device", self.err.getvalue())
        self.assertEqual(self.server.calls[0][1], "/api/auth/device/code")
        for method, path, token, body in self.server.calls[1:]:
            self.assertEqual((method, path, token, body), ("POST", "/api/auth/device/token", None,
                                                           {"deviceCode": "private-code"}))

    def test_device_failures_and_fallback(self):
        for error in ("access_denied", "expired_token"):
            self.server.replies = [self.device, (400, {"errorCode": error})]
            with patch.object(auth, "headless", return_value=False), \
                    patch.object(auth.HTTPServer, "server_bind", side_effect=OSError), patch.object(auth.time, "sleep"):
                self.assertEqual(1, self.call(lit, "login"))
                self.assertIn(error, self.err.getvalue())
                self.assertFalse(self.auth.exists())
        self.server.replies = [(200, dict(self.device[1], expiresIn=1))]
        with patch.object(auth, "headless", return_value=True):
            self.assertEqual(1, self.call(lit, "login"))
        self.assertIn("expired_token", self.err.getvalue())

    def test_no_guest_and_interactive_retry(self):
        self.assertEqual(1, self.call(lit, "search", "test"))
        auth.save(GRANT)
        for code, reason in auth.REAUTH.items():
            self.server.replies = [(401, {"code": code})]
            self.assertEqual(1, self.call(lit, "search", "test"))
            self.assertIn(reason, self.err.getvalue())
        self.assertEqual(3, len(self.server.calls))
        self.assertTrue(all(c[2] == "Bearer test-session" for c in self.server.calls))
        self.server.replies = [(401, {"errorCode": "TOKEN_REVOKED"}), self.device,
                               (200, dict(GRANT, accessToken="new")), (200, {})]
        with patch.object(auth, "headless", return_value=True), patch.object(auth.time, "sleep"):
            self.assertEqual(0, self.call(lit, "search", "test", interactive=True))
        self.assertEqual("Bearer new", self.server.calls[-1][2])
        self.assertEqual(self.server.calls[-1][3], self.server.calls[-4][3])

    def test_literature_contracts(self):
        auth.save(GRANT)
        doi = "10.1234/j." + "cn" + "ki.2026.01"
        for args, expected in [
            (["search", "数字经济", "--scope", "zh"], {"query": "数字经济", "scope": "zh", "sort": "relevance", "limit": 10}),
            (["detail", "--work-id", "wy_zh_123"], {"workIds": ["wy_zh_123"], "citationStyle": "all"}),
            (["citations", "--work-id", "wy_zh_123"], {"workIds": ["wy_zh_123"], "direction": "both", "limit": 20}),
            (["verify", "--doi", doi], {"references": [{"index": 0, "doi": doi}], "includeCandidates": True}),
            (["resolve", "--work-id", "wy_zh_123"], {"workId": "wy_zh_123"}),
        ]:
            self.server.replies = [(200, {"code": 200, "data": {"doi": doi}})]
            self.assertEqual(0, self.call(lit, *args))
            self.assertEqual(doi, json.loads(self.out.getvalue())["doi"])
            self.assertEqual(("POST", "/api/literature/v2/" + args[0], "Bearer test-session", expected),
                             self.server.calls[-1])

    def test_datasets(self):
        auth.save(GRANT)
        for cmd, path in [("list", "list?keyword=&page=1&size=10"), ("my", "my"), ("info", "9"),
                          ("preview", "9/preview"), ("manifest", "9/manifest"), ("literature", "9/literature")]:
            self.server.replies = [(200, {"code": 200, "data": []})]
            self.assertEqual(0, self.call(data, cmd, *([] if cmd in ("list", "my") else ["9"])))
            self.assertEqual(("GET", "/api/dataset/" + path, "Bearer test-session", None), self.server.calls[-1])
        item = {"fileName": "table.csv", "subtableCode": "a", "fileSize": 3,
                "checksumAlg": "sha256", "checksum": hashlib.sha256(b"abc").hexdigest(),
                "downloadUrl": self.site + "/file"}
        self.server.replies = [(200, {"datasetId": 9, "files": [item]}), (200, b"abc")]
        with patch.object(data, "file_url", side_effect=lambda url: url):
            self.assertEqual(0, self.call(data, "sync", "9", "--subtable-id", "2"))
            target = self.home / ".wenyi/datasets/9/a/table.csv"
            self.assertEqual(b"abc", target.read_bytes())
            self.assertEqual(("POST", "/api/dataset/9/sync?subtableId=2", "Bearer test-session", {}),
                             self.server.calls[-2])
            self.assertEqual(("GET", "/file", None, None), self.server.calls[-1])
            self.server.replies = [(200, b"bad")]
            with self.assertRaisesRegex(RuntimeError, "checksum"):
                data.fetch(item, target)
            self.assertEqual(b"abc", target.read_bytes())
            self.assertEqual([target], list(target.parent.iterdir()))

    def test_unsafe_paths(self):
        for bad in ("../x", "/x", "c:\\x", "..\\x", "x/../../escape", ".", "x//y", "x:stream", "NUL"):
            with self.assertRaises(RuntimeError, msg=bad):
                data.relative_name({"fileName": bad})
        for url in ("file:///tmp/x", "http://localhost", "https://evil.invalid/a"):
            with self.assertRaises(RuntimeError):
                data.file_url(url)
        self.assertTrue(data.file_url("https://bucket.oss-cn-guangzhou.aliyuncs.com/file"))
        root = self.auth.parent / "datasets/9"
        root.mkdir(parents=True)
        (root / "out").symlink_to(self.home, target_is_directory=True)
        with self.assertRaises(RuntimeError):
            data.sync("9", {"datasetId": 9, "files": [{"fileName": "out/escape"}]})

    def test_each_install_is_standalone(self):
        self.assertEqual((LIT / "wenyi_auth.py").read_bytes(), (DATA / "wenyi_auth.py").read_bytes())
        for path, script in [(LIT, "wenyi_lit.py"), (DATA, "wenyi_data.py")]:
            dest = shutil.copytree(path, self.home / script)
            result = subprocess.run([sys.executable, "-S", str(dest / script), "--help"], timeout=10,
                                    capture_output=True, env={"HOME": str(self.home), "PATH": os.defpath})
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn(b"whoami", result.stdout)

    def test_public_sources(self):
        forbidden = ("cn" + "ki", "知" + "网", "shared-" + "session", "down" + "loads",
                     "wenyi-" + "desktop", "wenyi-" + "cli", ".dpa" + "pi", "credentials" + ".json")
        for file in ROOT.rglob("*"):
            if set(file.parts) & {".git", "__pycache__", ".venv"} or not file.is_file():
                continue
            source = file.read_text(encoding="utf-8").lower()
            for word in forbidden:
                self.assertNotIn(word, source, f"{file} contains {word}")
            if file.suffix == ".json":
                json.loads(source)

    def test_doctor_is_read_only_and_distinguishes_protocol_and_session(self):
        self.server.replies = [(404, {"message": "路由不存在"})]
        self.assertEqual(1, self.call(lit, "doctor", interactive=True))
        report = json.loads(self.out.getvalue())
        self.assertEqual("protocol_unavailable", report["status"])
        self.assertEqual("not_logged_in", report["session"]["status"])
        self.assertEqual(404, report["protocol"]["httpStatus"])
        self.assertFalse(self.auth.exists())
        self.assertEqual([("OPTIONS", "/api/auth/device/code", None, None)], self.server.calls)
        self.server.replies = [(204, b"")]
        self.assertEqual(1, self.call(data, "doctor", interactive=True))
        self.assertEqual("not_logged_in", json.loads(self.out.getvalue())["status"])
        auth.save(GRANT)
        original = self.auth.read_bytes()
        for response, status in [
            ((401, {"code": 40102}), "session_expired_or_revoked"),
            ((200, {"code": 40101}), "session_expired_or_revoked"),
            ((200, {"code": 200, "data": {"id": "1", "username": "private-name"}}), "ok"),
            ((200, b"<html>login</html>"), "protocol_unavailable"),
        ]:
            self.server.replies = [(204, b""), response]
            self.assertEqual(int(status != "ok"), self.call(lit, "doctor", interactive=True))
            self.assertEqual(status, json.loads(self.out.getvalue())["status"])
            self.assertNotIn("private-name", self.out.getvalue())
            self.assertEqual(original, self.auth.read_bytes())
            self.assertEqual([("OPTIONS", "/api/auth/device/code", None, None),
                              ("GET", "/api/user/info", "Bearer test-session", None)], self.server.calls[-2:])

    def test_network_and_messages_are_safe(self):
        auth.save(GRANT)
        with patch.object(auth.HTTP, "open", side_effect=OSError("private-code")):
            self.assertEqual(1, self.call(lit, "doctor"))
            self.assertEqual("network_error", json.loads(self.out.getvalue())["status"])
            self.assertEqual(1, self.call(lit, "search", "ESG"))
            self.assertIn("HTTPS", self.err.getvalue())
            self.assertIn("doctor", self.err.getvalue())
        for status in (400, 404, 429):
            self.server.replies = [(status, {"code": status, "message": "具体原因"})]
            self.assertEqual(1, self.call(lit, "search", "ESG"))
            self.assertIn("具体原因", self.err.getvalue())
        for msg in ("invalid test-session", "Authorization: Bearer private-code", "https://example.org/?code=private-code"):
            self.server.replies = [(400, {"message": msg, "code": "private-code"})]
            self.assertEqual(1, self.call(lit, "search", "ESG"))
        self.server.replies = [(302, {})]
        self.assertEqual(1, self.call(lit, "search", "ESG"))
        self.assertEqual("/api/literature/v2/search", self.server.calls[-1][1])
        with self.assertRaises(RuntimeError):
            auth.save(dict(GRANT, tokenKind="WRONG"))

    def test_search_filters_compact_and_browse(self):
        auth.save(GRANT)
        self.server.replies = [(200, {"items": [{"id": 0, "retracted": False, "doi": None, "tags": []}],
                                      "empty": {"x": ""}, "hasMore": False})]
        self.assertEqual(0, self.call(lit, "search", "", "--year-from", "2019", "--year-to", "2025",
                                      "--venue", "A", "--venue", "B", "--core-tag", "CSSCI", "--core-tag", "AMI",
                                      "--author", "Smith", "--no-exclude-retracted", "--preset", "FIN_TOP3",
                                      "--sort", "year", "--compact"))
        self.assertEqual({"query": "", "scope": "auto", "limit": 10, "sort": "year", "preset": "FIN_TOP3",
                          "filters": {"yearFrom": 2019, "yearTo": 2025, "venues": ["A", "B"],
                                      "coreTags": ["CSSCI", "AMI"], "author": "Smith", "excludeRetracted": False}},
                         self.server.calls[-1][3])
        self.assertEqual('{"items":[{"id":0,"retracted":false}],"hasMore":false}\n', self.out.getvalue())
        self.server.replies = [(200, {})]
        self.assertEqual(0, self.call(lit, "--compact", "search", "ESG", "--exclude-retracted"))
        self.assertEqual({"excludeRetracted": True}, self.server.calls[-1][3]["filters"])
        self.assertEqual(1, self.call(lit, "search", "", "--preset", "ALL"))
        self.assertEqual(1, self.call(lit, "search", "ESG", "--year-from", "2024", "--year-to", "2018"))
        with self.assertRaises(SystemExit):
            self.call(lit, "search", "ESG", "--preset", "TYPO")
        self.assertIn("ACCT_TOP3", self.err.getvalue())
        self.assertIn("UTD24", self.err.getvalue())
        self.assertIn("FT50", self.err.getvalue())
        self.assertIn("PHBS50", self.err.getvalue())
        self.server.replies = [(200, {}), (200, {}), (200, {})]
        for preset in ("UTD24", "FT50", "PHBS50"):
            self.assertEqual(0, self.call(lit, "search", "", "--preset", preset, "--compact"))
            self.assertEqual(preset, self.server.calls[-1][3]["preset"])
        self.assertEqual(5, len(self.server.calls))

    def test_verify_batch_file_and_stdin(self):
        auth.save(GRANT)
        rows = [{"title": f"Paper {i}", "authors": "A", "year": 2022} for i in range(20)]
        file = self.home / "refs.json"
        file.write_text(json.dumps(rows), encoding="utf-8")
        self.server.replies = [(200, {}), (200, {}), (200, {})]
        self.assertEqual(0, self.call(lit, "verify", "--file", str(file), "--compact"))
        self.assertEqual({"references": [dict(row, index=i) for i, row in enumerate(rows)],
                          "includeCandidates": True}, self.server.calls[-1][3])
        with patch.object(sys, "stdin", io.StringIO('{"workId":"wy_en_1"}\n{"doi":"10.1234/example"}\n')):
            self.assertEqual(0, self.call(lit, "verify", "--stdin"))
        self.assertEqual([{"index": 0, "workId": "wy_en_1"}, {"index": 1, "doi": "10.1234/example"}],
                         self.server.calls[-1][3]["references"])
        self.assertEqual(0, self.call(lit, "verify", "--title", "标题", "--authors", "作者", "--venue", "期刊",
                                      "--year", "2023"))
        self.assertEqual([{"index": 0, "title": "标题", "authors": "作者", "venue": "期刊", "year": 2023}],
                         self.server.calls[-1][3]["references"])
        for bad in ("", "[]", "{}", "[true]", '[{"doi":" "}]', '{"title":"ok"}\nbad',
                    '[{"title":"ok","year":true}]', json.dumps(rows + rows[:1])):
            file.write_text(bad, encoding="utf-8")
            self.assertEqual(1, self.call(lit, "verify", "--file", str(file)), bad)
        self.assertEqual(1, self.call(lit, "verify", "--file", str(file), "--title", "title"))
        self.assertEqual(3, len(self.server.calls))

    def test_doctor_rejects_invalid_local_credentials_before_sending(self):
        auth.save(GRANT)
        for grant in (dict(GRANT, tokenKind="OTHER"), dict(GRANT, accessToken="bad\nheader")):
            self.auth.write_text(json.dumps(grant), encoding="utf-8")
            self.server.replies = [(204, b"")]
            self.assertEqual(1, self.call(lit, "doctor"))
            self.assertEqual("session_error", json.loads(self.out.getvalue())["session"]["status"])
            self.assertEqual("OPTIONS", self.server.calls[-1][0])

    def test_doctor_preserves_both_findings_without_suggesting_another_probe(self):
        auth.save(GRANT)
        self.server.replies = [(404, {"message": "资源不存在"}), (200, {"id": "A"})]
        self.assertEqual(1, self.call(lit, "doctor"))
        report = json.loads(self.out.getvalue())
        self.assertEqual("ok", report["session"]["status"])
        self.assertIn("资源不存在", report["protocol"]["message"])
        self.assertNotIn("doctor", report["protocol"]["message"])
        self.server.replies = [(200, {"code": 500, "message": "暂时不可用"}), (401, {})]
        self.assertEqual(1, self.call(lit, "doctor"))
        report = json.loads(self.out.getvalue())
        self.assertEqual("service_error", report["protocol"]["status"])
        self.assertEqual("session_expired_or_revoked", report["session"]["status"])

    def test_device_retries_transient_network_errors_and_succeeds(self):
        for exc, kind in [
            (URLError(TimeoutError("timed out private-code")), "timeout"),
            (ConnectionResetError("reset private-code"), "connection_reset"),
            (RemoteDisconnected("closed private-code"), "remote_disconnected"),
            (IncompleteRead(b"partial"), "incomplete_read"),
            (URLError(socket.gaierror(socket.EAI_AGAIN, "temporary")), "dns_temporary"),
        ]:
            self.auth.unlink(missing_ok=True)
            self.server.calls = []
            self.server.replies = [(200, dict(self.device[1], interval=5, expiresIn=600)), SUCCESS]
            real_open = auth.HTTP.open
            timeouts = []
            state = {"failed": False}

            def flaky_open(req, timeout=None):
                timeouts.append((req.full_url, timeout))
                if req.full_url.endswith("/api/auth/device/token") and not state["failed"]:
                    state["failed"] = True
                    raise exc
                return real_open(req, timeout=timeout)

            with patch.object(auth.HTTP, "open", side_effect=flaky_open), \
                    patch.object(auth, "device_jitter", return_value=0.0), \
                    patch.object(auth.time, "sleep") as sleep:
                self.assertEqual(0, self.call(data, "login", "--device"), self.err.getvalue())
            self.assertEqual({"signedIn": True}, json.loads(self.out.getvalue()))
            self.assertEqual([5, 10.0], [c.args[0] for c in sleep.call_args_list])
            self.assertIn("stage=device_token_poll", self.err.getvalue())
            self.assertIn(f"error={kind}", self.err.getvalue())
            self.assertIn("req_id=wy-", self.err.getvalue())
            token_timeouts = [t for url, t in timeouts if url.endswith("/api/auth/device/token")]
            self.assertEqual([auth.DEVICE_TOKEN_TIMEOUT, auth.DEVICE_TOKEN_TIMEOUT], token_timeouts)
            self.assertEqual("test-session", auth.credentials())

    def test_device_response_lost_then_expired_reports_reauth_without_clobbering_session(self):
        auth.save(dict(GRANT, accessToken="existing-session"))
        self.server.replies = [(200, dict(self.device[1], interval=5, expiresIn=600)),
                               (400, {"errorCode": "expired_token"})]
        real_open = auth.HTTP.open
        state = {"failed": False}

        def drop_once(req, timeout=None):
            if req.full_url.endswith("/api/auth/device/token") and not state["failed"]:
                state["failed"] = True
                raise IncompleteRead(b"{")
            return real_open(req, timeout=timeout)

        with patch.object(auth.HTTP, "open", side_effect=drop_once), \
                patch.object(auth, "device_jitter", return_value=0.0), \
                patch.object(auth.time, "sleep"):
            self.assertEqual(1, self.call(lit, "login", "--device"))
        err = self.err.getvalue()
        self.assertIn("连接中断", err)
        self.assertIn("重新运行 login --device", err)
        self.assertIn("error=expired_token", err)
        self.assertIn("prior=incomplete_read@wy-", err)
        # Only one /device/code call (no automatic re-request) and existing session stays intact.
        self.assertEqual(1, sum(1 for c in self.server.calls if c[1] == "/api/auth/device/code"))
        self.assertEqual("existing-session", auth.credentials())

    def test_device_transient_cleared_after_pending_then_normal_expired(self):
        self.server.replies = [(200, dict(self.device[1], interval=5, expiresIn=600)),
                               (400, {"errorCode": "authorization_pending"}),
                               (400, {"errorCode": "expired_token"})]
        real_open = auth.HTTP.open
        state = {"failed": False}

        def timeout_first_poll(req, timeout=None):
            if req.full_url.endswith("/api/auth/device/token") and not state["failed"]:
                state["failed"] = True
                raise TimeoutError("timed out")
            return real_open(req, timeout=timeout)

        with patch.object(auth.HTTP, "open", side_effect=timeout_first_poll), \
                patch.object(auth, "device_jitter", return_value=0.0), \
                patch.object(auth.time, "sleep"):
            self.assertEqual(1, self.call(data, "login", "--device"))
        self.assertIn("Device authorization: expired_token", self.err.getvalue())
        self.assertNotIn("无法确认登录是否完成", self.err.getvalue())

    def test_device_retries_502_429_and_retry_after_and_caps_consecutive_failures(self):
        future = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=55), usegmt=True)
        self.server.replies = [
            (200, dict(self.device[1], interval=5, expiresIn=600)),
            (502, b"<html>bad gateway</html>"),
            (429, {}, {"Retry-After": "25"}),
            (503, {}, {"Retry-After": future}),
            SUCCESS,
        ]
        with patch.object(auth, "device_jitter", return_value=0.0), patch.object(auth.time, "sleep") as sleep:
            self.assertEqual(0, self.call(data, "login", "--device"), self.err.getvalue())
        sleeps = [c.args[0] for c in sleep.call_args_list]
        self.assertEqual([5, 10.0, 25.0], sleeps[:3])
        self.assertGreater(sleeps[3], 45.0)

        # Exceeding DEVICE_MAX_TRANSIENT_RETRIES (3 retries => 4 consecutive failures) stops with backoff 10, 20, 40.
        self.auth.unlink(missing_ok=True)
        self.server.calls = []
        self.server.replies = [(200, dict(self.device[1], interval=5, expiresIn=600))]
        real_open = auth.HTTP.open

        def always_timeout(req, timeout=None):
            if req.full_url.endswith("/api/auth/device/token"):
                raise TimeoutError("timed out private-code")
            return real_open(req, timeout=timeout)

        with patch.object(auth.HTTP, "open", side_effect=always_timeout), \
                patch.object(auth, "device_jitter", return_value=0.0), \
                patch.object(auth.time, "sleep") as sleep:
            self.assertEqual(1, self.call(data, "login", "--device"))
        self.assertEqual([5, 10.0, 20.0, 40.0], [c.args[0] for c in sleep.call_args_list])
        self.assertIn("attempt=4", self.err.getvalue())
        self.assertIn("error=timeout", self.err.getvalue())

    def test_device_stops_immediately_on_non_retryable_errors(self):
        for exc, expected in [
            (URLError(ssl.SSLCertVerificationError(1, "cert verify failed")), "tls_error"),
            (URLError(OSError("Tunnel connection failed: 407 Proxy Authentication Required")), "proxy_auth_required"),
        ]:
            self.server.calls = []
            self.server.replies = [(200, dict(self.device[1], interval=5, expiresIn=600))]
            real_open = auth.HTTP.open
            polls = 0

            def fail_immediately(req, timeout=None):
                nonlocal polls
                if req.full_url.endswith("/api/auth/device/token"):
                    polls += 1
                    raise exc
                return real_open(req, timeout=timeout)

            with patch.object(auth.HTTP, "open", side_effect=fail_immediately), patch.object(auth.time, "sleep"):
                self.assertEqual(1, self.call(lit, "login", "--device"))
            self.assertEqual(1, polls)
            self.assertIn(f"error={expected}", self.err.getvalue())

        # HTTP 407 response and explicit OAuth errors must stop immediately without retrying.
        for reply in [(407, {}), (400, {"error": "invalid_client"}), (429, {"errorCode": "access_denied"})]:
            self.server.calls = []
            self.server.replies = [(200, dict(self.device[1], interval=5, expiresIn=600)), reply]
            with patch.object(auth.time, "sleep"):
                self.assertEqual(1, self.call(lit, "login", "--device"))
            self.assertEqual(1, sum(1 for c in self.server.calls if c[1] == "/api/auth/device/token"))

    def test_device_slow_down_combined_with_network_backoff_recovers_with_slowed_interval(self):
        self.server.replies = [
            (200, dict(self.device[1], interval=5, expiresIn=600)),
            (400, {"errorCode": "slow_down"}),
            (400, {"errorCode": "authorization_pending"}),
            SUCCESS,
        ]
        real_open = auth.HTTP.open
        state = {"poll": 0, "dropped": False}

        def drop_after_slow_down(req, timeout=None):
            if req.full_url.endswith("/api/auth/device/token"):
                state["poll"] += 1
                if state["poll"] == 2 and not state["dropped"]:
                    state["dropped"] = True
                    raise TimeoutError("timed out")
            return real_open(req, timeout=timeout)

        with patch.object(auth.HTTP, "open", side_effect=drop_after_slow_down), \
                patch.object(auth, "device_jitter", return_value=0.0), \
                patch.object(auth.time, "sleep") as sleep:
            self.assertEqual(0, self.call(data, "login", "--device"), self.err.getvalue())
        # 5 (initial) -> slow_down (+5 => 10) -> 10 (poll 2 timeout, backoff=20) -> 20 (poll 3 pending, reset to 10) -> 10 (success)
        self.assertEqual([5, 10, 20.0, 10], [c.args[0] for c in sleep.call_args_list])

    def test_device_does_not_retry_past_deadline(self):
        self.server.replies = [(200, dict(self.device[1], interval=5, expiresIn=12))]
        real_open = auth.HTTP.open
        polls = 0
        clock = {"now": 100.0}

        def fake_monotonic():
            return clock["now"]

        def fake_sleep(seconds):
            clock["now"] += seconds

        def timeout_poll(req, timeout=None):
            nonlocal polls
            if req.full_url.endswith("/api/auth/device/token"):
                polls += 1
                raise TimeoutError("timed out")
            return real_open(req, timeout=timeout)

        with patch.object(auth.HTTP, "open", side_effect=timeout_poll), \
                patch.object(auth, "device_jitter", return_value=0.0), \
                patch.object(auth.time, "monotonic", side_effect=fake_monotonic), \
                patch.object(auth.time, "sleep", side_effect=fake_sleep):
            self.assertEqual(1, self.call(data, "login", "--device"))
        # At t=105 poll 1 fails; retry wait=10 would reach 115 >= deadline(112), so no second poll.
        self.assertEqual(1, polls)
        self.assertIn("reason=deadline_exceeded", self.err.getvalue())
