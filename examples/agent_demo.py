"""An AI agent that cannot present an unsourced hadith as sourced.

The model answers questions about hadith, but every quotation it wants to
show must go through ISNAD's verification gate, and the quotations the user
sees are rendered from the gate's stored text, not from the model's words.

    pip install -e ".[agent]"
    cp .env.example .env            # put your ANTHROPIC_API_KEY in .env
    python examples/agent_demo.py "What did the Prophet say about intentions? Quote it with its source."
    python examples/agent_demo.py --check "The reward of deeds depends upon the intentions, and every person who fasts on Monday will get double the reward."

Provider: Anthropic (Claude API). Model: claude-opus-5-5 by default; set
ISNAD_MODEL to use another. The key is read from ANTHROPIC_API_KEY (or an
`ant auth login` profile). Everything else in ISNAD works without a key.

Server-side refusal fallbacks are enabled: if the model declines a request,
the API re-runs it on a fallback model in the same call.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from isnad import analysis as A  # noqa: E402
from isnad.verify import verify  # noqa: E402

MODEL = os.environ.get("ISNAD_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("ISNAD_EFFORT", "medium")

SYSTEM = """You answer questions about hadith using ISNAD, a graph of 34,457 reports
from the six canonical collections and their chains of transmission.

Rules:
- Before you present any wording as a hadith, call verify_quote with that exact
  wording. Present it as a hadith only if the verdict is VERIFIED, and then cite
  match.label. The application shows the user the stored text the gate returns;
  refer to it rather than restating your own version.
- If the verdict is ALTERED, say which words differ (from the diff) and point to
  the stored text instead.
- If the verdict is NOT_FOUND, say the wording cannot be presented as sourced from
  the indexed collections. Never call a text fabricated: six books are not every book.
- Use trace_chain, transmission_breadth and chain_surgery to explain how a report
  was transmitted. Grades belong to the critic who gave them; never turn a grade
  or a structural result into a ruling on authenticity.
- Be brief."""


def tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {"type": "object", "properties": properties, "required": required,
                         "additionalProperties": False},
    }


TOOLS = [
    tool("verify_quote", "Check whether a quotation (Arabic or English) occurs in a report in the indexed "
         "collections and whether its chain resolves. Returns VERIFIED, ALTERED (with a word diff) or "
         "NOT_FOUND, and the stored text.", {"text": {"type": "string"}}, ["text"]),
    tool("search_reports", "Find reports whose English text matches some words, to locate a report to verify. "
         "Returns labels and stored text.", {"words": {"type": "string"}}, ["words"]),
    tool("trace_chain", "Every route of one report (e.g. 'bukhari 1', 'SM-HD4927'), hop by hop, with each "
         "narrator's dates and grades and each hop's evidence.", {"report": {"type": "string"}}, ["report"]),
    tool("transmission_breadth", "Narrators per generation across all parallel versions of a report, its "
         "pivot narrators and its structural profile.", {"report": {"type": "string"}}, ["report"]),
    tool("chain_surgery", "Remove one narrator: which versions of the report keep a complete route?",
         {"report": {"type": "string"}, "remove": {"type": "string"}}, ["report", "remove"]),
]


def run_tool(name: str, args: dict):
    if name == "verify_quote":
        return verify(args["text"])
    if name == "search_reports":
        from isnad.store import shared
        return shared().query("search_text_en", q=args["words"], limit=5)
    if name == "trace_chain":
        t = A.trace(args["report"])
        for r in t["routes"]:  # keep tool results compact
            r["narrators"] = [{k: n.get(k) for k in ("name", "generation", "died", "grade")} for n in r["narrators"]]
        t["report"].pop("text_ar", None)
        return t
    if name == "transmission_breadth":
        return A.breadth(args["report"])
    if name == "chain_surgery":
        return A.surgery(args["report"], args["remove"])
    raise ValueError(f"unknown tool {name}")


def load_env() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("question", nargs="?", help="a question for the agent")
    p.add_argument("--check", help="ask the agent to vet a quotation someone (or some AI) gave you")
    args = p.parse_args()
    if not args.question and not args.check:
        p.error("give a question, or --check 'a quotation'")
    question = args.question or (
        f'Someone was told this is a hadith: "{args.check}". Can it be quoted as one? Verify it.')

    load_env()
    try:
        import anthropic
    except ImportError:
        print('Install the agent extra first: pip install -e ".[agent]"')
        return 1
    client = anthropic.Anthropic()

    messages = [{"role": "user", "content": question}]
    verified: list[dict] = []
    print(f"> {question}\n")
    for _ in range(12):
        try:
            resp = client.beta.messages.create(
                model=MODEL,
                max_tokens=16000,
                system=SYSTEM,
                tools=TOOLS,
                messages=messages,
                output_config={"effort": EFFORT},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.AuthenticationError:
            print("No valid Anthropic credentials. Put ANTHROPIC_API_KEY in .env (see .env.example).")
            return 1
        except TypeError as e:
            if "authentication" not in str(e).lower():
                raise
            print("No Anthropic credentials found. Put ANTHROPIC_API_KEY in .env (see .env.example), "
                  "or try the keyless gate directly:  isnad verify \"<quotation>\"")
            return 1
        except anthropic.RateLimitError:
            print("Rate limited by the API; try again shortly.")
            return 1
        except anthropic.APIConnectionError:
            print("Could not reach the Anthropic API.")
            return 1

        if resp.stop_reason == "refusal":
            print("The model declined this request.")
            return 1
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            print("\n".join(b.text for b in resp.content if b.type == "text"))
            break

        results = []
        for block in resp.content:
            if block.type != "tool_use":
                continue
            print(f"  · {block.name}({json.dumps(block.input, ensure_ascii=False)[:120]})")
            try:
                out = run_tool(block.name, block.input)
                if block.name == "verify_quote":
                    print(f"    -> {out['verdict']}" + (f" ({out['match']['label']})" if out.get("match") else ""))
                    if out["verdict"] == "VERIFIED":
                        verified.append(out["match"])
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(out, ensure_ascii=False, default=str)[:30000]})
            except Exception as e:  # report the failure to the model instead of crashing
                results.append({"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                                "content": f"{type(e).__name__}: {e}"})
        messages.append({"role": "user", "content": results})

    # Quotations are rendered from the store, never from the model's text.
    for m in verified:
        print("\n" + "─" * 72)
        print(f"VERIFIED · {m['label']} · {m.get('versions') or 1} version(s) across {', '.join(m.get('collections') or [])}")
        print(m["stored_text"])
        if m.get("chain"):
            print("chain: " + " → ".join(m["chain"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
