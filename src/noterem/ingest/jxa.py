"""Fallback extractor: Notes.app via osascript (JXA). Slower, but needs no Full Disk Access."""
from __future__ import annotations

import html
import json
import re
import subprocess
from datetime import datetime
from typing import Callable, Iterator

from noterem.store.db import Note, hash_note

SCRIPT = """
const app = Application('Notes');
const out = app.notes().map(n => ({
  id: n.id(), name: n.name(), body: n.body(),
  folder: (() => { try { return n.container().name(); } catch (e) { return ''; } })(),
  created: n.creationDate().toISOString(), modified: n.modificationDate().toISOString(),
  locked: n.passwordProtected()
}));
JSON.stringify(out);
"""


def html_to_text(s: str) -> str:
    s = re.sub(r"<(br|/div|/p|/li|/h[1-6])\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def read_notes_jxa(run: Callable = subprocess.run) -> Iterator[Note]:
    r = run(["osascript", "-l", "JavaScript", "-e", SCRIPT], capture_output=True, text=True, check=True)
    for d in json.loads(r.stdout):
        if d.get("locked"):
            continue
        body = html_to_text(d["body"])
        title = d["name"] or ""
        yield Note(d["id"], title, d.get("folder", ""),
                   datetime.fromisoformat(d["created"].replace("Z", "+00:00")),
                   datetime.fromisoformat(d["modified"].replace("Z", "+00:00")),
                   body, hash_note(title, body))
