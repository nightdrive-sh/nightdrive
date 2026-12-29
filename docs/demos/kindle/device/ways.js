// The three starts, each with its own way to move. A way gives the view's box and what stands around it.
// a  Front page: everything of now on one page, each thing a door to its view; five words along the foot of every view
// b  Thumb index: a clock to be read from across the room; tabs down the right edge, under the thumb, with a number each
// c  Always on top: no start of its own; now and four cards stay at the top, the view changes under them
var NAMES = [["start", "Now"], ["home", "Home"], ["reader", "Reader"], ["deck", "Deck"], ["today", "Today"]];

function box() {
  return S.way === "a" ? { x: 0, y: 0, w: 1072, h: 1316 } : S.way === "b" ? { x: 0, y: 0, w: 912, h: 1448 } : { x: 0, y: 336, w: 1072, h: 1112 };
}
function playing() { return S.state !== "quiet"; }

// The numbers of the house: three or four beside each other, a tap on any opens Home
function numbers(x, y, w, list) {
  var cw = Math.floor(w / list.length), out = "", i;
  for (i = 0; i < list.length; i++) {
    out += '<div style="float:left;width:' + cw + 'px"><div class="small cut">' + list[i][0] + '</div><div style="font-size:64px;line-height:76px"><b>' + list[i][1] + "</b></div></div>";
  }
  return at(x, y, w, 140, out, "", act("go", "home"));
}

function startA() {
  var r = DATA.rooms, s = STORIES[0], d = DATA.deck, t = d.tracks[d.track], n = DATA.next, w = 944;
  return at(M, 30, 560, 190, '<b>' + clock() + "</b>", "serif", ' id="clock"') + at(M, 214, 560, 0, DATA.date) + '<div class="head">' + asof() + "</div>" +
    at(600, 120, 130, 0, img("cloud-snow", 120)) + at(744, 116, 270, 0, '<div style="font-size:84px;line-height:90px"><b>' + DATA.weather.temp + "</b></div>" + DATA.weather.what) +
    '<div class="rule" style="top:290px"></div>' +
    at(M, 306, w, 180, '<div class="small">Next, in ' + n.away + ' min</div><div class="cut" style="font-size:56px;line-height:70px"><b>' + n.when + " " + n.what + '</b></div><div class="cut small">' + n.where + " · then " + DATA.events[1].when + " " + DATA.events[1].what + "</div>", "", act("go", "today")) +
    '<div class="rule thin" style="top:492px"></div>' +
    numbers(M, 512, w, [["Living room", deg(r[0].temp)], ["Bedroom", deg(r[2].temp)], ["Humidity", r[0].hum + " %"], ["Lights on", lightsOn() || "None"]]) +
    '<div class="rule thin" style="top:660px"></div>' +
    at(M, 676, w, 400, '<div class="small">' + s.feed + " · " + s.ago + '</div><div class="serif" style="font-size:68px;line-height:84px;height:168px;overflow:hidden"><b>' + s.title +
      '</b></div><div class="serif" style="font-size:42px;line-height:58px;height:116px;overflow:hidden">' + s.lead + '</div><div class="small" style="margin-top:8px">' + (unread() - 1) + " more in Reader</div>", "", act("story", 0)) +
    '<div class="rule thin" style="top:1088px"></div>' +
    (playing() ? at(M, 1112, 740, 180, '<img src="img/cover-180.png" width="180" height="180" alt="" style="float:left;margin-right:32px"><div style="padding-top:26px"><div class="cut" style="font-size:44px;line-height:56px"><b>' + t.name +
      '</b></div><div class="cut">' + d.artist + '</div><div class="small">' + (d.playing ? "Plays" : "Paused") + " in " + d.speaker + "</div></div>", "", act("go", "deck")) +
      at(828, 1154, 180, 0, iconButton(180, d.playing ? "pause" : "play", "toggle"), "", ' id="startplay"')
      : at(M, 1112, 560, 180, '<div style="padding-top:62px">Nothing plays</div>', "", act("go", "deck")) + at(688, 1154, 320, 0, button(320, "Pick for me", "pick")));
}

function startB() {
  var r = DATA.rooms, n = DATA.next, w = 784;
  return '<div class="head">' + asof() + "</div>" +
    at(0, 230, 912, 320, "<b>" + clock() + "</b>", "serif mid huge") + at(0, 560, 912, 0, DATA.date, "mid date") +
    at(150, 700, 170, 0, img("cloud-snow", 160)) + at(344, 696, 510, 0, '<div style="font-size:104px;line-height:112px"><b>' + DATA.weather.temp + "</b></div>" + DATA.weather.what) +
    '<div class="rule" style="top:920px"></div>' +
    at(M, 944, w, 200, '<div class="small">Next, in ' + n.away + ' min</div><div class="cut" style="font-size:60px;line-height:78px"><b>' + n.when + " " + n.what + '</b></div><div class="cut small">' + n.where + "</div>", "", act("go", "today")) +
    '<div class="rule thin" style="top:1160px"></div>' +
    numbers(M, 1190, w, [["Living room", deg(r[0].temp)], ["Bedroom", deg(r[2].temp)], ["Lights on", lightsOn() || "None"]]);
}

// The numbers and names of what each view has now, for the index and the cards
function live(view) {
  var d = DATA.deck;
  if (view === "start") return [clock(), ""];
  if (view === "home") return [deg(DATA.rooms[0].temp), lightsLine()];
  if (view === "reader") return [unread() + " new", STORIES[0].feed];
  if (view === "deck") return !playing() ? ["Quiet", "Nothing plays"] : [d.playing ? "Plays" : "Paused", d.artist];
  return [DATA.next.when, DATA.next.what];
}

function around() {
  var out = "", i, name, on, h, l;
  if (S.way === "a") {
    for (i = 0; i < 5; i++) { name = NAMES[i][0]; out += "<div" + (S.view === name ? ' class="on"' : "") + act("go", name) + ">" + NAMES[i][1] + "</div>"; }
    return '<div class="bar">' + out + "</div>";
  }
  if (S.way === "b") {
    for (i = 0; i < 5; i++) {
      name = NAMES[i][0]; h = i < 4 ? 290 : 288;
      out += '<div class="tab' + (S.view === name ? " on" : "") + '" style="top:' + i * 290 + "px;height:" + h + "px;padding-top:" + (h / 2 - 46) + 'px"' + act("go", name) + "><b>" + NAMES[i][1] + "</b><span>" + live(name)[0] + "</span></div>";
    }
    return '<div class="index">' + out + "</div>";
  }
  for (i = 1; i < 5; i++) {
    name = NAMES[i][0]; l = live(name); on = S.view === name;
    out += '<div class="card' + (on ? " on" : "") + '" style="left:' + (i - 1) * 268 + 'px;width:268px"' + act("go", name) + "><b>" + NAMES[i][1] + '</b><span class="cut">' + l[0] + '</span><i class="cut">' + l[1] + "</i></div>";
  }
  return at(M, 14, 330, 120, "<b>" + clock() + "</b>", "serif", ' id="topclock"') + at(400, 28, 90, 0, img("cloud-snow", 90)) +
    at(510, 26, 520, 0, '<div class="cut"><b>' + DATA.weather.temp + "</b> " + DATA.weather.what + '</div><div class="small cut">' + DATA.date + "</div>") + out;
}

function startView() { return S.way === "a" ? startA() : startB(); }
