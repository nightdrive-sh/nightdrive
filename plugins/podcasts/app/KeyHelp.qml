import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (?): PodKeys does what they say, with the shared ones from the kit's AppKeys
QtObject {
    readonly property var groups: [
        { title: "Playing", keys: [
            ["Space", "Play, pause"],
            ["← →", "Skip back, skip forward (how far: Settings)"],
            ["p", "Play the episode; in For you, the podcast’s newest"],
            ["n", "Now playing, and back"]] },
        { title: "Episodes: the picked one, or those marked", keys: [
            Shared.line("move"),
            Shared.line("ends"),
            Shared.line("open"),
            ["q  ⇧Q", "Add to Up Next (or take away), play next"],
            ["e", "Mark as played, or not"],
            ["w", "Download, or remove the download"],
            Shared.line("delete", "Remove from Up Next; in the sidebar, unsubscribe"),
            ["⇧J ⇧K", "In Up Next: move it down, up"],
            ["m", "More"],
            Shared.line("select"),
            Shared.line("undo")] },
        { title: "Going about", keys: [
            Shared.line("search", "Find podcasts"),
            Shared.line("goto", "Go to a podcast: a few letters of its name, ⏎"),
            Shared.like("back", "h", "Back; from a list to the sidebar"),
            Shared.line("close"),
            Shared.line("views"),
            Shared.line("stepView"),
            Shared.line("panes"),
            Shared.line("sidebar")] },
        { title: "Window", keys: [
            Shared.line("reload", "Fetch the podcasts’ new episodes"),
            Shared.line("settings"),
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}
