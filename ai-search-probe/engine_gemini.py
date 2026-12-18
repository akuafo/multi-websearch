"""Gemini with Google Search grounding."""

from __future__ import annotations

import httpx
from google import genai
from google.genai import types

from common import add_unique, clean, get_key, missing_key, new_record

DEFAULT_MODEL = "gemini-4-carbon"
_DROP = frozenset({"rendered_content", "thought_signature"})
_REDIRECT_MARK = "grounding-api-redirect"


def _resolve(uri: str) -> str:
    """Grounding URIs are Google redirect links. Read where one points without visiting the page."""
    if _REDIRECT_MARK not in uri:
        return uri
    try:
        resp = httpx.head(uri, follow_redirects=False, timeout=10.0)
        return resp.headers.get("location") or uri
    except httpx.HTTPError:
        return uri


def ask(question: str, *, model: str | None = None, **_: object) -> dict:
    model = model or DEFAULT_MODEL
    rec = new_record("gemini", model, question)
    # Gemini grounding has no documented location setting, so none is sent.

    api_key = get_key("GEMINI_API_KEY")
    if not api_key:
        rec["error"] = missing_key("GEMINI_API_KEY")
        return rec

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents=question,
            config=types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())]),
        )
    except Exception as e:  # google-genai raises several unrelated error types
        rec["error"] = f"{type(e).__name__}: {e}"
        return rec

    data = response.model_dump(mode="json", exclude_none=True)
    rec["model_served"] = data.get("model_version") or model
    usage = data.get("usage_metadata") or {}
    rec["usage"] = {
        "input_tokens": usage.get("prompt_token_count"),
        "output_tokens": usage.get("candidates_token_count"),
    }

    candidates = data.get("candidates") or []
    if not candidates:
        rec["error"] = "no candidates returned"
        rec["raw"] = clean(data, _DROP)
        return rec

    candidate = candidates[0]
    parts = (candidate.get("content") or {}).get("parts") or []
    rec["answer"] = "".join(p.get("text") or "" for p in parts if not p.get("thought"))

    meta = candidate.get("grounding_metadata") or {}
    # Per the docs this lists only queries linked to sources cited in the answer.
    rec["search_queries"] = list(meta.get("web_search_queries") or [])

    chunks = []
    for chunk in meta.get("grounding_chunks") or []:
        web = chunk.get("web") or {}
        uri = web.get("uri") or ""
        chunks.append({"url": _resolve(uri), "site": web.get("title") or ""})

    for chunk in chunks:
        add_unique(rec["sources"], chunk["url"], chunk["site"])
    # A chunk is a citation only when a passage of the answer is tied to it.
    for support in meta.get("grounding_supports") or []:
        for index in support.get("grounding_chunk_indices") or []:
            if 0 <= index < len(chunks):
                add_unique(rec["citations"], chunks[index]["url"], chunks[index]["site"])

    if not meta:
        rec["notes"].append("the model answered without searching")
    rec["raw"] = clean(candidate, _DROP)
    return rec
