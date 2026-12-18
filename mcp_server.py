"""
mcp_server.py - the MCP *server* for the Research Assistant.

An MCP server is a small program that "exposes" tools. Any MCP client
(our main.py, Claude Desktop, an IDE...) can connect, ask "what tools do you
have?", and call them. Here we expose three:

    web_search(query)          -> search the web (DuckDuckGo, no API key)
    save_note(title, content)  -> write a markdown note into ./notes
    list_notes()               -> list the notes saved so far

You normally don't run this file yourself: main.py launches it as a
subprocess and talks to it over stdio.
"""

import re
from datetime import datetime
from pathlib import Path

from ddgs import DDGS  # successor of the `duckduckgo-search` package
from mcp.server.fastmcp import FastMCP

# Notes live next to this file, no matter where the server is started from.
NOTES_DIR = Path(__file__).parent / "notes"

# FastMCP turns plain Python functions into MCP tools. The function's name,
# type hints and docstring become the tool's name, input schema and
# description, which is exactly what the LLM reads to decide how to use it.
mcp = FastMCP("research-assistant")


@mcp.tool()
def web_search(query: str) -> str:
    """Search the web with DuckDuckGo and return the top results
    (title, URL and a short snippet for each)."""
    # Try backends in turn: some return redirect links or nothing at times.
    results, error = [], None
    for backend in ("yahoo", "auto"):
        try:
            results = DDGS().text(query, max_results=5, backend=backend)
            results = [r for r in results if r["href"].startswith("http")]  # drop redirect stubs
            if results:
                break
        except Exception as exc:  # network issues, rate limits, ...
            error = exc
    if not results and error:
        return f"Search failed: {error}"

    if not results:
        return "No results found."

    lines = []
    for i, r in enumerate(results, start=1):
        lines.append(f"{i}. {r['title']}\n   URL: {r['href']}\n   {r['body']}")
    return "\n\n".join(lines)


@mcp.tool()
def save_note(title: str, content: str) -> str:
    """Save a markdown note to the local notes/ folder.
    `title` becomes the file name; `content` is the markdown body."""
    NOTES_DIR.mkdir(exist_ok=True)

    # Turn "Small Language Models: 2025!" into "small-language-models-2025".
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "note"
    path = NOTES_DIR / f"{slug}.md"

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    path.write_text(f"# {title}\n\n_Saved {timestamp}_\n\n{content}\n", encoding="utf-8")
    return f"Saved note to notes/{path.name}"


@mcp.tool()
def list_notes() -> str:
    """List the names of all saved notes."""
    if not NOTES_DIR.exists():
        return "No notes yet."
    files = sorted(p.name for p in NOTES_DIR.glob("*.md"))
    if not files:
        return "No notes yet."
    return "\n".join(f"- {name}" for name in files)


if __name__ == "__main__":
    # stdio transport: the client starts this process and exchanges
    # JSON-RPC messages over stdin/stdout.
    mcp.run(transport="stdio")
