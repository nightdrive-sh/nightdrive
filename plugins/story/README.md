# Story

A writing app for stories, with Claude as your helper (coming next). Each story is a folder of Markdown files in `~/Documents/Stories`: an overview of what the story is, a file for each character, and the story itself in a tree on the left: groups in groups as deep as you like (chapters, the days in each, the story and dialogue files of a day), in the order you give them. The file you pick is written in the middle, with the same Markdown help as Notes.

![Story: a story's chapters, days and files in a tree on the left, a dialogue being written in the middle](story.jpg)

## Using it

| Keys | |
| --- | --- |
| `?` | Story's keys |
| ↑ ↓ or `j` `k` | Move in the tree, each file opening as you go |
| ← → or `h` `l` | Fold a group, unfold it (← on what is in one: to its group); a click on a group's icon does the same |
| `Enter`, `e` or `Esc` | Write in it; a group gets a text of its own (`Esc` in the text: back to the tree) |
| `n` or ⌘N | New file after the one picked, beside it: a new day after a day, a new file after a day's file |
| ⇧N, `a` or ⇧⌘N | New file in the one picked: a file in a day (a file picked becomes a group) |
| F2 or `r` | Rename: the file, and its heading if it was the old name |
| ⌥↑ ⌥↓ | Move up, down |
| ⌥→ or `Tab`, ⌥← or ⇧Tab | Move into the one above, and out of its group again |
| `Delete` or ⌘⌫ | Move to the trash; Undo (⌘Z) in the notice puts it back in its place |
| `s` or ⌘O | Another story, or a new one |
| ⌘\ | Hide or show the tree |

- A new story gets its folder with `Overview.md` (what the story is, which Claude reads beside the text) and `Characters/`. Every story is a folder in `~/Documents/Stories`, and Story opens the one you had last.
- The folders on disk are the tree: a group is a folder (`Chapter 1/Day 1/`), its files are in it, and its own text, when it has one, is the file named after it inside (`Chapter 1/Chapter 1.md`). So the story reads the same in Files or any editor, and two days can each have their `Dialogue.md`.
- The order at every level is kept in the story's `.story.json`, not in the file names. Adding something in a file makes it a group: `Day 1.md` becomes `Day 1/Day 1.md`, its text kept. Moving a file or group moves it on disk, with all in it.
- Files and folders added elsewhere (Files, Claude) come last in their group; one removed leaves the tree.
- Writing is Notes': the Markdown as it is in the file, `Enter` going on with a list, ⌘B ⌘I ⌘K, and a bar over selected text for headings, lists, quotes and code. It saves by itself a moment after you stop typing. A change made elsewhere shows at once; if you have unsaved text then, Keep mine (⌘S) or Keep theirs.
- A right click on a row has the same: write, new file after it or in it, rename, move, trash.

## Commands

| Command | |
| --- | --- |
| `story` | Open Story, or bring it forward |
| `story new NAME`, `story projects` | A new story; the stories, `*` the open one |
| `story show NAME` | Open Story on that story |
| `story -p NAME tree` | A story's groups and files in their order (`create`, `note`, `rename`, `move`, `trash`, `read`, `write` too: `story help`) |
| `story install` | Story among the desktop's apps (`uninstall` takes it out; the stories stay) |
| `story restart`, `story quit`, `story log` | After a change to the app; quit; its log |

The commands that answer with something take `--json`.
`STORIES_DIR` points the command and the window at another folder.

Needs: python3
