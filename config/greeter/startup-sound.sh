# The startup sound, once: startup-sound.sh FILE.wav. Played by the login screen's intro (LoginView.qml) and, where the
# disk's password was the login password and there is no login screen, as the desktop opens (hypr/scripts/boot-lock).
# Says "playing" as it starts. Run with sh: the greeter's copy in /etc/greetd is read but not executed (SELinux).
#
# At boot the screen comes up before PipeWire has its outputs, and a sound started then went nowhere: it waits (at most
# 4 s) for the default output, on a Mac (asahi-audio, Aurora's sgv2) for the speakers' filter, the headphone jack or
# Bluetooth: the raw speakers come before the filter.
i=0
while [ $i -lt 40 ]; do
  case $(wpctl inspect @DEFAULT_AUDIO_SINK@ 2>/dev/null | sed -n 's/^.* node.name = "\(.*\)"$/\1/p') in
    audio_effect.*|sgv2.voicing.*|bluez_*|*Headphones*) break ;;
    ?*) [ -d /usr/share/asahi-audio ] || break ;;
  esac
  sleep 0.1; i=$((i + 1))
done
[ $i -gt 0 ] && sleep 0.3    # just came up: a moment for it to be linked to the speakers
echo playing
# Apart from the caller: a view whose screen goes (a hotplug at boot) took the sound with it. node.dont-move: EasyEffects,
# started with the session, would move it into its own sink, which isn't linked to the output yet
exec setsid -f pw-play --volume 0.7 -P "{ node.dont-move = true }" "$1"
