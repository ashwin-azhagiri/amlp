"""Smoke-check a running read API, locally or at the deployed URL (docs/DEPLOYMENT.md).

    uv run --locked python app/server/check_api.py http://127.0.0.1:8080
    uv run --locked python app/server/check_api.py https://<server-url> --user viewer1

Checks readiness, a ranked site with its site and well details, a site's inspection
history, a site without an official rank, an unknown ID, an invalid ID, the review
queue, and that the export has sites without a map pin.
Exits 0 when every check passes, 1 otherwise. Only reads; never changes data.
"""

from __future__ import annotations

import argparse
import base64
import getpass
import json
import sys
import urllib.error
import urllib.request

CHECKS = [
    ("ready", "/healthz", 200, lambda b: b == {"status": "ok"}),
    ("ranked site 159818", "/api/v1/sites/159818/prediction", 200,
     lambda b: b["official_category"] == "Medium" and b["predicted_category"] == "Medium"),
    ("site and well details", "/api/v1/sites/159818/prediction", 200,
     lambda b: b["site"]["county"] == "Rio Blanco" and b["site"]["state"] == "Colorado"
     and [w["api"] for w in b["wells"]] == b["site"]["well_apis"] == ["05-103-40674"]),
    ("inspection history", "/api/v1/sites/312749/inspections?limit=2", 200,
     lambda b: b["total"] >= 20 and len(b["items"]) == 2 and b["items"][0]["inspection_date"] >= "2025-08-26"),
    ("unranked site 312749", "/api/v1/sites/312749/prediction", 200,
     lambda b: b["official_category"] is None and b["predicted_category"] in ("Low", "Medium", "High")
     and "no_official_priority" in b["site"]["review_reasons"]),
    ("unknown ID", "/api/v1/sites/9999999999/prediction", 404, lambda b: b["error"]["code"] == "site_not_found"),
    ("invalid ID", "/api/v1/sites/abc/prediction", 400, lambda b: b["error"]["code"] == "invalid_request"),
    ("review queue", "/api/v1/sites?review=needs_review&limit=100", 200,
     lambda b: b["items"] and all(i["review_reasons"] for i in b["items"])),
    ("export with missing pins", "/api/v1/sites/export", 200,
     lambda b: b["items"] and any(i["coordinates"] is None for i in b["items"])
     and len({b["snapshot_id"]}) == 1),
]


def fetch(base, path, auth):
    request = urllib.request.Request(base.rstrip("/") + path, headers={"Authorization": auth} if auth else {})
    try:
        with urllib.request.urlopen(request, timeout=90) as response:  # sleeping hosts can take a minute
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read() or b"null")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("base_url")
    parser.add_argument("--user", help="viewer name when the server requires sign-in")
    args = parser.parse_args(argv)
    auth = None
    if args.user:
        token = f"{args.user}:{getpass.getpass(f'Password for {args.user}: ')}".encode()
        auth = "Basic " + base64.b64encode(token).decode()
    failures = 0
    for name, path, status, test in CHECKS:
        try:
            got, body = fetch(args.base_url, path, auth)
            ok = got == status and bool(test(body))
            detail = f"HTTP {got}"
        except Exception as exc:  # noqa: BLE001 - report every check
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name:<26} {detail}")
    print("All checks passed." if not failures else f"{failures} check(s) failed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
