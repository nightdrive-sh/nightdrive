.pragma library

// A write that outlives the program that asked for it. Settings' window quits as it closes, which kills a Process still
// running: a change made just before was lost, or left half done (`nightdrive mcp install` has several steps). Here the
// command has a session of its own and writes to a file already unlinked, not to a pipe that would break under it; while
// the window is there its output and exit status come back as ever.
// It runs "$@": in Sh's script after `set -- COMMAND ARGS`, or as command() for ShQueue.
var RUN = 'f=$(mktemp) && exec 3>"$f" 4<"$f" && rm -f "$f"\n' +
          'setsid "$@" >&3 2>&3 3>&- 4<&- & wait $!; r=$?; cat <&4; (exit $r)'
// A script of one's own for Sh, which keeps its environment (a password); no ' in it
function script(text) { return "set -- bash -c '" + text + "'\n" + RUN }
function command(argv) { return ["bash", "-c", RUN, "_"].concat(argv) }
