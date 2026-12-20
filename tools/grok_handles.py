"""Run the multisearch Grok provider locally, with options the Modal endpoint cannot pass.

The deployed search endpoint takes only q, depth and providers. The Grok provider in
~/Dev/modal-agents/src/search also accepts a list of X handles and a date window.
This script calls that provider directly.

Usage (needs XAI_API_KEY in the environment):

    ~/Dev/modal-agents/.venv/bin/python tools/grok_handles.py "AI web design quality"
    ~/Dev/modal-agents/.venv/bin/python tools/grok_handles.py "AI web design quality" \
        --handles lukew,brad_frost --from 2026-06-20 --to 2026-12-20
    ... --handles lukew,brad_frost --list   # whatever these accounts posted, any topic

The provider uses at most 10 handles per call. Split longer lists into several calls.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path.home() / "Dev" / "modal-agents"))
from src.search.providers.grok import GrokProvider  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("query")
    parser.add_argument("--handles", default="", help="comma-separated X handles, at most 10")
    parser.add_argument("--from", dest="from_date", help="YYYY-MM-DD")
    parser.add_argument("--to", dest="to_date", help="YYYY-MM-DD")
    parser.add_argument("--list", action="store_true", help="list the accounts' notable posts on any topic")
    args = parser.parse_args()

    handles = [h for h in args.handles.split(",") if h.strip()]
    result = GrokProvider().search(
        args.query,
        x_handles=handles,
        from_date=args.from_date,
        to_date=args.to_date,
        list_handles=args.list,
    )
    data = result.__dict__ if hasattr(result, "__dict__") else result
    print(json.dumps(data, default=str, indent=1))


if __name__ == "__main__":
    main()
