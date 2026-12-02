"""The demo's Notes view (noteview.py): a few made-up notes in a folder of their own, changed there only through the
real `notes` command pointed at it (NOTES_DIR), the computer's ~/Notes untouched."""
import struct
import tempfile
import zlib
from pathlib import Path

import noteview


def picture(w=480, h=180):
    """A PNG of a violet-to-blue band, so a note's ![](…) shows a picture"""
    rows = b"".join(b"\0" + bytes(c for x in range(w) for c in (120 + x * 60 // w, 60 + y * 40 // h, 200 - x * 40 // w))
                    for y in range(h))
    chunk = lambda kind, data: (struct.pack(">I", len(data)) + kind + data +
                                struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


NOTES = {
    "Shopping list.md": "# Shopping list\n\n- [ ] Coffee\n- [x] Oat milk\n- [ ] Winter tyres #car\n",
    "Ideas.md": "# Ideas\n\nA widget for Today on the phone's home screen. #idea\n\nNotes in Companion, read and "
                "written with the computer off.\n",
    "Work/Release 0.7.md": "# Release 0.7\n\nWhat goes in, in order:\n\n1. Companion's Notes\n2. The Inbox\n\n"
                           "![The plan](plan.png)\n\n#work/release\n",
    "Work/Meetings/Monday.md": "# Monday\n\nTalked about the Hub's new home. **Decision:** the user picks it.\n",
    "Recipes/Pulla.md": "# Pulla\n\n500 g flour, 2 eggs, cardamom. Knead for ten minutes.\n",
}


class Demo(noteview.Computer):
    def __init__(self):
        self.dir = tempfile.TemporaryDirectory(prefix="companion-demo-notes-")
        root = Path(self.dir.name)
        for name, text in NOTES.items():
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        (root / "Work/plan.png").write_bytes(picture())
        super().__init__(root)
        # Without the session's runtime folder: the made-up notes' changes send no signal to the user's bus (their
        # rules), and the open Notes window isn't told to look again
        self.env.pop("XDG_RUNTIME_DIR", None)

    def trash(self, body):
        # The demo's notes are its own: gone for good, not into the computer's trash
        p = self.path(str(body.get("id") or ""))
        p.unlink()
        return {"id": str(body.get("id")), "trashed": True}
