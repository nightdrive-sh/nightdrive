// The state, the taps, and what is drawn again. draw() draws the whole screen (another view or page); part() only the
// pieces a tap changed, by their ids, which e-ink does without a flash. The demo around it is told of each (tell).
var S = { way: "a", view: "start", page: 0, pages: 1, story: -1, source: "new", size: 0, state: "ok" };
var VIEWS = { start: startView, home: homeView, reader: readerView, deck: deckView, today: todayView };
var screen_ = document.getElementById("screen");

function tell(kind, share) {
  if (window.parent !== window && window.postMessage) window.parent.postMessage({ kindle: kind, share: share, way: S.way, view: S.view, state: S.state, story: S.story, page: S.page }, "*");
}

function draw(kind) {
  var b, html;
  if (S.way === "c" && S.view === "start") S.view = "today";     // c has no start of its own: it opens on Today
  if (S.view === "reader" && S.story >= 0) html = storyView();
  else {
    b = box();
    html = at(b.x, b.y, b.w, b.h, VIEWS[S.view](b), "view") + around();
  }
  screen_.innerHTML = html;
  tell(kind || "page", 1);
}

function part(list) {
  var i, el, area = 0;
  for (i = 0; i < list.length; i++) {
    el = document.getElementById(list[i][0]);
    if (!el) continue;
    el.innerHTML = list[i][1];
    area += el.offsetWidth * el.offsetHeight;
  }
  tell("part", area / (1072 * 1448));
}
// What a tap changed is also in the numbers of the index (b) and the cards (c): those are drawn with it
function redrawn() {
  var old = screen_.getElementsByTagName("div"), i, fresh = document.createElement("div"), a, b, k;
  if (S.way === "a") return;
  fresh.innerHTML = around();
  a = []; b = [];
  for (i = 0; i < old.length; i++) if (/^(tab|card)\b/.test(old[i].className)) a.push(old[i]);
  old = fresh.getElementsByTagName("div");
  for (i = 0; i < old.length; i++) if (/^(tab|card)\b/.test(old[i].className)) b.push(old[i]);
  for (k = 0; k < a.length; k++) if (a[k].innerHTML !== b[k].innerHTML) a[k].innerHTML = b[k].innerHTML;
}

function turn(by) {
  var to = S.page + by;
  if (to < 0 || to >= S.pages) return;
  S.page = to; draw();
}
function song() {
  var w = box().w - 2 * M;
  if (S.view === "start") return part([["startplay", iconButton(180, DATA.deck.playing ? "pause" : "play", "toggle")]]);
  part([["song", songHtml()], ["controls", controlsHtml(w)]]);
  redrawn();
}

var ACTS = {
  go: function (v) { S.view = v; S.page = 0; S.story = -1; draw("view"); },
  turn: function (by) { turn(+by); },
  source: function (v) { S.source = v; S.page = 0; draw(); },
  story: function (i) { S.from = S.view === "reader" && S.story < 0 ? S.page : S.from || 0; S.view = "reader"; S.story = +i; S.page = 0; STORIES[S.story].read = true; draw("view"); },
  back: function () { S.story = -1; S.page = S.from || 0; draw("view"); },
  later: function () { var s = STORIES[S.story]; s.later = !s.later; part([["later", laterButton()]]); },
  size: function () { S.size = (S.size + 1) % SIZES.length; draw(); },
  fetch: function () {
    if (S.state === "offline") return;
    DATA.minute = (DATA.minute + 1) % 60; DATA.next.away = Math.max(0, DATA.next.away - 1);
    DATA.rooms[0].temp = DATA.minute % 2 ? 21.5 : 21.4;
    draw();
  },
  light: function (i) {
    var r = DATA.rooms[i], bw = box().w - 2 * M > 850 ? 230 : 210;
    r.on = r.on ? 0 : r.lights;
    part([["light" + i, lightButton(i, bw)], ["alloff", allOff(bw + 70)]]); redrawn();
  },
  alloff: function () {
    var i, bw = box().w - 2 * M > 850 ? 230 : 210, list = [["alloff", ""]];
    for (i = 0; i < DATA.rooms.length; i++) if (DATA.rooms[i].on) { DATA.rooms[i].on = 0; list.push(["light" + i, lightButton(i, bw)]); }
    list[0][1] = allOff(bw + 70);
    part(list); redrawn();
  },
  task: function (i) { DATA.tasks[i].done = !DATA.tasks[i].done; part([["task" + i, taskRow(+i, box().w - 2 * M)]]); },
  toggle: function () { DATA.deck.playing = !DATA.deck.playing; song(); },
  like: function () { DATA.deck.liked = !DATA.deck.liked; song(); },
  next: function () { var d = DATA.deck; d.track = (d.track + 1) % d.tracks.length; d.playing = true; song(); },
  previous: function () { ACTS.next(); },                       // the album has two songs
  volume: function (by) { var d = DATA.deck; d.volume = Math.max(0, Math.min(100, d.volume + +by)); part([["volume", volumeHtml(box().w - 2 * M)]]); },
  pick: function () { S.state = "ok"; DATA.deck.playing = true; DATA.deck.track = 0; draw(); }
};

// A tap: what it hit, or else a page turned. In a story the left third goes back and the rest on; elsewhere the edges do
document.addEventListener("click", function (e) {
  var el = e.target, name, x = e.clientX;
  while (el && el.getAttribute) {
    name = el.getAttribute("data-act");
    if (name) return ACTS[name](el.getAttribute("data-arg"));
    el = el.parentNode;
  }
  if (S.view === "reader" && S.story >= 0) { if (e.clientY > 120) turn(x < 357 ? -1 : 1); }
  else if (x < M) turn(-1);
  else if (x > box().w - M && x < box().w) turn(1);
}, false);

// The keys and the demo's own switches, from the page around this one
function set(what) {
  var k;
  if (what.turn) return turn(what.turn);
  for (k in what) if (what.hasOwnProperty(k) && S.hasOwnProperty(k)) S[k] = what[k];
  if (!what.page) S.page = 0;
  if (what.view && what.story === undefined) S.story = -1;
  draw("view");
}
window.addEventListener("message", function (e) { if (e.source === window.parent && e.data && e.data.set) set(e.data.set); }, false);
document.addEventListener("keydown", function (e) {
  if (e.keyCode === 37 || e.keyCode === 39) turn(e.keyCode === 37 ? -1 : 1);
  else if (window.parent !== window) window.parent.postMessage({ key: e.key }, "*");
}, false);

(function () {
  var q = location.search.slice(1).split("&"), i, p, given = {};
  for (i = 0; i < q.length; i++) { p = q[i].split("="); if (S.hasOwnProperty(p[0])) given[p[0]] = p[0] === "story" || p[0] === "size" ? +p[1] : p[0] === "page" ? p[1] - 1 : p[1]; }
  set(given);
})();
