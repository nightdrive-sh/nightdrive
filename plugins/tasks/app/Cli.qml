import QtQuick
import Quickshell
import qs.kit

// lib/cli.py's commands one after another (the kit's AppCli): run(args, then, input).
AppCli {
    // Another command of the same kind may be given (InboxDraft: the core's inbox/cli.py)
    property string helper: Quickshell.shellDir + "/../lib/cli.py"
    command: ["python3", helper]
    // The window's changes are the user's (signal_emit.by), even when it was started from a Claude session's shell and
    // has its CLAUDECODE (#3889)
    // This window, which an action's end is told to (action_end.py, #5050): a test window runs beside the user's own
    environment: ({ NIGHTDRIVE_TASKS_BY: "user", NIGHTDRIVE_TASKS_WINDOW: String(Quickshell.processId) })
    failure: "That didn't work: tasks log says why."
}
