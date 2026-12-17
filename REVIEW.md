# Review before landing

When `nightdrive verify` says `review: needed`, or the change is risky in a way its paths don't tell (it deletes,
moves, saves or syncs the user's data, sends something out, or touches Claude's access, passwords, the lock, install or
update), a new agent reads the diff before the branch lands (#4823).

1. Start one agent with the Agent tool (a fresh one, not a fork, not a skill): the prompt below, with the task's goal
   in a line or two and the diff command for the branch (`git diff BASE` in the checkout, BASE as verify printed it).
   Give it the goal and the code, not your reasons: it reads the change without them.
2. Check each finding yourself. Fix the real ones in the same branch, each with a test, and run verify again. A finding
   outside the task becomes a task of its own (`tasks_add`).
3. One round. A second only when the fixes themselves are past verify's line.
4. One line in the report and the task's note: `Review: N findings, M fixed` (and the tasks made).

## The prompt

> Review a change before it lands. Goal: GOAL. The diff: run `DIFF` in CHECKOUT; read the files around it as needed.
> Look for real defects: data lost or overwritten, races, acting on the wrong target (file, window, account, task),
> error paths that leave things half done or say nothing, security (injection, paths, permissions, secrets), and what
> the goal needs but the change doesn't do. Not style, naming or taste. Change nothing and run nothing that writes
> outside a temporary folder. For each finding: the file and line, what goes wrong, and how to reproduce it (the input or
> state, then the wrong result). Say "no findings" if there are none; don't pad the list.
