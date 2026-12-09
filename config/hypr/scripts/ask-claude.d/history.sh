# Sourced by ask-claude list: the conversations kept (KEEP_DAYS after their last turn), newest first, from each one's
# events.jsonl and results.json (Dashboard #2244; the launcher's history row is #2246).
#   [{id, title, started, last, turns, status: running|done|error|timeout|cancelled, results}]   times in ms
# shellcheck shell=bash
# The parts share their globals with ask-claude, which sources them all (shellcheck can't follow its loop)
# shellcheck disable=SC2034,SC2154

list_turns() {   # json: 1 for JSON, else one tab-separated line each
  local json=$1 running ev dir out=()
  prune_old   # a week gone by without a turn: unit.sh
  running=$(running_ids)
  for ev in "$ask_state"/*/events.jsonl; do
    [[ -s $ev ]] || continue
    dir=${ev%/events.jsonl}
    # Only Nightdrive's own lines: Claude's partial messages make up most of the file
    out+=("$(grep -F '"type":"nightdrive_' "$ev" | jq -cs --arg id "${dir##*/}" --arg run "$running" \
      --argjson results "$(jq '.cards | length' "$dir/results.json" 2>/dev/null || echo 0)" '
        (map(select(.type == "nightdrive_turn"))) as $t | select($t | length > 0)
        # The title Claude gave (title.sh, #4502) names it, else the first request; it may come after the end of a
        # turn, so the rest is read without it
        | (map(select(.type == "nightdrive_title")) | last | .title?) as $named
        | (map(select(.type != "nightdrive_title")) | last) as $end
        | { id: $id, title: ($named // ($t[0].prompt | split("\n")[0] | .[0:120])), started: $t[0].at, last: $end.at,
            turns: ($t | length),
            status: (if ($run | split("\n") | index($id)) then "running" elif $end.type == "nightdrive_end" then $end.status else "error" end),
            results: $results }' 2>/dev/null)")
  done
  printf '%s\n' "${out[@]}" | jq -cs 'map(select(. != null)) | sort_by(-.last)' | {
    if (( json )); then cat
    else jq -r '.[] | [.id, (.last / 1000 | floor | strflocaltime("%Y-%m-%d %H:%M")), .status, .title] | @tsv'; fi
  }
}
