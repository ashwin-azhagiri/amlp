"""API server for the orphan site review app (API.md, docs/openapi.json).

Local development:
    uv run --locked python app/server/serve_api.py
    uv run --locked python app/server/serve_api.py --allow-origin http://localhost:5173

The backend reads the full application database data/amlp.sqlite (build it with
the README.md "Build the database" commands) read-only, with the saved model in artifacts/model.

One-origin demo (UI and API together, previous database/model as fallback, viewer sign-in):
    uv run --locked python app/server/serve_api.py --host 0.0.0.0 --static app/ui \\
        --fallback-database <previous amlp.sqlite> --fallback-model-dir <previous model> \\
        --viewer-credentials ~/amlp-viewers.json

Create a viewer credentials file (keep it outside Git; delete it after the class window):
    uv run --locked python app/server/serve_api.py --add-viewer ~/amlp-viewers.json --user viewer1

Operator imports (upload a new ECMC GIS pair, re-score with the same model, publish):
    uv run --locked python app/server/serve_api.py --add-operator ~/amlp-operators.json --user admin1
    uv run --locked python app/server/serve_api.py --operator-credentials ~/amlp-operators.json
Published snapshots, job records and uploads are kept in --store (default data/serving/).
Set AMLP_TOKEN_SECRET to keep operator sign-ins valid across restarts.

Routes (GET/HEAD):
    /healthz                                   200 {"status":"ok"} or 503 (never needs sign-in)
    /api/v1/sites?q=&review=&limit=&offset=    catalog and review queue, paged
    /api/v1/sites/{location_id}/prediction     one site with evidence
    /api/v1/sites/{location_id}/inspections?limit=&offset=
                                               the site's inspections and findings, newest first, paged
    /api/v1/sites/export                       every site summary for maps and charts
    /api/v1/admin/session                      the signed-in operator (operator token)
    /api/v1/admin/jobs/{job_id}                import job status (operator token)
    anything else                              files from --static (index.html for app routes)
Routes (POST):
    /api/v1/admin/login                        {"username","password"} -> operator token
    /api/v1/admin/logout                       ends the token (operator token)
    /api/v1/admin/uploads                      multipart owp_zip, wells_zip, gis_as_of -> 202 job
    /api/v1/admin/restore                      republish the November baseline -> 202 job
    /api/v1/admin/refresh                      503: fetching from ECMC is not available yet
Without --operator-credentials every admin route answers 503.

The port defaults to $PORT when set (Render, Heroku), otherwise 8080. Standard
library only. Bind to localhost unless serving behind the documented tunnel or host.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import email.parser
import email.policy
import getpass
import hashlib
import hmac
import json
import logging
import mimetypes
import os
import re
import secrets
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from serving import Release, ReleaseError, RequestError  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE = ROOT / "data/amlp.sqlite"
DEFAULT_MODEL_DIR = ROOT / "artifacts/model"
DEFAULT_STORE = ROOT / "data/serving"
DEFAULT_BASELINE_PAIR = ROOT / "data/raw/colorado_ecmc/2026-11-08"
PREDICTION = re.compile(r"^/api/v1/sites/([^/]+)/prediction$")
INSPECTIONS = re.compile(r"^/api/v1/sites/([^/]+)/inspections$")
JOB = re.compile(r"^/api/v1/admin/jobs/([^/]+)$")
USERNAME = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
PBKDF2_ITERATIONS = 310_000
REQUEST_TIMEOUT_SECONDS = 20
DEFAULT_TOKEN_TTL = 3600
DEFAULT_MAX_UPLOAD_MB = 100
MAX_LOGIN_BYTES = 4096
MAX_DRAIN_BYTES = 512 * 2**20  # larger bodies are cut off without reading them
LOGIN_ATTEMPTS, LOGIN_WINDOW_SECONDS = 5, 300
log = logging.getLogger("amlp.api")

UNAVAILABLE = RequestError(503, "service_unavailable", "The prediction service is temporarily unavailable.")
NOT_IMPLEMENTED = RequestError(503, "service_unavailable", "Refresh and upload are not available in this release.")
NO_FETCH = RequestError(503, "service_unavailable",
                        "Fetching from ECMC is not available yet. Upload the OWP and Wells files instead.")
UNKNOWN_ROUTE = RequestError(404, "invalid_request", "Unknown API route.")
NOT_FOUND = RequestError(404, "invalid_request", "Page not found.")
SIGN_IN = RequestError(401, "authentication_required", "Sign in to view the review app.")
OPERATOR_SIGN_IN = RequestError(401, "authentication_required", "Sign in with an operator account.")
OPERATOR_ONLY = RequestError(403, "operator_required", "An operator account is required.")
BAD_LOGIN = RequestError(401, "authentication_required", "Wrong username or password.")
TOO_MANY = RequestError(429, "too_many_attempts", "Too many failed sign-ins. Wait a few minutes and try again.")
INTERNAL = RequestError(500, "internal_error", "The request could not be completed.")


# ------------------------------------------------------------------ releases
def load_release(database, model_dir):
    """Return a Release, or None (logged) when the database and model cannot be served."""
    try:
        return Release(database, model_dir)
    except ReleaseError as exc:
        log.error("database %s with model %s unavailable: %s", database, model_dir, exc)
    except Exception:  # noqa: BLE001 - any load failure means "not ready", never a crash
        log.error("database %s with model %s failed to load:\n%s", database, model_dir, traceback.format_exc())
    return None


def choose_release(database, model_dir, fallback_database=None, fallback_model_dir=None):
    """Load the active database and model; if they fail their checks, serve the previous pair."""
    release = load_release(database, model_dir)
    if release is None and fallback_database:
        release = load_release(fallback_database, fallback_model_dir or model_dir)
        if release is not None:
            log.warning("serving fallback database %s (%s)", fallback_database, release.snapshot_id)
    return release


# ------------------------------------------------------------------ accounts
def hash_password(password, salt=None, iterations=PBKDF2_ITERATIONS):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations).hex()
    return f"pbkdf2_sha256${iterations}${salt}${digest}"


class Accounts:
    """Accounts of one role from a JSON file {"<role>": {"name": "pbkdf2_sha256$..."}}."""

    def __init__(self, path, role):
        data = json.loads(Path(path).read_text())
        self.role = role
        self._hashes = dict(data.get(role, {}))
        if not self._hashes:
            raise ValueError(f"credentials file has no {role}")
        for name, stored in self._hashes.items():
            if not re.match(r"^pbkdf2_sha256\$\d+\$[0-9a-f]+\$[0-9a-f]{64}$", stored):
                raise ValueError(f"{role[:-1]} {name!r} has an unsupported password hash")
        self._verified, self._lock = set(), threading.Lock()

    def verify(self, user, password):
        stored = self._hashes.get(user)
        if stored is None:
            hash_password(password, "0" * 32)  # same work for unknown users
            return False
        key = hashlib.sha256(f"{user}\0{password}\0{stored}".encode()).digest()
        with self._lock:
            if key in self._verified:
                return True
        _, iterations, salt, digest = stored.split("$")
        ok = hmac.compare_digest(hash_password(password, salt, int(iterations)).split("$")[3], digest)
        if ok:
            with self._lock:
                self._verified.add(key)
        return ok

    def check(self, header):
        """HTTP Basic credentials for this role."""
        if not header or not header.startswith("Basic "):
            return False
        try:
            user, _, password = base64.b64decode(header[6:], validate=True).decode().partition(":")
        except (binascii.Error, UnicodeDecodeError):
            return False
        return self.verify(user, password)


class Viewers(Accounts):
    """Viewer accounts from a JSON file {"viewers": {"name": "pbkdf2_sha256$..."}}."""

    def __init__(self, path):
        super().__init__(path, "viewers")


def add_account(path, role, user, password):
    path = Path(path)
    data = json.loads(path.read_text()) if path.exists() else {}
    data.setdefault(role, {})[user] = hash_password(password)
    path.write_text(json.dumps(data, indent=2) + "\n")
    path.chmod(0o600)


def add_viewer(path, user, password):
    add_account(path, "viewers", user, password)


def add_operator(path, user, password):
    add_account(path, "operators", user, password)


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class Tokens:
    """Signed, expiring operator tokens (HMAC-SHA256). Logout revokes a token until it expires."""

    def __init__(self, ttl=DEFAULT_TOKEN_TTL, secret=None):
        self.ttl = int(ttl)
        self._secret = secret or secrets.token_bytes(32)
        self._revoked, self._lock = {}, threading.Lock()

    def issue(self, user):
        claims = {"sub": user, "role": "operator", "exp": int(time.time()) + self.ttl, "jti": secrets.token_hex(8)}
        body = _b64(json.dumps(claims, separators=(",", ":")).encode())
        signature = _b64(hmac.new(self._secret, body.encode(), hashlib.sha256).digest())
        return f"{body}.{signature}", claims

    def check(self, header):
        """Claims of a valid bearer token, or None."""
        if not header or not header.startswith("Bearer "):
            return None
        body, _, signature = header[7:].strip().partition(".")
        expected = _b64(hmac.new(self._secret, body.encode(), hashlib.sha256).digest())
        if not signature or not hmac.compare_digest(signature, expected):
            return None
        try:
            claims = json.loads(_unb64(body))
        except (ValueError, binascii.Error):
            return None
        now = time.time()
        if claims.get("role") != "operator" or not isinstance(claims.get("exp"), int) or claims["exp"] <= now:
            return None
        with self._lock:
            self._revoked = {k: v for k, v in self._revoked.items() if v > now}
            if claims.get("jti") in self._revoked:
                return None
        return claims

    def revoke(self, claims):
        with self._lock:
            self._revoked[claims["jti"]] = claims["exp"]


class LoginThrottle:
    """Refuses sign-in from a client after repeated failures within a time window."""

    def __init__(self, attempts=LOGIN_ATTEMPTS, window=LOGIN_WINDOW_SECONDS):
        self.attempts, self.window = attempts, window
        self._failures, self._lock = {}, threading.Lock()

    def blocked(self, client):
        now = time.time()
        with self._lock:
            recent = [t for t in self._failures.get(client, []) if now - t < self.window]
            self._failures[client] = recent
            return len(recent) >= self.attempts

    def failed(self, client):
        with self._lock:
            self._failures.setdefault(client, []).append(time.time())

    def succeeded(self, client):
        with self._lock:
            self._failures.pop(client, None)


class Operators:
    """Operator sign-in and the import worker, configured together."""

    def __init__(self, accounts, tokens, importer):
        self.accounts, self.tokens, self.importer = accounts, tokens, importer
        self.throttle = LoginThrottle()


def parse_upload(content_type, body):
    """Multipart form -> ({"owp_zip": bytes, "wells_zip": bytes}, gis_as_of). Raises RequestError."""
    invalid = lambda msg: RequestError(400, "invalid_request", msg)  # noqa: E731
    if not content_type or not content_type.lower().startswith("multipart/form-data"):
        raise invalid("Send the files as multipart/form-data.")
    message = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
        b"Content-Type: " + content_type.encode("latin1") + b"\r\n\r\n" + body)
    if not message.is_multipart():
        raise invalid("Send the files as multipart/form-data.")
    fields = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name or name in fields:
            raise invalid("Each form field must be named once.")
        fields[name] = part.get_payload(decode=True) or b""
    if {"inspections_zip", "inspections_as_of"} & set(fields):
        raise invalid("Inspection uploads are not supported yet. Upload the OWP and Wells files only.")
    unknown = set(fields) - {"owp_zip", "wells_zip", "gis_as_of"}
    if unknown:
        raise invalid(f"Unknown form fields: {', '.join(sorted(unknown))}.")
    missing = [k for k in ("owp_zip", "wells_zip", "gis_as_of") if not fields.get(k)]
    if missing:
        raise invalid(f"Missing form fields: {', '.join(missing)}.")
    try:
        gis_as_of = fields["gis_as_of"].decode("ascii").strip()
    except UnicodeDecodeError:
        raise invalid("Enter gis_as_of as a YYYY-MM-DD date.")
    return {"owp_zip": fields["owp_zip"], "wells_zip": fields["wells_zip"]}, gis_as_of


# ------------------------------------------------------------------ HTTP
def make_handler(state, allowed_origins=(), static_dir=None, viewers=None, operators=None,
                 max_upload_bytes=DEFAULT_MAX_UPLOAD_MB * 2**20):
    """state.release is the served Release (None when unavailable); imports swap it."""
    allowed = set(allowed_origins)
    static = Path(static_dir).resolve() if static_dir else None

    class Handler(BaseHTTPRequestHandler):
        server_version = "amlp-api"
        sys_version = ""
        timeout = REQUEST_TIMEOUT_SECONDS  # drop stalled connections

        def _headers(self, status, kind, length, cache="no-store", extra=()):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            origin = self.headers.get("Origin")
            if origin and origin in allowed:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Credentials", "true")
                self.send_header("Vary", "Origin")
            for name, value in extra:
                self.send_header(name, value)
            self.end_headers()

        def _send(self, status, body, extra=()):
            data = json.dumps(body, separators=(",", ":")).encode()
            self._headers(status, "application/json; charset=utf-8", len(data), extra=extra)
            if self.command != "HEAD":
                self.wfile.write(data)

        def _error(self, err, scheme="Basic"):
            extra = []
            if err.status == 401:
                realm = 'Basic realm="AMLP review", charset="UTF-8"' if scheme == "Basic" else 'Bearer realm="AMLP operator"'
                extra.append(("WWW-Authenticate", realm))
            self._send(err.status, {"error": {"code": err.code, "message": err.message}}, extra)

        def _file(self, path):
            data = path.read_bytes()
            if static is not None and path == static / "index.html":
                # The page is served next to the API, so it reads live data by default.
                data = data.replace(b"<head>", b'<head>\n  <meta name="data-source" content="live">', 1)
            kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if kind.startswith("text/") or kind in ("application/javascript", "application/json"):
                kind += "; charset=utf-8"
            cache = "no-cache" if path.suffix == ".html" else "public, max-age=300"
            self._headers(200, kind, len(data), cache=cache)
            if self.command != "HEAD":
                self.wfile.write(data)

        def _static(self, url_path):
            if static is None:
                return self._error(UNKNOWN_ROUTE)
            relative = unquote(url_path).lstrip("/")
            target = (static / relative).resolve() if relative else static / "index.html"
            if static not in target.parents and target != static / "index.html":
                return self._error(NOT_FOUND)  # path traversal
            if target.is_dir():
                target = target / "index.html"
            if target.is_file():
                return self._file(target)
            if not Path(relative).suffix and (static / "index.html").is_file():
                return self._file(static / "index.html")  # app routes handled by the UI
            return self._error(NOT_FOUND)

        # -------------------------------------------------------- sign-in
        def _operator(self):
            """Claims of the signed-in operator; raises 401, or 403 for a viewer's credentials."""
            header = self.headers.get("Authorization")
            claims = operators.tokens.check(header)
            if claims:
                return claims
            if viewers is not None and viewers.check(header):
                raise OPERATOR_ONLY
            raise OPERATOR_SIGN_IN

        def _may_view(self):
            header = self.headers.get("Authorization")
            if viewers is None or viewers.check(header):
                return True
            return operators is not None and operators.tokens.check(header) is not None

        def _body(self, limit, too_large):
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                raise RequestError(400, "invalid_request", "The request needs a Content-Length.")
            if length < 0:
                raise RequestError(400, "invalid_request", "The request needs a Content-Length.")
            if length > limit:
                self.close_connection = True
                if length <= MAX_DRAIN_BYTES:  # read and drop it so the client receives the 413
                    remaining = length
                    while remaining > 0:
                        chunk = self.rfile.read(min(remaining, 1 << 20))
                        if not chunk:
                            break
                        remaining -= len(chunk)
                raise too_large
            return self.rfile.read(length)

        # -------------------------------------------------------- routes
        def do_GET(self):
            try:
                url = urlsplit(self.path)
                release = state.release
                if url.path == "/healthz":
                    return self._send(200, {"status": "ok"}) if release and release.ready() else self._error(UNAVAILABLE)
                if url.path.startswith("/api/v1/admin/"):
                    return self._admin_get(url)
                if not self._may_view():
                    return self._error(SIGN_IN)
                if not url.path.startswith("/api/"):
                    return self._static(url.path)
                if not url.path.startswith("/api/v1/"):
                    return self._error(UNKNOWN_ROUTE)
                if release is None:
                    return self._error(UNAVAILABLE)
                params = dict(parse_qsl(url.query, keep_blank_values=True))
                if url.path == "/api/v1/sites":
                    return self._send(200, release.sites(params))
                if url.path == "/api/v1/sites/export":
                    return self._send(200, release.export())
                match = PREDICTION.match(url.path)
                if match:
                    return self._send(200, release.prediction(match.group(1)))
                match = INSPECTIONS.match(url.path)
                if match:
                    return self._send(200, release.inspections(match.group(1), params))
                return self._error(UNKNOWN_ROUTE)
            except RequestError as err:
                return self._error(err, "Bearer" if urlsplit(self.path).path.startswith("/api/v1/admin/") else "Basic")
            except Exception:  # noqa: BLE001 - never leak internals to clients
                log.error("unhandled error for %s:\n%s", self.path, traceback.format_exc())
                return self._error(INTERNAL)

        do_HEAD = do_GET

        def _admin_get(self, url):
            if operators is None:
                if viewers is not None and not viewers.check(self.headers.get("Authorization")):
                    return self._error(SIGN_IN)
                return self._error(NOT_IMPLEMENTED)
            claims = self._operator()
            if url.path == "/api/v1/admin/session":
                return self._send(200, {"username": claims["sub"], "role": "operator",
                                        "expires_at": claims["exp"]})
            match = JOB.match(url.path)
            if match:
                return self._send(200, operators.importer.job(match.group(1)))
            return self._error(UNKNOWN_ROUTE)

        def do_POST(self):
            try:
                url = urlsplit(self.path)
                if not url.path.startswith("/api/v1/admin/"):
                    if not self._may_view():
                        return self._error(SIGN_IN)
                    return self._error(UNKNOWN_ROUTE)
                if operators is None:
                    if viewers is not None and not viewers.check(self.headers.get("Authorization")):
                        return self._error(SIGN_IN)
                    return self._error(NOT_IMPLEMENTED)
                if url.path == "/api/v1/admin/login":
                    return self._login()
                claims = self._operator()
                if url.path == "/api/v1/admin/logout":
                    operators.tokens.revoke(claims)
                    return self._send(200, {"status": "signed_out"})
                if url.path == "/api/v1/admin/refresh":
                    return self._error(NO_FETCH)
                if url.path == "/api/v1/admin/restore":
                    return self._accepted(operators.importer.submit_restore(claims["sub"]))
                if url.path == "/api/v1/admin/uploads":
                    too_large = RequestError(413, "upload_too_large",
                                             "The upload exceeds the configured size limit.")
                    body = self._body(max_upload_bytes, too_large)
                    files, gis_as_of = parse_upload(self.headers.get("Content-Type"), body)
                    return self._accepted(operators.importer.submit_upload(files, gis_as_of, claims["sub"]))
                return self._error(UNKNOWN_ROUTE)
            except RequestError as err:
                return self._error(err, "Bearer")
            except Exception:  # noqa: BLE001 - never leak internals to clients
                log.error("unhandled error for POST %s:\n%s", self.path, traceback.format_exc())
                return self._error(INTERNAL)

        def _login(self):
            client = self.client_address[0]
            if operators.throttle.blocked(client):
                raise TOO_MANY
            body = self._body(MAX_LOGIN_BYTES, RequestError(413, "upload_too_large", "The request is too large."))
            try:
                data = json.loads(body)
                user, password = data["username"], data["password"]
            except (ValueError, KeyError, TypeError):
                raise RequestError(400, "invalid_request", 'Send {"username": "...", "password": "..."} as JSON.')
            if not isinstance(user, str) or not isinstance(password, str):
                raise RequestError(400, "invalid_request", 'Send {"username": "...", "password": "..."} as JSON.')
            if not USERNAME.match(user) or not operators.accounts.verify(user, password):
                operators.throttle.failed(client)
                log.warning("failed operator sign-in for %r from %s", user[:64], client)
                raise BAD_LOGIN
            operators.throttle.succeeded(client)
            token, claims = operators.tokens.issue(user)
            log.info("operator %s signed in from %s", user, client)
            return self._send(200, {"token": token, "token_type": "Bearer", "username": user,
                                    "expires_at": claims["exp"]})

        def _accepted(self, job):
            location = f"/api/v1/admin/jobs/{job['job_id']}"
            return self._send(202, {"job_id": job["job_id"], "status": "queued"}, extra=[("Location", location)])

        def do_OPTIONS(self):
            origin = self.headers.get("Origin")
            ok = origin in allowed
            self.send_response(204 if ok else 403)
            if ok:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "GET, HEAD, POST")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                self.send_header("Access-Control-Expose-Headers", "Location")
                self.send_header("Access-Control-Allow-Credentials", "true")
                self.send_header("Access-Control-Max-Age", "600")
                self.send_header("Vary", "Origin")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, fmt, *args):
            log.info("%s %s", self.address_string(), fmt % args)

    return Handler


def make_server(database=DEFAULT_DATABASE, model_dir=DEFAULT_MODEL_DIR, host="127.0.0.1", port=8080,
                allowed_origins=(), fallback_database=None, fallback_model_dir=None, static_dir=None,
                viewer_credentials=None, operator_credentials=None, store_dir=DEFAULT_STORE,
                baseline_pair=DEFAULT_BASELINE_PAIR, token_ttl=DEFAULT_TOKEN_TTL,
                max_upload_mb=DEFAULT_MAX_UPLOAD_MB, token_secret=None):
    from publication import ActiveRelease, Importer, Store, load_active_release

    if static_dir and not (Path(static_dir) / "index.html").is_file():
        raise SystemExit(f"--static {static_dir} has no index.html")
    viewers = Viewers(viewer_credentials) if viewer_credentials else None
    state, operators = ActiveRelease(), None
    if operator_credentials:
        accounts = Accounts(operator_credentials, "operators")
        store = Store(store_dir, baseline_pair)
        try:
            state.release = load_active_release(store, database, model_dir)
        except Exception as exc:  # noqa: BLE001 - fall back like the read-only server
            log.error("active data unavailable (%s); trying the fallback database", exc)
            state.release = choose_release(database, model_dir, fallback_database, fallback_model_dir)
        importer = Importer(store, state, database, model_dir)
        secret = token_secret or (os.environ.get("AMLP_TOKEN_SECRET") or "").encode() or None
        operators = Operators(accounts, Tokens(token_ttl, secret), importer)
    else:
        state.release = choose_release(database, model_dir, fallback_database, fallback_model_dir)
    handler = make_handler(state, allowed_origins, static_dir, viewers, operators, int(max_upload_mb * 2**20))
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    server.state, server.operators = state, operators
    return server, state.release


def _new_password(parser, user):
    password = getpass.getpass(f"Password for {user}: ")
    if len(password) < 10 or password != getpass.getpass("Repeat password: "):
        parser.error("passwords must match and be at least 10 characters")
    return password


def main(argv=None):
    parser = argparse.ArgumentParser(description="Serve the API.")
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE, help="full application database")
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR, help="saved model folder")
    parser.add_argument("--fallback-database", type=Path,
                        help="previous database served if --database or --model-dir fails its checks")
    parser.add_argument("--fallback-model-dir", type=Path, help="model for the fallback database (default --model-dir)")
    parser.add_argument("--static", type=Path, help="built UI folder to serve at / (one-origin deployment)")
    parser.add_argument("--viewer-credentials", type=Path, help="JSON file of viewer password hashes; enables sign-in")
    parser.add_argument("--operator-credentials", type=Path,
                        help="JSON file of operator password hashes; enables sign-in, uploads and imports")
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE,
                        help="folder for published snapshots, job records and uploads")
    parser.add_argument("--baseline-pair", type=Path, default=DEFAULT_BASELINE_PAIR,
                        help="raw GIS pair of the November baseline")
    parser.add_argument("--token-ttl", type=int, default=DEFAULT_TOKEN_TTL, help="operator sign-in lifetime in seconds")
    parser.add_argument("--max-upload-mb", type=float, default=DEFAULT_MAX_UPLOAD_MB, help="largest accepted upload")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8080)))
    parser.add_argument("--allow-origin", action="append", default=[],
                        help="development UI origin allowed to call the API (repeatable)")
    parser.add_argument("--add-viewer", type=Path, metavar="FILE", help="add or reset a viewer in FILE and exit")
    parser.add_argument("--add-operator", type=Path, metavar="FILE", help="add or reset an operator in FILE and exit")
    parser.add_argument("--user", help="account name for --add-viewer or --add-operator")
    args = parser.parse_args(argv)
    if args.add_viewer or args.add_operator:
        if not args.user or not USERNAME.match(args.user):
            parser.error("--add-viewer/--add-operator need --user with letters, digits, '.', '_' or '-'")
        password = _new_password(parser, args.user)
        if args.add_viewer:
            add_viewer(args.add_viewer, args.user, password)
            print(f"Saved viewer {args.user} in {args.add_viewer}")
        else:
            add_operator(args.add_operator, args.user, password)
            print(f"Saved operator {args.user} in {args.add_operator}")
        return
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server, release = make_server(args.database, args.model_dir, args.host, args.port, args.allow_origin,
                                  fallback_database=args.fallback_database,
                                  fallback_model_dir=args.fallback_model_dir, static_dir=args.static,
                                  viewer_credentials=args.viewer_credentials,
                                  operator_credentials=args.operator_credentials, store_dir=args.store,
                                  baseline_pair=args.baseline_pair, token_ttl=args.token_ttl,
                                  max_upload_mb=args.max_upload_mb)
    address = f"http://{args.host}:{server.server_address[1]}"
    if release:
        log.info("serving %s with %s (%d sites, %d sites checked against inference.predict) on %s%s%s%s",
                 release.snapshot_id, release.model_version, len(release.export()["items"]),
                 len(release.reference_ids), address, " with viewer sign-in" if args.viewer_credentials else "",
                 " with operator imports" if args.operator_credentials else "",
                 f", UI from {args.static}" if args.static else "")
    else:
        log.warning("database or model unavailable; /healthz answers 503 on %s", address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
