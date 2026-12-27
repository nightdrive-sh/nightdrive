#!/usr/bin/python3 -I
"""What a rule does when it fires (Dashboard #3747 › Säännöt, #3752), and the runner that does it.

An action is one of
  {"type": "notify", "title": "Matti replied", "body": "{subject}", "icon": "lucide:mail", "urgency": "normal",
   "actions": [{"label": "Open", "run": ["nightdrive", "mail", "{thread}"]}]}   buttons: their command runs on a click
   "phone": true: on the phone too, as a plain notification (phone_notify.py, #6165)
  {"type": "remind", "text": "Take the laundry out", "note": "…"}      the Remind banner (quickshell/RemindToast.qml)
  {"type": "claude", "text": "Summarise Matti's mail", "to": "SESSION"} a message to a Claude session, or a new one
                                                                       (schedule_claude.deliver, as schedule sends one)
  {"type": "run", "argv": ["backup", "--now"]}                         a command, without a shell; the signal is in
                                                                       NIGHTDRIVE_SIGNAL as JSON
  {"type": "tool", "tool": "deck_play_album", "args": {…}}             one of Nightdrive's tools for Claude (an
                                                                       mcp.json's), run as its own command, without
                                                                       Claude (Jari 27.11., log 7201)
  {"type": "alarm", "text": "Matti replied", "title": "…"}             a big card on the main display and a sound
                                                                       until acknowledged, through Do not disturb;
                                                                       the broker's (alarms.py)
  {"type": "hold", "text": "Phone on the charger"}                     a request's only (sleep.request…): its card
                                                                       with Continue / Cancel before it happens; the
                                                                       broker's, not the runner's (holds.py)
Text and argv may name the signal's fields, {from}, {device.name}, {@key} (rules_match.field_of): fill() puts the values
in, never through a shell.

The broker never waits for an action. A rule of notify actions alone, kept nowhere (no once, no expiry), is sent from
the broker with notify-send; any other is run here, in a unit of its own (systemd-run), so a long command, or one that
waits for the unlock, outlives a restart of the bus. remind, claude and run wait for the screen to be unlocked, as
schedule's lines do (nothing runs behind the lock); notify and tool don't (the lights go down as you come in, before
you have unlocked). A once rule, and an expired one, is taken out of the file here before its actions run (#4687), as
a row is claimed: a restart of the bus while they wait (an unlock, a notification's button) would read it from the
file again and fire it twice. Whichever runner removed it acts; one that finds it gone does nothing.
A row's rule (rules_rows.py: schedule, remind, a mail watch) is claimed instead, after the unlock and before it acts
(its expiry too), so it acts once whoever else starts it; a `run` action gets that rule in NIGHTDRIVE_RULE (`schedule fire` runs the row in it).

  actions.py      the runner: the job ({rule, signal, why: fired | expired}) in $NIGHTDRIVE_RULE_JOB
"""
import json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.realpath(os.path.join(HERE, "../.."))
SCRIPTS = os.path.join(REPO, "config/hypr/scripts")
MCP = os.path.join(REPO, "config/mcp")
sys.path.insert(0, HERE)
import phone_notify  # noqa: E402
from fill import fill, present  # noqa: E402

NOTIFY_LOOK = ("app", "tag", "desktop_entry", "glyph")    # how a source's notification looked before the bus (catalog.py)
TYPES = {"notify": ({"title"}, {"body", "icon", "urgency", "actions", "clear", "phone", *NOTIFY_LOOK}), "remind": ({"text"}, {"note"}),
         "claude": ({"text"}, {"to"}), "run": ({"argv"}, set()), "tool": ({"tool"}, {"args"}),
         "hold": ({"text"}, set()), "alarm": ({"text"}, {"title"})}
WAITS_FOR_UNLOCK = ("remind", "claude", "run")
URGENCY = ("low", "normal", "critical")
TEXT_MAX = 2000
TEXTS = ("title", "body", "text", "note", "to", "icon", *NOTIFY_LOOK)
ICON = "lucide:zap"
APP = "Nightdrive"
UNLOCK_POLL = float(os.environ.get("NIGHTDRIVE_RULES_POLL") or 3)   # s between looks at the lock while it waits
UNLOCK_MAX = 24 * 3600       # a rule's action that waited this long for the unlock gives up, and says so; a row's never does
# The tests' buses set it to `true`: a test's rule must not put notifications on the desktop it runs on
NOTIFY_SEND = os.environ.get("NIGHTDRIVE_RULES_NOTIFY") or "notify-send"


def problems(a, tools=None):
    """What is wrong with one action, as texts. tools (registry's, by name) checks a tool action's arguments."""
    if not isinstance(a, dict) or not isinstance(a.get("type"), str) or a["type"] not in TYPES:
        return [f"an action's type is one of {', '.join(TYPES)}"]
    t = a["type"]
    needed, optional = TYPES[t]
    out = [f"{t}: unknown key {k!r}" for k in sorted(set(a) - needed - optional - {"type"})]
    out += [f"{t} needs {k}" for k in sorted(needed - set(a))]
    for k in TEXTS:
        if k in a and (not isinstance(a[k], str) or not (a[k].strip() or k == "note") or len(a[k]) > TEXT_MAX):
            out.append(f"{t}: {k} is text, at most {TEXT_MAX} characters")
    if a.get("urgency", "normal") not in URGENCY:
        out.append(f"notify: urgency {' / '.join(URGENCY)}")
    if not isinstance(a.get("phone", False), bool):
        out.append("notify: phone is true or false")
    if t == "notify" and ("actions" in a or "clear" in a):
        import catalog
        out += catalog.notify_problems({"title": "-", **{k: a[k] for k in ("actions", "clear") if k in a}}, "event", False)
    if t == "run" and not (isinstance(a.get("argv"), list) and a["argv"]
                           and all(isinstance(x, str) and x for x in a["argv"])):
        out.append("run: argv is a list of words, the command first (no shell)")
    if t == "tool":
        if not isinstance(a.get("args", {}), dict):
            out.append("tool: args is an object, the tool's arguments")
        elif tools is not None:
            out += tool_problems(a, tools)
    return out


def any_text(a):
    """The action with "-" for each of its texts and words, so problems() checks its shape but not how long or empty they
    are: for a row's, whose text came from a person or a signal and not from who wrote the rule."""
    def dash(v):
        return "-" if isinstance(v, str) else v

    def dashes(v):
        return [dash(x) for x in v] if isinstance(v, list) else v
    if not isinstance(a, dict):
        return a
    out = {k: dash(v) if k in TEXTS else dashes(v) if k == "argv" else v for k, v in a.items()}
    if isinstance(a.get("actions"), list):
        out["actions"] = [{**b, "run": dashes(b.get("run"))} if isinstance(b, dict) else b for b in a["actions"]]
    return out


def tool_problems(a, tools):
    import run as mcp_run
    tool = tools.get(a.get("tool"))
    if tool is None:
        return [f"tool: no tool {a.get('tool')!r} (an installed plugin's, as Claude has them)"]
    if not tool.spec.get("command"):
        return [f"tool: {tool.name} is the MCP server's own, not a command a rule can run"]
    try:
        mcp_run.check(tool, a.get("args", {}))
        mcp_run.prepare(tool, a.get("args", {}))
    except mcp_run.ToolError as e:
        return [f"tool: {e}"]
    return []


def filled(a, msg):
    """The action with the signal's fields in its text, argv and string arguments."""
    out = dict(a)
    for k in ("title", "body", "text", "note", "icon", "tag"):
        if k in out:
            out[k] = fill(out[k], msg)
    if "argv" in out:
        out["argv"] = [fill(x, msg) for x in out["argv"]]
    if "actions" in out:
        # A button with "if": "field" only when the signal has that field, not empty (Calendar's Join, with a link)
        out["actions"] = [{k: v for k, v in b.items() if k != "if"} | {"run": [fill(x, msg) for x in b["run"]]}
                          for b in out["actions"] if "if" not in b or present(msg, b["if"])]
        # The card's click is the first that has it; another one's is a button here (a failed backup opens its page, and
        # Show the log, the click of the other units, stands beside it)
        clicks = [b for b in out["actions"] if b.get("click")]
        for b in clicks[1:]:
            del b["click"]
    if isinstance(out.get("clear"), dict):
        out["clear"] = {**out["clear"], "match": {k: fill(v, msg) for k, v in (out["clear"].get("match") or {}).items()}}
    if isinstance(out.get("args"), dict):
        out["args"] = {k: fill(v, msg) if isinstance(v, str) else v for k, v in out["args"].items()}
    return out


def named(a, rule):
    """A filled action whose title or text came out empty (a mail without a subject) with the rule's name in its place:
    notify-send shows nothing without a title."""
    row = rule.get("row") if rule.get("app") == "wait" else None     # its own label says "Waiting: …"
    name = (row.get("label") or (row.get("signal") or {}).get("t") if row else rule.get("label")) or rule.get("on") or APP
    return {**a, **{k: name for k in ("title", "text") if k in a and not a[k].strip()}}


def notify_argv(title, body="", icon=None, urgency="normal", pinned=False, buttons=(), look=None, clear=None, cause={}):   # noqa: B006 (only read)
    """notify-send for a rule's notification. x-nightdrive-src marks it as the bus's own, so it never comes back
    as a notification.received signal (#3769): no loop. look: a template's app, tag and desktop_entry (catalog.py),
    so a source's notification keeps its app's name and replaces its own as before. A button with click is the
    click on the card (the action "default"), the others are numbered. x-nightdrive-open is what that click (or Open)
    runs, and x-nightdrive-clear the signal that says it was dealt with: the card's Later keeps both in a quick task,
    which opens the very thing later, as only this runner knew the command (#4490). x-nightdrive-glyph is the Lucide
    icon that quick task gets when the card shows the app's own icon (Mail's, #4518)."""
    look = look or {}
    argv = [NOTIFY_SEND, "-a", look.get("app") or APP, "-i", icon or ICON, "-u", urgency,
            "-h", "string:x-nightdrive-src:signals"]
    if look.get("tag"):
        argv += ["-h", f"string:x-dunst-stack-tag:{look['tag']}"]
    if look.get("desktop_entry"):
        argv += ["-h", f"string:desktop-entry:{look['desktop_entry']}"]
    if look.get("glyph"):
        argv += ["-h", f"string:x-nightdrive-glyph:{look['glyph']}"]
    if pinned:
        argv += ["-h", "boolean:x-nightdrive-pin:true"]
    opens = [b["run"] for b in buttons if b.get("click")] or [b["run"] for b in buttons if b.get("label") == "Open"]
    if opens:
        argv += ["-h", "string:x-nightdrive-open:" + json.dumps(opens[0], ensure_ascii=False)]
    if clear:
        argv += ["-h", "string:x-nightdrive-clear:" + json.dumps(clear, ensure_ascii=False)]
    if cause != {}:     # {}: nothing was filled, the text is its sender's own (None: filled, from what can't be told)
        argv += ["-h", "string:x-nightdrive-cause:" + json.dumps(cause, ensure_ascii=False)]
    if buttons:      # waits for the click: only the runner sends these, never the broker
        argv += ["-w", *[f"--action={button_key(i, b)}={b['label']}" for i, b in enumerate(buttons)]]
    return argv + ["--", title, body]


def button_key(i, b):
    return "default" if b.get("click") else str(i)


def notify_of(a, cause={}):   # noqa: B006 (only read)
    """notify_argv for a filled notify action, cause what it was filled from (cause_of)."""
    return notify_argv(a["title"], a.get("body", ""), a.get("icon"), a.get("urgency", "normal"),
                       buttons=a.get("actions", ()), look={k: a[k] for k in NOTIFY_LOOK if a.get(k)},
                       clear=a.get("clear"), cause=cause)


def cause_of(a, rule, msg):
    """The signal an action's texts are filled from, kept with what they make (a notification, a reminder) so Claude
    sees those only when it may see that signal whole (claude_view.py, #4822), as an alarm keeps its own (alarms.cause).
    {} when nothing was filled: the text is the rule's own, or a row's (a reminder's, a schedule's). A wait's were
    filled as it started, from the signal it keeps (rules_wait.py); one kept without it is None: can't be told. A
    rule's reminder put off by Later is a remind row that keeps its signal (remind_open.py)."""
    import alarms, rules_store, rules_wait   # noqa: F401  rules_store first: it imports rules_wait
    app = rule.get("app")
    if app == "wait":
        return rule["row"].get("signal")
    if app:
        if app != "remind":
            return {}
        # A rule's put off by Later keeps its signal; one kept before signals were (no key) can't be told
        return rule["row"].get("signal", None if str(rule["row"].get("id", "")).startswith("rule-") else {})
    return {} if filled(a, msg) == a else rules_wait.kept_signal(alarms.cause(msg))


def broker_may_send(rule):
    """Whether the broker sends this rule's actions itself (notify-send, no runner): notify alone, nothing to keep."""
    return (all(a["type"] == "notify" and not a.get("actions") for a in rule["do"]) and not rule.get("once")
            and "expires" not in rule)


# --- the runner ------------------------------------------------------------------------------------------------------

def log(text):
    print(text, flush=True)          # the unit's journal


def screen_locked():
    if os.environ.get("NIGHTDRIVE_RULES_LOCK"):   # the tests' lock: up while that file is there
        return os.path.exists(os.environ["NIGHTDRIVE_RULES_LOCK"])
    sys.path.insert(0, SCRIPTS)
    import events
    return events.screen_locked()


def wait_for_unlock(limit=None):
    """True once the screen is unlocked (at once when it is), False when limit seconds passed first. Without a limit for a
    row: nothing else starts it at the unlock, so a runner that gave up after a weekend's lock left it for the next login."""
    start = time.monotonic()
    while screen_locked():
        if limit is not None and time.monotonic() - start > limit:
            return False
        time.sleep(UNLOCK_POLL)
    return True


def remind(a, rule, cause=None):
    """Through remind's one path (remind_open.tell): kept open until Done, then its banner. A Remind row's id is its
    own, so its Later waits with it again; a rule's is rule-ID, so its next firing replaces its open row, and it keeps
    the signal its text came from (cause_of) for Claude's view."""
    sys.path.insert(0, SCRIPTS)
    import remind_open
    row = rule["row"] if rule.get("app") == "remind" else {}
    rid = row["id"] if row else "rule-" + rule["id"]
    remind_open.tell(rid, a["text"], a.get("note", rule.get("label", "")), again=bool(row.get("again")),
                     fallback=lambda text, note: subprocess.run(notify_argv(text, note, "lucide:alarm-clock", pinned=True,
                                                                            cause=cause), capture_output=True),
                     signal=cause, row=row or None)


def claude(a):
    sys.path.insert(0, SCRIPTS)
    import schedule_claude
    code, out = schedule_claude.deliver(a.get("to"), a["text"])
    if code != 0:
        raise RuntimeError(out or f"exit {code}")
    log(out)


def in_service(cgroup="/proc/self/cgroup"):
    """Whether this process is in a systemd service's cgroup, with the user's manager there to make a scope."""
    run = os.environ.get("XDG_RUNTIME_DIR", "")
    if not run or not os.path.exists(os.path.join(run, "systemd/private")):
        return False
    try:
        with open(cgroup) as f:
            return f.read().strip().rsplit("/", 1)[-1].endswith(".service")
    except OSError:
        return False


def own_scope(argv):
    """argv in a scope of its own when the runner is a unit's (systemd-run, as the bus and the fallback start it): a
    unit's end takes its whole cgroup, setsid or not, so a window a command starts (`today`'s qs, a button's Open)
    died with the runner the moment it was done, the notification gone and nothing open (#4456). The scope lives on
    while what it started does. Outside a service unit, or without the user's systemd under $XDG_RUNTIME_DIR (the
    tests' throwaway one, a container), argv as it is."""
    import shutil
    if not in_service() or not shutil.which("systemd-run"):
        return argv
    return ["systemd-run", "--user", "--scope", "--quiet", "--collect", "--", *argv]


def run_argv(a, msg, rule=None):
    env = {**os.environ, "NIGHTDRIVE_SIGNAL": json.dumps(msg, ensure_ascii=False)}
    if rule is not None and rule.get("app"):   # a schedule row's `schedule fire ID`: the row it was handed (rules_rows)
        env["NIGHTDRIVE_RULE"] = json.dumps(rule, ensure_ascii=False)
    local = os.path.expanduser("~/.local/bin")
    if local not in env.get("PATH", "").split(":"):
        env["PATH"] = local + ":" + env.get("PATH", "/usr/bin:/bin")
    p = subprocess.run(own_scope(a["argv"]), env=env, cwd=os.path.expanduser("~"), stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if p.stdout:
        log(p.stdout.rstrip())
    if p.returncode != 0:
        raise RuntimeError(f"{a['argv'][0]} exited with {p.returncode}: " + p.stdout.strip()[-300:])


def tool(a, rule):
    """A tool as the MCP server would run it, with its area's choices in Access, but without Claude or a card: the
    rule was allowed as a whole when it was made. One made by Claude stops working when its area is No for Claude."""
    sys.path.insert(0, MCP)
    import access, registry, run as mcp_run
    tools, _ = registry.all_tools()
    t = tools.get(a["tool"])
    if t is None:
        raise RuntimeError(f"no tool {a['tool']} (its plugin removed or off?)")
    rules = access.load()
    if rule.get("by") == "claude" and rules.decide(t.cls, t.area, t.right) == "no":
        raise RuntimeError(f"{t.name}: Access no longer lets Claude use {t.area}")
    if rule.get("by") == "claude" and not t.spec.get("in_rules", True):
        raise RuntimeError(f"{t.name} asks the user each time: a rule of Claude's doesn't run it")
    t.keep(rules.options(t.area))
    t.options_from = {x: rules.options(x) for x in t.spec.get("options_from", [])}
    args = a.get("args", {})
    mcp_run.check(t, args)
    answer = mcp_run.run(t, args)
    log(f"{t.name}: " + json.dumps(answer, ensure_ascii=False)[:300])


def perform(a, rule, msg, cause={}):   # noqa: B006 (only read)
    t = a["type"]
    if t == "notify":
        # Before the card: with buttons it is waited on. Without a bus it goes nowhere, which is told once the card is up
        # A wait's id is its own each time: the rule it waits for is what the phone's limit counts by (askedpush.py)
        rid = rule["row"]["rule"] if rule.get("app") == "wait" else rule["id"]
        lost = a.get("phone") and not phone_notify.send(a["title"], a.get("body", ""), "rule", rid)
        p = subprocess.run(notify_of(a, cause), capture_output=True, text=True)
        key = p.stdout.strip()
        pressed = [b for i, b in enumerate(a.get("actions", ())) if button_key(i, b) == key]
        if pressed:
            run_argv({"argv": pressed[0]["run"]}, msg)
        if lost:
            raise RuntimeError("the signal bus didn't take it to the phone")
    elif t == "remind":
        remind(a, rule, cause)
    elif t == "claude":
        claude(a)
    elif t == "run":
        run_argv(a, msg, rule)
    elif t == "tool":
        tool(a, rule)
    elif t == "alarm":
        # The broker raises alarms itself (alarms.py): here only without one, as a critical notification
        subprocess.run(notify_argv(a.get("title") or rule.get("label") or "Alarm", a["text"], "lucide:siren",
                                   "critical", pinned=True, cause=cause), capture_output=True)
    # hold: the broker held the request already (holds.py); nothing to do here


def main():
    job = json.loads(os.environ.get("NIGHTDRIVE_RULE_JOB", "{}"))
    return run_job(job["rule"], job.get("signal", {}), job.get("why", "fired"))


def take_row(rule, todo):
    """A row's rule (rules_rows.py: schedule, remind, Mail's watches): its own once and only once. Waits for the unlock
    with the row marked, then claims it; None when another runner, a restore or a cancel had it first. A watch's
    expiry is claimed too, so of its waking and its time-out only one ever acts."""
    import rules_rows
    waits = any(a["type"] in WAITS_FOR_UNLOCK for a in todo)
    row = rules_rows.take(rule["app"], rule["row"]["id"], waits=waits)
    if row is None:
        log(f"rule {rule['id']}: taken already, or cancelled")
        return None
    return {**rule, "row": row}


def run_job(rule, msg, why="fired"):
    """The rule's actions (or on_expire's) one by one → the exit code. The runner's main, and timer_fire.py's when no
    bus took its timer.fired."""
    import rules_store
    row = bool(rule.get("app"))
    todo = rule.get("on_expire", []) if why == "expired" else rule["do"]
    if row:
        rule = take_row(rule, todo)
        if rule is None:
            return 0
    elif rule.get("once") or why == "expired":
        try:
            if not rules_store.remove(rule["id"], why=why):
                log(f"rule {rule['id']}: removed already (another runner, or the user)")
                return 0
        except Exception as e:      # a full disk, an unwritable file: its actions still run, as before #4687
            log(f"rule {rule['id']}: couldn't take it out of the file: {e!r}")
    label = rule.get("label") or rule["on"]
    failed = []
    for a in todo:
        cause = cause_of(a, rule, msg)
        a = named(a if row else filled(a, msg), rule)   # a row's text is the user's own: {braces} in a reminder stay as typed
        if a["type"] in WAITS_FOR_UNLOCK and not row and not wait_for_unlock(UNLOCK_MAX):
            failed.append(f"{a['type']}: the screen stayed locked")
            continue
        try:
            perform(a, rule, msg, cause)
            log(f"rule {rule['id']} ({label}): {a['type']} done")
        except Exception as e:      # one action's failure doesn't stop the rest
            failed.append(f"{a['type']}: {e}")
            log(f"rule {rule['id']} ({label}): {a['type']} failed: {e}")
    if failed:
        subprocess.run(notify_argv("A rule failed: " + label, "\n".join(failed)[:TEXT_MAX] +
                                   f"\njournalctl --user -u 'nightdrive-rule-{rule['id']}*'", "lucide:zap-off",
                                   pinned=True), capture_output=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
