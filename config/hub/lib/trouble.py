"""An error a sync meets: one file's, which is skipped with its reason while the rest goes on, or everyone's (#4676).

One awkward file (no permission to read it, a name that doesn't fit, a folder where the Hub has a file) used to end the
whole sync, every time, and with it the apps after it. Now such a file goes in Report.skipped, and a change from the Hub
that couldn't be taken in waits in the manifest (Manifest.held) and is tried again on each sync.
"""
import errno

import client as hubclient

# The disk or the process is out of room, not a file in the way: the collection stops where it was, rather than every
# file being fetched only to fail
NO_ROOM = (errno.ENOSPC, errno.EDQUOT, errno.EMFILE, errno.ENFILE)

# The Hub's answer to a read of a file whose content it lost (a disk fault), when it serves the rest (#4681)
DAMAGED = "damaged"
LINK = "a link here, which isn't synced"
NOT_A_FILE = "not a file here"
NOT_UTF8 = "its name isn't UTF-8"


class Outside(hubclient.HubError):
    """A link in the app's folder leads the path out of it: not written there (#4347), and that path's trouble alone."""

    def __init__(self, message):
        super().__init__(200, "outside", message)
        self.message = message


def of_a_file(e):
    """Whether the sync can skip the file that raised e and go on. The Hub out of reach, another Hub and an answer the
    protocol doesn't allow aren't a file's; anything else is, a merge's bug on an odd file too."""
    if isinstance(e, Outside):
        return True
    if isinstance(e, hubclient.HubError) and e.code == DAMAGED:
        return True     # the Hub lost this file's content (its doctor names it): the rest of its files are there
    if isinstance(e, (hubclient.Offline, hubclient.ServerChanged, hubclient.HubError)):
        return False
    return not (isinstance(e, OSError) and e.errno in NO_ROOM)


def why(e):
    """The error in a few words, for the status: "Permission denied"."""
    if isinstance(e, Outside):
        return e.message
    if isinstance(e, OSError):
        return e.strerror or str(e)
    if isinstance(e, (hubclient.Offline, hubclient.ServerChanged, hubclient.HubError)):
        return str(e)
    return "%s: %s" % (type(e).__name__, e)


def show(path):
    """The path as text that can be written and printed: a byte that isn't UTF-8 as \\xe9. "" is the app's folder."""
    try:
        raw = path.encode("utf-8", "surrogateescape")
    except UnicodeEncodeError:      # a surrogate that stands for no byte: only a broken Hub's path has one
        raw = path.encode("utf-8", "backslashreplace")
    return raw.decode("utf-8", "backslashreplace") or "its folder"
