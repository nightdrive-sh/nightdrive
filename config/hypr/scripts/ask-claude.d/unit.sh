# Sourced by ask-claude: a turn as a transient systemd user unit (log 4039, Dashboard #2244), so it outlives
# Quickshell's restart and the launcher that started it. The unit runs `ask-claude --run` (run.sh), which appends
# Claude's events to the conversation's events.jsonl; whoever shows the conversation reads that file, not the process.
# Each conversation's turn runs in a unit of its own ($UNIT-ID, #4502), so one moved to a window goes on beside the
# toast's next and other windows'. The toast still has one turn at a time: its `current` conversation's (active), which
# a conversation moved to a window stops being (--detach). Without a user manager (the sandbox) the turn runs under
# setsid instead, and its pid file says whether it still runs.
#   events.jsonl: Claude Code's stream-json, one object a line, and Nightdrive's own around each turn:
#     {"type":"nightdrive_turn","prompt":…,"at":ms[,"dictated":true][,"attachments":[{name,size,type}]][,"followup":ID]}   written
#       here, before the unit starts; prompt is what the user asked, run.sh adds the attachments' block for Claude
#     {"type":"nightdrive_end","status":done|error|timeout|cancelled,"message":…,"at":ms}   run.sh, or seal() here
#     {"type":"nightdrive_title","title":…,"at":ms}   Claude's name for it (title.sh, #4502), once, after a turn
# shellcheck shell=bash
# The parts share their globals with ask-claude, which sources them all (shellcheck can't follow its loop)
# shellcheck disable=SC2034,SC2154

# The caller's variables a unit gets too: the user manager has none of a terminal's. CLAUDE_CONFIG_DIR, so the turn
# reads the server from the account's .claude.json that ready() found it in (setup.sh, #4920)
pass_env=(); [[ -n ${CLAUDE_CONFIG_DIR:-} ]] && pass_env=(-E CLAUDE_CONFIG_DIR)
systemd_here() { [[ -S ${XDG_RUNTIME_DIR:-/run/user/$UID}/systemd/private ]] && command -v systemd-run >/dev/null; }

current_id() { local id; read -r id 2>/dev/null <"$ask_state/current" && [[ $id =~ ^[0-9a-f-]{36}$ ]] && echo "$id"; }

# Whether the toast's current conversation's turn runs now
active() { local id; id=$(current_id) && running_id "$id"; }

# Whether conversation $1's turn runs (the shared $UNIT: a turn started before each had its own)
running_id() {
  local id=$1 pid
  if systemd_here; then
    systemctl --user is-active -q "$UNIT-$id" && return 0
    [[ $(current_id) == "$id" ]] && systemctl --user is-active -q "$UNIT"; return
  fi
  read -r pid 2>/dev/null <"$(conv_dir "$id")/pid" && kill -0 "$pid" 2>/dev/null
}

# The ids of the conversations whose turns run now, one a line (ask-claude list)
running_ids() {
  if systemd_here; then
    active && current_id
    systemctl --user list-units --state=active --plain --no-legend "$UNIT-*" 2>/dev/null \
      | sed -n "s/^$UNIT-\([0-9a-f-]\{36\}\)\.service.*/\1/p"
    return 0
  fi
  local d pid
  for d in "$ask_state"/*/pid; do
    read -r pid 2>/dev/null <"$d" && kill -0 "$pid" 2>/dev/null && basename "${d%/pid}"
  done
  return 0
}

end_line() {   # status message
  jq -cn --arg s "$1" --arg m "${2:-}" --argjson at "$(now_ms)" '{ type: "nightdrive_end", status: $s, message: $m, at: $at }'
}

# A turn that ended without saying so (killed with the session, the machine off) gets its end, so nothing waits on it
seal() {   # id status message
  local ev; ev="$(conv_dir "$1")/events.jsonl"
  [[ -s $ev ]] || return 0
  # Its last line but a title (title.sh), which may come after the end
  [[ $(grep -vF '"type":"nightdrive_title"' "$ev" | tail -n1 | jq -r '.type? // empty' 2>/dev/null) == nightdrive_end ]] && return 0
  end_line "$2" "$3" >>"$ev"
}

# A command that outlives the unit: a notification's buttons are waited on after the turn has ended, and the unit's
# processes go with it
detach() {
  if systemd_here; then systemd-run --user --collect --quiet -E PATH "${pass_env[@]}" -- "$@" >/dev/null 2>&1
  else setsid -f "$@" >/dev/null 2>&1 </dev/null; fi
}

# Conversations untouched for KEEP_DAYS go, with their results and downloads (log 4039): as a turn starts, and as
# the list is read (ask-claude list) and at Quickshell's start (--current), so they don't outlast the docs' week until Ask Claude is used again (#4735)
prune_old() { find "$ask_state" -mindepth 1 -maxdepth 1 -type d -mtime +"$KEEP_DAYS" -exec rm -rf {} + 2>/dev/null; return 0; }

# Starts a turn: prints {"id"} or {"error"}, and returns 4 only for "busy" (one runs). mode: toast | window | notify
# (run.sh). resume: an existing conversation's id. A window's turn waits only on its own conversation, and isn't the
# toast's `current`. Under a lock: two starts a moment apart both passed the busy check before either turn ran, and the
# later took `current` from the earlier (#4735)
start_turn() {   # id mode name resume prompt
  local lock rc
  # shellcheck disable=SC2174   # 700 matters here, ask's own; its parent is the usual state folder
  mkdir -p -m 700 "$ask_state" && exec {lock}>"$ask_state/.start.lock" || { jq -cn '{ error: "Ask Claude has no folder" }'; return 1; }
  if ! flock -w 20 "$lock"; then
    exec {lock}>&-; jq -cn '{ error: "busy" }'; return 4
  fi
  start_locked "$@"
  rc=$?
  exec {lock}>&-
  return "$rc"
}

start_locked() {   # id mode name resume prompt
  local id=$1 mode=$2 name=$3 resume=$4 prompt=$5 dir unit="$UNIT-$1"
  if [[ $mode == window || $mode == round ]]; then   # a follow-up's round (#5540) waits only on its own conversation too
    running_id "$id" && { jq -cn '{ error: "busy" }'; return 4; }
  elif active || { [[ -n $resume ]] && running_id "$id"; }; then
    jq -cn '{ error: "busy" }'; return 4
  fi
  dir=$(conv_dir "$id")
  # shellcheck disable=SC2174   # 700 matters on these two, ask's own; their parents are the usual state folders
  mkdir -p -m 700 "$ask_state" "$dir" && touch "$dir" || { jq -cn '{ error: "Ask Claude has no folder" }'; return 1; }
  prune_old
  # --attach's files (ask-claude's global `attach`, #4439), copied into the conversation before anything says it began
  local attached='[]' err
  if (( ${#attach[@]} )); then
    if ! attached=$(python3 "$attachments" copy "$dir" "${attach[@]}" 2>"$dir/attach.err"); then
      err=$(tail -n1 "$dir/attach.err"); rm -f "$dir/attach.err"
      [[ -n $err ]] || err="The files weren't attached"
      jq -cn --arg e "$err" '{ error: $e }'; echo "$err" >&2; return 2
    fi
    rm -f "$dir/attach.err"
  fi
  [[ $mode == window || $mode == round ]] || printf '%s\n' "$id" >"$ask_state/current"
  # dictated (ask-claude's global): the toast strips the unsure mark from this turn's answer, after a restart too
  jq -cn --arg p "$prompt" --argjson at "$(now_ms)" --argjson d "$(( ${dictated:-0} ? 1 : 0 ))" --argjson a "$attached" --arg f "${followup:-}" \
    '{ type: "nightdrive_turn", prompt: $p, at: $at } + (if $d == 1 then { dictated: true } else {} end)
     + (if ($a | length) > 0 then { attachments: $a } else {} end)
     + (if $f != "" then { followup: $f } else {} end)' >>"$dir/events.jsonl"
  local cmd=("$scripts/ask-claude" --run "$id" "$mode" ${name:+--name "$name"} ${resume:+--resume})
  (( ${dictated:-0} )) && cmd+=(--dictated)
  cmd+=(-- "$prompt")
  if systemd_here; then
    # RuntimeMaxSec only backs up run.sh's own limit, which can say the turn ran out of time. KillMode=mixed: Cancel's
    # SIGTERM goes to run.sh alone, which stops Claude and writes the end before the rest is killed
    if ! systemd-run --user --unit "$unit" --collect --quiet -E PATH "${pass_env[@]}" -p RuntimeMaxSec=$(( LIMIT + 60 )) \
           -p KillMode=mixed --description "Ask Claude" -- "${cmd[@]}" >/dev/null 2>"$dir/start.err"; then
      # Its own reason, not "busy": that said "Claude is still working" with nothing running (#4735). Busy only when
      # the unit is there after all
      local err; err=$(grep -v '^[[:space:]]*$' "$dir/start.err" | tail -n1); rm -f "$dir/start.err"
      [[ -n $err ]] || err="Ask Claude's turn didn't start"
      if systemctl --user is-active -q "$unit"; then jq -cn '{ error: "busy" }'; return 4; fi
      seal "$id" error "$err"
      jq -cn --arg e "$err" '{ error: $e }'; echo "$err" >&2; return 1
    fi
    rm -f "$dir/start.err"
  else
    setsid -f "${cmd[@]}" >/dev/null 2>&1 </dev/null {lock}>&-   # the turn mustn't hold the lock on
    # Its pid file is what says it runs: the lock waits for it, or for the end of a turn that ended first
    local i
    for (( i = 0; i < 50; i++ )); do
      [[ -e $dir/pid ]] && break
      [[ $(tail -n1 "$dir/events.jsonl" 2>/dev/null | jq -r '.type? // empty' 2>/dev/null) == nightdrive_end ]] && break
      sleep 0.1
    done
  fi
  jq -cn --arg id "$id" '{ id: $id }'
}

# Cancel (Ask Claude's ⌃C, the working notification's Cancel): run.sh writes "cancelled" as it stops. With an
# id (a window's ⌃C), that conversation's turn, wherever it runs
cancel_turn() {   # [id]
  local id=${1:-} pid i
  if [[ -z $id ]]; then id=$(current_id) || return 0; fi
  if systemd_here; then
    systemctl --user stop "$UNIT-$id" 2>/dev/null
    [[ $(current_id) == "$id" ]] && systemctl --user stop "$UNIT" 2>/dev/null
  elif read -r pid 2>/dev/null <"$(conv_dir "$id")/pid" && kill -TERM "$pid" 2>/dev/null; then
    for (( i = 0; i < 50; i++ )); do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
  fi
  seal "$id" cancelled ""
}

# Conversation $1 moved to a window of its own (#4502): no longer the toast's, which may start another at once, and
# doesn't take it back after a restart
detach_turn() { [[ $(current_id) == "$1" ]] && rm -f "$ask_state/current"; return 0; }

# The latest conversation, for the toast after Quickshell's restart: {id, running, last (ms)}, or {} when none
current_turn() {
  local id run=false ev last
  prune_old   # Quickshell asks at every start: the week holds without a turn or the history opened
  id=$(current_id) && ev="$(conv_dir "$id")/events.jsonl" && [[ -s $ev ]] || { echo '{}'; return; }
  if active; then run=true; else seal "$id" error "Stopped before it answered"; fi
  last=$(( $(stat -c %Y "$ev") * 1000 ))
  jq -cn --arg id "$id" --argjson r "$run" --argjson l "$last" '{ id: $id, running: $r, last: $l }'
}
