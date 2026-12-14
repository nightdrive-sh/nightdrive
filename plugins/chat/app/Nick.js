.pragma library
// A person's colour (#5147): the same for a name everywhere, so a channel's runs are told apart at a glance without
// avatars. Soft hues at one lightness, readable on the window's dark ground.
function color(nick) {
    let h = 0
    for (let i = 0; i < nick.length; i++) h = (h * 31 + nick.charCodeAt(i)) % 360
    return Qt.hsla(h / 360, 0.5, 0.72, 1)
}
