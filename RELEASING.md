# Releasing

For the session that makes a release. A release, and pushing, are the user's decisions: don't do either unasked
(AGENTS.md › Branches).

- `nightdrive release [patch|minor|major]` makes one from `dev`: the plugins' versions (`plugins bump`,
  plugins/README.md › Versions), the notes as a new section of `CHANGELOG.md`, the website's docs check, a warning when
  Deck, Ferry or the Hub has a newer release than the one pinned (`DECK_REF` in `plugins/deck/install.sh`,
  `plugins/ferry/pin`, `HUB_REF`/`HUB_TAG` in `config/hub/lib/setup.py`, the code `nightdrive hub setup` installs;
  `config/hypr/scripts/release-pins`), then the commit, the tag `vX.Y.Z` and the push of `dev` and the tag. Then it
  waits for CI's `check` on that commit (`release-finish`): the ruleset "main: CI green" takes `main` only to a commit
  with a green `check`, so `main` moves after it, then the GitHub release and, once the website has rebuilt, its
  publishing (its `tools/publish.sh`). `--dry-run` shows what it would do.
- A red `check` (a flaky test) stops it with `dev` and the tag pushed: rerun the failed jobs (`gh run rerun ID
  --failed`, the command it prints) or fix it, then `nightdrive release --finish X.Y.Z` waits again and does the rest.
  Push nothing to `dev` until `main` has moved: CI cancels the release commit's run for a newer one, and its `check`
  goes red. `check` is ci.yml's aggregate job, the only one the ruleset requires: adding a share of the tests leaves it alone.
- Release notes are for users, in plain words: what they can now do, what works better, what they need to do. Never
  the commit messages as such. Write them from the commits (`--dry-run` lists them), let the user read them, also as
  the website's Changelog page (`nightdrive release … --notes FILE --preview`, or with `--dry-run`: built in throwaway
  clones of dotfiles and the website's checkout, served on 127.0.0.1 for 20 minutes and opened in the browser), then
  `nightdrive release … --notes FILE --yes`. The lines go under **New** and **Fixed** by their task's type (`tasks list --view all
  --kind bug` and `feature`; Tasks' `kind`, #3898): a bug's under Fixed, the rest under New, an untyped one where it reads. A release with a name (Afterglow) gets `--name NAME`: the heading
  `## 0.6.0 Afterglow – date` and the GitHub release "Nightdrive 0.6 Afterglow"; the tag and updates keep the number.
- When it suits what was released, the notes get a picture of it (a collage of a few redesigned menus, a new window):
  `docs/releases/<version>-<name>.jpg`, on a line of its own `![What it shows](docs/releases/…)`. The website's
  Changelog shows it, the GitHub release too (the script points it at the tag), `nightdrive update` leaves it out.
- Before a release, check the website's build against `dev` (`tools/build.sh --ref dev` in its checkout): a README
  section or `docs/` file with no place in its contents stops the build (AGENTS.md › Documentation).
- After a release, once the website is published, collect its new pictures for the look back at how Nightdrive has
  changed: in the website's checkout, `git pull --ff-only`, then `python3 tools/collect-shots.py`. It adds only the
  pictures it hasn't collected yet to the folder set there (`git config nightdrive.shots DIR`; a folder in
  `~/Pictures` shows in Photos).
