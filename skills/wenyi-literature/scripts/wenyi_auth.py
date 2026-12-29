"""Shared Wenyi Skill session. Bundled in both standalone skills."""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time
import webbrowser
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

SITE = "https://www.fintextai.com"
AUTH = Path.home() / ".wenyi" / "skill-auth.json"
REAUTH = {40101: "TOKEN_EXPIRED", 40102: "TOKEN_REVOKED", 40103: "TOKEN_INVALID"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # Do not forward authorization or signed URLs.


HTTP = build_opener(NoRedirect())


class ApiError(RuntimeError):
    def __init__(self, status, response):
        self.status = status
        code = response.get("code")
        self.reason = REAUTH.get(code) or response.get("errorCode") or response.get("error")
        if status == 401 or self.reason in REAUTH.values():
            self.status = 401
            reason = self.reason if self.reason in REAUTH.values() else "UNAUTHORIZED"
            message = f"{reason} 请重新登录 / Sign in again with login or login --device"
        elif status == 429:
            message = "Wenyi quota or rate limit reached. Wait before retrying."
        elif status == 403:
            message = "Access denied. Check permissions on the Wenyi website."
        elif self.reason in ("authorization_pending", "slow_down", "expired_token", "access_denied"):
            message = f"Device authorization: {self.reason}"
        else:
            message = f"Wenyi API error (HTTP {status}, code {code})"
        super().__init__(message)


def api(path, body=None, token=None):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    payload = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        payload = json.dumps(body).encode()
    req = Request(SITE + "/api/" + path, data=payload, headers=headers)
    try:
        with HTTP.open(req, timeout=30) as r:
            result = json.loads(r.read() or b"{}")
    except HTTPError as exc:
        with exc:
            try:
                result = json.load(exc)
            except ValueError:
                result = {}
            raise ApiError(exc.code, result if isinstance(result, dict) else {}) from None
    if isinstance(result, dict) and "code" in result:
        if result["code"] not in (0, 200):
            raise ApiError(200, result)
        return result.get("data")
    return result


def credentials():
    if AUTH.parent.is_symlink() or AUTH.is_symlink():
        raise RuntimeError("Unsafe session path")
    try:
        info = AUTH.stat()
        if info.st_nlink != 1 or not AUTH.is_file():
            raise RuntimeError("Unsafe session file")
        with AUTH.open(encoding="utf-8") as f:
            token = json.load(f)["accessToken"]
    except FileNotFoundError:
        return None
    except (ValueError, KeyError, TypeError):
        raise RuntimeError("Unreadable session. Run login again.") from None
    if not isinstance(token, str) or not token.strip():
        raise RuntimeError("Invalid session. Run login again.")
    return token


def save(grant):
    if not isinstance(grant, dict):
        raise RuntimeError("Invalid authorization response")
    token = grant.get("accessToken")
    if not isinstance(token, str) or not token.strip() or grant.get("tokenKind") != "SKILL_OAUTH":
        raise RuntimeError("Expected a Wenyi Skill authorization")
    if AUTH.parent.is_symlink() or AUTH.is_symlink():
        raise RuntimeError("Unsafe session path")
    AUTH.parent.mkdir(mode=0o700, exist_ok=True)
    session = {k: grant[k] for k in ("accessToken", "tokenKind", "expiresAt", "reauthRequiredAt") if k in grant}
    fd, name = tempfile.mkstemp(dir=AUTH.parent, prefix=".skill-auth-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            os.chmod(name, 0o600)
            json.dump(session, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, AUTH)
    finally:
        Path(name).unlink(missing_ok=True)
    return token


def device_login():
    info = api("auth/device/code", {"clientType": "skill"})
    delay = max(1, int(info.get("interval", 5)))
    deadline = time.monotonic() + int(info["expiresIn"])
    if info["verificationUri"] != SITE + "/auth/device":
        raise RuntimeError("Unexpected verification site")
    print(f'请打开 / Open {info["verificationUri"]}\n授权码 / User code: {info["userCode"]}',
          file=sys.stderr, flush=True)
    while time.monotonic() + delay < deadline:
        time.sleep(delay)
        if time.monotonic() >= deadline:
            break
        try:
            return api("auth/device/token", {"deviceCode": info["deviceCode"]})
        except ApiError as e:
            if e.reason == "slow_down":
                delay += 5
            elif e.reason != "authorization_pending":
                raise
    raise RuntimeError("expired_token. Run login --device again.")


def headless():
    return bool(os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY") or
                (sys.platform not in ("darwin", "win32") and
                 not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))))


def loopback_login():
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Never log callback parameters.

        def do_GET(self):
            url = urlsplit(self.path)
            params = parse_qs(url.query)
            if url.path != "/callback" or params.get("state") != [state]:
                self.send_error(400)
                return
            if "error" in params:
                result["error"] = True
            elif len(params.get("code", [])) == 1:
                result["code"] = params["code"][0]
            else:
                self.send_error(400)
                return
            self.send_response(200)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b"Return to your Wenyi Skill.")

    class Listener(HTTPServer):
        def get_request(self):
            stream, address = super().get_request()
            stream.settimeout(3)
            return stream, address

    try:
        server = Listener(("127.0.0.1", 0), Callback)
    except OSError:
        return None
    with server:
        redirect = f"http://127.0.0.1:{server.server_port}/callback"
        query = urlencode(dict(client_type="skill", code_challenge=challenge,
                               code_challenge_method="S256", state=state, redirect_uri=redirect))
        try:
            if not webbrowser.open(SITE + "/auth/desktop?" + query):
                return None
        except (OSError, webbrowser.Error):
            return None
        deadline = time.monotonic() + 180
        while not result:
            server.timeout = deadline - time.monotonic()
            if server.timeout <= 0:
                raise RuntimeError("Callback timed out. Run login --device.")
            server.handle_request()
    if "error" in result:
        raise RuntimeError("access_denied")
    return api("auth/desktop/token", dict(code=result["code"], codeVerifier=verifier,
                                          redirectUri=redirect, clientType="skill"))


def login(device=False):
    grant = None if device or headless() else loopback_login()
    return save(device_login() if grant is None else grant)


def authorized(path, body=None):
    token = credentials()
    if not token:
        if not sys.stdin.isatty():
            raise RuntimeError("请先登录 / Run login or login --device")
        token = login()
    try:
        return api(path, body, token)
    except ApiError as err:
        if err.status != 401 or not sys.stdin.isatty():
            raise
        print(err, file=sys.stderr)
    return api(path, body, login())


def commands(parser):
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("login").add_argument("--device", action="store_true")
    sub.add_parser("logout")
    sub.add_parser("whoami")
    return sub


def execute(args, run):
    if args.command == "login":
        login(args.device)
        return {"signedIn": True}
    if args.command == "logout":
        try:
            token = credentials()
            if token:
                api("auth/desktop/revoke", {}, token)
        finally:
            if not AUTH.parent.is_symlink():
                AUTH.unlink(missing_ok=True)
        return {"signedIn": False}
    if args.command == "whoami":
        return authorized("user/info")
    return run(args)


def main(parser, run):
    try:
        print(json.dumps(execute(parser.parse_args(), run), ensure_ascii=False, indent=2))
    except (RuntimeError, HTTPException, OSError, ValueError, KeyError, TypeError) as e:
        print(str(e) if isinstance(e, RuntimeError) else f"Wenyi request failed ({type(e).__name__})",
              file=sys.stderr)
        return 1
    return 0
