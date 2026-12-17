import QtQuick
import Quickshell
import Quickshell.Io

// Choose models in a file dialog (zenity, as Garage's ISO), from ~/Downloads, where one usually is. chosen gets their
// paths; nothing comes out if the dialog is cancelled.
Item {
    id: root
    signal chosen(var paths)
    function open() { if (!dialog.running) dialog.running = true }
    Process {
        id: dialog
        command: ["zenity", "--file-selection", "--multiple", "--separator=\n", "--title=Add a model",
                  "--filename=" + Quickshell.env("HOME") + "/Downloads/",
                  "--file-filter=Models | *.stl *.STL *.3mf *.3MF *.obj *.OBJ *.step *.STEP *.stp *.STP *.zip *.ZIP",
                  "--file-filter=All files | *"]
        stdout: StdioCollector { onStreamFinished: { const p = text.split("\n").filter(l => l); if (p.length) root.chosen(p) } }
    }
}
