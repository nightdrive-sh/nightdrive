// Everything the views show, made up: no one's home, calendar or feeds. As a server would send it, in one piece
var DATA = {
  date: "Thursday 14 January",
  hour: 7, minute: 42,
  weather: { temp: "−4°", what: "Light snow" },
  next: { when: "8:30", what: "Dentist", where: "Station Street 4", away: 48 },
  rooms: [
    { name: "Living room", temp: 21.4, hum: 34, lights: 4, on: 2 },
    { name: "Kitchen", temp: 21.9, hum: 38, lights: 3, on: 3 },
    { name: "Bedroom", temp: 18.6, hum: 41, lights: 2, on: 0 },
    { name: "Study", temp: 20.7, hum: 33, lights: 2, on: 0 },
    { name: "Bathroom", temp: 22.8, hum: 52, lights: 1, on: 0 },
    { name: "Hall", temp: 19.2, hum: 36, lights: 2, on: 1 }
  ],
  outside: { temp: "−4.1", hum: 86 },
  door: "Front door locked",
  deck: {
    album: "Bitter Oblivion", artist: "Mummypowder", speaker: "Living room", volume: 35, playing: true, track: 0, liked: false,
    tracks: [{ name: "Bitter Oblivion", time: "3:29" }, { name: "Stars In The Snow", time: "3:45" }]
  },
  events: [
    { when: "8:30", end: "9:15", what: "Dentist", where: "Station Street 4" },
    { when: "10:00", end: "10:30", what: "Weekly planning", where: "Video call" },
    { when: "13:00", end: "14:00", what: "Lunch with Anna Example", where: "Café by the river" },
    { when: "18:00", end: "19:30", what: "Swimming", where: "The pool" }
  ],
  tomorrow: [
    { when: "9:00", end: "11:00", what: "Kitchen fitter comes", where: "At home" },
    { when: "17:30", end: "18:00", what: "Pick up the skis", where: "Ski shop" }
  ],
  tasks: [
    { what: "Return the library books", late: true },
    { what: "Pay the electricity bill" },
    { what: "Answer the offer for the kitchen" },
    { what: "Book a table for Saturday" },
    { what: "Water the plants" }
  ]
};
