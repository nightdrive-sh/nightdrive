# shellcheck shell=bash
# Part of the nightdrive command (bin/nightdrive sources every bin/nightdrive.d/*.sh): what updates compare against.
# The repos an update pulls, what each follows, how far behind it is, the release notes since a commit, the version, and
# `nightdrive update check`. Kept apart from update.sh so the timer's check and `version` read as small pieces.

# Repos to update: Nightdrive, the repos the git-ignored local slots link into (a private overlay), external plugins,
# Deck's source
repos() {
  echo "$repo"
  local f
  for f in "$repo"/config/hypr/local.d/* "$repo"/config/hypr/*.local* "$repo"/config/quickshell/local \
           "$repo"/config/topbar/local.* "$repo"/config/topbar/status.local; do
    [[ -L $f ]] && git -C "$(dirname "$(readlink -f "$f")")" rev-parse --show-toplevel 2>/dev/null
  done | sort -u
  for f in "$external"/*/; do [[ -e $f.git ]] && echo "${f%/}"; done   # external plugins (plugins add)
  [[ -d ${DECK_SRC:-$HOME/.local/src/deck}/.git ]] && readlink -f "${DECK_SRC:-$HOME/.local/src/deck}"
}
# What a repo updates to: Nightdrive follows its channel's branch on origin (channel below), the others their upstream
upstream() {
  local b
  b=$(git -C "$1" branch --show-current 2>/dev/null)
  if [[ $1 == "$repo" && $b =~ ^(main|dev)$ ]] && git -C "$1" rev-parse -q --verify "refs/remotes/origin/$b" >/dev/null; then
    echo "origin/$b"
  else
    echo "@{upstream}"
  fi
}
behind() { git -C "$1" rev-list --count "HEAD..$(upstream "$1")" 2>/dev/null || echo 0; }

# fetch_repo REPO [SECONDS]: git fetch, given up after SECONDS (FETCH_TIMEOUT): with no limit a network that went away
# mid-fetch held the update at "==> dotfiles" for good (#4727). A transfer slower than 1 kB/s for 30 s ends sooner. No
# password prompt for an external plugin's repo, nor off a terminal (stderr), where nobody would answer it.
FETCH_TIMEOUT=${ND_FETCH_TIMEOUT:-120}
fetch_repo() {
  local quiet=()
  [[ $1 == "$external"/* || ! -t 2 ]] && quiet=(GIT_TERMINAL_PROMPT=0)
  env "${quiet[@]}" timeout -k 5 "${2:-$FETCH_TIMEOUT}" \
    git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 -C "$1" fetch -q </dev/null
}

# news_brief REPO RANGE: what a pull brings, briefly (#5255). This repo's commit messages are a paragraph on one
# line, and a stable update spans hundreds or thousands of them (0.6.1 → 0.7: 2329), which once all scrolled past. So
# only the newest few, merges left out, each cut to its first sentence and to NEWS_WIDTH, then how many more; the
# release notes tell the rest.
NEWS_SHOWN=5 NEWS_WIDTH=96
news_brief() {
  local LC_ALL=C.UTF-8 s shown=0 total
  # Merges are left out of the count too: "N more" would name commits that are never listed
  total=$(git -C "$1" rev-list --count --no-merges "$2" 2>/dev/null) || total=0
  while IFS= read -r s; do
    s=${s%%. *}; s=${s%.}
    (( ${#s} > NEWS_WIDTH )) && s="${s:0:NEWS_WIDTH-1}…"
    echo "    $s"; shown=$((shown + 1))
  done < <(git -C "$1" --no-pager log --no-merges -n "$NEWS_SHOWN" --format=%s "$2")
  (( total > shown )) && echo "    … and $(( total - shown )) more"
  return 0
}

# pull_repos: update's first step. Fetches each repo (repos) and fast-forwards it to what it follows (upstream), never over
# the user's own work: what it couldn't pull goes to the caller's missed, with why and what to run; Deck's source coming
# in sets deck=1 (rebuilt later). The reason comes from the repo's state, not from merge's exit (#4727): own commits are
# counted, an index.lock is another git at work, untracked files in the way are named.
pull_repos() {
  local r name n u b why err lock deck_src
  deck_src=$(readlink -f "${DECK_SRC:-$HOME/.local/src/deck}")
  while read -r r; do
    name=$(basename "$r")
    echo "==> $name"
    fetch_repo "$r" || { echo "    couldn't fetch, skipping"; missed+=("$name: couldn't fetch, not updated"); continue; }
    u=$(upstream "$r")
    if ! git -C "$r" rev-parse -q --verify "$u^{commit}" >/dev/null 2>&1; then
      # Nothing to follow: once read as 0 behind, "up to date" (#4727). Deck's own clone is detached at its pin on
      # purpose: update rebuilds it when the pin moves.
      b=$(git -C "$r" branch --show-current 2>/dev/null)
      if [[ -z $b && -z ${DECK_SRC:-} && $r == "$deck_src" ]]; then echo "    pinned (rebuilt when its pin moves)"; continue; fi
      if [[ -n $b ]]; then why="no upstream (branch $b)"; else why="not on a branch (at $(git -C "$r" rev-parse --short HEAD))"; fi
      echo "    $why: not updated"
      if [[ -n $b ]]; then missed+=("$name: $why, not updated: git -C $r branch -u origin/$b")
      else missed+=("$name: $why, not updated: git -C $r switch BRANCH"); fi
      continue
    fi
    n=$(git -C "$r" rev-list --count "HEAD..$u")
    if (( n == 0 )); then echo "    up to date"; continue; fi
    if [[ -n $(git -C "$r" status --porcelain --untracked-files=no) ]]; then
      echo "    $n new, but it has uncommitted changes: skipped (commit or stash them, then run this again)"
      missed+=("$name: $n new, not pulled over uncommitted changes (commit or stash them in $r)"); continue
    fi
    news_brief "$r" "HEAD..$u"
    if ! err=$(git -C "$r" merge -q --ff-only "$u" 2>&1); then
      lock=$(git -C "$r" rev-parse --path-format=absolute --git-path index.lock)
      if (( $(git -C "$r" rev-list --count "$u..HEAD" 2>/dev/null || echo 0) > 0 )); then
        echo "    has its own commits: skipped (rebase it by hand)"
        missed+=("$name: has its own commits, not pulled: git -C $r pull --rebase")
      elif [[ -e $lock ]]; then
        echo "    another git command is at work in it: skipped"
        missed+=("$name: $n new, not pulled: another git command was at work in it; run this again once it ends (if none is, remove $lock)")
      elif [[ $err == *"untracked working tree files"* ]]; then
        why=$(sed -n 's/^\t//p' <<<"$err" | head -5 | tr '\n' ' ')
        echo "    untracked files in the way: skipped (${why% })"
        missed+=("$name: $n new, not pulled: untracked files would be overwritten (${why% }); move them away, then run this again")
      else
        echo "    couldn't fast-forward: skipped"; sed 's/^/      /' <<<"$err"
        missed+=("$name: $n new, not pulled: $(head -1 <<<"$err") (git -C $r merge --ff-only $u)")
      fi
      continue
    fi
    # shellcheck disable=SC2034  # update's, read after the pull
    [[ $r == "$deck_src" ]] && deck=1
  done < <(repos | sort -u)
}

# update_lock: one update at a time (#4727). Two at once ran link.sh, dnf and the desktop's restart twice, and the second's
# pulls failed on the first's index.lock. The lock is held on an open file (update_lockfd) until the update ends; its
# re-exec in the new version (update) inherits it as ND_UPDATE_LOCK_FD. A child that may outlive the update (the desktop's
# restart) gets it closed, or the next update would find it still held.
update_lock() {
  local fd=${ND_UPDATE_LOCK_FD:-}
  if [[ $fd =~ ^[0-9]+$ ]] && flock -n "$fd" 2>/dev/null; then update_lockfd=$fd; return; fi
  mkdir -p "$cache"; exec {update_lockfd}>>"$cache/update.lock"
  if ! flock -n "$update_lockfd"; then
    exec {update_lockfd}>&-
    echo "Another nightdrive update is running (pid $(cat "$cache/update.pid" 2>/dev/null || echo "?")): wait for it to end, then run this again" >&2
    return 1
  fi
  echo $$ > "$cache/update.pid"
}
# The same for the Nightdrive repo, leaving out the commits whose every path is in the folder of a plugin that isn't on
# here (plugins/<id>/ of one that isn't installed, or is off): nothing in them reaches this desktop. A merge counts by its
# own changes (against its first parent); the merged commits count one by one.
behind_nightdrive() {
  local on
  [[ -e $HOME/.local/state/nightdrive/plugins.d/active ]] || plugins_installed >/dev/null
  on=$(cut -f1 "$HOME/.local/state/nightdrive/plugins.d/active" 2>/dev/null | tr '\n' ' ')
  git -C "$repo" log --format=tformat:@ --name-only --diff-merges=first-parent "HEAD..$(upstream "$repo")" 2>/dev/null | awk -v on=" $on" '
    function count() { if (started && (keep || !paths)) n++ }
    $0 == "@" { count(); started = 1; keep = 0; paths = 0; next }
    NF { paths++; if (!match($0, /^plugins\/[^\/]+\//) || index(on, " " substr($0, 9, RLENGTH - 9) " ")) keep = 1 }
    END { count(); print n + 0 }'
}

# whats_new COMMIT: the sections of CHANGELOG.md that weren't there at COMMIT (the releases since), newest first
whats_new() {
  SEEN=$(git -C "$repo" show "$1:CHANGELOG.md" 2>/dev/null | grep '^## ' || true) awk '
    BEGIN { n = split(ENVIRON["SEEN"], s, "\n"); for (i = 1; i <= n; i++) old[s[i]] = 1 }
    /^## / { on = !($0 in old) } on' "$repo/CHANGELOG.md"
}

# version: the release this checkout is at (its tag), how many changes past it, and the channel
version() {
  local d ch
  case $(git -C "$repo" branch --show-current) in main) ch=stable ;; dev) ch=dev ;; *) ch=custom ;; esac
  if ! d=$(git -C "$repo" describe --tags --long --match 'v[0-9]*.[0-9]*.[0-9]*' 2>/dev/null); then
    echo "Nightdrive, no release yet ($ch channel, $(git -C "$repo" rev-parse --short HEAD))"; return
  fi
  local tag=${d%-*-g*} rest=${d%-g*}; local n=${rest##*-}
  if (( n == 0 )); then echo "Nightdrive ${tag#v} ($ch channel)"
  else echo "Nightdrive ${tag#v}, and $n change$( (( n == 1 )) || echo s) since ($ch channel, ${d##*-g})"; fi
}

# update check: fetch only, count the new commits; notifies once per new count (nightdrive-update-check.timer, every 6 h).
# The notification is update.available's default rule (config/signals/system.json, #3778): its Update button runs the
# update in a terminal. With no bus it shows anyway (--or-notify).
check() {
  total=0
  # Not while an update runs: their fetches would meet on the same refs, and the update counts afresh at its end
  local fd; mkdir -p "$cache"; exec {fd}>>"$cache/update.lock"
  if ! flock -n "$fd"; then exec {fd}>&-; return 0; fi
  exec {fd}>&-
  while read -r r; do
    fetch_repo "$r" 30 2>/dev/null || continue
    if [[ $r == "$repo" ]]; then total=$(( total + $(behind_nightdrive) )); else total=$(( total + $(behind "$r") )); fi
  done < <(repos | sort -u)
  # System files that differ from the repo's (config/system/sync): on the machine Nightdrive is developed on, the checkout
  # is never behind origin, so these are what tells it to update (keyd's /etc config after #1731 went unseen, #1917)
  total=$(( total + $("$repo/config/system/sync" --check | wc -l) ))
  mkdir -p "$cache"
  echo "$total" > "$cache/updates"
  last=$(cat "$cache/updates-notified" 2>/dev/null || echo 0)
  if (( total > 0 && total != last )); then
    echo "$total" > "$cache/updates-notified"
    (( total == 1 )) && what="1 new change" || what="$total new changes"
    bus_signal update.available update "commits:=$total" "channel=$(channel_name)" "changes=$what" --or-notify
  fi
}
