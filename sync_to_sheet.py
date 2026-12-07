#!/usr/bin/env python3
"""
Push new records from static/reports.json to the Google Sheet via the Apps Script web app.

Env vars (set as GitHub secrets, or export locally):
    SHEET_WEBAPP_URL   the Apps Script /exec URL
    SCRAPER_TOKEN      must match the SCRAPER_TOKEN script property

State: .synced_ids.json tracks IDs already accepted by the sheet, so each run only
sends what's new. If a batch fails, its IDs are not marked synced and get retried
next run. (The Apps Script also dedupes on id, so retries are safe.)
"""
import json
import os
import sys
import time
from pathlib import Path

import requests

REPORTS = Path("static/reports.json")
STATE = Path(".synced_ids.json")
BATCH = 25  # keeps each POST comfortably small


def main():
    url = os.environ.get("SHEET_WEBAPP_URL")
    token = os.environ.get("SCRAPER_TOKEN")
    if not url or not token:
        sys.exit("Missing SHEET_WEBAPP_URL or SCRAPER_TOKEN")
    if not REPORTS.exists():
        sys.exit("static/reports.json not found; run gao_scraper.py first")

    reports = json.loads(REPORTS.read_text(encoding="utf-8"))
    synced = set(json.loads(STATE.read_text(encoding="utf-8"))) if STATE.exists() else set()
    pending = [r for r in reports if r["id"] not in synced]
    print(f"{len(pending)} pending of {len(reports)} total")

    # oldest first so the sheet reads chronologically top to bottom
    pending.sort(key=lambda r: r.get("published_date") or "")

    failed = False
    for i in range(0, len(pending), BATCH):
        batch = pending[i:i + BATCH]
        try:
            # requests follows Apps Script's 302 redirect automatically; the doPost has
            # already run by then, and the redirect target just returns its JSON output.
            resp = requests.post(url, json={"token": token, "reports": batch}, timeout=120)
            result = resp.json()
        except (requests.RequestException, ValueError) as e:
            print(f"  batch {i // BATCH + 1} failed: {e}")
            failed = True
            break
        if "error" in result:
            print(f"  batch {i // BATCH + 1} rejected: {result['error']}")
            failed = True
            break
        synced.update(r["id"] for r in batch)
        STATE.write_text(json.dumps(sorted(synced)), encoding="utf-8")
        print(f"  batch {i // BATCH + 1}: added {result.get('added')}, skipped {result.get('skipped')}")
        time.sleep(1)

    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()