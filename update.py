"""One update: ask NRP which GPUs are free, then publish the page and its data.

    python update.py             fetch and publish (needs FIREBASE_SERVICE_ACCOUNT)
    python update.py --local     fetch only, and write site/data.json
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

import nrp

SITE = os.environ.get("HOSTING_SITE", "checkavailgpus")
OLD_SITE = os.environ.get("OLD_SITE", "")      # its visitors are sent to SITE
FOLDER = Path(__file__).parent / "site"
HEADERS = {
    "/": {"Cache-Control": "public, max-age=300"},
    "/data.json": {"Cache-Control": "no-cache", "Access-Control-Allow-Origin": "*"},
}


def main() -> int:
    try:
        nodes = nrp.fetch_nodes()
    except (requests.RequestException, ValueError, KeyError, TypeError) as err:
        # Not a failed run: the page keeps the last list and says how old it is.
        print(f"::warning::NRP did not answer, so the last list stays up ({type(err).__name__}: {err})")
        return 0
    document = {"checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **nrp.summarize(nodes)}
    data = json.dumps(document, separators=(",", ":")).encode()
    print(f"{document['gpus_free']} GPUs available on {len(document['nodes'])} nodes; not usable: {document['not_usable']}")
    if "--local" in sys.argv:
        (FOLDER / "data.json").write_bytes(data)
        return 0

    from hosting import Site
    site = Site(SITE, os.environ["FIREBASE_SERVICE_ACCOUNT"])
    if os.environ.get("SET_UP_SITE") == "true":
        site.create_if_missing()
    files = {"/index.html": (FOLDER / "index.html").read_bytes(), "/data.json": data}
    site.publish(files, HEADERS)
    print(f"Published https://{SITE}.web.app")
    if OLD_SITE and os.environ.get("SET_UP_SITE") == "true":
        new = f"https://{SITE}.web.app"
        page = f'<!DOCTYPE html><title>Moved</title><meta http-equiv="refresh" content="0; url={new}/"><a href="{new}/">{new}</a>'
        Site(OLD_SITE, os.environ["FIREBASE_SERVICE_ACCOUNT"]).publish(
            {"/index.html": page.encode()}, {}, [("/data.json", f"{new}/data.json"), ("**", f"{new}/")])
        print(f"https://{OLD_SITE}.web.app now sends visitors to {new}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
