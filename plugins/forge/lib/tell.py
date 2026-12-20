"""What the watch tells (#4470): signals on Nightdrive's bus (../signals.json), whose done and failed show a notification,
and a message in Inbox with the picture when nobody is at the computer. Nothing here fails the watch.

The signals go through `signals emit`, which finds the bus only through XDG_RUNTIME_DIR (#3816)."""
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile

from words import copies_text, duration

ROOT = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..")
SIGNALS = os.path.join(ROOT, "config", "hypr", "scripts", "signals")
NIGHTDRIVE = os.path.join(ROOT, "bin", "nightdrive")
PRESENCE = os.path.join(ROOT, "config", "companion", "lib", "presence.py")


def run(argv):
    try:
        return subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        print("forge: %s: %s" % (os.path.basename(argv[0]), e), flush=True)


def signal(topic, data):
    """An event. With no bus the notification of one that has one shows anyway (--or-notify)."""
    run([SIGNALS, "emit", topic, "--json", json.dumps(data, ensure_ascii=False), "--src", "forge", "-q", "--or-notify"])


def state(data):
    run([SIGNALS, "emit", "forge.printer.state", "--json", json.dumps(data, ensure_ascii=False), "--src", "forge", "-q",
         "--state"])


def alarm(title, text):
    """An alarm (Claude's watch found a ruined print, guard.py): a card and a sound until acknowledged, through Do not
    disturb. Without the bus `nightdrive alarm` shows a critical notification instead."""
    run([NIGHTDRIVE, "alarm", "--title", title, "--", text])     # Claude's words or a name may begin with "-"


def away():
    """Nobody at the computer, as Companion sees it: the screen locked, or no input for 5 minutes."""
    spec = importlib.util.spec_from_file_location("nightdrive_presence", PRESENCE)
    presence = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(presence)
    return bool(presence.detect())


def missed(data):
    """A print that waited for its time and didn't begin (wait.py)."""
    signal("forge.print.missed", data)
    if away():
        post([title(data) + " didn't start", "--body", "It was to begin by itself, but %s." % data["message"], "--app", "Forge",
              "--action", "run", "Print it now", "nightforge again " + data["id"]])


def post(args):
    r = run([NIGHTDRIVE, "inbox", "post", *args])
    if r and r.returncode:
        print("forge: inbox: " + r.stderr.strip(), flush=True)


def title(data):
    return data["name"] + (" × %d" % data["copies"] if (data["copies"] or 1) > 1 else "")


def material_label(material):
    """"PLA+" for one of the user's (#5525); its id in capitals when even that fails, as nothing here may"""
    try:
        import materials
        return materials.label(material)
    except Exception:
        return str(material or "?").upper()


def inbox(data, picture):
    """"Pipe hook is ready", its picture and the question, to find on coming back."""
    body = "Printed in %s: %s, %s. Did it come out right?" % (
        duration(data["seconds"]), copies_text(data["copies"] or 1), material_label(data["material"]))
    args = [title(data) + " is ready", "--body", body, "--app", "Forge",
            "--action", "run", "Say how it came out", "nightforge result " + data["id"]]
    # Inbox takes no file of a hidden folder, and the model's picture is in ~/.cache
    with tempfile.TemporaryDirectory(prefix="forge-", dir="/tmp") as tmp:
        if picture and os.path.exists(picture):
            copy = os.path.join(tmp, data["id"] + os.path.splitext(picture)[1])
            shutil.copyfile(picture, copy)
            args += ["--attach", copy]
        post(args)
