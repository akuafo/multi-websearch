"""Exa search. A plain search index, used as a baseline. It ranks pages and writes no answer."""

from __future__ import annotations

from exa_py import Exa

from common import add_unique, get_key, missing_key, new_record

NUM_RESULTS = 10


def ask(question: str, **_: object) -> dict:
    rec = new_record("exa", "exa-search-auto", question)

    api_key = get_key("EXA_API_KEY")
    if not api_key:
        rec["error"] = missing_key("EXA_API_KEY")
        return rec

    try:
        response = Exa(api_key=api_key).search(
            question,
            type="auto",
            num_results=NUM_RESULTS,
            contents={"highlights": True},
        )
    except Exception as e:  # exa-py raises plain exceptions
        rec["error"] = f"{type(e).__name__}: {e}"
        return rec

    raw = []
    for result in response.results:
        url = getattr(result, "url", "")
        title = getattr(result, "title", "") or ""
        add_unique(rec["sources"], url, title)
        raw.append(
            {
                "url": url,
                "title": title,
                "published_date": getattr(result, "published_date", None),
                "highlights": getattr(result, "highlights", None) or [],
            }
        )

    rec["search_queries"] = [question]
    rec["notes"].append("search index only: ranked pages, no written answer, no citations")
    rec["raw"] = raw
    return rec
