# Demos

A demo is a web page that plays a new look or motion on the desk before it is built: a field that opens, an answer
that animates in, a bar that changes. Clicking through one agrees on it faster than words, and the Quickshell work then
builds what was agreed. Not every task needs one: only a look or motion hard to agree on in words.

These pages are for those who build Nightdrive, not its users, and aren't on the website (its `data/docs.json` leaves
`docs/demos/` out). Nothing in them is wired to the real desktop.

## Opening one

`nightdrive demo` lists them; `nightdrive demo NAME` opens one in the browser (`--print` gives its address instead).
They open straight from the file, no server needed. Press F11 for full screen: it is then 1:1 with the desk.
`?wall=URL` after the address sets another wallpaper.

## On an iPad or a phone

A demo to be tried by touch needs an address: serve `docs/demos` on this machine's Tailscale address, and only there,
then open `http://<that address>:8790/NAME/` on the device (Tailscale on there too):

```
python3 -m http.server 8790 --bind "$(tailscale ip -4)" -d docs/demos
```

Nothing outside `docs/demos` is served, so such a demo copies what it needs from the apps into its own folder (as
`studio-ipad/studio/`). The wallpaper isn't there either: draw the page over the whole screen.

## Starting one

Copy `template/` to a folder of its own, named for what it shows, and put its task number in the `<title>` (the list
shows it). The template is the smallest demo: the desk with both bars and one card, in under 20 lines.

The desk comes from `kit/`: `desk.css` (Theme's colours as `--text`, `--accent`, `--primary`…, the font, the bars'
heights) and `desk.js`, loaded first in `<body>`, which draws the wallpaper, the top bar as it is by default and the
black bottom bar. The demo then draws only what it is about; `desk.js`' first lines list what `Desk` gives it:
`Desk.bottom.left` and `.right` for the bottom bar's parts, `Desk.top.center`, `Desk.module(icon, text)` and
`Desk.icon(name)` for Lucide icons. `<body class="no-topbar">` leaves the top bar out.

Say in the page's comment what was agreed and when, and the keys it takes. A change to the kit shows in every demo:
look at each one after it.

## The demos

| Demo | What | Task |
|------|------|------|
| `ask-claude` | Ask Claude's field at the bottom, the answer animating in, the conversation as a card | #5478 |
| `ask-claude-glow` | Companion's Ask Claude button while Claude works: a halo that breathes, a light round its edge, a streak over its face, or one round and a rest (picked); speed and strength, on a phone too | #6203 |
| `ask-claude-robot` | Ask Claude's robot: a small motion for each thinking line (moods), and lines of the running tool's area | #5556 |
| `bottom-bar` | What comes and goes in the bottom bar (sessions, prints, music, quick tasks), tried and not taken: the split stays (the page says why) | #5503 |
| `controllers` | Controllers, an app to come: a Launchkey and an Xbox controller drawn, an action picked for each control, the pads lit as they would be; it opens with what was picked (the actions in a pane at the side), the bottom bar has the ways not taken | #5754 |
| `files-copying` | Files: where a long copy shows how far it is, in place of the toast that jumped over the header: the sidebar's foot, a status line or a ring in the header, with one and two copies, long names, narrow windows and the upload that follows to a network drive; the sidebar was picked | #6170 |
| `kindle` | A Kindle Paperwhite 3 picked up now and then: a start, Home, Reader, Deck and Today on e-ink, with three starts and ways to move (the front page is suggested, nothing picked yet), at the device's real size too; `kindle/device/` is a page of its own for its old browser | #6287 |
| `lock-finger` | The lock screen's finger: a fingerprint icon that lights up, in place of "OR TOUCH ID"; three ways, with a right finger, a wrong one and too many | #6230 |
| `maps-route` | Maps' sidebar with a route open, made clearer; it opens with what was picked (a row a matter, opened by a click), the bottom bar has the ways not taken and the sidebar as it was, on a long route that needs charging, a short one, one with four places and one with long names | #6079 |
| `photos` | Photos, a photo library to come: the timeline, zooming out, going years back, a photo open; it opens with what was picked, the bottom bar has the ways not taken | #5720 |
| `photos-settings` | Photos' settings made clearer, Photos Cloud and From iCloud: rows in groups, the state first with steps, one page without tabs, or a sidebar as in Settings (picked, 29.12.2026: how the app is now); the limit asked with what would stay and go, and the sign-in with six boxes for the code | #6259 |
| `podcasts` | Podcasts, an app to come: the same app in the window and on the phone, kept in step; it opens with what was picked, the strip over the bottom bar has the ways not taken | #5738 |
| `studio-ipad` | Studio's controls on an iPad: the synth a row at a time with its curve, effects, the mixer, by several fingers; it opens with the size and grip picked, the bottom strip has the others | #5725 |
| `tiles` | Companion's home: its tiles from an icon to 4×3 by dragging a corner, a larger one showing more; a phone and an iPad | #5953 |
| `template` | Where a new demo starts | #5502 |
