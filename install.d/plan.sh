# shellcheck shell=bash disable=SC2034,SC2154
# Part of install.sh (sourced): what this run will do, said before anything is changed. The same on every run and in
# --dry-run, which adds the packages' names and stops.

# The lists' packages not here yet (groups, @…, left out: dnf installs what of them is missing)
missing_packages() {
  local lists=("$repo/packages.txt" "$repo/packages-hyprland.txt" ${own_pkgs:+"$own_pkgs"}) p
  while read -r p; do rpm -q --whatprovides "$p" >/dev/null 2>&1 || echo "$p"; done \
    < <("$repo/config/system/packages" "${lists[@]}" | grep -v '^@')
}

# What Nightdrive does to an sshd that stays on (Remote login's setup, config/system/sshd*.conf)
ssh_rules() {
  local t="stays on"
  (( firewall )) && t+=", but only over Tailscale and on the networks you are on now"
  t+=". No root login"
  (( ssh_keys )) && t+=", and no passwords, as you have a key"
  echo "$t"
}

show_plan() {
  local n apps other adds
  n=$(grep -c . <<<"$missing" || true)
  if (( n )); then adds="$n packages and what they need, Hyprland among them (from Nightdrive's own COPR), and Claude Code"
  else adds="no packages: they are all here already"; fi
  apps=$(chosen_names app); other=$(chosen_names other)
  printf '\n%sNightdrive installer%s: %s\n' "$c_head" "$c_0" "$machine_desc"
  (( wrong_version )) && warn "Made for Fedora 44 and 45; this is $os_name. It may not work here."
  title "What happens"
  row "Adds" "$adds" \
    ${apps:+"Nightdrive's apps: $apps"} ${other:+"and: $other"}
  (( nvidia )) && row "" "NVIDIA's driver from RPM Fusion (--no-nvidia leaves it alone)"
  (( guest_agent )) && row "" "qemu-guest-agent, for the host's shutdown and clock"
  row "Updates" "the whole system (dnf upgrade)"
  if (( greeter )); then
    row "Login" "Nightdrive's login screen$([[ -z $dm || $ours == 1 ]] || echo ", in place of $dm")$( (( autologin )) && echo ". The desktop starts at boot, locked" || true) (--no-greeter, --no-autologin)"
  elif (( !other_dm )); then row "Login" "a text login (greetd), which starts the desktop"
  else row "Login" "stays as it is: pick Hyprland there"; fi
  (( to_graphical )) && row "" "the computer boots to it, not to a text console"
  (( splash )) && row "Boot" "Nightdrive's boot splash, the GRUB menu hidden (--no-splash)"
  [[ -z $kb_set ]] || row "Keyboard" "$kb_set"
  (( kb_ask && dry )) && row "Keyboard" "asks for the layout (still the image's us)"
  case $ssh in
    off) row "SSH" "turned off: Fedora Minimal has it on, and nobody is using it here. Settings > Remote login turns it on" ;;
    on) row "SSH" "$(ssh_rules)" ;;
  esac
  case $fw in
    none) row "Firewall" "turned on (firewalld), as this computer has none. Open: SSH, ports above 1024 (LocalSend, AirPlay)${fw_ports:+ and those in use now ($fw_ports)}" ;;
    other*) row "Firewall" "${fw#other } stays as it is: what LocalSend, AirPlay and SSH need is for you to open" ;;
    off) row "Firewall" "firewalld is turned off here, and stays off" ;;
    *) (( !fw_desktop )) || row "Firewall" "a desktop's settings, as on Fedora KDE: ports above 1024 open (LocalSend, AirPlay)" ;;
  esac
  [[ -z $power ]] || row "Power" "$power stays, in place of the tuned-ppd Nightdrive would install"
  (( mako )) && row "mako" "turned off: Nightdrive shows the notifications itself"
  (( other_dm )) && row "GTK apps" "get Nightdrive's fonts, icons and dark colours, in your other desktop too"
  [[ $remix != aurora ]] || row "Aurora" "its kernel, Mesa, boot loader and speaker protection stay its own"
  if (( remove && ${#removable[@]} )); then row "Removes" "${removable[*]}" "and what needs them"
  else row "Removes" "nothing: your packages, apps and files stay"; fi
  row "Yours" "settings Nightdrive has its own for (~/.config/hypr, kitty…) move to NAME.bak-TIME. The end lists them"
}

# Shown only by --dry-run
show_details() {
  title "Optional parts"
  show_parts
  echo; echo "  Their ids, for --with and --without:"
  echo "${ids[*]}" | fold -s -w $((cols - 4)) | sed 's/^/    /'
  title "Packages to add"
  if [[ -n $missing ]]; then echo $missing | fold -s -w $((cols - 2)) | sed 's/^/  /'; else echo "  none"; fi
  if (( !remove && ${#removable[@]} )); then
    title "Not removed, but a Mac seldom uses them (--remove-unused)"
    echo "${removable[*]}" | fold -s -w $((cols - 2)) | sed 's/^/  /'
  fi
  printf '\nA dry run: nothing was changed.\n'
}
