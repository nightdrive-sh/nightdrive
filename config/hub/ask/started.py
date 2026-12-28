"""Whether the Ask service came up on the Hub's machine after `ask on`, and if not, why (#6180): what systemd says of it
and the last lines of its log, read there without sudo (its user is in wheel, whom the journal lets read)."""
import remote

# systemd's own exit codes for a service it couldn't start (systemd.exec(5)), the ones this unit can meet
STEPS = {"200": "its home folder isn't there", "203": "its Python couldn't be run",
         "217": "its user isn't there", "226": "systemd couldn't set up its sandbox (226/NAMESPACE)",
         "243": "its token couldn't be decrypted (243/CREDENTIALS): run this again with --new-token"}
# systemd's lines around a failure, which say only that there was one
AROUND = ("Main process exited", "Failed with result", "Scheduled restart job", "Started ", "Starting ", "Stopped ",
          "Stopping ", "Deactivated successfully", "Consumed ")
LINES = 5
TRIES = 2       # restarts after which it is given up on: one may be a slow start of the network

LOOK = r"""
systemctl show %(name)s.service -p ActiveState -p SubState -p Result -p ExecMainStatus -p NRestarts
echo "selinux=$(getenforce 2>/dev/null)"
echo ---
id=$(systemctl show %(name)s.service -p InvocationID --value)
[ -z "$id" ] || journalctl -q --no-pager -o cat -n 40 _SYSTEMD_INVOCATION_ID="$id" + INVOCATION_ID="$id" 2>/dev/null
true
"""


def look(ssh, name):
    """(facts, log): systemd's properties of the service and its last start's lines. Empty when they can't be read."""
    try:
        _, out, _ = ssh.run("sh -s", input=LOOK % {"name": name})
    except RuntimeError:
        return {}, []
    head, _, log = out.partition("---\n")
    facts = dict(ln.split("=", 1) for ln in head.splitlines() if "=" in ln)
    return facts, [remote.clean(ln).strip() for ln in log.splitlines() if ln.strip()]


def restarts(facts):
    n = facts.get("NRestarts", "")
    return int(n) if n.isdigit() else 0


def given_up(facts, before=0):
    """It won't come up by waiting: failed, or down again after TRIES restarts. before: restarts() when the wait began,
    as systemd goes on counting from a service that was already failing when `ask on` started it again."""
    return facts.get("ActiveState") == "failed" or (
        facts.get("SubState") == "auto-restart" and restarts(facts) - before >= TRIES)


def why(facts, log, name, url):
    """What to tell the person, in lines."""
    see = "Its log there: sudo journalctl -u %s -n 30" % name
    if facts.get("ActiveState") == "active":
        return ["The service runs there, but %s doesn't answer from here yet: tailscale serve status there says "
                "whether it is passed on, and a new certificate can take a minute." % url, see]
    if not facts.get("ActiveState"):
        return ["It doesn't answer yet, and its state there couldn't be read.", see]
    status = facts.get("ExecMainStatus", "")
    reason = STEPS.get(status) or "%s, status %s" % (facts.get("Result") or "stopped", status or "?")
    out = ["The service doesn't start there: %s" % reason]
    told = []
    for ln in log:
        ln = ln.removeprefix(name + ".service: ")
        if not ln.startswith(AROUND) and ln not in told:
            told.append(ln)
    out += ["  " + ln for ln in told[-LINES:]]
    if facts.get("selinux") == "Enforcing" and any("Permission denied" in ln for ln in told):
        out.append("SELinux is enforcing there. What it denied: sudo ausearch -m avc -ts recent")
    return out + [see]
