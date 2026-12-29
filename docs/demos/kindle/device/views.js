// Home, Today and Deck: what the Home window, Companion's Today and Deck have, as far as one would use it from here

function lightsOn() { var n = 0, i; for (i = 0; i < DATA.rooms.length; i++) n += DATA.rooms[i].on; return n; }
function lightsLine() { var n = lightsOn(); return n ? n + (n === 1 ? " light on" : " lights on") : "Lights off"; }

// A room's lights: one button, all of them on or off. The number says how many burn
function lightButton(i, w) {
  var r = DATA.rooms[i];
  return button(w, r.on ? (r.lights > 1 ? r.on + " of " + r.lights + " on" : "On") : "Off", "light", i, r.on > 0);
}
function homeView(box) {
  var w = box.w - 2 * M, bw = w > 850 ? 230 : 210, blocks = [], i, r;
  function row(name, temp, hum, last) {
    return '<table class="line" width="' + w + '" height="124"><tr><td>' + name + '</td><td width="190" class="temp">' + temp +
      '</td><td width="' + (w > 850 ? 150 : 110) + '" class="small">' + hum + ' %</td><td width="' + bw + '">' + last + "</td></tr></table>";
  }
  blocks.push({ h: 124, html: row("Outside", DATA.outside.temp + "°", DATA.outside.hum, "") });
  for (i = 0; i < DATA.rooms.length; i++) {
    r = DATA.rooms[i];
    blocks.push({ h: 124, html: row(r.name, deg(r.temp), r.hum, '<div id="light' + i + '">' + lightButton(i, bw) + "</div>") });
  }
  blocks.push({ h: 124, html: '<table class="line" width="' + w + '" height="124"><tr><td width="64">' + img("lock", 44) + "</td><td>" + DATA.door +
    '</td><td width="' + (bw + 70) + '"><div id="alloff">' + allOff(bw + 70) + "</div></td></tr></table>" });
  return pages("Home", blocks, box);
}
function allOff(w) { return lightsOn() ? button(w, "All lights off", "alloff") : '<div class="btn no" style="width:' + w + 'px">All lights off</div>'; }

function eventRow(e, w, first) {
  return '<table class="line" width="' + w + '" height="124"><tr><td width="150"><b>' + e.when + '</b></td><td><div class="cut">' + (first ? "<b>" + e.what + "</b>" : e.what) +
    '</div><div class="small cut">' + (e.end ? "to " + e.end + " · " : "") + e.where + "</div></td></tr></table>";
}
function taskRow(i, w) {
  var t = DATA.tasks[i], off = S.state === "offline";
  return '<table class="line" width="' + w + '" height="108"' + (off ? "" : act("task", i)) + '><tr><td width="88"><div class="box">' + (t.done ? img("check", 48) : "") +
    '</div></td><td><div class="cut' + (t.done ? " gone" : "") + '">' + t.what + '</div></td><td width="130" class="small right">' + (t.late && !t.done ? "<b>Late</b>" : "") + "</td></tr></table>";
}
function tasksLeft() { var n = 0, i; for (i = 0; i < DATA.tasks.length; i++) if (!DATA.tasks[i].done) n++; return n; }
function todayView(box) {
  var w = box.w - 2 * M, blocks = [], i;
  function sec(t) { blocks.push({ h: 76, html: '<div class="sec">' + t + "</div>", keep: true }); }
  sec("Calendar");
  for (i = 0; i < DATA.events.length; i++) blocks.push({ h: 124, html: eventRow(DATA.events[i], w, !i) });
  sec("Tasks");
  for (i = 0; i < DATA.tasks.length; i++) blocks.push({ h: 108, html: '<div id="task' + i + '">' + taskRow(i, w) + "</div>" });
  sec("Tomorrow");
  for (i = 0; i < DATA.tomorrow.length; i++) blocks.push({ h: 124, html: eventRow(DATA.tomorrow[i], w) });
  return pages("Today", blocks, box);
}

// Deck: no playhead, as it would draw the screen every second; the song's place among the album's and its length do
function deckView(box) {
  var d = DATA.deck, w = box.w - 2 * M, low = box.h < 1200, px = low ? 520 : 660, x = M + (w - px) / 2, y = HEAD, html = head("Deck");
  S.pages = 1;
  if (S.state === "quiet") {
    return html + at(M, y + 120, w, 0, '<div class="mid" style="font-size:52px;line-height:72px"><b>Nothing plays</b></div><div class="mid small" style="margin:12px 0 60px">Pick for me plays an album not heard in a while</div>') +
      at(M + (w - 480) / 2, y + 340, 480, 0, button(480, "Pick for me", "pick")) + at(M + (w - 480) / 2, y + 470, 480, 0, button(480, "From Curated", "pick"));
  }
  html += '<img class="at" style="left:' + x + "px;top:" + y + 'px" src="img/cover-' + px + '.png" width="' + px + '" height="' + px + '" alt="">';
  y += px + (low ? 12 : 30);
  html += '<div id="song" class="at mid" style="left:' + M + "px;top:" + y + "px;width:" + w + 'px">' + songHtml() + "</div>";
  y += low ? 164 : 184;
  html += '<div id="controls" class="at" style="left:' + M + "px;top:" + y + "px;width:" + w + 'px">' + controlsHtml(w) + "</div>";
  y += low ? 128 : 150;
  return html + '<div id="volume" class="at" style="left:' + M + "px;top:" + y + "px;width:" + w + 'px">' + volumeHtml(w) + "</div>";
}
function songHtml() {
  var d = DATA.deck, t = d.tracks[d.track];
  return '<div class="cut" style="font-size:50px;line-height:62px"><b>' + t.name + '</b></div><div class="cut">' + d.artist + " · " + d.album +
    '</div><div class="small">Track ' + (d.track + 1) + " of " + d.tracks.length + " · " + t.time + (d.playing ? "" : " · Paused") + "</div>";
}
function controlsHtml(w) {
  var bw = Math.floor((w - 3 * 24) / 4), d = DATA.deck;
  return at(0, 0, bw, 0, d.liked ? button(bw, "Liked", "like", undefined, true) : iconButton(bw, "heart", "like")) +
    at(bw + 24, 0, bw, 0, iconButton(bw, "skip-back", "previous")) +
    at(2 * (bw + 24), 0, bw, 0, iconButton(bw, d.playing ? "pause" : "play", "toggle")) +
    at(3 * (bw + 24), 0, bw, 0, iconButton(bw, "skip-forward", "next"));
}
function volumeHtml(w) {
  return '<table width="' + w + '" height="100"><tr><td><div class="cut">' + DATA.deck.speaker + '</div></td><td width="190" class="right small" style="padding-right:24px">Volume ' + DATA.deck.volume +
    '</td><td width="154">' + iconButton(140, "minus", "volume", -5) + '</td><td width="140">' + iconButton(140, "plus", "volume", 5) + "</td></tr></table>";
}
