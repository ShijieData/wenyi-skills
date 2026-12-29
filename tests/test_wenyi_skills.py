import base64
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen
from urllib.error import HTTPError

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
        status, result = self.server.replies.pop(0)
        self.send_response(status)
        self.end_headers()
        self.wfile.write(result if isinstance(result, bytes) else json.dumps(result).encode())

    do_POST = do_GET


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
