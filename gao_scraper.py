#!/usr/bin/env python3
"""
GAO reports & testimonies scraper (RSS-first) -> static/reports.json

Uses GAO's official feeds:
  - https://www.gao.gov/rss/reports.xml          main feed: new reports + testimonies
  - https://www.gao.gov/rss/topic/<Topic_Name>   one feed per GAO topic (optional, --topics)

Usage:
    pip install requests beautifulsoup4 feedparser
    python gao_scraper.py              # main feed only
    python gao_scraper.py --topics     # also pull topic feeds for GAO topic tags

Output: static/reports.json, a list of records keyed by "id" (e.g. "GAO-26-109086").
Re-running merges new reports in; IDs already present are left untouched.
"""

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import feedparser
import requests
from bs4 import BeautifulSoup

BASE = "https://www.gao.gov"
MAIN_FEED = f"{BASE}/rss/reports.xml"
TOPIC_FEED = f"{BASE}/rss/topic/{{}}"
TOPICS = [
    "Agriculture_and_Food", "Auditing_and_Financial_Management", "Budget_and_Spending",
    "Business_Regulation_and_Consumer_Protection", "Economic_Development", "Education",
    "Employment", "Energy", "Equal_Opportunity", "Financial_Markets_and_Institutions",
    "GAO_Mission_and_Operations", "Government_Operations", "Health_Care", "Homeland_Security",
    "Housing", "Human_Capital", "Information_Management", "Information_Security",
    "Information_Technology", "International_Affairs", "Justice_and_Law_Enforcement",
    "National_Defense", "Natural_Resources_and_Environment", "Retirement_Security",
    "Science_and_Technology", "Space", "Tax_Policy_and_Administration", "Telecommunications",
    "Transportation", "Veterans", "Worker_and_Family_Assistance",
]

OUT_FILE = Path("static/reports.json")
DELAY = 2.0
HEADERS = {
    "User-Agent": "gao-report-tracker/0.2 (personal research tool; contact: ammowrea@gmail.com)",
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.5",
    "Accept-Language": "en-US,en;q=0.9",
}
ID_RE = re.compile(r"/products/([A-Za-z0-9.-]+)")


class Blocked(Exception):
    pass


def fetch(url):
    """One polite GET. Raises Blocked on 403/429 (we do NOT hammer retries)."""
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
    except requests.RequestException as e:
        print(f"  ! network error on {url}: {e}")
        return None
    if r.status_code in (403, 429):
        raise Blocked(f"{r.status_code} from {url}")
    if r.status_code != 200:
        print(f"  ! HTTP {r.status_code} on {url}")
        return None
    return r.text


def clean_html(s):
    if not s:
        return None
    text = BeautifulSoup(s, "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text) or None


def entry_date(e):
    for key in ("published_parsed", "updated_parsed"):
        t = e.get(key)
        if t:
            return datetime(*t[:6], tzinfo=timezone.utc).strftime("%Y-%m-%d")
    return None


def entry_id(e):
    for field in (e.get("link"), e.get("id"), e.get("guid")):
        if field:
            m = ID_RE.search(field)
            if m:
                return m.group(1).upper()
    return None


COMMITTEE_RE = re.compile(
    r"((?:House|Senate|Joint)?\s*(?:Committee|Subcommittee)\s+on\s+[A-Z][\w,&\s'-]{3,80}?)(?=[.;,]|\sand\s|$)"
)
AGENCY_KEYWORDS = {
    "Defense": ["department of defense", "dod", "army", "navy", "air force", "marine corps", "space force", "pentagon"],
    "Homeland Security": ["homeland security", "dhs", "fema", "tsa", "cbp", "coast guard", "secret service", "cisa"],
    "Health & Human Services": ["hhs", "health and human services", "cms", "medicare", "medicaid", "nih", "fda", "cdc"],
    "Veterans Affairs": ["veterans affairs", "veterans health", "veterans"],
    "Treasury / IRS": ["treasury", "irs", "internal revenue"],
    "Justice": ["department of justice", "doj", "fbi", "atf", "bureau of prisons"],
    "State / USAID": ["department of state", "usaid", "foreign assistance"],
    "Energy": ["department of energy", "nnsa", "nuclear"],
    "Transportation": ["department of transportation", "faa", "fhwa", "nhtsa", "amtrak"],
    "Education": ["department of education", "student loan", "federal student aid"],
    "Agriculture": ["usda", "department of agriculture"],
    "Interior / Environment": ["interior", "epa", "environmental protection", "national park"],
    "Commerce": ["department of commerce", "noaa", "census bureau", "nist"],
    "Housing": ["hud", "housing and urban"],
    "Labor": ["department of labor", "osha"],
    "NASA": ["nasa"],
    "IT / Cybersecurity / AI": ["cybersecurity", "information technology", "artificial intelligence", "cyber"],
    "Government-wide": ["federal agencies", "government-wide", "improper payments", "federal workforce"],
}


def tag_report(rec):
    blob = " ".join(filter(None, [rec.get("title"), rec.get("summary")])).lower()
    rec["agency_tags"] = [
        n for n, kws in AGENCY_KEYWORDS.items()
        if any(re.search(rf"\b{re.escape(k)}\b", blob) for k in kws)
    ]
    text = " ".join(filter(None, [rec.get("title"), rec.get("summary")]))
    rec["requesting_committees"] = sorted({c.strip() for c in COMMITTEE_RE.findall(text)})
    rec["requesting_members"] = []
    return rec


def make_record(e):
    rid = entry_id(e)
    if not rid:
        return None
    summary = clean_html(e.get("summary") or e.get("description"))
    feed_cats = [t.get("term") for t in e.get("tags", []) if t.get("term")]
    rec = {
        "id": rid,
        "title": clean_html(e.get("title")),
        "url": f"{BASE}/products/{rid.lower()}",
        "doc_type": "Testimony" if rid.endswith("T") else "Report",
        "published_date": entry_date(e),
        "publicly_released": None,
        "summary": summary,
        "why_gao_did_this": None,
        "what_gao_found": None,
        "recommendations": None,
        "topics": sorted(set(feed_cats)),
        "requesters_raw": None,
        "pdf_url": f"{BASE}/assets/{rid.lower()}.pdf",
        "pdf_filename": f"{rid}.pdf",
        "scraped_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    return tag_report(rec)


def parse_feed(xml_text):
    return feedparser.parse(xml_text).entries


def topic_map():
    """id -> set of GAO topics, built from the per-topic feeds."""
    mapping = {}
    for slug in TOPICS:
        name = slug.replace("_", " ")
        try:
            xml = fetch(TOPIC_FEED.format(slug))
        except Blocked as e:
            print(f"  ! blocked on topic feeds ({e}); stopping topic tagging")
            break
        time.sleep(DELAY)
        if not xml:
            continue
        for e in parse_feed(xml):
            rid = entry_id(e)
            if rid:
                mapping.setdefault(rid, set()).add(name)
    return mapping


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topics", action="store_true", help="also pull per-topic feeds for GAO topic tags")
    args = ap.parse_args()

    existing = json.loads(OUT_FILE.read_text(encoding="utf-8")) if OUT_FILE.exists() else []
    known = {r["id"] for r in existing}

    try:
        xml = fetch(MAIN_FEED)
    except Blocked as e:
        sys.exit(f"BLOCKED: {e}. Akamai is rejecting this IP; try again later or from another network.")
    if not xml:
        sys.exit("Could not fetch main feed")

    entries = parse_feed(xml)
    print(f"main feed: {len(entries)} items")
    records = {}
    for e in entries:
        rec = make_record(e)
        if rec:
            records[rec["id"]] = rec

    tmap = {}
    if args.topics:
        tmap = topic_map()
        print(f"topic feeds: {len(tmap)} ids tagged")
        for rid, rec in records.items():
            rec["topics"] = sorted(set(rec["topics"]) | tmap.get(rid, set()))

    new = [r for rid, r in records.items() if rid not in known]
    merged = new + existing
    merged.sort(key=lambda r: r.get("published_date") or "", reverse=True)

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"done: {len(new)} new, {len(merged)} total -> {OUT_FILE}")


if __name__ == "__main__":
    main()