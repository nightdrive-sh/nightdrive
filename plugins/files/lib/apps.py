#!/usr/bin/env python3
"""The apps that can open a file, for Files' Open with (O, app/OpenWith.qml).

  apps.py list FILE...                     JSON: the first file's type, its default app and the apps to offer
  apps.py open APP.desktop [--default] FILE...
                                           open the files in APP; --default makes it the type's default first
  apps.py --args-from - ...                the arguments from stdin instead, as cli.py takes them (OpenWith.qml)
  apps.py --wire ...                       the arguments in argv as Format.wire writes them (list: #4895)

The list is GIO's (the same the desktop's "Open with" dialogs show): the default first, then the apps recommended for
the type, then the rest that say they open it ("type"), and after them every other app the launcher shows ("other"):
a type no app claims (a script, a log with no ending) still opens in an editor picked by name. Files itself stays out.
The default is written by GIO to ~/.config/mimeapps.list for this one type, as Settings › Default apps does for a kind
(hypr/scripts/default-apps); the files open through gtk-launch, as the launcher starts apps.

Thousands of marked files are refused with a word rather than started: their paths in gtk-launch's argv would pass
ARG_MAX and nothing would open, and an app whose Exec takes one file (%f, %u) is started once for each (#4868).
"""
import json, os, re, subprocess, sys
from urllib.parse import unquote_to_bytes

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio
try:                                         # GLib 2.86 moved it; Gio's name still works there, with a warning
    gi.require_version("GioUnix", "2.0")
    from gi.repository import GioUnix
    DesktopAppInfo = GioUnix.DesktopAppInfo
except (ImportError, ValueError):
    DesktopAppInfo = Gio.DesktopAppInfo

# hypr/scripts in this checkout: fitting_app.py, the file's type as Files' open and xdg-open's no-app see it
SCRIPTS = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config/hypr/scripts"))
sys.path.insert(0, SCRIPTS)
import fitting_app  # noqa: E402

ONE_EACH_MAX = 20                           # files for an app started once a file: as many windows
SELF = "nightdrive-files.desktop"           # Files' own entry (share/files.desktop): not an app to open a file in


def content_type(path):
    """The file's type as fitting_app.py sees it (Files' open and no-app share it): by its content, an empty file's by
    its name (#4325), so a new .txt lists the editors; a folder is inode/directory."""
    return fitting_app.content_type(path)


def row(app, kind, default_id):
    icon = app.get_icon()
    name = ""
    if isinstance(icon, Gio.ThemedIcon):
        names = icon.get_names()
        name = names[0] if names else ""
    elif isinstance(icon, Gio.FileIcon):
        name = icon.get_file().get_path() or ""
    return {"id": app.get_id(), "name": app.get_display_name() or app.get_name(), "icon": name, "kind": kind,
            "default": app.get_id() == default_id}


def offer(ctype):
    """The type, its description, its default app's id and the apps to offer, in the order the menu shows them."""
    default = Gio.AppInfo.get_default_for_type(ctype, False)
    default_id = default.get_id() if default else ""
    seen, rows = {SELF}, []

    def add(app, kind):
        aid = app.get_id() if app else None
        if not aid or aid in seen or not app.should_show():
            return
        seen.add(aid)
        rows.append(row(app, kind, default_id))

    add(default, "type")
    for a in Gio.AppInfo.get_recommended_for_type(ctype):
        add(a, "type")
    by_name = lambda a: (a.get_display_name() or "").lower()
    for a in sorted(Gio.AppInfo.get_all_for_type(ctype), key=by_name):
        add(a, "type")
    everything = sorted(Gio.AppInfo.get_all(), key=by_name)
    # Editors register few types (VS Code none but its workspaces), so a text file offers them by their category too,
    # as Settings › Default apps does for its code and text kinds
    if Gio.content_type_is_a(ctype, "text/plain"):
        for a in everything:
            cats = (a.get_categories() or "").split(";") if hasattr(a, "get_categories") else []
            if "TextEditor" in cats or "IDE" in cats:
                add(a, "type")
    for a in everything:
        add(a, "other")
    return {"type": ctype, "description": Gio.content_type_get_description(ctype), "default": default_id, "apps": rows}


def open_with(app_id, files, make_default=False):
    app = DesktopAppInfo.new(app_id)
    if app is None:
        sys.exit(f"No app {app_id}")
    paths = [os.path.abspath(f) for f in files]
    why = too_many(app, paths)
    if why:
        sys.exit(why)
    if make_default:
        app.set_as_default_for_type(content_type(files[0]))
    # gtk-launch takes the entry's full name: an id that itself ends in .desktop (org.telegram.desktop) is otherwise not
    # found (hypr/scripts/focus-app). The paths go as they are: it turns them into what the app's Exec asks for.
    # In a session of its own, so the app outlives Files' helper process; its failure is told (Files says it).
    try:
        r = subprocess.run(["gtk-launch", app_id] + paths, start_new_session=True, stderr=subprocess.PIPE, text=True)
    except OSError as e:
        sys.exit(f"Couldn't open {app.get_name()}: {e.strerror}")
    if r.returncode:
        sys.exit(r.stderr.strip().splitlines()[-1:][0] if r.stderr.strip() else f"{app.get_name()} didn't open")


def too_many(app, paths):
    """Why these files can't go to the app at once, or "" when they can"""
    name, n = app.get_name(), len(paths)
    # Exec's %F and %U take every file; %f, %u (or none) start the app once a file
    if n > ONE_EACH_MAX and not re.search(r"%[FU]", app.get_commandline() or ""):
        return f"{name} opens a window for each file: pick at most {ONE_EACH_MAX} for it"
    # Half of ARG_MAX: the environment and the app's own Exec words take their share of it
    size = sum(len(os.fsencode(p)) + 1 for p in paths)
    if size > os.sysconf("SC_ARG_MAX") // 2:
        return f"Too many files to open in {name} at once ({n}): pick fewer"
    return ""


def args_from(stream):
    """The arguments as OpenWith.qml writes them, as cli.args_from reads Ops.qml's: UTF-8, separated by NUL, "%XX" a
    byte (Format.wire)"""
    data = stream.read()
    return [os.fsdecode(unquote_to_bytes(b)) for b in data.split(b"\0")] if data else []


def main(args):
    if args[:2] == ["--args-from", "-"]:
        args = args_from(sys.stdin.buffer) + args[2:]
    elif args[:1] == ["--wire"]:
        args = [os.fsdecode(unquote_to_bytes(a)) for a in args[1:]]
    if len(args) >= 2 and args[0] == "list":
        print(json.dumps(offer(content_type(args[1]))))
    elif len(args) >= 3 and args[0] == "open":
        rest = args[2:]
        make_default = "--default" in rest
        files = [a for a in rest if a != "--default"]
        if not files:
            sys.exit(__doc__)
        open_with(args[1], files, make_default)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
