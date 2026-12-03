"""ISNAD as an MCP server: the verification gate and the transmission graph
as tools any agent can call (Claude Code, Claude Desktop, Cursor, ...).

    isnad-mcp                       # stdio transport
    claude mcp add isnad -- isnad-mcp
    isnad-mcp --http 8765 --allow-host abc.ngrok-free.app
                                    # streamable HTTP at /mcp, for remote
                                    # clients such as ChatGPT behind a tunnel

Runs on the MCP Python SDK 1.x or 2.x. ChatGPT speaks MCP 2026-07-28 and
accepts only servers that do, so serving ChatGPT needs `pip install "mcp>=2"`.

The store is opened read-only, so `run_cypher` cannot change it.

For raw Cypher access you can also serve the same store with Relate's own
MCP endpoint: `relate serve --database data/isnad --mcp 7475`. This server
adds the domain tools on top: the gate, surgery, breadth and evidence.
"""

from __future__ import annotations

import json
from typing import Any

try:  # mcp 2.x: speaks MCP 2026-07-28, which ChatGPT requires
    from mcp.server.mcpserver import MCPServer as _Server

    MCP_V2 = True
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

    MCP_V2 = False

from . import analysis as A
from .store import query_names, query_params, query_text, shared
from .verify import verify

INSTRUCTIONS = """\
ISNAD checks hadith quotations against 34,457 reports from the six canonical
collections, stored as a graph of who heard what from whom.

Rules for any answer that quotes a hadith:
1. Call verify_quote on the exact words before presenting them as a hadith.
2. If the verdict is VERIFIED, quote match.stored_text verbatim and cite
   match.label. Never reword, shorten or "improve" the stored text.
3. If ALTERED, say which words differ (from diff) and give the stored text.
4. If NOT_FOUND, say the wording cannot be presented as sourced from the
   indexed collections. Do not call it fabricated: six books are not every book.
5. Grades belong to the scholar who gave them: Ibn Hajar and al-Dhahabi for
   narrators; al-Albani, Zubair Ali Za'i and the Darussalam edition for
   reports of the four Sunan. Name the scholar with every grade, report
   disagreement as disagreement, and never turn a grade or a structural
   result into your own ruling on authenticity.
6. A reader who describes a hadith instead of quoting it: use
   search_by_topic, then get_report, and quote only the stored text.
"""

mcp = _Server("isnad", instructions=INSTRUCTIONS)


def _safe(fn, *args, **kwargs) -> Any:
    try:
        return fn(*args, **kwargs)
    except LookupError as e:
        return {"error": str(e)}


@mcp.tool()
def verify_quote(text: str) -> dict:
    """Check whether a quotation (Arabic or English) occurs in a report in the
    indexed collections and whether that report's chain resolves.

    Returns verdict VERIFIED, ALTERED (with a word-level diff of what was added,
    dropped or changed) or NOT_FOUND, plus the stored text, its source label,
    its chain and how many parallel versions exist across the six books.
    Always quote `match.stored_text`, never your own wording."""
    return verify(text)


@mcp.tool()
def trace_chain(report: str) -> dict:
    """Every route of one report, root first, with each narrator's dates and
    grades and, for every hop, its evidence level (attested in the
    biographical dictionaries / recurrent across collections / recorded only)
    and whether the recorded dates allow it. `report` accepts 'bukhari 1',
    'Sahih Muslim 1907a' (sunnah.com numbering), 'SB:1' or 'SB-HD0001'."""
    return _safe(A.trace, report)


@mcp.tool()
def transmission_breadth(report: str) -> dict:
    """How many distinct narrators carry the report at each generation across
    all its parallel versions in the six books, its pivot narrators (on every
    version) and its structural profile (gharib / 'aziz / widespread)."""
    return _safe(A.breadth, report)


@mcp.tool()
def chain_surgery(report: str, remove: str) -> dict:
    """Remove one narrator and recount: which versions of the report keep at
    least one complete route? Distinguishes a bottleneck (every route dies)
    from a redundant transmitter (other routes survive)."""
    return _safe(A.surgery, report, remove)


@mcp.tool()
def corpus_dependence(narrator: str) -> dict:
    """Across all 34,457 reports: how many have this narrator on a route, and
    how many rest on them alone (every route passes through them)."""
    return _safe(A.dependence, narrator)


@mcp.tool()
def narrator_profile(name: str) -> dict:
    """A narrator's grades (with critic and work), recorded places, teachers
    and students. Accepts English or Arabic names, or an id like HN08272."""
    return _safe(A.narrator, name)


@mcp.tool()
def chronology_flags(limit: int = 20) -> list[dict]:
    """Teacher -> student links that the recorded birth/death years cannot
    support: likely gaps in a chain, dating errors or mis-identified narrators."""
    return A.chronology_flags(limit)


@mcp.tool()
def get_report(report: str) -> dict:
    """One report exactly as stored: its citation and links (sunnah.com and
    the source page), whose words it records, the Arabic matn and full text,
    the English where checked, every named grade and the compiler's own
    remark. Quote `matn_ar` / `text_en` verbatim."""
    return _safe(A.get_report, report)


@mcp.tool()
def report_grades(report: str) -> dict:
    """The named grades of a report side by side (al-Albani, Zubair Ali Za'i,
    the Darussalam edition; each with its source and, for Za'i, his reasons),
    whether the scholars differ, and the compiler's own remark. ISNAD grades
    nothing itself: present each grade with its scholar's name."""
    def run():
        card = A.get_report(report)
        return {"report": card["label"], "grades": card["grades"], "summary": card["grading"],
                "compiler_note": card.get("compiler_note")}
    return _safe(run)


@mcp.tool()
def search_by_topic(words: str, limit: int = 5) -> dict:
    """Find reports from a description rather than a quotation ("asma bint
    abu bakr face and hands", "ablution after eating camel meat"), ranked by
    how many of its words they hold, with their named grades. This is a
    search, not a verification: open a result with get_report before
    quoting it."""
    return A.topic_search(words, limit)


@mcp.tool()
def report_versions(report: str) -> dict:
    """Every version of a report across the six books, with each version's
    first transmitters and named grades."""
    return _safe(A.report_versions, report)


@mcp.tool()
def scholars_differ(collection: str = "", limit: int = 20) -> dict:
    """Reports of the four Sunan where named scholars disagree: one grades it
    sound (sahih / hasan), another weak or fabricated. `collection`: abu
    dawud, tirmidhi, nasai, ibn majah, or empty for all."""
    return A.scholars_differ(collection or None, limit)


@mcp.tool()
def transmission_path(teacher: str, student: str, max_steps: int = 8) -> dict:
    """The shortest chain of stated teacher -> student links from one
    narrator down to another (e.g. Abu Hurayra -> Malik ibn Anas), each link
    with its evidence, its date check and a report that states it. Uses only
    links a chain's own text states, never reconstructed ones."""
    return _safe(A.transmission_path, teacher, student, max_steps)


@mcp.tool()
def shared_links(narrator_a: str, narrator_b: str, limit: int = 15) -> dict:
    """Teachers and students two narrators have in common (stated links)."""
    return _safe(A.shared_links, narrator_a, narrator_b, limit)


@mcp.tool()
def list_queries() -> list[dict]:
    """The named Cypher queries ISNAD is built on, with their parameters and
    the first line of their documentation."""
    return [{"name": n, "params": query_params(n), "about": query_text(n).splitlines()[0].lstrip("/ ")}
            for n in query_names()]


@mcp.tool()
def run_named_query(name: str, params_json: str = "{}") -> list[dict]:
    """Run one of the named queries from list_queries with JSON parameters,
    e.g. name='pivot_narrators', params_json='{"family": "F-SB-HD0001"}'."""
    return shared().query(name, **json.loads(params_json or "{}"))


@mcp.tool()
def run_cypher(query: str, params_json: str = "{}") -> list[dict]:
    """Run read-only Cypher against the store. Labels: Hadith, Narrator,
    Family, Collection, Compiler, Critic, City. Relationships: TRANSMITTED
    {hadith, route}, TAUGHT {evidence, chronology}, THROUGH {routes},
    VERSION_OF, PARALLEL, ROOT, GRADED, LIVED_IN, DIED_IN, TRAVELLED_TO."""
    rows = shared().run(query, **json.loads(params_json or "{}"))
    return rows[:500]


class _HttpCompat:
    """ASGI wrapper for HTTP clients the SDK is strict with.

    * ChatGPT's connector check POSTs JSON-RPC labelled application/octet-stream;
      the SDK accepts only application/json, so a POST is relabelled.
    * Every reply is streamed (chunked) instead of sent with a Content-Length:
      some antivirus web shields that inspect MCP traffic (Avast's "AI Agent
      Protection") drop the length and break such replies in transit.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        raw_send = send

        async def streamed(message: dict) -> None:
            if message["type"] == "http.response.start":
                message = {**message, "headers": [(k, v) for k, v in message.get("headers", [])
                                                  if k.lower() != b"content-length"]}
            await raw_send(message)

        if scope["method"] == "POST":
            headers = [(k, v) for k, v in scope["headers"] if k != b"content-type"]
            scope = {**scope, "headers": [*headers, (b"content-type", b"application/json")]}
        await self.app(scope, receive, streamed)


def main(argv: list[str] | None = None) -> None:
    import argparse

    from mcp.server.transport_security import TransportSecuritySettings

    ap = argparse.ArgumentParser(prog="isnad-mcp", description="ISNAD's MCP server (stdio by default).")
    ap.add_argument("--http", type=int, metavar="PORT",
                    help="serve streamable HTTP on this port (path /mcp) instead of stdio")
    ap.add_argument("--host", default="127.0.0.1", help="interface to listen on with --http (default 127.0.0.1)")
    ap.add_argument("--path", default="/mcp", help="URL path of the endpoint with --http (default /mcp)")
    ap.add_argument("--allow-host", action="append", default=[], metavar="HOST",
                    help="a public host name the server may be reached by, e.g. a tunnel's (repeatable); "
                         "requests naming any other host are refused")
    a = ap.parse_args(argv)
    if a.http is None:
        mcp.run()
        return
    from starlette.requests import Request
    from starlette.responses import HTMLResponse

    @mcp.custom_route("/", methods=["GET"])
    async def landing(request: Request) -> HTMLResponse:  # a page for people who open the URL
        url = f"{request.url.scheme}://{request.url.netloc}{a.path}"
        return HTMLResponse(
            "<!doctype html><meta charset=utf-8><title>ISNAD MCP server</title>"
            "<body style='font:16px/1.6 system-ui;max-width:640px;margin:48px auto;padding:0 16px'>"
            "<h1>ISNAD MCP server</h1><p>34,457 hadith reports from the six canonical collections as a "
            "Relate graph of who heard what from whom, with a verification gate for quotations.</p>"
            f"<p>Add this address to an MCP client (ChatGPT, Claude, Cursor ...):</p><pre>{url}</pre>"
            "<p>No sign-in. Read-only. Code and docs: "
            "<a href='https://github.com/Mohammad-Umar7/isnad'>github.com/Mohammad-Umar7/isnad</a></p>")
    # DNS-rebinding protection stays on: only localhost and the hosts named here
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*", *a.allow_host, *(f"{h}:*" for h in a.allow_host)],
        allowed_origins=["http://127.0.0.1:*", "http://localhost:*", *(f"https://{h}" for h in a.allow_host)],
    )
    if MCP_V2:
        app = mcp.streamable_http_app(streamable_http_path=a.path, stateless_http=True,
                                      transport_security=security, host=a.host)
    else:
        mcp.settings.host, mcp.settings.port = a.host, a.http
        mcp.settings.stateless_http, mcp.settings.streamable_http_path = True, a.path
        mcp.settings.transport_security = security
        app = mcp.streamable_http_app()
    import uvicorn

    uvicorn.run(_HttpCompat(app), host=a.host, port=a.http, log_level="info")


if __name__ == "__main__":
    main()
