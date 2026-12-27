"""What Claude may see of the bus: signals, rules, alarms and what rules made (--for-claude: signals_recent, rules_list,
alarm_list and alarm_ack, remind_list and its other tools; #3755, #4688, #4822; notifications_recent's rules' rows in
hypr/scripts/notifications). The user's own commands never come through here.

- A signal is seen as Access lets its area be read, Allow only (Ask can't ask here): catalog.visible, and without the
  mail and the notifications Access keeps from Claude (blocked_mail.py, hidden_notifications.py).
- What was filled from a signal's fields (an alarm's "Matti: {subject}", an unless rule's wait, a rule's reminder or
  notification) is seen only when that signal is, whole. An alarm keeps the signal it came from for this (alarms.py),
  and so do a wait (rules_wait.py), a rule's open reminder (remind_open.py) and its notification (actions.cause_of).
- A row another tool keeps as a rule (a reminder, a scheduled command, a mail watch) is seen as that tool's area is.
- What can't be told hides, as in blocked_mail.py: an alarm or a reminder of a rule without its signal (made before it
  was kept), a signal too big to be kept whole, a reminder a rule made on the bus (remind.came, and its row in
  rules_list: its id says so, not from what), a quick task's title (a notification's, so a mail's).

What lost something says "hidden": true, so Claude doesn't take it for a rule without conditions.
"""
import os, sys

import blocked_mail
import catalog
import hidden_notifications

ROW_AREAS = {"remind": "notifications", "schedule": "apps-files", "mail": "mail"}   # their tools' areas, by rule.app
RULE_MADE = "rule-"          # a reminder's id when a rule's remind action made it (actions.remind)
HIDDEN_REMINDER = "A rule's reminder"         # its message when Claude may not see what it was filled from
QUICK, QUICK_LABEL = "quick-", "Quick task"     # plugins/tasks/lib/quick_clear.py; tasks_quick_list has the titles
FILLED = ("if", "on_expire")                    # a wait's, filled from its signal (rules_wait.wait_of)


class View:
    def __init__(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../mcp"))
        import access
        entries, _ = catalog.load()
        rules = access.load()
        areas = {e["area"] for e in entries} | {f["area"] for e in entries for f in e.get("data", {}).values()
                                                if isinstance(f, dict) and "area" in f} | set(ROW_AREAS.values())
        self.allowed = {x for x in areas if rules.decide("read", x, "read") == "allow"} | {catalog.OWN_AREA}
        self.index, self.option = catalog.Index(entries), rules.option

    # --- signals --------------------------------------------------------------------------------------------------

    def judge(self, msgs):
        """For each signal (the signal as Claude may see it or None, whether that is the whole of it). All at once, as
        Mail is asked once for them all."""
        seen = [catalog.visible(m, self.allowed, self.index, self.option) for m in msgs]
        kept = hidden_notifications.keep(blocked_mail.keep([v for v in seen if v is not None]))
        kept = {id(v) for v in kept}
        seen = [v if id(v) in kept else None for v in seen]
        raised = [i for i, v in enumerate(seen) if v is not None and v.get("t") == "alarm.raised" and v.get("data")]
        alarms = dict(zip(raised, self.alarms([seen[i]["data"] for i in raised])))
        out = []
        for i, (m, v) in enumerate(zip(msgs, seen)):
            if v is None:
                out.append((None, False))
            elif i in alarms:
                out.append(({**v, "data": alarms[i]}, "hidden" not in alarms[i]))
            else:
                v = self.unlabelled(v)
                out.append((v, v.get("data") == m.get("data")))
        return out

    def unlabelled(self, msg):
        """A signal of the bus's own without the text it has from a row or a rule Claude may not see."""
        t, data = msg.get("t", ""), msg.get("data") or {}
        gone = ()
        if t == "remind.came" and str(data.get("id", "")).startswith(RULE_MADE):
            gone = ("text", "note")
        elif t.startswith("rule.") and self.closed(str(data.get("rule", ""))):
            gone = ("label",)
        elif t == "phone.notify" and data.get("by") != "claude":     # filled from what, or which app's, it doesn't say
            gone = ("title", "body")
        return {**msg, "data": {k: v for k, v in data.items() if k not in gone}} if gone else msg

    def signals(self, msgs):
        return [v for v, _ in self.judge(msgs) if v is not None]

    def whole(self, causes):
        """For each signal something was filled from, whether Claude may see all of it. {} is none at all (a rule that
        expired): nothing was filled. None, or one kept without its data, can't be told."""
        ask = [c for c in causes if isinstance(c, dict) and isinstance(c.get("data"), dict) and c.get("t")]
        told = {id(c): whole for c, (_, whole) in zip(ask, self.judge(ask) if ask else [])}
        return [c == {} or told.get(id(c), False) for c in causes]

    # --- alarms ---------------------------------------------------------------------------------------------------

    def alarms(self, rows):
        """The alarms, each without the signal it came from (signals_recent has it), and without its text and title
        when Claude may not see that signal. One raised by a command has neither rule nor signal: its text is its own."""
        causes = [a.get("signal", None if a.get("rule") else {}) for a in rows]
        out = []
        for a, whole in zip(rows, self.whole(causes)):
            a = {k: v for k, v in a.items() if k != "signal"}
            out.append(a if whole else {**a, "title": a.get("label") or "Alarm", "text": "", "hidden": True})
        return out

    # --- reminders ------------------------------------------------------------------------------------------------

    def reminders(self, pairs):
        """remind's rows, (as shown, as kept): a rule's (id rule-…) without its message and note when Claude may not
        see the signal they came from whole. Its kept signal: {} for none filled, none at all can't be told."""
        made = [i for i, (_, r) in enumerate(pairs) if str(r.get("id", "")).startswith(RULE_MADE)]
        whole = dict(zip(made, self.whole([pairs[i][1].get("signal") for i in made])))
        out = []
        for i, (shown, _) in enumerate(pairs):
            if whole.get(i, True):
                out.append(shown)
            else:
                out.append({**shown, "message": HIDDEN_REMINDER, **({"note": ""} if "note" in shown else {}),
                            "hidden": True})
        return out

    # --- rules ----------------------------------------------------------------------------------------------------

    def closed(self, rid):
        """Whether the rule of this id is a row or a quick task whose text Claude may not see."""
        app, _, row = rid.partition("-")
        if app in ROW_AREAS:
            return ROW_AREAS[app] not in self.allowed or (app == "remind" and row.startswith(RULE_MADE))
        return rid.startswith(QUICK)

    def rules(self, rows):
        waits = [r for r in rows if r.get("app") == "wait"]
        whole = {id(r): w for r, w in zip(waits, self.whole([r["row"].get("signal") for r in waits]))}
        return [self.rule(r, whole.get(id(r))) for r in rows]

    def rule(self, r, whole):
        if r.get("app") == "wait":
            # An alarm's signal has the signal of the alarm in it, which is not for Claude even when it may see it
            if whole and r["row"]["signal"].get("t") != "alarm.raised":
                return r
            row = {k: v for k, v in r["row"].items() if k != "signal"}
            if whole:
                return {**r, "row": row}
            return {**{k: v for k, v in r.items() if k not in FILLED}, "row": row, "hidden": True}
        if not self.closed(r["id"]):
            return r
        if r["id"].startswith(QUICK):
            return {**r, "label": QUICK_LABEL, "hidden": True}
        return {**{k: v for k, v in r.items() if k not in (*FILLED, "row", "label")}, "do": [], "hidden": True}
