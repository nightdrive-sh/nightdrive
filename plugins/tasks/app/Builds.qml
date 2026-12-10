import QtQuick

// The repos' builds (#4393, lib/build.py): each build set on this computer, its tasks landed since the last good
// build, and whether one runs. Each is a row in its projects' ⋯ menu (rows(), #4402), a dot on ⋯ while there is news. Read with the tasks (shell.qml), and every 3 s while a build runs, so its end shows.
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
    // The menu's rows for a project (ProjectMenu): Build NAME, saying what is new, that it runs or failed, and its log
    // while it runs or after a failure (the old button's tip said these, #4393)
    function rows(id, c) {
        const out = []
        for (const b of forList(id)) {
            const news = b.new || []
            const detail = b.running ? "building since " + Qt.formatTime(new Date(b.running.at), "hh:mm")   // UTC with its offset (#4709)
                : b.failed ? "failed (exit " + b.failed.code + ")"
                : news.length ? news.length + " new" + (news.length <= 3 ? ": " + news.map(t => "#" + t.number).join(", ") : "")
                : "nothing new"
            out.push({ text: "Build " + b.name, act: "build", build: b, detail: detail,
                       glyph: b.running ? "loader-circle" : b.failed ? "triangle-alert" : "rocket",
                       tint: b.failed ? c.danger : news.length || b.running ? c.primary : "" })
            if (b.running || b.failed)
                // Its file's name alone: the menu's detail has no room for the folder
                out.push({ text: "Open " + b.name + "'s log", act: "build-log", build: b, glyph: "file-text",
                           detail: b.log.split("/").pop() })
        }
        return out
    }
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
    // Polled only while the window or a task's own is open (shell.qml's reading, #4769): a hidden window starts no
    // python3 for it. Shown again, it reads at once, so a build that ended meanwhile shows
    property bool active: true
    onActiveChanged: if (active) load()
    Timer { interval: 3000; running: builds.active && builds.anyRunning; repeat: true; onTriggered: builds.load() }
    // A build set or a landing recorded changes no task file: the minute's read finds them
    Timer { interval: 60000; running: builds.active; repeat: true; onTriggered: if (!builds.anyRunning) builds.load() }
}
