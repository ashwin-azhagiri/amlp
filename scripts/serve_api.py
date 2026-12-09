"""Read API server for the orphan site review app (API.md, docs/openapi.json).

    uv run --locked python scripts/serve_api.py
    uv run --locked python scripts/serve_api.py --port 8080 --allow-origin http://localhost:5173

Routes (GET):
    /healthz                                   200 {"status":"ok"} or 503
    /api/v1/sites?q=&review=&limit=&offset=    catalog and review queue, paged
    /api/v1/sites/{location_id}/prediction     one site with evidence
    /api/v1/sites/export                       every site summary for maps and charts

Refresh, upload and job routes belong to a later milestone and answer 503.
Standard library only: no new dependencies. Bind to localhost unless deployed
behind the documented tunnel or proxy.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from serving import Release, ReleaseError, RequestError  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RELEASE = ROOT / "artifacts/serving/gis_2026_11_08"
PREDICTION = re.compile(r"^/api/v1/sites/([^/]+)/prediction$")
log = logging.getLogger("amlp.api")

UNAVAILABLE = RequestError(503, "service_unavailable", "The prediction service is temporarily unavailable.")
NOT_IMPLEMENTED = RequestError(503, "service_unavailable", "Refresh and upload are not available in this release.")
UNKNOWN_ROUTE = RequestError(404, "invalid_request", "Unknown API route.")
INTERNAL = RequestError(500, "internal_error", "The request could not be completed.")


def load_release(release_dir, root=ROOT):
    """Return a Release, or None (logged) when the release cannot be served."""
    try:
        return Release(release_dir, root)
    except ReleaseError as exc:
        log.error("release unavailable: %s", exc)
    except Exception:  # noqa: BLE001 - any load failure means "not ready", never a crash
        log.error("release failed to load:\n%s", traceback.format_exc())
    return None


def make_handler(release, allowed_origins=()):
    allowed = set(allowed_origins)

    class Handler(BaseHTTPRequestHandler):
        server_version = "amlp-api"
        sys_version = ""

        def _send(self, status, body):
            data = json.dumps(body, separators=(",", ":")).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            origin = self.headers.get("Origin")
            if origin and origin in allowed:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def _error(self, err):
            self._send(err.status, {"error": {"code": err.code, "message": err.message}})

        def do_GET(self):
            try:
                url = urlsplit(self.path)
                params = dict(parse_qsl(url.query, keep_blank_values=True))
                if url.path == "/healthz":
                    return self._send(200, {"status": "ok"}) if release else self._error(UNAVAILABLE)
                if url.path.startswith("/api/v1/admin/"):
                    return self._error(NOT_IMPLEMENTED)
                if not url.path.startswith("/api/v1/"):
                    return self._error(UNKNOWN_ROUTE)
                if release is None:
                    return self._error(UNAVAILABLE)
                if url.path == "/api/v1/sites":
                    return self._send(200, release.sites(params))
                if url.path == "/api/v1/sites/export":
                    return self._send(200, release.export())
                match = PREDICTION.match(url.path)
                if match:
                    return self._send(200, release.prediction(match.group(1)))
                return self._error(UNKNOWN_ROUTE)
            except RequestError as err:
                return self._error(err)
            except Exception:  # noqa: BLE001 - never leak internals to clients
                log.error("unhandled error for %s:\n%s", self.path, traceback.format_exc())
                return self._error(INTERNAL)

        do_HEAD = do_GET

        def do_POST(self):
            url = urlsplit(self.path)
            return self._error(NOT_IMPLEMENTED if url.path.startswith("/api/v1/admin/") else UNKNOWN_ROUTE)

        def do_OPTIONS(self):
            origin = self.headers.get("Origin")
            self.send_response(204 if origin in allowed else 403)
            if origin in allowed:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "GET, HEAD")
                self.send_header("Access-Control-Max-Age", "600")
                self.send_header("Vary", "Origin")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, fmt, *args):
            log.info("%s %s", self.address_string(), fmt % args)

    return Handler


def make_server(release_dir=DEFAULT_RELEASE, host="127.0.0.1", port=8080, allowed_origins=(), root=ROOT):
    release = load_release(release_dir, root)
    server = ThreadingHTTPServer((host, port), make_handler(release, allowed_origins))
    server.daemon_threads = True
    return server, release


def main(argv=None):
    parser = argparse.ArgumentParser(description="Serve the read API.")
    parser.add_argument("--release", type=Path, default=DEFAULT_RELEASE)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--allow-origin", action="append", default=[],
                        help="development UI origin allowed to call the API (repeatable)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server, release = make_server(args.release, args.host, args.port, args.allow_origin)
    if release:
        log.info("serving %s with %s (%d sites) on http://%s:%d", release.snapshot_id, release.model_version,
                 len(release.export()["items"]), args.host, server.server_address[1])
    else:
        log.warning("release unavailable; /healthz answers 503 on http://%s:%d", args.host, server.server_address[1])
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
