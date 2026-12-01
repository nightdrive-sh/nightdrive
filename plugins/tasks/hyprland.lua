-- Tasks' New task (NewTaskDialog.qml, Hyper Space, #4104): a floating window of its own size, centred across the
-- screen and up where the eye is, as the overlay it replaced had its card. A drag on it, or ⌘ and a drag, moves it.
hl.window_rule({
    name  = "float-new-task",
    match = { class = "^org\\.quickshell$", title = "^New task$" },
    float = true,
    move  = "(monitor_w-window_w)*0.5 monitor_h*0.22",
})
