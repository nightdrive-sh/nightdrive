#!/bin/bash
# Installs Nightdrive in one line: the website serves this file at nightdrive.sh/install (its build copies it from main,
# with PINNED filled in).
#   curl --proto '=https' --tlsv1.2 -fsSL https://nightdrive.sh/install | bash
#   curl --proto '=https' --tlsv1.2 -fsSL https://nightdrive.sh/install | bash -s -- --dev --with deck   # the options go on to install.sh
# Clones the repo into ~/dotfiles (installing git first: a fresh Fedora lacks it) and runs ./install.sh there, which asks
# on the terminal as it does when started by hand. --dev clones the dev branch, the dev channel (`nightdrive channel`).
# A ~/dotfiles that is already a Nightdrive clone is used (a second run after a failed install), switched to the asked
# channel's branch first; anything else there stops it.
# Everything is in main(), called on the last line: bash reads a piped script as it runs it, so a download cut short
# runs nothing, and no command can read the rest of the script as its input.
set -euo pipefail

REPO_URL=https://github.com/nightdrive-sh/nightdrive.git
DIR=$HOME/dotfiles
# The release commit the website vouches for: its build (tools/build-install.py) writes main's commit here, and its
# publish.sh checks it against the release tag. A fresh stable install checks that commit out, so a commit pushed to
# GitHub's main behind the release's back isn't what runs. Empty in the repo: run from a clone, nothing is pinned.
PINNED=""

# The steps and errors in install.sh's colours (install.d/say.sh), which isn't here yet. None without a terminal or with
# NO_COLOR.
c_head="" c_err="" c_0=""
[[ -t 1 && -z ${NO_COLOR:-} && ${TERM:-dumb} != dumb ]] && c_head=$'\e[1;35m' c_err=$'\e[1;31m' c_0=$'\e[0m'
say() { printf '%s  ->%s %s\n' "$c_head" "$c_0" "$*"; }
die() { printf '%sError:%s %s\n' "$c_err" "$c_0" "$*" >&2; exit 1; }

# Whether an existing ~/dotfiles is Nightdrive's own clone: its origin must be exactly one of the project's addresses,
# https or ssh, with or without .git. A substring match let any URL that merely contains the name pass
# (github.com/someone/nightdrive-sh/nightdrive-fork, evil.example/nightdrive-sh/nightdrive), and install.sh would
# then run that repo's code. A clone made before the repo moved to the nightdrive-sh organisation still has the old
# address (jarilehtinen/nightdrive), which GitHub redirects.
is_nightdrive_origin() {
  local url=${1%.git} owner
  for owner in nightdrive-sh jarilehtinen; do
    case $url in
      "https://github.com/$owner/nightdrive" | "git@github.com:$owner/nightdrive" | \
        "ssh://git@github.com/$owner/nightdrive") return 0 ;;
    esac
  done
  return 1
}

# An existing clone is put on the asked channel's branch (--dev or not), as `nightdrive channel` would: without this a
# --dev run over a stable clone went on silently with main. Never over uncommitted changes: it stops and says so.
use_clone() {
  local want=$1 cur
  # A clone cut off (killed, power lost) leaves .git with the right origin and no commit or files checked out: install.sh
  # would then be missing, or part of the tree when it was cut off during the checkout (#4728)
  if ! git -C "$DIR" rev-parse -q --verify HEAD >/dev/null || [[ ! -f $DIR/install.sh ]] ||
    [[ -n $(git -C "$DIR" ls-files --deleted) ]]; then
    die "$DIR is an unfinished Nightdrive clone (its download was cut off, or files are missing): move it aside (mv $DIR $DIR.old) and run this again."
  fi
  cur=$(git -C "$DIR" branch --show-current)
  if [[ $cur != "$want" ]]; then
    if [[ -n $(git -C "$DIR" status --porcelain --untracked-files=no) ]]; then
      die "$DIR is on ${cur:-no branch} and has uncommitted changes, so it wasn't switched to $want. Commit or stash" \
        "them (or move $DIR aside), then run this again."
    fi
    say "Switching the Nightdrive clone in $DIR from ${cur:-no branch} to $want"
    git -C "$DIR" fetch -q origin "$want"
    if git -C "$DIR" rev-parse -q --verify "refs/heads/$want" >/dev/null; then
      git -C "$DIR" switch -q "$want"
    else
      git -C "$DIR" switch -q -c "$want" --track "origin/$want"
    fi
    # Only forward: a local branch with commits of its own stops here rather than losing them
    git -C "$DIR" merge -q --ff-only "origin/$want" ||
      die "The local $want branch in $DIR has commits that aren't on origin/$want: move them aside, then run this again."
  fi
  say "Using the Nightdrive clone already in $DIR ($want)"
}

# The fresh clone's main is put on PINNED, which must be in its history; if it isn't, the clone goes and nothing is
# installed. Later updates (nightdrive update) go forward from there as usual.
pin_clone() {
  [[ -n $PINNED ]] || return 0
  if ! git -C "$DIR" merge-base --is-ancestor "$PINNED" HEAD 2>/dev/null; then
    rm -rf "$DIR"
    # A release only moves main forward, so this means a rewritten main or a tampered site: never install either.
    die "The release nightdrive.sh names ($PINNED) isn't in GitHub's main, so nothing was installed. Please report" \
      "it: https://github.com/nightdrive-sh/nightdrive/issues"
  fi
  git -C "$DIR" reset -q --hard "$PINNED"
  say "Nightdrive at the release commit ${PINNED:0:7}"
}

main() {
  local branch=main args=() a
  for a in "$@"; do
    if [[ $a == --dev ]]; then branch=dev; else args+=("$a"); fi
  done
  (( EUID )) || die "Run this as your own user, not root: sudo asks for the password when it's needed."
  command -v dnf >/dev/null || die "Nightdrive installs on Fedora 44 or 45 (dnf not found)."

  # The pipe is curl's: install.sh asks its questions only when its input is a terminal, so give it the terminal.
  # Without one (a script, ssh without -t) it doesn't ask and installs the defaults, as install.sh does then.
  if { : </dev/tty; } 2>/dev/null; then exec </dev/tty; fi

  if [[ -e $DIR ]]; then
    local origin; origin=$(git -C "$DIR" remote get-url origin 2>/dev/null || true)
    if is_nightdrive_origin "$origin"; then
      use_clone "$branch"
    else
      die "$DIR is already there and isn't a Nightdrive clone: move it aside (mv $DIR $DIR.old) and run this again."
    fi
  else
    if ! command -v git >/dev/null; then
      say "Installing git"
      sudo dnf install -y git
    fi
    say "Cloning Nightdrive ($branch) into $DIR"
    git clone --branch "$branch" "$REPO_URL" "$DIR" ||
      die "Nightdrive couldn't be downloaded. Check the network (on Wi-Fi: nmcli device wifi connect \"Name\" --ask)," \
        "then run this again."
    [[ $branch != main ]] || pin_clone
  fi
  cd "$DIR"
  exec ./install.sh "${args[@]}"
}

main "$@"
