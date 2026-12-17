# Reader

Your RSS and Atom feeds read like a magazine. Paste a site's address and Reader finds its feed. New puts the stories of the last days on a front page, the most important ones biggest, and a story opens as an article in columns that you turn a page at a time, in a large serif.

## Using it

| Keys | |
| --- | --- |
| `?` | Reader's keys |
| ← → or `Space` ⇧Space | Turn the page: the front page's or the article's (a sideways swipe or the wheel too, and a click in the article's margin) |
| ↑ ↓ or `j` `k` | The story before or after on the front page |
| `Enter` | Read the story |
| `Esc` | Back to the front page |
| `[` `]` | In an article: the story before or after |
| ⌘+ ⌘− | Text size |
| `s` | Save the story, or no longer |
| `o` | Open it in the browser |
| ⌘V or ⌘N | Add a feed: ⌘V pastes the address |
| ⌘R | Fetch now |
| ⌘, | The feeds: remove one, see which didn't load |
| `1`–`9` or Ctrl+↑ Ctrl+↓ | A row of the sidebar |
| `Delete` | Remove the feed the sidebar is on, after asking |
| ⌘B | Hide or show the sidebar |

- New has the unread stories of the last three days, the most important first. Important means fresh; from a feed that posts rarely rather than one that posts fifty times a day; told by several of your feeds at once; from the feeds you read most; and with a picture. A story you read stays there, dimmed, until the next fetch.
- Each front page is laid out for the stories on it: the most important one with a picture gets the big slot, a portrait picture a tall one, and a story without a picture a slot in big type.
- When a feed gives only an excerpt, Reader reads the article's own page for its text, without the menus and share buttons around it. The text of new stories is kept as they are fetched, so they open at once and offline too. A page that won't open shows the feed's summary, and `o` the page itself.
- Reader fetches when it opens and every half hour while it is open. The feeds are in `~/.config/reader/feeds.json`, the stories in `~/.local/share/reader` (kept 45 days, saved ones for good) and the pictures in `~/.cache/reader`.

## In a terminal

| Command | What it does |
| --- | --- |
| `reader` | Opens Reader, or brings it forward |
| `reader add URL` | Adds a feed: its address, or a site's |
| `reader remove ID` | Removes a feed (`reader feeds` lists the ids); its saved stories stay |
| `reader fetch` | Fetches every feed now |
| `reader import FILE.opml`, `reader export` | Feeds from another reader, and to it |
| `reader restart`, `quit`, `log` | After a change to Reader, and its QML errors |

The headlines and text are set in Newsreader (Production Type, SIL Open Font License), which comes with Reader.

Keys: Hyper R
