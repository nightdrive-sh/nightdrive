#!/usr/bin/env python3
"""What is written to a story's Claude and not sent outlives Story's window (#5048):
`.github/ci/check.py --test plugins/story/app/draft_test.py`."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "config/quickshell/kit"))
import draftapp  # noqa: E402


class StoryDraft(draftapp.Editors, draftapp.Base):
    name = "story"
    fields = '''
            function type(text: string): void { claude.draft = text }
            function read(): string { return JSON.stringify({ ready: store.path !== "", open: claude.draft !== "", text: claude.draft }) }
            function drop(): void { claude.draft = "" }'''

    def make(self):
        self.plugin("story")
        self.probe()
        (self.root / "home/Documents/Stories/A story").mkdir(parents=True)


if __name__ == "__main__":
    unittest.main()
