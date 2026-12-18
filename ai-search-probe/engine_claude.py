"""Claude with the Messages API web search tool."""

from __future__ import annotations

import anthropic

from common import add_unique, clean, get_key, location_param, missing_key, new_record

DEFAULT_MODEL = "claude-opus-5-5"
MAX_RESUMES = 5
_DROP = frozenset({"encrypted_content", "encrypted_index", "signature"})


def ask(question: str, *, model: str | None = None, location: dict | None = None, plain_search: bool = False) -> dict:
    model = model or DEFAULT_MODEL
    rec = new_record("claude", model, question)

    tool: dict = {"type": "web_search_20260318", "name": "web_search"}
    loc = location_param(location)
    if loc:
        tool["user_location"] = loc
    if plain_search:
        # Turns off dynamic filtering, so every search is a direct, visible call.
        tool["allowed_callers"] = ["direct"]

    # The key goes to the client directly and is never exported to the environment,
    # so Claude Code sessions on this machine never pick it up.
    api_key = get_key("ANTHROPIC_API_KEY")
    if not api_key:
        rec["error"] = missing_key("ANTHROPIC_API_KEY")
        return rec
    client = anthropic.Anthropic(api_key=api_key)
    messages: list = [{"role": "user", "content": question}]
    blocks: list[dict] = []
    searches = 0
    container_id: str | None = None
    response = None

    try:
        for _ in range(MAX_RESUMES + 1):
            extra = {"container": container_id} if container_id else {}
            response = client.beta.messages.create(
                model=model,
                max_tokens=16000,
                output_config={"effort": "medium"},
                tools=[tool],
                # If the model declines, the API re-runs the request on a fallback
                # model. model_served records which model actually answered.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                messages=messages,
                **extra,
            )
            dumped = response.model_dump(mode="json")
            blocks.extend(dumped.get("content") or [])
            usage = dumped.get("usage") or {}
            searches += ((usage.get("server_tool_use") or {}).get("web_search_requests")) or 0
            container = dumped.get("container") or {}
            if container.get("id"):
                container_id = container["id"]
            if response.stop_reason != "pause_turn":
                break
            # A long server-side turn paused. Send it back unchanged to resume.
            messages.append({"role": "assistant", "content": response.content})
        else:
            rec["error"] = f"turn still paused after {MAX_RESUMES} resumes"
    except anthropic.AuthenticationError as e:
        rec["error"] = f"authentication failed: {e.message}"
        return rec
    except anthropic.RateLimitError as e:
        rec["error"] = f"rate limited: {e.message}"
        return rec
    except anthropic.APIStatusError as e:
        rec["error"] = f"API error {e.status_code}: {e.message}"
        return rec
    except anthropic.APIConnectionError as e:
        rec["error"] = f"connection error: {e}"
        return rec

    rec["model_served"] = response.model
    rec["usage"] = {
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "web_search_requests": searches,
    }
    if response.stop_reason == "refusal":
        details = getattr(response, "stop_details", None)
        rec["error"] = f"refused (category: {getattr(details, 'category', None)})"

    answer: list[str] = []
    for block in blocks:
        kind = block.get("type")
        if kind == "server_tool_use" and block.get("name") == "web_search":
            query = (block.get("input") or {}).get("query")
            if query:
                rec["search_queries"].append(query)
        elif kind == "web_search_tool_result":
            content = block.get("content")
            if isinstance(content, list):
                for result in content:
                    add_unique(rec["sources"], result.get("url"), result.get("title"), page_age=result.get("page_age"))
            elif isinstance(content, dict):
                rec["notes"].append(f"search error: {content.get('error_code')}")
        elif kind == "text":
            answer.append(block.get("text") or "")
            for cite in block.get("citations") or []:
                add_unique(rec["citations"], cite.get("url"), cite.get("title"), cited_text=cite.get("cited_text"))
        elif kind == "fallback":
            rec["notes"].append("a fallback model took over part of this answer")

    rec["answer"] = "".join(answer)
    rec["raw"] = clean(blocks, _DROP)
    return rec
