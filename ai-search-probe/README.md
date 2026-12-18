# AI search probe

Read this first if you are a new session picking up this work.

## What this is

A script that sends one question, unmodified, to several AI search engines and saves what each one did with it:

- the answer it wrote, verbatim
- the search queries the model itself issued
- the pages it cited, in order
- every page it retrieved, cited or not

One JSON file per question. Nothing is summarized, merged or deduplicated across engines.

## Why it exists

Built 2026-12-18 for the matt.tv website research. The question behind it: when a business owner asks an AI assistant for help with a problem Matt solves, what does the assistant search for, and which pages does it cite?

The answers decide which pages the site needs and how their questions are worded. The research plan and the positioning it tests live in the `consulting-knowledge` repo:

- `platform-profiles/matt-tv-positioning.md` (positioning and proposed page list)
- `market-research/` (research plan and results)

## The three places search code lives

There are three separate things. They do different jobs. Do not merge them without being asked.

**1. `~/Dev/modal-agents/src/search/` — the deployed multisearch service**
- Runs on Modal as the `search-api` app. This is what "use multisearch" calls.
- Providers: Gemini, Exa, Grok. Keys are Modal secrets.
- Built for general search. It rewrites the Grok query to search X posts only, cuts each provider's content to 3,000 characters, and has Claude Haiku compress everything into one summary of under 600 words.
- The endpoint returns that summary plus counts. It does not return each provider's answer or URLs.
- It has the newest provider code (Grok handle lists, date windows).

**2. `~/Dev/multi-websearch/servers/` — the Cowork plugin**
- This repo's original purpose: an older copy of the same search module, packaged as an MCP server, skill, command and hook.
- Same pipeline and the same summarizing step. Keys come from environment variables.
- It has drifted from the Modal copy.

**3. `~/Dev/multi-websearch/ai-search-probe/` — this folder**
- Does not use Modal. Does not import the plugin's providers. Shares only this repo and the same environment variables.
- Exists because the first two throw away exactly what this research needs: each engine's own answer, its own search queries and its citations.

If the plugin is ever bundled for distribution, leave this folder out of the bundle.

## Engines

| Engine | What it calls | Default model | Location sent |
|---|---|---|---|
| `claude` | Messages API, `web_search_20260318` tool | `claude-opus-5-5` | yes |
| `openai` | Responses API, `web_search` tool | `gpt-6.3-astra` | yes |
| `gemini` | `generate_content` with Google Search grounding | `gemini-4-carbon` | no (not supported) |
| `exa` | Exa search, 10 results | n/a | no |

Exa is a search index, not an assistant. It is a baseline for what a plain semantic search ranks.

Grok is left out on purpose. Add it only if X sentiment becomes part of the research.

Model IDs were taken from each provider's docs on 2026-12-18. Override them with `--claude-model`, `--openai-model`, `--gemini-model`.

## Setup

Each engine looks for its key in the environment first, then in the macOS Keychain under the service name `ai-search-probe`.

| Key | Where it lives |
|---|---|
| `GEMINI_API_KEY` | `~/.zshrc` (already there) |
| `EXA_API_KEY` | `~/.zshrc` (already there) |
| `OPENAI_API_KEY` | Keychain |
| `ANTHROPIC_API_KEY` | Keychain |

**Do not put `ANTHROPIC_API_KEY` in `~/.zshrc` or any shell profile.** Claude Code reads that variable. If it is exported, Claude Code sessions on this machine can use the API key in place of the subscription login and bill the API account. The probe passes the key straight to the SDK client and never exports it.

To add a key, run this and paste the value at the prompt. Nothing lands in shell history:

```bash
security add-generic-password -s ai-search-probe -a ANTHROPIC_API_KEY -w
security add-generic-password -s ai-search-probe -a OPENAI_API_KEY -w
```

**Keys longer than 128 characters are cut off by that prompt.** OpenAI project keys are longer. For those, copy the key to the clipboard and run this instead. The key still stays out of shell history:

```bash
security add-generic-password -U -s ai-search-probe -a OPENAI_API_KEY -w "$(pbpaste)"
```

To replace a key, add `-U` to the same command. To remove one: `security delete-generic-password -s ai-search-probe -a ANTHROPIC_API_KEY`.

Dependencies are in `requirements.txt`. This folder has its own `.venv`, separate from the repo's root `.venv`, because the Claude engine needs a much newer `anthropic` package than the plugin uses. Run the probe with `.venv/bin/python probe.py ...` from this folder.

## Usage

```bash
python probe.py "who can connect my business systems?" --out ./results
python probe.py --questions questions.txt --out ~/Dev/consulting-knowledge/market-research/probe-results
python probe.py "..." --engines gemini,exa --out ./results
python probe.py "..." --city Boston --region Massachusetts --out ./results
```

- `--country` defaults to `US`, because the buyers are US businesses and the script may be run from elsewhere.
- `--claude-plain-search` turns off Claude's dynamic filtering. Use it if Claude's search queries are missing from a result.
- A question file takes one question per line. Lines starting with `#` are skipped.
- An engine that fails is recorded with its error. The others still run.

## Reading a result file

Each engine's record has the same fields:

- `answer`: the engine's text, verbatim
- `search_queries`: what the model searched for
- `citations`: pages tied to a passage of the answer, in order of first appearance. Links written into the answer text count too, and are marked `via: inline link`. Claude cites this way.
- `sources`: every page retrieved
- `notes`: for example "the model answered without searching"
- `model_served`: the model that actually answered
- `raw`: the provider's response, with encrypted fields removed

## Limits

- **API results are not the consumer apps.** ChatGPT, Claude and Gemini add their own system prompts, memory and search settings. Treat this as a proxy and spot-check a few questions by hand in the apps.
- **A model may answer without searching.** That is a finding, not a failure. It means the question as worded does not send the assistant to the web.
- **Gemini lists only the queries linked to cited sources**, per its docs. Its real query count can be higher.
- **Results change between runs.** Ask important questions more than once before drawing a conclusion.
- **No client names or private details in questions.** Everything sent here goes to four outside services.

## Status

- 2026-12-18: Claude, Gemini and Exa engines tested and working, in the folder's own `.venv` (anthropic 2.22.0, google-genai 3.11.1, exa-py 2.30.0, openai 3.73.0).
- 2026-12-18: OpenAI engine written from the docs and not yet run successfully. The first stored key was rejected, most likely cut off at 128 characters by the Keychain prompt.
- Cost seen on one test question: Claude used about 70,000 input tokens and 11 searches, roughly $0.45 at Opus 5.5 rates.
