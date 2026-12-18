"""Shared helpers for the AI search probe engines."""

from __future__ import annotations

import os
import re
import subprocess
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

KEYCHAIN_SERVICE = "ai-search-probe"


def get_key(name: str) -> str | None:
    """Find an API key: the environment first, then the macOS Keychain.

    The key is returned to the caller and handed straight to the SDK client. It is
    never written to os.environ, so no child process or other tool inherits it.
    """
    value = os.environ.get(name)
    if value:
        return value
    try:
        result = subprocess.run(
            ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", name, "-w"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def missing_key(name: str) -> str:
    return f"{name} not found in the environment or the Keychain (service '{KEYCHAIN_SERVICE}')"


def new_record(engine: str, model: str, question: str) -> dict:
    """One engine's result for one question. Every engine fills the same shape."""
    return {
        "engine": engine,
        "model_requested": model,
        "model_served": None,
        "question": question,
        "answer": "",
        # Search queries the model itself issued, in order.
        "search_queries": [],
        # Pages the answer cites, in order of first appearance.
        "citations": [],
        # Every page the engine retrieved, cited or not, in order.
        "sources": [],
        "usage": {},
        "notes": [],
        "error": None,
        "raw": None,
    }


def normalize_url(url: str) -> str:
    """Drop utm_* tracking parameters so the same page compares equal across engines."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not k.lower().startswith("utm_")]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def add_unique(items: list[dict], url: str | None, title: str | None = None, **extra: object) -> None:
    """Append {url, title, ...} unless that URL is already in the list."""
    if not url:
        return
    url = normalize_url(url)
    if any(item["url"] == url for item in items):
        return
    entry = {"url": url, "title": title or ""}
    entry.update({k: v for k, v in extra.items() if v})
    items.append(entry)


_URL_RE = re.compile(r"https?://[^\s\)\]>\"'`*|]+")


def add_inline_links(record: dict) -> None:
    """Count links written into the answer text as citations.

    Some engines return no structured citations and put the links in the prose
    instead (Claude does this when it filters search results in code). A link in
    the answer is what the reader sees, so it is a citation for this research.
    """
    found = 0
    for match in _URL_RE.finditer(record.get("answer") or ""):
        before = len(record["citations"])
        add_unique(record["citations"], match.group(0).rstrip(".,;:"), None, via="inline link")
        found += len(record["citations"]) - before
    if found:
        record["notes"].append(f"{found} citation(s) taken from links in the answer text")


def clean(obj: object, drop_keys: frozenset[str]) -> object:
    """Remove bulky opaque fields (encrypted blobs, rendered HTML) from a raw response dump."""
    if isinstance(obj, dict):
        return {k: clean(v, drop_keys) for k, v in obj.items() if k not in drop_keys}
    if isinstance(obj, list):
        return [clean(v, drop_keys) for v in obj]
    return obj


def location_param(location: dict | None) -> dict | None:
    """Claude and OpenAI take the same approximate-location shape."""
    if not location:
        return None
    return {"type": "approximate", **location}
