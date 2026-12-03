import QtQuick
import qs.kit

// A repo's Build button in a project's head (#4393): its name and the tasks landed since the last build
// ("TestFlight · 2 new: #4380, #4382"), tinted while there are any, quiet when none (still pressed to build anyway),
// turning while it runs, and saying a failure until the next press. The tip names the tasks, the last build and the log.
AppButton {
    id: btn
    required property var build
    // How much it says, by the list's room (the project's name keeps its own): 2 the tasks' numbers too
    // ("TestFlight · 2 new: #4380, #4382"), 1 the count ("TestFlight · 2"), 0 the glyph and the count alone
    property int level: 2
    readonly property var news: build.new || []
    readonly property bool running: !!build.running
    readonly property bool failed: !!build.failed
    large: true
    tinted: !running && !failed && news.length > 0
    quiet: !running && !failed && news.length === 0
    busy: running
    glyph: running ? "loader-circle" : failed ? "triangle-alert" : "rocket"
    label: {
        const n = news.length
        if (level === 0) return n && !running ? String(n) : ""
        const name = build.name
        if (running) return name + (level === 2 ? " · building" : "")
        const parts = [name]
        if (failed) parts.push("failed")
        if (n) parts.push(level === 1 ? String(n) : n + " new" + (n <= 3 ? ": " + news.map(t => "#" + t.number).join(", ") : ""))
        return parts.join(" · ")
    }
    tip: {
        const lines = [build.name + " · " + build.repo]
        if (running) lines.push("Building since " + build.running.at.slice(11, 16))
        else if (failed) lines.push("Failed (exit " + build.failed.code + "): " + build.failed.tail.split("\n").slice(-3).join(" · "))
        if (news.length) lines.push("New since the last build: " + news.map(t => "#" + t.number + " " + t.title).join(", "))
        else lines.push("Nothing new in " + build.repo + " since the last build")
        if (build.last) lines.push("Last: " + build.last.at.slice(0, 16).replace("T", " ")
                                   + (build.last.number ? ", build " + build.last.number : ""))
        if (failed || running) lines.push("Log: " + build.log.replace(/^\/home\/[^/]+/, "~"))
        else lines.push("Press to run " + build.command + " in " + build.repo)
        return lines.join("\n")
    }
}
