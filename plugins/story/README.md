# Story

A writing app for stories, with Claude as your helper (coming next). Each story is a folder of Markdown files in `~/Documents/Stories`: an overview of what the story is, a file for each character, and the story's own files in a tree on the left, in the order you give them, a dialogue under its scene. The file you pick is written in the middle, with the same Markdown help as Notes.

![Story: a story's files in a tree on the left, a chapter being written in the middle](story.jpg)

## Using it

| Keys | |
| --- | --- |
| `?` | Story's keys |
| ↑ ↓ or `j` `k` | Move in the tree, each file opening as you go |
| `Enter`, `e` or `Esc` | Write in the file (`Esc` in the text: back to the tree) |
| `n` or ⌘N | New file after the one picked (a folder picked: in it) |
| ⇧N, `a` or ⇧⌘N | New file under the one picked |
| F2 or `r` | Rename: the file, and its heading if it was the old name |
| ⌥↑ ⌥↓ | Move up, down |
| ⌥→ or `Tab`, ⌥← or ⇧Tab | Move under the one above, and out again |
| `Delete` or ⌘⌫ | Move to the trash; Undo (⌘Z) in the notice puts it back in its place |
| `s` or ⌘O | Another story, or a new one |
| ⌘\ | Hide or show the tree |

- A new story gets its folder with `Overview.md` (what the story is, which Claude reads beside the text) and `Characters/`. Every story is a folder in `~/Documents/Stories`, and Story opens the one you had last.
- The tree shows every `.md` file and folder in the story, but hidden ones. Its order and which file is under which are kept in the story's `.story.json`, not in the file names, so they stay as you left them.
- A file under another stays beside it on disk; moving one into a folder (`Characters/`) or out of it moves its file, with the files under it. Files added elsewhere (Files, Claude) come last in their folder; a file removed takes itself out of the tree, the ones under it taking its place.
- Writing is Notes': the Markdown as it is in the file, `Enter` going on with a list, ⌘B ⌘I ⌘K, and a bar over selected text for headings, lists, quotes and code. It saves by itself a moment after you stop typing. A change made elsewhere shows at once; if you have unsaved text then, Keep mine (⌘S) or Keep theirs.
- A right click on a file has the same: write, new file under it, rename, move, trash.

## Commands

| Command | |
| --- | --- |
| `story` | Open Story, or bring it forward |
| `story new NAME`, `story projects` | A new story; the stories, `*` the open one |
| `story show NAME` | Open Story on that story |
| `story -p NAME tree` | A story's files in their order (`create`, `rename`, `move`, `trash`, `read`, `write` too: `story help`) |
| `story install` | Story among the desktop's apps (`uninstall` takes it out; the stories stay) |
| `story restart`, `story quit`, `story log` | After a change to the app; quit; its log |

The commands that answer with something take `--json`.
`STORIES_DIR` points the command and the window at another folder.

Needs: python3
