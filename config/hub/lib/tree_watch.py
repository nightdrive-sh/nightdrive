"""An inotify watch on a collection's folders, for `nightdrive hub live` (live.py), on the kit's (folderwatch.py): at any
depth, as Notes' folders (#3399) and Inbox's messages (#3513) go. Hidden folders and links are left out, as their rules
leave them out of the collection."""
import os
import sys

# realpath: ~/.config/hub is a link
sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../quickshell/kit"))
import folderwatch  # noqa: E402


class Watcher(folderwatch.Tree):
    """Every folder under the root, added as they come and dropped as they go."""

    def folders(self):
        for d, dirs, _ in os.walk(self.root):
            dirs[:] = [x for x in dirs if not x.startswith(".") and not os.path.islink(os.path.join(d, x))]
            yield d


class FolderWatcher(folderwatch.Tree):
    """The root alone, none of the folders in it: a collection whose files sit among another program's (Rule.flat,
    Snippets' in ~/.config/nightdrive), whose folders' changes are nothing to it."""
