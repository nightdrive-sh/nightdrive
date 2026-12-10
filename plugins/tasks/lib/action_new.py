#!/usr/bin/env python3
"""New action… (#5013): an action planned with the user in a Claude conversation, which adds it with tasks_action_set
(its card shows what will run). The conversation is a task's, as a Claude action's run is (action_claude.py), in the
project's own folder and no worktree: the script an action runs must be there, where the action runs it."""

import re

import action_claude
import folders
import handoff
import remote
import work

NAME = "New action"
NOTE = "An action for {project}'s Actions menu, planned here with Claude."
FIRST = """The user pressed New action… in the Actions menu of the project {project}: plan the action here with them,
then add it with the tasks_action_set tool (project: {project}). An action is what a project needs run by hand (build
the app, publish the site to staging, deploy to production), one press in that menu.

- Begin with a short look at what the project has for it (its scripts, package.json, Makefile, CI, README) and which
  actions it has already (tasks_actions). Then ask with AskUserQuestion what the action should do, your own
  suggestions as the choices, unless the user has said.
- Agree on what matters and choose the rest: its name, short; a command (a script that needs no thinking: fast, no
  tokens) or an instruction for Claude (when errors need judgement, or something is checked after); its group, the
  menu's heading; confirm, for what is hard to take back.
- If it needs a script, write it in the project, and try it when that is harmless. You work in {where}, the project's
  own folder and no worktree, which others may be working in too: change nothing else, and commit only with the user's
  yes. Don't run the action itself unless the user asks.
- Once it is added, say so in a line, and mark this task done (tasks_done)."""
# As it shows in the thread: a line a point, not this file's line breaks
FIRST = re.sub(r"(?<!\n)\n(?![\n-])\s*", " ", FIRST)


def start(lst):
    """{id, number, session}: the task made and its session's first turn started; ValueError, and no task, when it
    can't be"""
    where = folders.folder(lst)
    if not where:
        raise ValueError(f"{lst['name']} has no folder on this computer: tasks folder {lst['name']!r} PATH sets one.")
    if remote.parse(where):     # Claude there has no tool to add it with, and a command runs only here
        raise ValueError(f"{lst['name']}'s folder is on another computer, and its actions run on this one: add one with "
                         f"tasks action {lst['name']!r} --add NAME --cmd CMD --dir FOLDER.")
    task = action_claude.make({"name": NAME, "instruction": NOTE.format(project=lst["name"])}, lst)
    try:
        r = work.start(str(task["number"]), "do", None, handoff.MODEL, handoff.EFFORT, where,
                       handoff.opener(handoff.caller()), extra=FIRST.format(project=lst["name"], where=where))
    except BaseException:
        action_claude.unmake(task["id"])
        raise
    return {"id": task["id"], "number": task["number"], "session": r["session"], "project": lst["name"]}
