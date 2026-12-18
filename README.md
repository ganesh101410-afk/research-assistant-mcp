# AI Research Assistant (MCP Demo)

A small, beginner-friendly project that shows how the **Model Context Protocol (MCP)** works end to end: a Python MCP server exposes tools, and an LLM-driven agent discovers and calls them to research a question, save notes, and report back with sources.

## What this demonstrates

1. **MCP tool exposure** – `mcp_server.py` turns three plain Python functions into MCP tools using the official `mcp` SDK.
2. **Agent orchestration** – `main.py` connects as an MCP client, discovers the tools at runtime, and runs a ReAct (Reason → Act → Observe) loop where the LLM decides which tool to call next.
3. **Provider-agnostic LLM layer** – switch between Groq and Gemini by changing one variable.

| Tool | What it does |
|------|--------------|
| `web_search(query)` | DuckDuckGo search, top 5 results (no API key) |
| `save_note(title, content)` | Writes a markdown note to `notes/` |
| `list_notes()` | Lists saved notes |

## 100% free

- **Groq** (default, `llama-3.3-70b-versatile`) – free tier, free signup at [console.groq.com](https://console.groq.com)
- **Gemini** (fallback, `gemini-1.5-flash`) – free tier, free key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey)
- **DuckDuckGo search** – no key at all

No credit card is needed for any of them.

## Architecture

```mermaid
flowchart LR
    U[User question<br/>CLI] --> A[main.py<br/>ReAct agent / MCP client]
    A <-->|prompt + JSON reply| L[(LLM<br/>Groq or Gemini)]
    A <-->|MCP over stdio| S[mcp_server.py<br/>MCP server]
    S --> W[web_search<br/>DuckDuckGo]
    S --> N[save_note]
    S --> LN[list_notes]
    N --> F[(notes/*.md)]
    LN --> F
```

The ReAct loop:

```
question -> LLM thinks -> picks tool -> MCP runs it -> result fed back -> LLM thinks ... -> final answer + sources
```

## Setup

```bash
git clone <this-repo> && cd research-assistant-mcp
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Then edit `.env`:

```
LLM_PROVIDER=groq          # or gemini
GROQ_API_KEY=your_key_here
GEMINI_API_KEY=your_key_here
```

> **You must add your own free Groq key** (or Gemini key if you set `LLM_PROVIDER=gemini`) to run this live. Keys are not included in the repo. Only the key for your chosen provider is required.

## Run

```bash
python main.py "What are the latest developments in small language models?"
```

Run it with no argument and it will prompt you for a question. You don't need to start the server separately; `main.py` launches it for you.

Expected output shape:

```
Connected to MCP server. Tools: web_search, save_note, list_notes

[Step 1] Thought: I need current information...
          Action: web_search({"query": "latest developments small language models"})
          Observation: 1. ...
[Step 2] Thought: I have enough to write up the findings.
          Action: save_note({...})
[Step 3] ...
=== Answer ===
...
=== Sources ===
- https://...
```

Saved notes appear in `notes/` (git-ignored).

## Example queries

- `What are the latest developments in small language models?`
- `Compare RAG and fine-tuning for domain-specific chatbots`
- `What is the Model Context Protocol and who supports it?`
- `Summarize recent progress in open-source text-to-speech models`

## Project structure

```
research-assistant-mcp/
├── mcp_server.py      # MCP server exposing the 3 tools
├── main.py            # ReAct agent + MCP client, provider-switchable
├── requirements.txt
├── .env.example
├── .gitignore
└── notes/.gitkeep     # saved notes land here
```

## How it works

- **Tool discovery**: the client calls `list_tools()` and puts each tool's name, arguments, and docstring into the system prompt. Add a tool to the server and the agent sees it automatically.
- **Provider-agnostic loop**: the LLM is asked to reply in JSON (`action` or `final_answer`), so both providers only need one method, `complete(system, messages)`. Adding another provider means writing one small class.
- **Guardrails**: a step limit (`MAX_STEPS`) prevents endless loops, and the agent must save a note before it can finish.

## Testing status

- Verified: the MCP server starts, the client discovers all 3 tools, and the full ReAct loop (real DuckDuckGo search, note saving, listing, final answer) runs end to end using a scripted stand-in for the LLM.
- Not verified live: calls to Groq/Gemini, since no API key was available when this was built. Add your free key to try it.
- `mcp` is pinned to `<2` because the 2.x SDK renamed `FastMCP`.

## Troubleshooting

- `Missing GROQ_API_KEY` – create `.env` from `.env.example` and add your key.
- `Search failed` / rate limit – DuckDuckGo throttles heavy use; wait a moment and retry.
- `duckduckgo-search` prints a rename notice (the package is now `ddgs`) and may return noisy results; swapping to `ddgs` is a one-line import change.
- `google-generativeai` and `gemini-1.5-flash` are older; if Google retires the model, change `MODEL` in `GeminiLLM` (e.g. to `gemini-2.0-flash`).
- Free-tier model names and limits can change; edit the `MODEL` constant in `main.py` if a model is retired.
