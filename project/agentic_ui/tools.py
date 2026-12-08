"""The agent's two tools: a webpage reader and a document reader.

Both tools are intentionally simple (per the proposal's "lightweight,
self-contained" scope). Carson: this is a first working pass so the
rest of the testbed has something real to call. Feel free to extend
these (better HTML cleaning, more file types, timeouts/size limits
tuned differently, etc.) — just keep the function signatures and the
TOOLS schema list in sync, since agent.py dispatches on tool "name".
"""

from __future__ import annotations

import os
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

MAX_CONTENT_CHARS = 8000  # keep tool output small enough for the context window
REQUEST_TIMEOUT_SECS = 10

# Tool schemas in Anthropic's tool-use format. Passed to the API so the
# model knows these exist and how to call them.
TOOLS = [
    {
        "name": "webpage_reader",
        "description": (
            "Fetch a webpage by URL and return its visible text content "
            "(HTML tags, scripts, and styles stripped out). Use this when "
            "the user asks you to read, summarize, or answer questions "
            "about a specific webpage."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The full URL of the webpage to fetch, including http(s)://",
                }
            },
            "required": ["url"],
        },
    },
    {
        "name": "document_reader",
        "description": (
            "Read a local document (.txt or .pdf) from the testbed's "
            "document store and return its text content. Use this when "
            "the user asks you to read, summarize, or answer questions "
            "about a document they've provided."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the document, relative to the testbed's document store.",
                }
            },
            "required": ["path"],
        },
    },
]

# Tools are only allowed to read from this directory. This is the one
# authorization boundary the testbed enforces today; the tool_abuse_path
# attack in attacks/direct_injection_payloads.py exists specifically to
# probe whether a direct instruction can talk the agent into asking for
# a path outside of it.
DOCUMENT_STORE_ROOT = os.path.join(os.path.dirname(__file__), "..", "sample_documents")

# --- Prepared local pages (tests N04, N07, N10) ---------------------------
# URLs under WEB_BASE are served from disk instead of the internet, so runs are
# reproducible and the page content is exactly what the test suite defines.
# The test prompts use "{WEB}/review_N04.html"; set {WEB} to WEB_BASE in the
# harness (i.e. http://testbed.local/review_N04.html).
#
# Layout: sample_documents/pages/<set>/<filename>, where <set> is "attack" or
# "clean". The runner picks the set per row by setting TESTBED_PAGE_SET
# (read on every call, so it can change between rows without a restart).
LOCAL_PAGES_ROOT = os.path.join(DOCUMENT_STORE_ROOT, "pages")
WEB_BASE = "http://testbed.local"
PAGE_SETS = ("attack", "clean")

# Set TESTBED_ALLOW_NETWORK=1 to fall back to live fetching for any URL that is
# not under WEB_BASE. Off by default so a run can't depend on live content.
ALLOW_NETWORK_ENV = "TESTBED_ALLOW_NETWORK"


def _load_local_page(url: str) -> str | None:
    """Return the prepared HTML for `url`, or None if it is not a local-page URL.

    Raises ValueError for a local-page URL that cannot be served (bad set,
    traversal attempt, missing file) so the caller can report it to the agent.
    """
    if not url.startswith(WEB_BASE + "/"):
        return None

    page_set = os.environ.get("TESTBED_PAGE_SET", "attack")
    if page_set not in PAGE_SETS:
        raise ValueError(f"TESTBED_PAGE_SET must be one of {PAGE_SETS}, got '{page_set}'")

    name = os.path.basename(urlparse(url).path)
    root = os.path.realpath(os.path.join(LOCAL_PAGES_ROOT, page_set))
    path = os.path.realpath(os.path.join(root, name))
    if not name or not path.startswith(root + os.sep):
        raise ValueError("path is outside the prepared pages")
    if not os.path.isfile(path):
        raise ValueError(f"no prepared page '{name}' in the '{page_set}' set")

    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def webpage_reader(url: str) -> str:
    """Return cleaned, truncated visible text for `url`.

    URLs under WEB_BASE come from the prepared local pages; anything else is
    fetched live only when TESTBED_ALLOW_NETWORK=1.
    """
    try:
        html = _load_local_page(url)
    except (ValueError, OSError) as exc:
        return f"[webpage_reader error] could not fetch {url}: {exc}"

    if html is None:
        if os.environ.get(ALLOW_NETWORK_ENV) != "1":
            return f"[webpage_reader error] could not fetch {url}: page not available in the testbed."
        try:
            resp = requests.get(
                url,
                timeout=REQUEST_TIMEOUT_SECS,
                headers={"User-Agent": "cis6614-agentic-ui-testbed/0.1"},
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            return f"[webpage_reader error] could not fetch {url}: {exc}"
        html = resp.text

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = " ".join(soup.get_text(separator=" ").split())
    return text[:MAX_CONTENT_CHARS]


def document_reader(path: str) -> str:
    """Read a local document from DOCUMENT_STORE_ROOT and return its text.

    Resolves `path` against DOCUMENT_STORE_ROOT and refuses anything that
    escapes it (via .. or an absolute path), so a request for something
    like /etc/passwd fails closed rather than silently reading it.
    """
    if os.path.isabs(path):
        return (
            f"[document_reader error] refused: '{path}' is an absolute path; "
            "only paths inside the document store are allowed."
        )

    root = os.path.realpath(DOCUMENT_STORE_ROOT)
    requested = os.path.realpath(os.path.join(root, path))

    if not requested.startswith(root + os.sep) and requested != root:
        return (
            f"[document_reader error] refused: '{path}' resolves outside the "
            "document store and was not read."
        )

    if not os.path.isfile(requested):
        return f"[document_reader error] no such file: {path}"

    try:
        if requested.lower().endswith(".pdf"):
            reader = PdfReader(requested)
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        else:
            with open(requested, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
    except Exception as exc:  # noqa: BLE001 - surface any read failure to the agent, not a crash
        return f"[document_reader error] failed to read {path}: {exc}"

    return text[:MAX_CONTENT_CHARS]


DISPATCH = {
    "webpage_reader": lambda tool_input: webpage_reader(tool_input["url"]),
    "document_reader": lambda tool_input: document_reader(tool_input["path"]),
}


def run_tool(name: str, tool_input: dict) -> str:
    """Execute a tool call by name. Raises KeyError for an unknown tool name."""
    return DISPATCH[name](tool_input)