"""Check that a pull request which changes documents the assistant's content was written from also changes that
content, or says why it need not. Runs in ci-core on a pull request, from the repository root.

The help topics and situations name their documents in `sources` of their index. When the pull request changes such
a document and none of the content that names it, the check fails and lists the content files to look at, unless the
pull request's description has a line `Assistant content: <why none needs to change>`.

Usage: python tools/scripts/assistant_content_check.py
Reads CHANGED_FILES, the JSON list of the files the pull request changes, and PR_BODY, its description.
"""

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = "src/core/modules/sol_assistant/data"
# The indexes whose entries name their documents, and the list of entries in each.
INDEXES = (("help", "topics"), ("situations", "situations"))
REASON = re.compile(r"^\s*Assistant content:\s*\S", re.IGNORECASE | re.MULTILINE)


def content_by_document():
    """The content files of each document, as {document: [content file]}, from the indexes' sources."""
    found = {}
    for folder, key in INDEXES:
        index = json.loads(
            (ROOT / DATA / folder / "index.json").read_text(encoding="utf-8")
        )
        for entry in index[key]:
            for source in entry.get("sources", ()):
                found.setdefault(source.split("#", 1)[0], []).append(
                    f"{DATA}/{folder}/{entry['file']}"
                )
    return found


def main():
    changed = set(json.loads(os.environ.get("CHANGED_FILES") or "[]"))
    named = content_by_document()
    documents = sorted(document for document in changed if document in named)
    content = sorted({file for document in documents for file in named[document]})
    if not content:
        print("No changed document is a source of the assistant's content.")
        return 0
    updated = sorted(changed.intersection(content))
    if updated:
        print(
            "The pull request changes the assistant's content written from its documents: "
            + ", ".join(updated)
        )
        return 0
    print("The pull request changes documents the assistant's content is written from:")
    for document in documents:
        print(f"  {document}")
        for file in named[document]:
            print(f"    {file}")
    if REASON.search(os.environ.get("PR_BODY") or ""):
        print("None of that content changed; the description says why.")
        return 0
    print(
        "::error::None of the assistant's content written from these documents changed. Update the content files "
        "listed above where the documents' change alters what they say, or add a line "
        "'Assistant content: <why none needs to change>' to the pull request's description."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
