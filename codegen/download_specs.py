#!/usr/bin/env python3
"""Download the Webex OpenAPI specs that drive code generation.

The specs come from the public-spec/ folder of github.com/webex/webex-openapi-specs.
Every file is fetched from one commit so a refresh is reproducible, and that
commit is recorded in openapi/SOURCE.json. No credentials are required;
GITHUB_TOKEN, when set, only raises the GitHub API rate limit.
"""

import argparse
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request

from openapi_spec import SPEC_DIR, SPEC_FILES

SOURCE_PATH = os.path.join(SPEC_DIR, "SOURCE.json")

REPOSITORY = "webex/webex-openapi-specs"

MAX_RETRIES = 3
RETRY_BACKOFF = 2  # seconds, doubles each retry


def _make_ssl_context():
    """Create an SSL context, falling back to system cert bundle on macOS."""
    ctx = ssl.create_default_context()
    if not ctx.get_ca_certs():
        system_certs = "/etc/ssl/cert.pem"
        if os.path.exists(system_certs):
            ctx.load_verify_locations(system_certs)
    return ctx


_SSL_CONTEXT = _make_ssl_context()


def fetch(url, headers=None):
    """GET a URL and return the body bytes, retrying on transient errors."""
    req = urllib.request.Request(url, headers={"User-Agent": "webex-cli-codegen", **(headers or {})})
    for attempt in range(MAX_RETRIES):
        try:
            with urllib.request.urlopen(req, timeout=120, context=_SSL_CONTEXT) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES - 1:
                wait = RETRY_BACKOFF * (2 ** attempt)
                print(f"  HTTP {e.code}, retrying in {wait}s...")
                time.sleep(wait)
                continue
            raise
        except urllib.error.URLError as e:
            if attempt < MAX_RETRIES - 1:
                wait = RETRY_BACKOFF * (2 ** attempt)
                print(f"  Network error ({e.reason}), retrying in {wait}s...")
                time.sleep(wait)
                continue
            raise


def resolve_commit(ref):
    """Return the full commit SHA that a branch, tag, or SHA names."""
    headers = {"Accept": "application/vnd.github.sha"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    sha = fetch(f"https://api.github.com/repos/{REPOSITORY}/commits/{ref}", headers).decode().strip()
    if len(sha) != 40:
        raise ValueError(f"Unexpected commit lookup response for {ref!r}: {sha[:80]!r}")
    return sha


def download_spec(commit, filename):
    """Download one spec at a commit and check that it is an OpenAPI document."""
    body = fetch(f"https://raw.githubusercontent.com/{REPOSITORY}/{commit}/public-spec/{filename}")
    doc = json.loads(body)
    if not str(doc.get("openapi", "")).startswith("3.") or not doc.get("paths"):
        raise ValueError(f"{filename} is not an OpenAPI 3 document with paths")
    return body


def read_source():
    """Return the recorded upstream source, or an empty dict."""
    try:
        with open(SOURCE_PATH) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def main():
    parser = argparse.ArgumentParser(description="Download the Webex OpenAPI specs used by codegen")
    parser.add_argument("--ref", default="main", help="Branch, tag, or commit of %s (default: main)" % REPOSITORY)
    args = parser.parse_args()

    commit = resolve_commit(args.ref)
    previous = read_source().get("commit")
    print(f"{REPOSITORY}@{commit}" + (" (unchanged)" if commit == previous else f" (was {previous})"))

    # Download everything before writing anything so a failure leaves the
    # committed specs and SOURCE.json consistent with each other.
    bodies = {}
    for name, filename in SPEC_FILES.items():
        print(f"Downloading {name} ({filename})...")
        try:
            bodies[filename] = download_spec(commit, filename)
        except Exception as e:
            print(f"  ERROR: {e}", file=sys.stderr)
            sys.exit(1)

    os.makedirs(SPEC_DIR, exist_ok=True)
    changed = []
    for filename, body in bodies.items():
        path = os.path.join(SPEC_DIR, filename)
        if os.path.exists(path):
            with open(path, "rb") as f:
                if f.read() == body:
                    continue
        with open(path, "wb") as f:
            f.write(body)
        changed.append(filename)

    with open(SOURCE_PATH, "w") as f:
        json.dump({"repository": REPOSITORY, "commit": commit}, f, indent=2)
        f.write("\n")

    print(f"\nChanged ({len(changed)}): {', '.join(changed)}" if changed else "\nNo spec changes.")


if __name__ == "__main__":
    main()
