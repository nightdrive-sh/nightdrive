"""Claude's follow-ups (#5540, `followup`) as `schedule` sees them: listed among its rows (kind followup), and its
show, run, cancel and uncancel handed to `followup` for their ids. Imported by `schedule`."""
import importlib.machinery, importlib.util, json, os, subprocess

HERE = os.path.dirname(os.path.realpath(__file__))
FOLLOWUP = os.path.join(HERE, "followup")


def module():
    loader = importlib.machinery.SourceFileLoader("followup", FOLLOWUP)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("followup", loader))
    loader.exec_module(mod)
    return mod


def rows(now):
    """The waiting follow-ups, as schedule list --json's rows."""
    f = module()
    with f.rows() as fs:
        return [f.public(r, now) for r in fs]


def owns(cmd, rid):
    """Whether ID is a follow-up's: a waiting one, or for uncancel a cancelled one."""
    f = module()
    with (f.cancelled() if cmd == "uncancel" else f.rows()) as fs:
        return any(r["id"] == rid for r in fs)


def hand_over(cmd, rid, as_json):
    """Its own command in this one's place: what it prints and its exit are the user's answer."""
    os.execv(FOLLOWUP, [FOLLOWUP, cmd, rid, *(["--json"] if as_json else [])])


def cancel_all():
    """`schedule cancel all` takes the follow-ups too → their rows as cancelled."""
    p = subprocess.run([FOLLOWUP, "cancel", "all", "--json"], capture_output=True, text=True)
    try:
        return json.loads(p.stdout).get("cancelled", [])
    except ValueError:
        return []
