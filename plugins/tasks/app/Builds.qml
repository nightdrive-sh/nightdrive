import QtQuick

// The repos' Build buttons (#4393, lib/build.py): each build set on this computer, its tasks landed since the last good
// build, and whether one runs. Read with the tasks (shell.qml), and every 3 s while a build runs, so its end shows.
// No builds.json: all stays empty and no button shows.
Item {
    id: builds
    required property var cli
    required property var toast
    property var all: []
    property string text: ""            // the last read as it came: the same again sets nothing
    readonly property bool anyRunning: all.some(b => !!b.running)

    // The builds whose button shows on a list: those its tasks land in, or its folder is in
    function forList(id) { return id ? all.filter(b => (b.lists || []).indexOf(id) >= 0) : [] }
    function load() {
        cli.run(["build", "--json"], (d, err, out) => {
            if (!d || out === text) return
            text = out
            all = d.builds || []
        })
    }
    function start(b) {
        if (b.running) return
        cli.run(["build", "--json", "--start", "--", b.checkout], (d, err) => {
            if (!d) toast.show(err, { danger: true })
            else toast.show(b.name + " started · " + b.repo)
            load()
        })
    }
    Timer { interval: 3000; running: builds.anyRunning; repeat: true; onTriggered: builds.load() }
    // A build set or a landing recorded changes no task file: the minute's read finds them
    Timer { interval: 60000; running: true; repeat: true; onTriggered: if (!builds.anyRunning) builds.load() }
}
