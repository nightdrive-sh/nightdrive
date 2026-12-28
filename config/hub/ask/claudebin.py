"""Which Claude Code the Ask service runs (#6180): the newest one in the user's ~/.local/share/claude/versions.

The unit gives that folder, not ~/.local/bin/claude: that is a symlink to one version in it, and binding a file in the
sandbox's empty home needs systemd to make a file there to mount on, which SELinux (EL9, Enforcing) doesn't let it do
(226/NAMESPACE). A folder it may. The folder is looked at on every run, so an update of Claude Code there is taken by
the next request, with the unit as it was. The link can't be seen from the sandbox, so going back to an older version
there is followed only once the newer one's file is removed.
"""
import os
import re
import threading
from pathlib import Path

# Its installer writes a version beside its place first (another name), so a half-copied one never matches
VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)(-[\w.]+)?$")


def newest(versions):
    """The path of the newest version in the folder that can be run, or None."""
    found = []
    for name in os.listdir(str(versions)):
        m = VERSION.match(name)
        path = Path(versions) / name
        # An update that broke off (a full disk) can leave an empty file under the version's own name
        if m and path.is_file() and path.stat().st_size and os.access(str(path), os.X_OK):
            found.append((tuple(int(n) for n in m.groups()[:3]), not m.group(4), m.group(4) or "", path))
    return max(found)[-1] if found else None


def current(claude, home):
    """The Claude Code to run: `claude` itself when it is a program; for a folder of versions, a link to the newest at
    ~/.local/bin/claude in the service's own home, as Podcasts' search finds it by its name in PATH. Raises OSError when
    there is none."""
    if not os.path.isdir(str(claude)):
        return str(claude)
    path = newest(claude)
    if path is None:
        raise FileNotFoundError("no version of it in %s" % claude)
    link = Path(home) / ".local/bin/claude"
    if not link.is_symlink() or os.readlink(str(link)) != str(path):
        link.parent.mkdir(parents=True, exist_ok=True)
        tmp = link.with_name("claude.%d-%d" % (os.getpid(), threading.get_ident()))
        os.symlink(str(path), str(tmp))
        os.replace(str(tmp), str(link))
    return str(link)
