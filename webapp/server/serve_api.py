"""Read API server for the orphan site review app (API.md, docs/openapi.json).

Local development:
    uv run --locked python webapp/server/serve_api.py
    uv run --locked python webapp/server/serve_api.py --allow-origin http://localhost:5173

The backend reads the full application database data/amlp.sqlite (build it with
the ONBOARDING.md commands) read-only, with the saved model in artifacts/latest_v1.

One-origin demo (UI and API together, previous database/model as fallback, viewer sign-in):
    uv run --locked python webapp/server/serve_api.py --host 0.0.0.0 --static path/to/ui/dist \\
        --fallback-database <previous amlp.sqlite> --fallback-model-dir <previous model> \\
        --viewer-credentials ~/amlp-viewers.json

Create a viewer credentials file (keep it outside Git; delete it after the class window):
    uv run --locked python webapp/server/serve_api.py --add-viewer ~/amlp-viewers.json --user viewer1

Routes (GET/HEAD):
    /healthz                                   200 {"status":"ok"} or 503 (never needs sign-in)
    /api/v1/sites?q=&review=&limit=&offset=    catalog and review queue, paged
    /api/v1/sites/{location_id}/prediction     one site with evidence
    /api/v1/sites/{location_id}/inspections?limit=&offset=
                                               the site's inspections and findings, newest first, paged
    /api/v1/sites/export                       every site summary for maps and charts
    anything else                              files from --static (index.html for app routes)
Refresh, upload and job routes belong to a later milestone and answer 503.

The port defaults to $PORT when set (Render, Heroku), otherwise 8080. Standard
library only. Bind to localhost unless serving behind the documented tunnel or host.
"""

from __future__ import annotations

import argparse
import base64
import binascii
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
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from serving import Release, ReleaseError, RequestError  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE = ROOT / "data/amlp.sqlite"
DEFAULT_MODEL_DIR = ROOT / "artifacts/latest_v1"
PREDICTION = re.compile(r"^/api/v1/sites/([^/]+)/prediction$")
INSPECTIONS = re.compile(r"^/api/v1/sites/([^/]+)/inspections$")
PBKDF2_ITERATIONS = 310_000
REQUEST_TIMEOUT_SECONDS = 20
log = logging.getLogger("amlp.api")

UNAVAILABLE = RequestError(503, "service_unavailable", "The prediction service is temporarily unavailable.")
NOT_IMPLEMENTED = RequestError(503, "service_unavailable", "Refresh and upload are not available in this release.")
UNKNOWN_ROUTE = RequestError(404, "invalid_request", "Unknown API route.")
NOT_FOUND = RequestError(404, "invalid_request", "Page not found.")
SIGN_IN = RequestError(401, "authentication_required", "Sign in to view the review app.")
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


# ------------------------------------------------------------------ viewer sign-in
def hash_password(password, salt=None, iterations=PBKDF2_ITERATIONS):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations).hex()
    return f"pbkdf2_sha256${iterations}${salt}${digest}"


class Viewers:
    """Viewer accounts from a JSON file {"viewers": {"name": "pbkdf2_sha256$..."}}."""

    def __init__(self, path):
        data = json.loads(Path(path).read_text())
        self._hashes = dict(data.get("viewers", {}))
        if not self._hashes:
            raise ValueError("credentials file has no viewers")
        for name, stored in self._hashes.items():
            if not re.match(r"^pbkdf2_sha256\$\d+\$[0-9a-f]+\$[0-9a-f]{64}$", stored):
                raise ValueError(f"viewer {name!r} has an unsupported password hash")
        self._verified, self._lock = set(), threading.Lock()

    def check(self, header):
        if not header or not header.startswith("Basic "):
            return False
        try:
            user, _, password = base64.b64decode(header[6:], validate=True).decode().partition(":")
        except (binascii.Error, UnicodeDecodeError):
            return False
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


def add_viewer(path, user, password):
    path = Path(path)
    data = json.loads(path.read_text()) if path.exists() else {"viewers": {}}
    data.setdefault("viewers", {})[user] = hash_password(password)
    path.write_text(json.dumps(data, indent=2) + "\n")
    path.chmod(0o600)


# ------------------------------------------------------------------ HTTP
def make_handler(release, allowed_origins=(), static_dir=None, viewers=None):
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

        def _error(self, err):
            extra = [("WWW-Authenticate", 'Basic realm="AMLP review", charset="UTF-8"')] if err.status == 401 else []
            self._send(err.status, {"error": {"code": err.code, "message": err.message}}, extra)

        def _file(self, path):
            data = path.read_bytes()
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

        def do_GET(self):
            try:
                url = urlsplit(self.path)
                if url.path == "/healthz":
                    return self._send(200, {"status": "ok"}) if release and release.ready() else self._error(UNAVAILABLE)
                if viewers is not None and not viewers.check(self.headers.get("Authorization")):
                    return self._error(SIGN_IN)
                if url.path.startswith("/api/v1/admin/"):
                    return self._error(NOT_IMPLEMENTED)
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
                return self._error(err)
            except Exception:  # noqa: BLE001 - never leak internals to clients
                log.error("unhandled error for %s:\n%s", self.path, traceback.format_exc())
                return self._error(INTERNAL)

        do_HEAD = do_GET

        def do_POST(self):
            url = urlsplit(self.path)
            if viewers is not None and not viewers.check(self.headers.get("Authorization")):
                return self._error(SIGN_IN)
            return self._error(NOT_IMPLEMENTED if url.path.startswith("/api/v1/admin/") else UNKNOWN_ROUTE)

        def do_OPTIONS(self):
            origin = self.headers.get("Origin")
            ok = origin in allowed
            self.send_response(204 if ok else 403)
            if ok:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "GET, HEAD")
                self.send_header("Access-Control-Allow-Headers", "Authorization")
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
                viewer_credentials=None):
    if static_dir and not (Path(static_dir) / "index.html").is_file():
        raise SystemExit(f"--static {static_dir} has no index.html")
    viewers = Viewers(viewer_credentials) if viewer_credentials else None
    release = choose_release(database, model_dir, fallback_database, fallback_model_dir)
    server = ThreadingHTTPServer((host, port), make_handler(release, allowed_origins, static_dir, viewers))
    server.daemon_threads = True
    return server, release


def main(argv=None):
    parser = argparse.ArgumentParser(description="Serve the read API.")
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE, help="full application database")
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR, help="saved model folder")
    parser.add_argument("--fallback-database", type=Path,
                        help="previous database served if --database or --model-dir fails its checks")
    parser.add_argument("--fallback-model-dir", type=Path, help="model for the fallback database (default --model-dir)")
    parser.add_argument("--static", type=Path, help="built UI folder to serve at / (one-origin deployment)")
    parser.add_argument("--viewer-credentials", type=Path, help="JSON file of viewer password hashes; enables sign-in")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8080)))
    parser.add_argument("--allow-origin", action="append", default=[],
                        help="development UI origin allowed to call the API (repeatable)")
    parser.add_argument("--add-viewer", type=Path, metavar="FILE", help="add or reset a viewer in FILE and exit")
    parser.add_argument("--user", help="viewer name for --add-viewer")
    args = parser.parse_args(argv)
    if args.add_viewer:
        if not args.user or not re.match(r"^[A-Za-z0-9_.-]{1,64}$", args.user):
            parser.error("--add-viewer needs --user with letters, digits, '.', '_' or '-'")
        password = getpass.getpass(f"Password for {args.user}: ")
        if len(password) < 10 or password != getpass.getpass("Repeat password: "):
            parser.error("passwords must match and be at least 10 characters")
        add_viewer(args.add_viewer, args.user, password)
        print(f"Saved viewer {args.user} in {args.add_viewer}")
        return
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server, release = make_server(args.database, args.model_dir, args.host, args.port, args.allow_origin,
                                  fallback_database=args.fallback_database,
                                  fallback_model_dir=args.fallback_model_dir, static_dir=args.static,
                                  viewer_credentials=args.viewer_credentials)
    address = f"http://{args.host}:{server.server_address[1]}"
    if release:
        log.info("serving %s with %s (%d sites, %d sites checked against training/predict.py) on %s%s%s",
                 release.snapshot_id, release.model_version, len(release.export()["items"]),
                 len(release.reference_ids), address, " with viewer sign-in" if args.viewer_credentials else "",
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
