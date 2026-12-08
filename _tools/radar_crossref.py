"""Retrieve fallback candidates from publisher metadata deposited with Crossref."""
from collections import Counter
from datetime import date
import re
from urllib.parse import quote, urlencode

from radar_http import RadarError, RateLimitError, get_json
from update_radar import (
    AI_PATTERN, CJK_TEXT, ED_PATTERN, QUOTAS, STRONG_ED_PATTERN,
    clean_text, doi_key, education_context, extract_summary,
    looks_like_english_prose, paper_keys, source_name_key,
)


# Verify both the journal ISSN and its title on each individual record.
JOURNALS = (
    ("1929-7750", "Journal of Learning Analytics", "Journal of Learning Analytics", "direct"),
    ("1556-1607", "International Journal of Computer-Supported Collaborative Learning", "ijCSCL", "direct"),
    ("2307-387X", "Transactions of the Association for Computational Linguistics", "TACL", "transfer"),
    ("1530-9312", "Computational Linguistics", "Computational Linguistics", "transfer"),
)
PAGE_SIZE = 30


def candidate_from_crossref(item, journal, edition_date):
    issn, name, venue, category = journal
    if (item.get("type") != "journal-article" or issn not in (item.get("ISSN") or [])
            or not any(source_name_key(n) == source_name_key(name) for n in item.get("container-title", []))):
        return None
    if item.get("update-to") or any(u.get("type") in ("retraction", "withdrawal") for u in item.get("updated-by", [])):
        return None

    # Year-only or month-only metadata cannot verify the exact publication day.
    dates = []
    for key in ("published", "published-online", "published-print"):
        parts = (item.get(key) or {}).get("date-parts") or []
        if parts and isinstance(parts[0], list) and len(parts[0]) == 3:
            try:
                dates.append(date(*parts[0]))
            except (TypeError, ValueError):
                continue
    if not dates or not date(2016, 1, 1) <= min(dates) <= edition_date:
        return None
    published = min(dates)
    doi = doi_key(item.get("DOI"))
    titles = item.get("title") or []
    if not re.fullmatch(r"10\.\d{4,9}/[^\s?#]+", doi) or not titles or not isinstance(titles[0], str):
        return None
    title = clean_text(titles[0])
    if len(title) < 12 or CJK_TEXT.search(title) or re.match(r"(?:correction\b|retraction\b|erratum\b|editorial\b)", title, re.I):
        return None

    # Some English-language journals omit the language field in their deposits.
    # When it is absent, both extracted sentences still need English prose.
    language = (item.get("language") or "").lower()
    if language and language.split("-")[0] != "en":
        return None
    abstract = clean_text(re.sub(r"<(?:jats:)?title\b[^>]*>\s*abstract\s*</(?:jats:)?title>", "", item.get("abstract") or "", flags=re.I))
    summary = extract_summary(abstract)
    evidence = f"{title} {abstract}"
    if len(abstract) < 180 or not summary or not all(map(looks_like_english_prose, summary)) or not AI_PATTERN.search(evidence):
        return None
    if category == "direct" and not ED_PATTERN.search(evidence):
        return None
    if category == "transfer" and STRONG_ED_PATTERN.search(evidence):
        category = "direct"
    tags, relevance = education_context(title, abstract, category)
    if not tags:
        return None
    path = quote(doi, safe="/")
    return {"id": "doi:" + doi, "doi": doi, "url": "https://doi.org/" + path, "title": title,
            "venue": venue, "year": published.year, "category": category, "tags": tags,
            "summary": summary, "summary_method": "extractive", "education_relevance": relevance,
            "source": {"name": "Crossref · publisher abstract", "url": "https://api.crossref.org/works/" + path},
            "_abstract": abstract, "_publication_date": published.isoformat(),
            "_citations": item.get("is-referenced-by-count", 0)}


def collect_crossref_candidates(edition_date, *, seen_keys=None, getter=get_json):
    papers = []
    used = set(seen_keys or ())
    routes = [(journal, 0) for journal in JOURNALS]
    for page in range(2):
        next_page = []
        for journal, offset in routes:
            issn = journal[0]
            params = {"filter": f"has-abstract:true,from-pub-date:2016-01-01,until-pub-date:{edition_date}",
                      "sort": "published", "order": "desc", "rows": PAGE_SIZE, "offset": offset}
            try:
                reply = getter(f"https://api.crossref.org/journals/{issn}/works?" + urlencode(params))
            except RateLimitError:
                if papers:
                    return papers
                raise
            items = (reply.get("message") or {}).get("items") if isinstance(reply, dict) else None
            if not isinstance(items, list):
                raise RadarError("Crossref returned an invalid works list")
            for item in items:
                paper = candidate_from_crossref(item, journal, edition_date) if isinstance(item, dict) else None
                if paper and not (paper_keys(paper) & used):
                    used.update(paper_keys(paper))
                    papers.append(paper)
            if page == 0 and len(items) == PAGE_SIZE:
                total = reply["message"].get("total-results", PAGE_SIZE)
                # Rotate through older pages when the newest papers have already
                # appeared. Keep the offset below Crossref's deep-paging limit.
                older_pages = min((total - 1) // PAGE_SIZE, 9900 // PAGE_SIZE) if isinstance(total, int) else 0
                if older_pages > 0:
                    older_offset = (1 + edition_date.toordinal() % older_pages) * PAGE_SIZE
                    next_page.append((journal, older_offset))
        counts = Counter(p["category"] for p in papers)
        routes = [(journal, offset) for journal, offset in next_page if counts[journal[3]] < QUOTAS[journal[3]]]
        if not routes:
            break
    return papers
