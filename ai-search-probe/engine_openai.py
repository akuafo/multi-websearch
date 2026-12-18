"""OpenAI Responses API with the web search tool."""

from __future__ import annotations

import openai

from common import add_unique, clean, get_key, location_param, missing_key, new_record

DEFAULT_MODEL = "gpt-6.3-astra"
_DROP = frozenset({"encrypted_content"})


def ask(question: str, *, model: str | None = None, location: dict | None = None, **_: object) -> dict:
    model = model or DEFAULT_MODEL
    rec = new_record("openai", model, question)

    tool: dict = {"type": "web_search"}
    loc = location_param(location)
    if loc:
        tool["user_location"] = loc

    api_key = get_key("OPENAI_API_KEY")
    if not api_key:
        rec["error"] = missing_key("OPENAI_API_KEY")
        return rec
    client = openai.OpenAI(api_key=api_key)
    try:
        response = client.responses.create(
            model=model,
            tools=[tool],
            # Without this the full list of consulted pages is not returned.
            include=["web_search_call.action.sources"],
            input=question,
        )
    except openai.AuthenticationError as e:
        rec["error"] = f"authentication failed: {e.message}"
        return rec
    except openai.RateLimitError as e:
        rec["error"] = f"rate limited: {e.message}"
        return rec
    except openai.APIStatusError as e:
        rec["error"] = f"API error {e.status_code}: {e.message}"
        return rec
    except openai.APIConnectionError as e:
        rec["error"] = f"connection error: {e}"
        return rec

    data = response.model_dump(mode="json")
    rec["model_served"] = data.get("model")
    usage = data.get("usage") or {}
    rec["usage"] = {"input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens")}

    answer: list[str] = []
    calls = 0
    for item in data.get("output") or []:
        kind = item.get("type")
        if kind == "web_search_call":
            calls += 1
            action = item.get("action") or {}
            # The docs show both a single `query` and a `queries` list. Read both.
            queries = list(action.get("queries") or [])
            if action.get("query"):
                queries.append(action["query"])
            for query in queries:
                if query not in rec["search_queries"]:
                    rec["search_queries"].append(query)
            for source in action.get("sources") or []:
                add_unique(rec["sources"], source.get("url"), source.get("title"))
            if action.get("type") == "open_page":
                add_unique(rec["sources"], action.get("url"), None, opened=True)
        elif kind == "message":
            for part in item.get("content") or []:
                if part.get("type") == "output_text":
                    answer.append(part.get("text") or "")
                for ann in part.get("annotations") or []:
                    if ann.get("type") == "url_citation":
                        add_unique(rec["citations"], ann.get("url"), ann.get("title"))

    rec["usage"]["web_search_calls"] = calls
    if calls == 0:
        rec["notes"].append("the model answered without searching")
    rec["answer"] = "".join(answer)
    rec["raw"] = clean(data.get("output") or [], _DROP)
    return rec
