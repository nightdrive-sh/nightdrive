.pragma library

// The keys in a task's note while it is written in (NoteWrite, the kit's MarkdownEditor and MarkdownHelp, #5003), for
// both key sheets: the main window's (TaskKeys) and a task's own window's (TaskWindow)
var group = { title: "Writing the note", keys: [["⌘B  ⌘I", "Bold, italic (again: no longer)"],
                    ["⌘K", "Link to a copied address; on a link, its address changed, or the link gone"],
                    ["Ctrl+1 … 6  Ctrl+0", "Heading of that level; plain text"],
                    ["Tab  ⇧Tab", "Nest a list item under the one above, and back; ⇧Tab off an indented item: to Claude"],
                    ["⌘⇧M", "Show the Markdown as it is, and back"],
                    ["{Select text}", "A bar over it: heading, bold, italic, code, link, lists, quote"],
                    ["{Click a box}", "Tick or untick it"], ["{⌘ Click a #42}", "Open that task"],
                    ["⌘S", "Save now and leave the note (it saves by itself); changed meanwhile: keep mine"]] }
