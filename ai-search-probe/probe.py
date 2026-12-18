#!/usr/bin/env python3
"""AI search probe.

Sends one question, unmodified, to several AI search engines and saves what each
one answered, which searches it ran and which pages it cited. One JSON file per
question. See README.md for why this exists and how it differs from the search
module elsewhere in this repo.

    python probe.py "who can connect my business systems?" --out ./results
    python probe.py --questions questions.txt --engines claude,openai --out ./results
"""

from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from common import add_inline_links, new_record

ENGINES = ("claude", "openai", "gemini", "exa")


def run_engine(name: str, question: str, options: dict) -> dict:
    """Run one engine. Any failure, including a missing SDK or key, becomes an error record."""
    started = time.monotonic()
    try:
        module = importlib.import_module(f"engine_{name}")
        record = module.ask(question, **options)
    except Exception as e:
        record = new_record(name, str(options.get("model") or ""), question)
        record["error"] = f"{type(e).__name__}: {e}"
    add_inline_links(record)
    record["seconds"] = round(time.monotonic() - started, 1)
    return record


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "question"


def read_questions(args: argparse.Namespace) -> list[str]:
    questions = [args.question] if args.question else []
    if args.questions:
        for line in Path(args.questions).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                questions.append(line)
    return questions


def main() -> int:
    parser = argparse.ArgumentParser(description="Ask AI search engines one question and record answers, searches and citations.")
    parser.add_argument("question", nargs="?", help="the question, exactly as a buyer would ask it")
    parser.add_argument("--questions", help="file with one question per line (# starts a comment)")
    parser.add_argument("--engines", default=",".join(ENGINES), help=f"comma-separated, from: {', '.join(ENGINES)}")
    parser.add_argument("--out", required=True, help="directory for result files")
    parser.add_argument("--country", default="US", help="two-letter country for the searcher's location ('' to send none)")
    parser.add_argument("--region", default="", help="state or region, optional")
    parser.add_argument("--city", default="", help="city, optional")
    parser.add_argument("--timezone", default="", help="IANA timezone, optional")
    parser.add_argument("--claude-model", default=None)
    parser.add_argument("--openai-model", default=None)
    parser.add_argument("--gemini-model", default=None)
    parser.add_argument("--claude-plain-search", action="store_true", help="turn off Claude's dynamic filtering so every search is a direct call")
    args = parser.parse_args()

    questions = read_questions(args)
    if not questions:
        parser.error("give a question or --questions FILE")

    engines = [e.strip() for e in args.engines.split(",") if e.strip()]
    unknown = [e for e in engines if e not in ENGINES]
    if unknown:
        parser.error(f"unknown engine(s): {', '.join(unknown)}")

    location = {
        key: value
        for key, value in (("country", args.country), ("region", args.region), ("city", args.city), ("timezone", args.timezone))
        if value
    }
    options = {
        "claude": {"model": args.claude_model, "location": location, "plain_search": args.claude_plain_search},
        "openai": {"model": args.openai_model, "location": location},
        "gemini": {"model": args.gemini_model},
        "exa": {},
    }

    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    failures = 0

    for question in questions:
        asked_at = datetime.now(timezone.utc)
        with ThreadPoolExecutor(max_workers=len(engines)) as pool:
            futures = {name: pool.submit(run_engine, name, question, options[name]) for name in engines}
            records = {name: future.result() for name, future in futures.items()}

        result = {
            "question": question,
            "asked_at": asked_at.isoformat(timespec="seconds"),
            "location": location,
            "engines": records,
        }
        path = out_dir / f"{asked_at.strftime('%Y%m%d-%H%M%S')}-{slugify(question)}.json"
        path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

        print(f"\n{question}\n  saved: {path}")
        for name, rec in records.items():
            if rec["error"]:
                failures += 1
                print(f"  {name:7} ERROR  {rec['error'][:150]}")
            else:
                print(
                    f"  {name:7} ok     {len(rec['search_queries'])} searches, "
                    f"{len(rec['citations'])} cited, {len(rec['sources'])} retrieved, {rec['seconds']}s"
                )

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
