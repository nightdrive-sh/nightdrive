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
    environment: ({ NIGHTDRIVE_TASKS_BY: "user" })
    failure: "That didn't work: tasks log says why."
}
