# shellcheck shell=bash disable=SC2034,SC2154
# Part of install.sh (sourced): how it talks. Its phases and steps, warnings, and what it says when something stops it.
# Plain escapes and ASCII: this runs before anything is installed, often on the text console of a fresh Fedora, whose
# font and 8 colours are all there is. No colours when the output isn't a terminal, or with NO_COLOR (no-color.org).

colours() {  # colours on|off
  if [[ $1 == on ]]; then
    c_0=$'\e[0m' c_bold=$'\e[1m' c_dim=$'\e[2m' c_head=$'\e[1;35m' c_ok=$'\e[1;32m' c_warn=$'\e[1;33m' c_err=$'\e[1;31m'
  else c_0="" c_bold="" c_dim="" c_head="" c_ok="" c_warn="" c_err=""; fi
}
if [[ -t 1 && -z ${NO_COLOR:-} && ${TERM:-dumb} != dumb ]]; then colours on; else colours off; fi
# The text's width: the terminal's, but no wider than what reads well
cols=$(stty size 2>/dev/null </dev/tty | cut -d' ' -f2 || true)
[[ ${cols:-} =~ ^[0-9]+$ ]] && (( cols >= 60 )) || cols=80
(( cols <= 100 )) || cols=100

PHASES=6; phase_n=0; at=""
phase() { phase_n=$((phase_n + 1)); at=$1; printf '\n%s[%d/%d] %s%s\n' "$c_head" "$phase_n" "$PHASES" "$1" "$c_0"; }
step() { at_step=$1; printf '%s  ->%s %s%s%s\n' "$c_head" "$c_0" "$c_bold" "$1" "$c_0"; }
info() { printf '     %s\n' "$@"; }
warn() { printf '%s  !  %s%s\n' "$c_warn" "$1" "$c_0"; shift; (( $# == 0 )) || info "$@"; }
title() { printf '\n%s%s%s\n' "$c_bold" "$1" "$c_0"; }
# row LABEL TEXT...: a label and its lines, each wrapped to the width
row() {
  local label=$1 l t; shift
  for t; do
    while IFS= read -r l; do printf '  %s%-12s%s %s\n' "$c_head" "$label" "$c_0" "${l% }"; label=""; done \
      < <(fold -s -w $((cols - 16)) <<<"$t")
  done
}
# The scripts install.sh runs (setup-user.sh) have "==>" headings of their own: here they are steps of a phase
as_steps() { sed -u "s/^==> \(.*\)/$c_head  ->$c_0 $c_bold\1$c_0/; t; s/^/     /"; }

# die MESSAGE [WHAT TO DO...]: nothing has been changed yet
die() {
  printf '%sError:%s %s\n' "$c_err" "$c_0" "$1" >&2; shift
  (( $# == 0 )) || printf '       %s\n' "$@" >&2
  exit 1
}

# An install that stops halfway (set -e) ended with whatever the failed command said. Now it says where it was, and that
# it can simply be run again. started: from sudo on, when something may have changed
started=0; failed_cmd=""; at_step=""; keepalive=""
on_exit() {
  local rc=$1
  [[ -z $keepalive ]] || kill "$keepalive" 2>/dev/null || true
  (( rc && started )) || return 0
  {
    printf '\n%sThe install stopped at: %s%s%s\n' "$c_err" "$at" "${at_step:+ > $at_step}" "$c_0"
    if (( rc == 130 )); then echo "  You stopped it (Ctrl+C)."
    else echo "  Failed (exit $rc), the error is above: ${failed_cmd:-unknown}"; fi
    (( phase_n >= 5 )) || echo "  The login screen and the boot splash are still as they were."
    [[ -z $(kept_list) ]] || { echo "  Your settings that were moved aside:"; kept_list | sed 's/^/    /'; }
    printf '\n%sWhat to do%s\n' "$c_bold" "$c_0"
    echo "  Run it again, it's safe and skips what is done. A lost connection or a busy mirror is the usual reason:"
    echo "    $again"
    echo "  If it stops at the same place, report it with the lines above:"
    echo "    https://github.com/nightdrive-sh/nightdrive/issues/new/choose"
  } >&2
}
watch_errors() {
  set -E
  trap 'failed_cmd=$BASH_COMMAND' ERR
  trap 'on_exit $?' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM HUP
}
