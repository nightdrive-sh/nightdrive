// The demo's routes, all made up: places, roads, chargers and disturbances. A place's `f` is where it is on the way, 0 the
// start's and 1 the destination's place, so a stop, a changed order and the way back all get their distances from it.
"use strict";
const CAR = { name: "Aava 4 Long Range", usable: 77, use: 17.5, dc: 170 };      // kWh, kWh/100 km, kW
const LEAST = 10, WINTER = 25;                                                  // per cent, as Settings has them at first
const MODES = [["car", "Car", "car", "By car"], ["bike", "Bike", "bike", "By bike"], ["foot", "Walk", "footprints", "On foot"]];
const GLYPH = { car: "car", bike: "bike", foot: "footprints" };
const KINDS = { accident: ["Accident", "triangle-alert", "danger"], roadwork: ["Road work", "traffic-cone", "warning"] };

const ROUTES = {
  long: {
    name: "Long", start: 100, places: [["Koivuranta", 0], ["Tunturila", 1]],
    car: [{ km: 742, min: 532, via: "6" }, { km: 756, min: 545, via: "14" }, { km: 789, min: 571, via: "71", also: "ferry" }],
    bike: [{ km: 718, min: 2690, via: "Harjureitti" }],
    traffic: [{ kind: "roadwork", f: .42, title: "Bridge repair, one lane at a time", until: "until 30 Jan" }],
    chargers: [[.12, "Virtapiste Alakylä", 180, 4, 6, "0,39 €/kWh"], [.24, "Lataamo Kanervakangas", 150, 0, 4, "0,45 €/kWh"], [.375, "Virtapiste Mäntyharju keskusta", 300, 5, 8, "0,42 €/kWh"],
      [.45, "Tuulilataus Ristijärvi", 150, 2, 2, ""], [.55, "Lataamo Suopursu", 240, 3, 4, "0,45 €/kWh"], [.665, "Virtapiste Honkakoski", 225, 6, 8, "0,39 €/kWh"],
      [.74, "Revontuli Lataus Isokuru", 300, 7, 10, "0,49 €/kWh"], [.86, "Lataamo Poroaitta", 150, 1, 4, "0,45 €/kWh"], [.95, "Tuulilataus Tunturila", 160, 3, 4, "0,52 €/kWh"]],
  },
  short: {
    name: "Short", start: 80, places: [["Koivuranta", 0], ["Kalasatama", 1]],
    car: [{ km: 14.2, min: 18, via: "Rantatie" }, { km: 16.8, min: 21, via: "Kehätie" }],
    bike: [{ km: 12.9, min: 47, via: "Rantapolku" }, { km: 13.6, min: 51, via: "Myllykatu" }],
    foot: [{ km: 12.1, min: 151, via: "Rantapolku" }],
    traffic: [], chargers: [[.4, "Virtapiste Rantatori", 180, 3, 4, "0,39 €/kWh"], [.8, "Lataamo Kalasatama", 150, 0, 4, "0,45 €/kWh"]],
  },
  four: {
    name: "Four places", start: 90, places: [["Koivuranta", 0], ["Mummola", .22], ["Kesäkahvila Tuuli", .61], ["Mökki", 1]],
    car: [{ km: 418, min: 325, via: "9" }], bike: [{ km: 402, min: 1510, via: "Järvireitti" }],
    traffic: [{ kind: "accident", f: .31, title: "Right lane closed", until: "since 16:40" }, { kind: "roadwork", f: .78, title: "Resurfacing, 50 km/h", until: "until 12 Jan" }],
    chargers: [[.17, "Lataamo Myllymäki", 150, 2, 4, "0,45 €/kWh"], [.4, "Tuulilataus Saarikoski", 150, 1, 2, ""], [.58, "Virtapiste Tuulenkylä", 225, 4, 6, "0,39 €/kWh"], [.83, "Virtapiste Niemenkulma", 180, 3, 4, "0,39 €/kWh"]],
  },
  names: {
    name: "Long names", start: 60, places: [["Kauppakeskus Suurenmoinen Tavaratalo, pohjoinen sisäänkäynti", 0], ["Kolmen Kannon kansallispuiston luontokeskus ja leirintäalue", 1]],
    car: [{ km: 286, min: 214, via: "Vanha Pohjanmaantie / Ylinen Rantatie" }, { km: 301, min: 226, via: "Kantatie 88 / Kirkonkyläntie", also: "toll" }],
    bike: [{ km: 274, min: 1030, via: "Kansallispuistojen pyöräreitti 12" }],
    traffic: [{ kind: "roadwork", f: .7, title: "Culvert replacement between Yläkylä and Kolmen Kannon risteys", until: "until 28 Feb" }],
    chargers: [[.3, "Virtapiste Ylä-Pohjanmaan matkailukeskus", 180, 3, 4, "0,39 €/kWh"], [.47, "Lataamo Liikenneasema Kolmen Tien Risteys", 300, 5, 8, "0,45 €/kWh"], [.82, "Tuulilataus Luontokeskus", 150, 1, 2, "0,52 €/kWh"]],
  },
};
// What Charge, Food and Cafe suggest: the first is proposed, Change gives the next
const IDEAS = {
  charge: { one: "charger", glyph: "ev-charger", label: "Charge", key: "⇧E", list: [["Virtapiste Rantatori", .4, "180 kW · 3/4 free"]] },
  food: { one: "place to eat", glyph: "utensils", label: "Food", key: "⇧F", list: [["Ravintola Kelohonka", .38, "Open until 21:00"], ["Lounasravintola Vanha Asema", .52, "Opening hours unknown"]] },
  cafe: { one: "cafe", glyph: "coffee", label: "Cafe", key: "⇧K", list: [["Kahvila Pikku Myllytupa", .3, "Open until 18:00"], ["Paahtimo Satamamakasiini", .44, "Open until 20:00"]] },
};
const ASKED = [["Kirjakauppa Aapinen", .5], ["Uimaranta Hiekkaniemi", .65], ["Isoäidin puutarha", .35]];      // what Add stop finds, in turn
