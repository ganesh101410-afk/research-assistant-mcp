# AI Research Assistant (MCP Demo)

A small, beginner-friendly project that shows how the **Model Context Protocol (MCP)** works end to end: a Python MCP server exposes tools, and an LLM-driven agent discovers and calls them to research a question, save notes, and report back with sources.

## What this demonstrates

1. **MCP tool exposure** – `mcp_server.py` turns three plain Python functions into MCP tools using the official `mcp` SDK.
2. **Agent orchestration** – `main.py` connects as an MCP client, discovers the tools at runtime, and runs a ReAct (Reason → Act → Observe) loop where the LLM decides which tool to call next.
3. **Provider-agnostic LLM layer** – switch between Ollama, Groq and Gemini by changing one variable.

| Tool | What it does |
|------|--------------|
| `web_search(query)` | DuckDuckGo search, top 5 results (no API key) |
| `save_note(title, content)` | Writes a markdown note to `notes/` |
| `list_notes()` | Lists saved notes |

## 100% free

- **Ollama** (default, `llama3.2`) – open-source models running locally. **No API key, no account, no cost.** Install from [ollama.com](https://ollama.com), then `ollama pull llama3.2`.
- **Groq** (optional, `llama-3.3-70b-versatile`) – free tier, free signup at [console.groq.com](https://console.groq.com)
- **Gemini** (optional, `gemini-1.5-flash`) – free tier, free key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey)
- **Web search** (`ddgs`, the maintained successor of `duckduckgo-search`) – no key at all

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
git clone https://github.com/ganesh101410-afk/research-assistant-mcp.git
cd research-assistant-mcp
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Then edit `.env`:

```
LLM_PROVIDER=ollama        # or groq / gemini
OLLAMA_MODEL=llama3.2
GROQ_API_KEY=your_key_here
GEMINI_API_KEY=your_key_here
```

> With the default `ollama` provider you need **no keys at all**: just have Ollama running with a model pulled. Groq/Gemini keys are only needed if you switch to those providers.

## Run

### Web UI (easiest)

```bash
python ui.py
```

Then open <http://localhost:8000>. Type a question and watch each step (thought, tool call, observation, answer, sources) stream in live; saved notes show at the bottom.

### Command line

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
├── ui.py / ui.html    # optional local web UI (streams the agent's steps)
├── requirements.txt
├── LICENSE            # MIT
├── .env.example
├── .gitignore
└── notes/.gitkeep     # saved notes land here
```

## How it works

- **Tool discovery**: the client calls `list_tools()` and puts each tool's name, arguments, and docstring into the system prompt. Add a tool to the server and the agent sees it automatically.
- **Provider-agnostic loop**: the LLM is asked to reply in JSON (`action` or `final_answer`), so both providers only need one method, `complete(system, messages)`. Adding another provider means writing one small class.
- **Guardrails**: a step limit (`MAX_STEPS`) prevents endless loops, and the agent must save a note before it can finish.

## Testing status

- Verified: the MCP server starts, the client discovers all 3 tools, and the full ReAct loop (real web search, note saving, final answer with sources) runs end to end.
- Verified live with Ollama + `llama3.2` (no key). Groq and Gemini paths are untested because no keys were available; small local models give simpler answers than Groq's 70B.
- `mcp` is pinned to `<2` because the 2.x SDK renamed `FastMCP`.

## Troubleshooting

- `Missing GROQ_API_KEY` – create `.env` from `.env.example` and add your key.
- `Search failed` / rate limit – DuckDuckGo throttles heavy use; wait a moment and retry.
- `Could not reach Ollama` – start it with `ollama serve` and run `ollama pull llama3.2`.
- `google-generativeai` and `gemini-1.5-flash` are older; if Google retires the model, change `MODEL` in `GeminiLLM` (e.g. to `gemini-2.0-flash`).
- Free-tier model names and limits can change; edit the `MODEL` constant in `main.py` if a model is retired.

## License

MIT, see [LICENSE](LICENSE).
