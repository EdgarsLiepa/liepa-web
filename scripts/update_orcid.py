import json
import os
import sys
import urllib.request
from urllib.error import URLError, HTTPError

ORCID_ID = "0009-0003-6872-2819"
BASE_URL = f"https://pub.orcid.org/v3.0/{ORCID_ID}"
OUTPUT_FILE = "publications.json"
MAX_AUTHORS = 3


def fetch_json(url):
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "EdgarsLiepaPortfolioSync/1.0"
        }
    )
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def format_date(pub_date):
    if not pub_date:
        return ""
    year = (pub_date.get("year") or {}).get("value")
    month = (pub_date.get("month") or {}).get("value")
    day = (pub_date.get("day") or {}).get("value")
    parts = [p for p in (year, month, day) if p]
    return "-".join(parts)


def extract_doi(ext_ids):
    for eid in ext_ids or []:
        if (eid.get("external-id-type") or "").lower() == "doi":
            return eid.get("external-id-value")
    return None


def fetch_short_authors(put_code):
    if not put_code:
        return ""
    try:
        work_detail = fetch_json(f"{BASE_URL}/work/{put_code}")
    except (URLError, HTTPError, TimeoutError):
        return ""

    contributors = (work_detail.get("contributors") or {}).get("contributor") or []
    names = []
    for c in contributors:
        name = ((c.get("credit-name") or {}).get("value") or "").strip()
        if name:
            names.append(name)

    if not names:
        return ""
    if len(names) <= MAX_AUTHORS:
        return ", ".join(names)
    return ", ".join(names[:MAX_AUTHORS]) + ", et al."


def parse_articles(data):
    articles = []
    for group in data.get("group", []):
        summaries = group.get("work-summary", [])
        if not summaries:
            continue

        # ORCID puts the preferred source first in work-summary
        summary = summaries[0]
        if summary.get("type") != "journal-article":
            continue

        title = ((summary.get("title") or {}).get("title") or {}).get("value", "").strip()
        if not title:
            continue

        journal = (summary.get("journal-title") or {}).get("value", "").strip()
        date = format_date(summary.get("publication-date"))
        doi = extract_doi((summary.get("external-ids") or {}).get("external-id"))
        authors = fetch_short_authors(summary.get("put-code"))

        url = (summary.get("url") or {}).get("value", "").strip()
        if doi:
            url = f"https://doi.org/{doi}"

        articles.append({
            "title": title,
            "authors": authors,
            "journal": journal,
            "date": date,
            "doi": doi or "",
            "url": url
        })

    # Sort newest first
    articles.sort(key=lambda x: x["date"], reverse=True)
    return articles


def main():
    try:
        raw_data = fetch_json(f"{BASE_URL}/works")
    except (URLError, HTTPError, TimeoutError) as e:
        print(f"ORCID unreachable ({e}). Keeping existing {OUTPUT_FILE}.")
        sys.exit(0)

    new_articles = parse_articles(raw_data)
    new_json = json.dumps(new_articles, indent=2, ensure_ascii=False) + "\n"

    if os.path.exists(OUTPUT_FILE):
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            if f.read() == new_json:
                print("No changes in ORCID journal articles.")
                sys.exit(0)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(new_json)
    print(f"Updated {OUTPUT_FILE} with {len(new_articles)} journal articles.")


if __name__ == "__main__":
    main()
