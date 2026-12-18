# Viewer

Nightdrive's PDF viewer: a PDF from Files, Mail or a link opens here once Viewer is the PDF app (its install makes it
that, unless you chose another one in Launcher › Settings › Apps › Default apps). The pages scroll one under another,
as wide as the window until you zoom. The sidebar has them small, and the document's contents where it has them; the
text can be searched, selected and copied, and its links followed.

## Using it

| Keys | |
| --- | --- |
| j k, ↑ ↓ | Scroll |
| Space, PgDn | The next page |
| ⇧Space, PgUp | This page's top, or the page before |
| gg ⇧G, Home End | The first page, the last |
| a number, then ⏎ (or ⌘L) | Go to that page |
| ⌘+ ⌘−, a pinch, Ctrl and the wheel | Larger, smaller |
| ⌘0 | Fit again: the width, or the whole page |
| z | Fit the width, or the whole page |
| ⌘B, ⇧F | Show or hide the sidebar |
| ⌘F, / | Search the text: ⏎ ⇧⏎ (or n ⇧N on the pages) the next match, the one before; Esc closes it |
| ⌘A | Select the page's text |
| ⌘C, c | Copy the selected text |
| ? | Viewer's keys |

- The bar shows the page you're on ("3 / 12"): click its number to type another.
- The sidebar shows the pages small, the one you're on framed: click one to go to it. A PDF with contents (chapters, sections) has them there too, under Contents, the one you're in lit. A narrow window starts without the sidebar.
- The search marks every match on the pages and counts them ("3 / 12"); it starts from the page you're on.
- Drag over the text to select it, on one page at a time (a drag from the margin takes whole lines). A right click gives Copy, and on a link Open Link and Copy Link (Go to Page on a link inside the document).
- A link inside the document goes to its page; a web or mail link opens in your browser or mail app. Other kinds (a file on the disk) aren't opened.
- A scanned page is a picture: it has no text to search or select.
- Pages are rendered as they come into sight, at the zoom they're shown, so a long PDF opens at once and stays sharp up to 400 %.
- A PDF locked with a password asks for it. One that isn't a PDF, or is damaged, says so.
- One document at a time: opening another takes its place.
- For reading only: no forms, no notes on the pages. Printing and Save as are still to come.

## Commands

| Command | |
| --- | --- |
| `viewer [FILE.pdf]` | Open Viewer, with the PDF in it |
| `viewer install` | Viewer among the desktop's apps, and the PDF app unless you chose one (`uninstall` takes it out, and PDFs go back to the browser) |
| `viewer restart`, `viewer quit`, `viewer log` | After a change to the app; quit; its log |

Needs: qt6-qtpdf (Qt's PDFium)
