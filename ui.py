"""
ui.py - a tiny web UI for the Research Assistant.

Run:  python ui.py     then open  http://localhost:8000

It reuses the exact same agent as the CLI (main.run_agent) and streams each
step (thought, tool call, observation, answer) to the browser as it happens
using Server-Sent Events.
"""

import json
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse, StreamingResponse
from starlette.routing import Route

from main import run_agent

NOTES_DIR = Path(__file__).parent / "notes"


async def index(request):
    return HTMLResponse((Path(__file__).parent / "ui.html").read_text(encoding="utf-8"))


async def ask(request):
    question = request.query_params.get("q", "").strip()

    async def stream():
        try:
            async for event in run_agent(question):
                yield f"data: {json.dumps(event)}\n\n"
        except BaseException as exc:  # show problems (e.g. Ollama down) in the page
            yield f"data: {json.dumps({'type': 'error', 'text': f'{type(exc).__name__}: {exc}'})}\n\n"
        yield f"data: {json.dumps({'type': 'done'})}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


async def notes(request):
    items = []
    for p in sorted(NOTES_DIR.glob("*.md")):
        items.append({"name": p.name, "content": p.read_text(encoding="utf-8")})
    return JSONResponse(items)


app = Starlette(routes=[Route("/", index), Route("/api/ask", ask), Route("/api/notes", notes)])

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
