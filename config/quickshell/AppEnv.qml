pragma Singleton
import QtQuick
import Quickshell

// The shell drawn without the GPU, round its driver's fault (hypr/scripts/desktop-shell, #6126): what it opens isn't.
// AppEnv.of(cmd) is the command to start a program with: the same one whenever the shell is drawn as usual.
QtObject {
    readonly property bool software: !!Quickshell.env("NIGHTDRIVE_SHELL_SOFTWARE")
    function of(cmd) { return software ? ["env", "-u", "QT_QUICK_BACKEND", "-u", "NIGHTDRIVE_SHELL_SOFTWARE"].concat(cmd) : cmd }
}
