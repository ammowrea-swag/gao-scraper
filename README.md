# GAO Report Tracker

This project scrapes the U.S. Government Accountability Office (GAO) reports/testimonies feed into a local JSON file and publishes a static Svelte site that reads that data.

- Scraper output: static/reports.json
- Frontend: SvelteKit (static build for GitHub Pages)
- Optional sync script: push new records to Google Sheets via Apps Script

## What this repo does

1. `gao_scraper.py` crawls GAO listing pages and scrapes product detail pages.
2. New records are merged into `static/reports.json` (deduped by `id`).
3. `src/routes/+page.svelte` fetches `reports.json` and renders the list.
4. `sync_to_sheet.py` can send unsynced records to a Google Sheet endpoint.

## Requirements

- Python 3.10+
- Node 20+

Install Python dependencies:

```bash
pip install -r requirements.txt
```

Install frontend dependencies:

```bash
npm install
```

## Scraper usage

Basic incremental run (checks latest pages and adds only new IDs):

```bash
python3 gao_scraper.py
```

Common options:

```bash
# check N listing pages
python3 gao_scraper.py --pages 5

# first-time deep backfill
python3 gao_scraper.py --backfill 100

# also download report PDFs into pdfs/
python3 gao_scraper.py --download-pdfs

# write to a custom output file
python3 gao_scraper.py --out static/reports.json
```

## Run the site locally

```bash
npm run dev
```

Then open http://localhost:5173.

## Sync to Google Sheets (optional)

`sync_to_sheet.py` posts new records from `static/reports.json` to your Apps Script web app.

Set env vars:

- `SHEET_WEBAPP_URL` = your Apps Script `/exec` URL
- `SCRAPER_TOKEN` = token expected by your Apps Script

Run:

```bash
python3 sync_to_sheet.py
```

Notes:

- Sync state is stored in `.synced_ids.json`.
- Failed batches are retried on the next run.
- Server-side dedupe by `id` keeps retries safe.

## Data fields in `reports.json`

Each record may include:

- `id`, `title`, `url`, `doc_type`
- `published_date`, `publicly_released`
- `summary`, `why_gao_did_this`, `what_gao_found`, `recommendations`
- `topics`, `requesters_raw`
- `agency_tags`, `requesting_committees`, `requesting_members`
- `pdf_url`, `pdf_filename`, `scraped_at`

## Deploy

This repo is configured to build and deploy to GitHub Pages via GitHub Actions on push to `main`.

In GitHub:

1. Go to **Settings → Pages**
2. Set **Source** to **GitHub Actions**

## Useful scripts

- `npm run dev` — local Svelte dev server
- `npm run build` — production build
- `npm run test` — Vitest
- `npm run storybook` — component docs
