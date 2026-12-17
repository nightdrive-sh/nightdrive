"""The whole Tasks window (app/shell.qml) for a test to run offscreen (reads_test.py, drag_test.py): a copy of links under
the test's own folder, with QML of the test's put in shell.qml's scope, so its ids are at hand, and a cli.py of its own."""

from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent / "app"
REPO = HERE.parents[2]

# The big preview is a layer over the screen, which offscreen has none of
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"


def window(tmp, driver, cli, imports=""):
    """The app's folder for `qs -p`. driver: shell.qml's last lines, its closing brace among them."""
    app, lib = tmp / "plugins/tasks/app", tmp / "plugins/tasks/lib"
    app.mkdir(parents=True)
    lib.mkdir()
    (tmp / "config").symlink_to(REPO / "config")
    for f in APP.iterdir():
        if f.name not in ("shell.qml", "kit"):
            (app / f.name).symlink_to(f.resolve())
    (app / "kit").mkdir()
    for f in (APP / "kit").resolve().iterdir():
        if f.name != "AppImagePreview.qml":
            (app / "kit" / f.name).symlink_to(f)
    (app / "kit/AppImagePreview.qml").write_text(PREVIEW)
    shell = (APP / "shell.qml").read_text().rstrip()
    assert shell.endswith("}")
    # AppReload watches the files for a change: none comes here
    (app / "shell.qml").write_text(imports + shell[:-1].replace("    AppReload {}\n", "") + driver)
    for f in HERE.iterdir():
        if f.name != "cli.py":
            (lib / f.name).symlink_to(f)
    (lib / "cli.py").write_text(cli)
    return app
