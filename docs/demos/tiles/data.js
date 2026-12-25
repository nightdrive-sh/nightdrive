// What the tiles say, all made up. The newest or next first, so a larger tile only goes further down the same list.
"use strict";
const DATA = {
  music: [
    { title: "Harbour Lights", artist: "Vera Lund", album: "Low Season", length: 254, art: 1 },
    { title: "Paper Boats", artist: "Vera Lund", album: "Low Season", length: 198, art: 1 },
    { title: "Night Ferry", artist: "The Alder Trio", album: "Crossings", length: 312, art: 2 },
    { title: "Slow Signal", artist: "Mono Garden", album: "Relay", length: 227, art: 3 },
  ],
  podcasts: [
    { title: "The lighthouse that moved", show: "Small Wonders", left: 34, art: 4 },
    { title: "Why bread goes stale", show: "Kitchen Physics", left: 28, art: 5 },
    { title: "Maps of places that never were", show: "Off the Chart", left: 51, art: 6 },
  ],
  calendar: [
    { day: "Today", time: "9:30", end: "10:00", title: "Weekly planning", where: "Meeting room 2", color: "#c071eb" },
    { day: "Today", time: "13:00", end: "14:00", title: "Lunch with Noor", where: "Café Aurora", color: "#9ece6a" },
    { day: "Today", time: "17:45", end: "19:00", title: "Climbing", where: "", color: "#e0af68" },
    { day: "Tomorrow", time: "8:15", end: "9:00", title: "Dentist", where: "Harbour Street 4", color: "#f7768e" },
    { day: "Tomorrow", time: "11:00", end: "11:30", title: "Call with the printers", where: "Phone", color: "#c071eb" },
  ],
  mail: [
    { from: "Noor Haddad", subject: "Lunch at one?", text: "The place by the harbour has soup today, and", time: "8:52" },
    { from: "Alder Print", subject: "Your proofs are ready", text: "Have a look at page 12 before we go on with", time: "8:10" },
    { from: "Library", subject: "Two loans end on Monday", text: "You can renew them once more in your", time: "7:30" },
    { from: "Mikko Salo", subject: "Photos from the cabin", text: "Finally went through them all. The best ones", time: "Yesterday" },
    { from: "Climbing club", subject: "New routes this week", text: "The east wall has been set again, with", time: "Yesterday" },
  ],
  reader: [
    { title: "A city that turned its car parks into gardens", source: "Field Notes", time: "12 min", art: 2 },
    { title: "The quiet return of the night train", source: "Slow Travel", time: "40 min", art: 6 },
    { title: "What a glacier sounds like from inside", source: "Science Weekly", time: "1 h", art: 3 },
    { title: "Repairing a radio from 1958", source: "Workbench", time: "2 h", art: 5 },
    { title: "Why old maps put east at the top", source: "Off the Chart", time: "3 h", art: 4 },
  ],
  // Last edited first
  notes: [
    { title: "Cabin packing list", text: "Lamp oil, the good knife, wool socks", time: "9:14", folder: "Home" },
    { title: "Ideas for the balcony", text: "Two long boxes on the rail, thyme in the", time: "Yesterday", folder: "Home" },
    { title: "Proofs, round two", text: "Page 12: the caption is a line too low", time: "Yesterday", folder: "Work" },
    { title: "Books to look for", text: "The one about lighthouses Noor mentioned", time: "Tue", folder: "Reading" },
  ],
  tasks: [
    { title: "Send the signed offer", due: "10:00", list: "Work" },
    { title: "Book the train to Turku", due: "Today", list: "Home" },
    { title: "Check page 12 of the proofs", due: "Today", list: "Work" },
    { title: "Buy a new kettle", due: "Tomorrow", list: "Home" },
    { title: "Plan the spring hike", due: "Sun", list: "Friends" },
  ],
};
