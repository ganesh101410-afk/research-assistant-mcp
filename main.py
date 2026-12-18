"""
main.py - the AI Research Assistant agent (an MCP *client*).

What happens when you run it:
  1. It launches mcp_server.py as a subprocess and connects to it via MCP.
  2. It asks the server which tools exist (web_search, save_note, list_notes).
  3. It runs a ReAct loop (Reason + Act): the LLM thinks, picks a tool, we run
     it through MCP, feed the result back, and repeat until the LLM gives a
     final answer.

Usage:
    python main.py "What are the latest developments in small language models?"

The LLM provider is chosen with LLM_PROVIDER in .env ("ollama", "groq" or "gemini").
"""

import asyncio
import json
import os
import sys

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

load_dotenv()

MAX_STEPS = 8  # safety limit so the agent can never loop forever


# --------------------------------------------------------------------------
# 1. LLM providers
#    Both expose the same tiny interface: complete(system, messages) -> str.
#    That is all the agent needs, so switching provider is one env variable.
#    `messages` is a list like [{"role": "user" | "assistant", "content": "..."}].
# --------------------------------------------------------------------------
class GroqLLM:
    MODEL = "llama-3.3-70b-versatile"

    def __init__(self):
        from groq import Groq

        self.client = Groq(api_key=_require_key("GROQ_API_KEY"))

    def complete(self, system: str, messages: list[dict]) -> str:
        response = self.client.chat.completions.create(
            model=self.MODEL,
            messages=[{"role": "system", "content": system}, *messages],
            temperature=0.2,
            response_format={"type": "json_object"},  # force valid JSON replies
        )
        return response.choices[0].message.content


class GeminiLLM:
    MODEL = "gemini-1.5-flash"

    def __init__(self):
        import google.generativeai as genai

        genai.configure(api_key=_require_key("GEMINI_API_KEY"))
        self.genai = genai

    def complete(self, system: str, messages: list[dict]) -> str:
        model = self.genai.GenerativeModel(
            self.MODEL,
            system_instruction=system,
            generation_config={"temperature": 0.2, "response_mime_type": "application/json"},
        )
        # Gemini calls the assistant role "model" and wants a "parts" list.
        history = [
            {"role": "model" if m["role"] == "assistant" else "user", "parts": [m["content"]]}
            for m in messages
        ]
        return model.generate_content(history).text


class OllamaLLM:
    """Open-source models running locally via Ollama: no API key, no account, no cost.
    Install from https://ollama.com, then run: ollama pull llama3.2"""

    def __init__(self):
        self.model = os.getenv("OLLAMA_MODEL", "llama3.2")
        self.url = os.getenv("OLLAMA_HOST", "http://localhost:11434") + "/api/chat"

    def complete(self, system: str, messages: list[dict]) -> str:
        import httpx  # already installed as a dependency of mcp

        try:
            r = httpx.post(
                self.url,
                json={
                    "model": self.model,
                    "messages": [{"role": "system", "content": system}, *messages],
                    "format": "json",  # force valid JSON replies
                    "stream": False,
                    "options": {"temperature": 0.2},
                },
                timeout=300,
            )
            r.raise_for_status()
        except httpx.HTTPError as exc:
            sys.exit(f"Could not reach Ollama ({exc}). Is it running? Try: ollama serve, and ollama pull {self.model}")
        return r.json()["message"]["content"]


def _require_key(name: str) -> str:
    key = os.getenv(name)
    if not key or key == "your_key_here":
        sys.exit(f"Missing {name}. Copy .env.example to .env and add your free key.")
    return key


def get_llm():
    """Pick the provider from LLM_PROVIDER in .env (default: ollama, which needs no key)."""
    provider = os.getenv("LLM_PROVIDER", "ollama").lower()
    if provider == "ollama":
        return OllamaLLM()
    if provider == "groq":
        return GroqLLM()
    if provider == "gemini":
        return GeminiLLM()
    sys.exit(f"Unknown LLM_PROVIDER '{provider}'. Use 'ollama', 'groq' or 'gemini'.")


# --------------------------------------------------------------------------
# 2. The prompt that turns a plain chat model into a ReAct agent
# --------------------------------------------------------------------------
SYSTEM_PROMPT = """You are a research assistant that can use tools.

Available tools:
{tools}

On every turn reply with ONE JSON object and nothing else.

To use a tool:
{{"thought": "short reasoning", "action": "<tool name>", "action_input": {{...arguments...}}}}

To finish (only after saving a note):
{{"thought": "short reasoning", "final_answer": "<3-6 sentence summary of the findings>", "sources": ["<url>", ...]}}

Workflow:
1. Call web_search with a good query.
2. Call save_note with a title and markdown bullet points of the key findings,
   taken ONLY from the search results. Include the source URLs in the note.
3. Give the final_answer: a real summary of the findings (never just "done"),
   with the source URLs copied from the search results.

Example: {{"thought": "I need sources", "action": "web_search", "action_input": {{"query": "topic"}}}}
"""


def describe_tools(tools) -> str:
    """Format the MCP tool list so the LLM knows what it can call."""
    lines = []
    for t in tools:
        args = ", ".join(t.inputSchema.get("properties", {}).keys()) or "no arguments"
        lines.append(f"- {t.name}({args}): {t.description}")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# 3. The ReAct loop
# --------------------------------------------------------------------------
async def run_agent(question: str):
    """The ReAct loop, written as an async generator that yields events:
    {"type": "tools" | "thought" | "action" | "observation" | "answer" | "error", ...}
    The CLI below prints them; ui.py streams them to the browser."""
    llm = get_llm()

    # Launch the MCP server as a subprocess and talk to it over stdio.
    server = StdioServerParameters(
        command=sys.executable,
        args=[os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_server.py")],
    )

    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # Discovery: ask the server what tools it offers.
            tools = (await session.list_tools()).tools
            yield {"type": "tools", "tools": [t.name for t in tools]}

            system = SYSTEM_PROMPT.format(tools=describe_tools(tools))
            messages = [{"role": "user", "content": question}]
            saved_note = False

            for step in range(1, MAX_STEPS + 1):
                # REASON: ask the LLM what to do next (in a thread: the call blocks).
                raw = await asyncio.to_thread(llm.complete, system, messages)
                messages.append({"role": "assistant", "content": raw})
                try:
                    decision = json.loads(raw)
                except json.JSONDecodeError:
                    messages.append({"role": "user", "content": "Reply with valid JSON only."})
                    continue

                yield {"type": "thought", "step": step, "text": decision.get("thought", "")}

                # FINISH: the LLM gave its answer.
                if "final_answer" in decision:
                    if not saved_note:  # enforce the workflow: notes before answer
                        messages.append({"role": "user", "content": "Call save_note before finishing."})
                        continue
                    yield {
                        "type": "answer",
                        "text": decision["final_answer"],
                        "sources": decision.get("sources", []),
                    }
                    return

                # ACT: call the chosen tool through MCP.
                name = decision.get("action")
                args = decision.get("action_input") or {}
                if name not in {t.name for t in tools}:
                    observation = f"Unknown tool '{name}'. Choose from: {[t.name for t in tools]}"
                else:
                    yield {"type": "action", "name": name, "args": args}
                    result = await session.call_tool(name, args)
                    observation = "\n".join(c.text for c in result.content if hasattr(c, "text"))
                    saved_note = saved_note or (name == "save_note" and not result.isError)

                # OBSERVE: hand the tool result back to the LLM.
                yield {"type": "observation", "text": observation}
                messages.append({"role": "user", "content": f"Observation:\n{observation}"})

            yield {"type": "error", "text": "Reached the step limit without a final answer."}


async def run_cli(question: str) -> None:
    async for ev in run_agent(question):
        kind = ev["type"]
        if kind == "tools":
            print(f"Connected to MCP server. Tools: {', '.join(ev['tools'])}\n")
        elif kind == "thought":
            print(f"[Step {ev['step']}] Thought: {ev['text']}")
        elif kind == "action":
            print(f"          Action: {ev['name']}({json.dumps(ev['args'])[:100]})")
        elif kind == "observation":
            print(f"          Observation: {ev['text'][:120].replace(chr(10), ' ')}...\n")
        elif kind == "answer":
            print("\n=== Answer ===\n" + ev["text"] + "\n\n=== Sources ===")
            for url in ev["sources"]:
                print(f"- {url}")
        else:
            print(ev["text"])


def main():
    question = " ".join(sys.argv[1:]).strip() or input("Research question: ").strip()
    if not question:
        sys.exit("Please provide a research question.")
    asyncio.run(run_cli(question))


if __name__ == "__main__":
    main()
