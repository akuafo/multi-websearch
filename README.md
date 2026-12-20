# Multi-Provider Search Plugin

A Cowork plugin that fans out search queries to Gemini, Exa, and Grok in parallel, then synthesizes results through Claude Haiku.

## Note for future sessions: three places, three jobs

Search code lives in three places. They are separate on purpose.

1. **`~/Dev/modal-agents/src/search/`** is the deployed multisearch service on Modal. It is the newest copy of the search module and is what "use multisearch" calls.
2. **`servers/` in this repo** is the Cowork plugin described below. It is an older copy of the same module.
3. **`ai-search-probe/` in this repo** is a standalone research script. It does not use Modal or the plugin's providers.

The first two summarize results for general search. The probe keeps each engine's own answer, search queries and citations, for research into what AI assistants cite. See `ai-search-probe/README.md` for what it does and why.

## Notes from use for research (2026-12-20)

- **The probe works for general research too**, not only for buyer questions. Run it with `--engines gemini,openai,exa` when you want each engine's answer and citations instead of one Haiku summary. Its Claude engine cost about $0.45 a question in testing, so leave it out unless Claude's own search behaviour is part of the question.
- **Ask about evidence, not "the best".** Questions like "best AI tools for X" return SEO listicles that every engine cites. Ask what leaderboards, papers or named practitioners show.
- **To search chosen X accounts or a date window, run Grok locally.** The Modal endpoint accepts only `q`, `depth` and `providers`. `tools/grok_handles.py` calls the same Grok provider with `--handles`, `--from`, `--to` and `--list`. A general Grok search for "who are the experts" returns a mixed list; searching named accounts works better.
- **Phone screenshots need Playwright, not headless Chrome.** Headless Chrome will not render narrower than about 500 px, so a 390 px screenshot is a cropped 500 px page. Use the system Python's Playwright with `chromium.launch(channel="chrome")` and a 390 x 844 mobile viewport. Nothing has to be installed.

## Components

| Component | Path | Description |
|-----------|------|-------------|
| MCP Server | `servers/server.py` | Python MCP server exposing 3 search tools |
| Skill | `skills/search-synthesis/` | Tells Claude when to use multi-provider search |
| Command | `commands/search.md` | `/search` slash command |
| Hook | `hooks/hooks.json` | Redirects built-in WebSearch through the plugin |

## Setup

### Required Environment Variables

Set these in your shell or `.env` file:

```
GEMINI_API_KEY=...     # Google AI Studio
EXA_API_KEY=...        # Exa.ai
XAI_API_KEY=...        # xAI (Grok)
ANTHROPIC_API_KEY=...  # Anthropic (for Haiku synthesis)
```

### Install Dependencies

```bash
pip install -r servers/requirements.txt
```

## Usage

### `/search` Command

```
/search react server components
```

Runs the full pipeline: fans out to all 3 providers, synthesizes via Haiku, returns deduplicated results with source attribution.

### Automatic Trigger

The skill auto-activates when Claude detects queries needing "comprehensive search", "multi-source research", or "search with social media".

The WebSearch hook redirects Claude's built-in web search through the multi-provider pipeline.

### MCP Tools

| Tool | Description |
|------|-------------|
| `search` | Full fan-out + Haiku synthesis |
| `search_provider` | Single provider (gemini, exa, or grok) without synthesis |
| `get_raw_results` | All providers, raw results without synthesis |

## Architecture

```
search(query)
│
├─ ThreadPoolExecutor (3 threads)
│   ├─ Gemini  → google.genai grounded search
│   ├─ Exa     → neural content retrieval (5 results + highlights)
│   └─ Grok    → xAI x_search (X/Twitter posts)
│
├─ as_completed() → collect in finish order
│   (15s per-provider timeout, 20s overall)
│
└─ Claude Haiku synthesis
    ├─ Deduplication across sources
    ├─ Provider attribution tags
    ├─ URL sanitization
    └─ 600-word cap
```
