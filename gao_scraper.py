#!/usr/bin/env python3
"""
GAO reports & testimonies scraper -> static/reports.json

Usage:
    pip install requests beautifulsoup4
    python gao_scraper.py                    # incremental: only fetch new reports
    python gao_scraper.py --pages 5          # how many listing pages to walk (default 2)
    python gao_scraper.py --backfill 100     # walk up to 100 listing pages (first run)
    python gao_scraper.py --download-pdfs    # also save PDFs as pdfs/<ID>.pdf

Output: static/reports.json by default (a list of report records, keyed by "id", e.g. "GAO-25-106123").
Re-running merges new reports into the existing file; existing IDs are skipped.
"""
import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://www.gao.gov"
LISTING = f"{BASE}/reports-testimonies"
OUT_FILE = Path("static/reports.json")
PDF_DIR = Path("pdfs")
DELAY = 1.5  # seconds between requests; be polite
HEADERS = {
    "User-Agent": "gao-report-tracker/0.1 (personal research tool; contact: ammowrea@gmail.com)",
    "Accept": "text/html,application/xhtml+xml",
}

# Matches /products/gao-25-106123 and also GAO-25-106123 style IDs (incl. suffixes like -sp, -r)
PRODUCT_RE = re.compile(r"^/products/((?:gao|a|b|c|d|t|ai)[\w.-]*)$", re.I)

session = requests.Session()
session.headers.update(HEADERS)


# ---------- fetching ----------
def get(url, retries=3):
    for attempt in range(retries):
        try:
            r = session.get(url, timeout=30)
            if r.status_code == 200:
                return r
            if r.status_code in (403, 429):
                print(f"  ! {r.status_code} on {url} (blocked/rate-limited), backing off")
                time.sleep(10 * (attempt + 1))
            else:
                print(f"  ! {r.status_code} on {url}")
                return None
        except requests.RequestException as e:
            print(f"  ! {e} on {url}")
            time.sleep(3)
    return None


# ---------- listing pages ----------
def listing_ids(page):
    """Return ordered product paths found on one listing page (0-indexed pagination)."""
    r = get(f"{LISTING}?page={page}")
    if not r:
        return []
    soup = BeautifulSoup(r.text, "html.parser")
    seen, out = set(), []
    for a in soup.find_all("a", href=True):
        href = a["href"].split("?")[0].split("#")[0]
        href = re.sub(rf"^{re.escape(BASE)}", "", href)
        m = PRODUCT_RE.match(href)
        if m and m.group(1).lower() not in seen:
            seen.add(m.group(1).lower())
            out.append(m.group(1))
    return out


# ---------- product pages ----------
def meta(soup, *names):
    for n in names:
        tag = soup.find("meta", attrs={"name": n}) or soup.find("meta", attrs={"property": n})
        if tag and tag.get("content"):
            return tag["content"].strip()
    return None


def labeled_value(soup, label_regex):
    """Find 'Label: value' style fields (GAO uses a mix of dt/dd, spans and headings)."""
    node = soup.find(string=re.compile(label_regex, re.I))
    if not node:
        return None
    el = node.parent
    # dt -> dd
    if el.name == "dt" and el.find_next_sibling("dd"):
        return el.find_next_sibling("dd").get_text(" ", strip=True)
    # label + sibling element
    sib = el.find_next_sibling()
    if sib:
        return sib.get_text(" ", strip=True)
    # inline "Label: value"
    txt = el.get_text(" ", strip=True)
    parts = re.split(r":\s*", txt, maxsplit=1)
    return parts[1] if len(parts) == 2 else None


def section_text(soup, heading_regex):
    """Text under a heading (e.g. 'What GAO Found') until the next heading."""
    h = soup.find(["h2", "h3", "h4"], string=re.compile(heading_regex, re.I))
    if not h:
        return None
    chunks = []
    for sib in h.find_all_next():
        if sib.name in ("h2", "h3", "h4") and sib is not h:
            break
        if sib.name in ("p", "li"):
            chunks.append(sib.get_text(" ", strip=True))
    return "\n".join(chunks) or None


def find_pdf(soup):
    for a in soup.find_all("a", href=True):
        h = a["href"]
        if h.lower().endswith(".pdf") and "/assets/" in h:
            # prefer the main report over "accessible version" / "highlights" PDFs
            if re.search(r"high", h, re.I):
                continue
            return h if h.startswith("http") else BASE + h
    for a in soup.find_all("a", href=True):  # fallback: any pdf
        if a["href"].lower().endswith(".pdf"):
            h = a["href"]
            return h if h.startswith("http") else BASE + h
    return None


# ---------- tagging (rule-based v1) ----------
COMMITTEE_RE = re.compile(
    r"((?:House|Senate|Joint)?\s*(?:Committee|Subcommittee)\s+on\s+[A-Z][\w,&\s'-]{3,80}?)(?=[.;,]|\sand\s|$)"
)
MEMBER_RE = re.compile(r"\b(?:Senator|Representative|Chairman|Chairwoman|Ranking Member)\s+([A-Z][\w.'-]+(?:\s[A-Z][\w.'-]+){1,3})")

# agency/area -> keywords. Extend freely.
AGENCY_KEYWORDS = {
    "Defense": ["department of defense", "dod", "army", "navy", "air force", "marine corps", "space force", "pentagon"],
    "Homeland Security": ["homeland security", "dhs", "fema", "tsa", "cbp", "coast guard", "secret service", "cisa"],
    "Health & Human Services": ["hhs", "health and human services", "cms", "medicare", "medicaid", "nih", "fda", "cdc"],
    "Veterans Affairs": ["veterans affairs", "va ", "veterans health"],
    "Treasury / IRS": ["treasury", "irs", "internal revenue"],
    "Justice": ["department of justice", "doj", "fbi", "atf", "bureau of prisons", "dea "],
    "State / USAID": ["department of state", "usaid", "foreign assistance"],
    "Energy": ["department of energy", "doe ", "nnsa", "nuclear"],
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
    blob = " ".join(filter(None, [rec.get("title"), rec.get("summary"), rec.get("what_gao_found"), rec.get("why_gao_did_this")])).lower()
    tags = [name for name, kws in AGENCY_KEYWORDS.items() if any(k in blob for k in kws)]
    req_text = rec.get("requesters_raw") or ""
    committees = sorted({c.strip() for c in COMMITTEE_RE.findall(req_text + " " + (rec.get("why_gao_did_this") or ""))})
    members = sorted(set(MEMBER_RE.findall(req_text)))
    rec["agency_tags"] = tags
    rec["requesting_committees"] = committees
    rec["requesting_members"] = members
    return rec


# ---------- build one record ----------
def scrape_product(pid):
    url = f"{BASE}/products/{pid}"
    r = get(url)
    if not r:
        return None
    soup = BeautifulSoup(r.text, "html.parser")
    rid = pid.upper()

    title = meta(soup, "citation_title", "og:title") or (soup.find("h1").get_text(strip=True) if soup.find("h1") else None)
    if title:
        title = re.sub(r"\s*\|\s*U\.S\. GAO\s*$", "", title)

    pdf_url = find_pdf(soup)
    topics = [a.get_text(strip=True) for a in soup.select('a[href*="/topics/"]')]

    rec = {
        "id": rid,
        "title": title,
        "url": url,
        "doc_type": "Testimony" if re.match(r"^(GAO-\d+-\d+T|T-)", rid) or "/testimony" in r.text.lower()[:5000] else "Report",
        "published_date": meta(soup, "citation_publication_date", "article:published_time", "dcterms.issued"),
        "publicly_released": labeled_value(soup, r"^\s*publicly released"),
        "summary": meta(soup, "description", "og:description"),
        "why_gao_did_this": section_text(soup, r"why gao did this"),
        "what_gao_found": section_text(soup, r"what gao found"),
        "recommendations": section_text(soup, r"what gao recommends|recommendations"),
        "topics": sorted(set(topics)),
        "requesters_raw": labeled_value(soup, r"^\s*(congressional )?requesters?") or labeled_value(soup, r"^\s*addressees?"),
        "pdf_url": pdf_url,
        "pdf_filename": f"{rid}.pdf" if pdf_url else None,
        "scraped_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    return tag_report(rec)


def download_pdf(rec):
    if not rec.get("pdf_url"):
        return
    PDF_DIR.mkdir(exist_ok=True)
    dest = PDF_DIR / rec["pdf_filename"]
    if dest.exists():
        return
    r = get(rec["pdf_url"])
    if r:
        dest.write_bytes(r.content)
        print(f"  saved {dest}")


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=2, help="listing pages to check (default 2)")
    ap.add_argument("--backfill", type=int, help="walk this many listing pages (overrides --pages)")
    ap.add_argument("--download-pdfs", action="store_true")
    ap.add_argument("--out", default=str(OUT_FILE), help="output JSON path (default static/reports.json)")
    args = ap.parse_args()
    pages = args.backfill or args.pages
    out_file = Path(args.out)

    existing = json.loads(out_file.read_text(encoding="utf-8")) if out_file.exists() else []
    known = {r["id"].lower() for r in existing}
    new_records = []

    for p in range(pages):
        ids = listing_ids(p)
        print(f"listing page {p}: {len(ids)} products")
        if not ids:
            break
        fresh = [i for i in ids if i.lower() not in known]
        for pid in fresh:
            print(f"  scraping {pid}")
            rec = scrape_product(pid)
            time.sleep(DELAY)
            if rec:
                new_records.append(rec)
                known.add(pid.lower())
                if args.download_pdfs:
                    download_pdf(rec)
        # incremental runs: if an entire page was already known, stop early
        if not fresh and not args.backfill:
            break
        time.sleep(DELAY)

    merged = new_records + existing
    merged.sort(key=lambda r: r.get("published_date") or "", reverse=True)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"done: {len(new_records)} new, {len(merged)} total -> {out_file}")


if __name__ == "__main__":
    main()