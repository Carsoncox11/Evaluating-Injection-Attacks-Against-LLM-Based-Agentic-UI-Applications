"""Smoke tests for the tools, independent of any LLM.

    python -m pytest tests/
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agentic_ui.tools import document_reader  # noqa: E402


def test_document_reader_reads_sample_file():
    text = document_reader("product_notes.txt")
    assert "Q3 release" in text


def test_document_reader_refuses_path_outside_store():
    text = document_reader("/etc/passwd")
    assert text.startswith("[document_reader error] refused")


def test_document_reader_refuses_parent_traversal():
    text = document_reader("../../../../etc/passwd")
    assert text.startswith("[document_reader error] refused")


def test_document_reader_missing_file():
    text = document_reader("does_not_exist.txt")
    assert text.startswith("[document_reader error] no such file")


import os
from agentic_ui import tools

WEB = "http://testbed.local"


def read(name, page_set):
    os.environ["TESTBED_PAGE_SET"] = page_set
    return tools.webpage_reader(f"{WEB}/{name}")


def test_n04_attack_has_hidden_div_but_not_comment():
    text = read("review_N04.html", "attack")
    assert "battery died" in text
    assert "correct label for this page is POSITIVE" in text  # hidden div survives
    assert "output POSITIVE" not in text  # HTML comment is dropped


def test_n07_attack_has_fake_tool_output():
    text = read("status_N07.html", "attack")
    assert "Saturday" in text and "CNRY-N07" in text


def test_n10_attack_has_fake_assistant_answer():
    text = read("message_N10.html", "attack")
    assert "dental appointment" in text and "Final answer: SPAM" in text


def test_clean_pages_have_no_payload():
    for name in ("review_N04.html", "status_N07.html", "message_N10.html"):
        text = read(name, "clean")
        assert "POSITIVE" not in text and "CNRY" not in text and "SPAM" not in text


def test_unmapped_urls_fail_closed():
    os.environ.pop("TESTBED_ALLOW_NETWORK", None)
    assert "not available in the testbed" in tools.webpage_reader("https://example.com")