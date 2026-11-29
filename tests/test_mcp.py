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


def test_get_report_returns_the_stored_text_and_links(store):
    out = mcp_server.get_report("abu dawud 4104")
    assert out["label"] == "Sunan Abi Dawud 4104"
    assert out["links"]["sunnah.com"] == "https://sunnah.com/abudawud:4104"
    from isnad.arabic import fold
    assert "مرسل" in fold(out["compiler_note"])
    assert out["matn_ar"] and out["matn_ar"] in out["text_ar"]


def test_report_grades_names_every_scholar(store):
    out = mcp_server.report_grades("abu dawud 4104")
    assert all(g["scholar"] and g["source"] for g in out["grades"])
    assert "not ISNAD's" in out["summary"]


def test_search_by_topic_finds_a_described_hadith(store):
    out = mcp_server.search_by_topic("asma bint abu bakr face and hands abu dawood")
    assert out["results"][0]["label"] == "Sunan Abi Dawud 4104"


def test_report_versions_lists_the_family(store):
    out = mcp_server.report_versions("bukhari 1")
    assert len(out["versions"]) == 15


def test_transmission_path_uses_stated_links(store):
    out = mcp_server.transmission_path("Abu Hurayra", "Malik ibn Anas")
    assert out["path"] and out["path"][0]["teacher"].startswith("Abu Hurayra")
    assert out["path"][-1]["student"].startswith("Malik ibn Anas")
    assert all(step["for_example"] for step in out["path"])


def test_shared_links_and_scholars_differ_answer(store):
    out = mcp_server.shared_links("Malik ibn Anas", "Sufyan ibn Uyayna")
    assert any(t["name"].startswith("Muhammad ibn Shihab al-Zuhri") for t in out["common_teachers"])
    assert "reports" in mcp_server.scholars_differ("abu dawud", 5)
