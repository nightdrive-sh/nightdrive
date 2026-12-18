# Viewer

Nightdrive's PDF viewer: a PDF from Files, Mail or a link opens here once Viewer is the PDF app (its install makes it
that, unless you chose another one in Launcher › Settings › Apps › Default apps). The pages scroll one under another,
as wide as the window until you zoom.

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
| ? | Viewer's keys |

- The bar shows the page you're on ("3 / 12"): click its number to type another.
- Pages are rendered as they come into sight, at the zoom they're shown, so a long PDF opens at once and stays sharp up to 400 %.
- A PDF locked with a password asks for it. One that isn't a PDF, or is damaged, says so.
- One document at a time: opening another takes its place.
- For reading only: no forms, no notes on the pages. Search, text selection, links, printing and Save as are still to come.

## Commands

| Command | |
| --- | --- |
| `viewer [FILE.pdf]` | Open Viewer, with the PDF in it |
| `viewer install` | Viewer among the desktop's apps, and the PDF app unless you chose one (`uninstall` takes it out, and PDFs go back to the browser) |
| `viewer restart`, `viewer quit`, `viewer log` | After a change to the app; quit; its log |

Needs: qt6-qtpdf (Qt's PDFium)
