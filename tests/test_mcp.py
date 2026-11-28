"""The MCP tools return the same answers as the library, and the server's
instructions tell agents to quote stored text only."""

import pytest

mcp_server = pytest.importorskip("isnad.mcp_server")


def test_instructions_forbid_rewording():
    assert "verbatim" in mcp_server.INSTRUCTIONS
    assert "Do not call it fabricated" in mcp_server.INSTRUCTIONS


def test_verify_tool(store):
    out = mcp_server.verify_quote("The reward of deeds depends upon the intentions and every person will get "
                                  "the reward according to what he has intended.")
    assert out["verdict"] == "VERIFIED"


def test_surgery_tool(store):
    out = mcp_server.chain_surgery("bukhari 1", "Yahya ibn Sa'id al-Ansari")
    assert out["surviving"] == 0


def test_unknown_report_is_an_error_not_a_crash(store):
    assert "error" in mcp_server.trace_chain("bukhari 999999")


def test_named_queries_are_listed():
    names = {q["name"] for q in mcp_server.list_queries()}
    assert {"chain_surgery", "transmission_breadth", "trace_routes"} <= names
