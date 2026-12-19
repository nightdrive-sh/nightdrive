// The bottom bar demo's made-up desk (#5503): what is on the bar at the start, and what comes and goes with E, in order.
// bar.js draws it; nothing here is read from the real desktop.
"use strict";

// A session: its name, its state (SessionChip.qml: working, asking a question, permission wanted, waiting for you, done)
// and how long it has worked or waited, in minutes (past 30 a turn is likely stuck: the warning colour). lead: a
// project manager, first, in bold, its bot breathing, no time.
function startState() {
  return {
    sessions: [
      { id: "pm", name: "Nightdrive PM", state: "working", lead: true },
      { id: "bb", name: "Bottom bar demo", state: "working", mins: 12 },
      { id: "mail", name: "Mail: thread view", state: "asking", mins: 3 },
      { id: "deck", name: "Deck radio fix", state: "permission", mins: 6 },
      { id: "cal", name: "Calendar sync", state: "working", mins: 41 },
      { id: "web", name: "Website build", state: "waiting", mins: 18 },
      { id: "forgecam", name: "Forge camera", state: "done" },
    ],
    // Quick tasks (SessionsQuick.qml): a notification put off with Later, a step of your own on a task
    quick: [
      { id: "q1", icon: "mail", text: "Reply to Anna" },
      { id: "q2", icon: "terminal", text: "Run nightdrive update" },
      { id: "q3", icon: "bell", text: "Dentist at 9:30" },
    ],
    forge: { pct: 22, left: "1 h 20 min", file: "gear-housing.3mf" },
    paper: { jobs: 1, page: 2, pages: 5, file: "lease-agreement.pdf" },
    music: { song: "Midnight City", artist: "M83", playing: true, at: 38 },
  };
}

const SONGS = [["Nightcall", "Kavinsky"], ["Tadow", "Masego & FKJ"], ["Resonance", "HOME"], ["Midnight City", "M83"]];

const session = (s, id) => s.sessions.find(x => x.id === id);

// What happens next, one an E: [what it says in the corner, the change]. Then it starts again from the top.
const EVENTS = [
  ["Paper: page 3 of 5", s => { s.paper.page = 3; }],
  ["The song changes", s => { s.music.song = SONGS[0][0]; s.music.artist = SONGS[0][1]; s.music.at = 2; }],
  ["A session finishes", s => { Object.assign(session(s, "bb"), { state: "done" }); }],
  ["Mail's question answered: back to work", s => { Object.assign(session(s, "mail"), { state: "working", mins: 0 }); }],
  ["The paper print ends", s => { s.paper = null; }],
  ["A new session starts", s => { s.sessions.push({ id: "hub", name: "Hub sync retry", state: "working", mins: 0 }); }],
  ["A quick task done", s => { s.quick = s.quick.filter(q => q.id !== "q2"); }],
  ["A session asks permission", s => { Object.assign(session(s, "cal"), { state: "permission", mins: 1 }); }],
  ["Forge: 23 %", s => { s.forge.pct = 23; s.forge.left = "1 h 15 min"; }],
  ["Music paused", s => { s.music.playing = false; }],
  ["Two finished sessions closed", s => { s.sessions = s.sessions.filter(x => x.state !== "done"); }],
  ["Forge finishes", s => { Object.assign(s.forge, { pct: 100, left: "", done: true }); }],
  ["Forge's done line goes", s => { s.forge = null; }],
  ["Music plays: next song", s => { s.music = { song: SONGS[1][0], artist: SONGS[1][1], playing: true, at: 0 }; }],
  ["Another session starts", s => { s.sessions.push({ id: "ferry", name: "Ferry protocol v3", state: "working", mins: 0 }); }],
  ["A notification put off with Later", s => { s.quick.unshift({ id: "q4", icon: "bell", text: "Hub: backup failed" }); }],
  ["Quick tasks all done: they go", s => { s.quick = []; }],
  ["A paper print starts", s => { s.paper = { jobs: 1, page: 1, pages: 2, file: "boarding-pass.pdf" }; }],
  ["Music stops", s => { s.music = null; }],
  ["A Forge print starts", s => { s.forge = { pct: 0, left: "3 h 10 min", file: "cable-clips.3mf" }; }],
];
