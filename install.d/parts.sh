# shellcheck shell=bash disable=SC2034,SC2154
# Part of install.sh (sourced): the optional parts (plugins.txt and the plugin folders, plugins/<id>/), ticked by the
# options or by hand (--choose), and installed at the end.
ids=(); names=(); descs=(); groups=(); bundled=(); on=(); order=()
declare -A group_title=([app]="Nightdrive apps" [recommended]="Recommended apps" [webapp]="Web apps" [plugin]="Plugins")

read_parts() {  # read_parts all|none|defaults|""
  local id name _ desc def group dir g i
  while IFS=$'\t' read -r id name _ desc def _ _ group dir _; do
    ids+=("$id"); names+=("$name"); descs+=("$desc"); groups+=("$group"); on+=("$([[ $def == on ]] && echo 1 || echo 0)")
    # An app with bundled=no (Garage) is listed with the apps but not ticked: one to pick, not one every install gets
    bundled+=("$([[ $group == app ]] && ! grep -qx 'bundled=no' "$dir/plugin.conf" 2>/dev/null && echo 1 || echo 0)")
  done < <("$repo/bin/nightdrive" plugins)
  # Shown by group like the launcher's Install menu; installed in the file's order. order: row number - 1 → index
  for g in app recommended webapp plugin; do
    for i in "${!ids[@]}"; do [[ ${groups[i]} == "$g" ]] && order+=("$i"); done
  done
  case $1 in
    all) on=("${on[@]/*/1}") ;;
    none) on=("${on[@]/*/0}") ;;
  esac
  for i in "${!ids[@]}"; do [[ " ${ALWAYS[*]} " == *" ${ids[i]} "* || ${bundled[i]} == 1 ]] && on[i]=1; done
  return 0
}
# --with/--without: ids (or names) separated by commas
toggle_listed() {  # toggle_listed LIST 0|1
  local list w i found
  IFS=, read -ra list <<<"$1"
  for w in "${list[@]}"; do
    [[ -n $w ]] || continue
    found=0
    for i in "${!ids[@]}"; do
      [[ ${ids[i],,} == "${w,,}" || ${names[i],,} == "${w,,}" ]] && { on[i]=$2; found=1; }
    done
    (( found )) || { echo "unknown optional part: $w (available: ${ids[*]})" >&2; exit 2; }
  done
}
all_on() { [[ " ${on[*]} " != *" 0 "* ]]; }
box() { if (( $1 )); then printf '[%sx%s]' "$c_ok" "$c_0"; else printf '[ ]'; fi; }
# After the parts: "Install all", then the removals (a Mac's, packages-remove-asahi.txt)
show_parts() {
  local i r w=$((cols - 28)) prev=""
  for r in "${!order[@]}"; do
    i=${order[r]}
    [[ ${groups[i]} != "$prev" ]] && { title "  ${group_title[${groups[i]}]:-${groups[i]}}"; prev=${groups[i]}; }
    printf '  %2d %s %-17s %s\n' $((r + 1)) "$(box "${on[i]}")" "${names[i]}" "${descs[i]:0:w}"
  done
  echo
  printf '  %2d %s %-17s %s\n' $((${#ids[@]} + 1)) "$(box "$(all_on && echo 1 || echo 0)")" "Install all" "every optional part above"
  (( ${#removable[@]} )) || return 0
  printf '  %2d %s %-17s %s\n' $((${#ids[@]} + 2)) "$(box "$remove")" "Remove unused" "${#removable[@]} packages a Mac seldom uses:"
  echo "${removable[*]}" | fold -s -w "$w" | sed 's/^/                           /'
}
choose_parts() {
  local ans a all_row=$((${#ids[@]} + 1)) removal_row=$((${#ids[@]} + 2))
  echo
  echo "Optional parts. Everything else is the same on every install; these can also be added later (launcher ›"
  echo "System › Install). Type numbers to tick or untick (e.g. 2 5), a = all, n = none, Enter continues."
  while true; do
    show_parts; echo
    read -rp "Toggle (Enter to continue): " ans
    [[ -z $ans ]] && break
    for a in $ans; do
      case $a in
        a) on=("${on[@]/*/1}") ;;
        n) on=("${on[@]/*/0}") ;;
        *) if [[ $a =~ ^[0-9]+$ ]] && (( a >= 1 && a <= ${#ids[@]} )); then on[order[a-1]]=$(( 1 - on[order[a-1]] ))
           elif [[ $a == "$all_row" ]]; then if all_on; then on=("${on[@]/*/0}"); else on=("${on[@]/*/1}"); fi
           elif [[ $a == "$removal_row" ]] && (( ${#removable[@]} )); then remove=$(( 1 - remove ))
           else echo "  not a number from the list: $a"; fi ;;
      esac
    done
  done
}
# The chosen ones' names by group ("app", or the rest), for the plan
chosen_names() {  # chosen_names app|other
  local i out=""
  for i in "${!ids[@]}"; do
    [[ ${on[i]} == 1 ]] || continue
    if [[ ${groups[i]} == app ]]; then [[ $1 == app ]] || continue; else [[ $1 == other ]] || continue; fi
    out+="${out:+, }${names[i]}"
  done
  echo "$out"
}
