#!/usr/bin/env python3
"""Nightdrive's MCP server as the Hub's machine runs it for Ask Claude while the user's computer is off (#4399, #4420):
server.py's protocol with only Tasks, Notes, Inbox and Podcasts, at the fixed level hub_profile.py gives, without a desktop.

    HOME=<the synced copy's home> python3 config/mcp/hub.py

HOME is the folder that holds the copy of the user's Tasks, Notes, Inbox and Podcasts synced from the Hub (#4421 sets it up):
the tools' commands read and write there as on a computer. Python 3.9 is enough (EL9). Nothing here opens a window or
sends a notification, and only Podcasts reaches the network (hub_profile.py); a change goes in the log, and Claude undoes it with undo_change.
"""

import os
import sys
from pathlib import Path

# Before anything reads Access: registry.py and access.py, and the commands the tools run, see the Hub's level
os.environ["NIGHTDRIVE_MCP_HUB"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent))

import server  # noqa: E402  (after the path above)
from registry import Registry  # noqa: E402

INSTRUCTIONS = """\
These are the tools of Nightdrive, the desktop of the person you are talking to, as its Hub runs them while their \
computer is off: their Tasks, Notes, Inbox and Podcasts, as last synced to the Hub. Mail, Deck, the calendar, devices, the \
screen and the web need the computer and aren't here; say so when asked for them, and that it works once the \
computer is on. You can read and change these, but not delete anything. Podcasts play on their phone: \
put an episode in Up Next, as nothing plays here. Every change is logged: \
recent_changes lists them and undo_change undoes one, which is how the user undoes what you did here, so say what \
you changed. Secrets (codes, login links, card numbers) are hidden from you."""


class HubServer(server.Server):
    def initialize(self, params):
        result = super().initialize(params)
        result["instructions"] = INSTRUCTIONS
        return result

    # server.Server's table holds its own functions: this one takes initialize's place there
    METHODS = {**server.Server.METHODS, "initialize": initialize}


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        HubServer(Registry()).serve(sys.stdin, sys.stdout)
    except (KeyboardInterrupt, BrokenPipeError):
        pass


if __name__ == "__main__":
    main()
