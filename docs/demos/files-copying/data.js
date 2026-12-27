// The copies under way and the folder on show, all made up. A copy's done grows with the clock (app.js); its file is
// only a name that changes, as with thousands of photos.
"use strict";
const GB = 1e9;
const PLACES = [["arrow-down-to-line", "Downloads"], ["house", "Home"], ["note", "Documents"], ["images", "Pictures"], ["music", "Music"], null, ["hard-drive", "Storage"], ["hard-drive", "Backup"], ["trash-2", "Trash"]];
const FOLDER = [["folder", "3D prints", "", "18 Dec"], ["folder", "Camera 2019", "", "Yesterday"], ["folder", "Camera 2020", "", "Yesterday"], ["folder", "Scans", "", "2 Nov"], ["folder", "Videos", "", "14 Oct"],
  ["images", "20190810_175835.jpg", "4.2 MB", "10 Aug 2019"], ["images", "20190810_175902.jpg", "3.9 MB", "10 Aug 2019"], ["images", "20190811_091214.jpg", "5.1 MB", "11 Aug 2019"], ["note", "Packing list.md", "2 kB", "9 Aug 2019"], ["note", "Tickets.pdf", "310 kB", "2 Aug 2019"], ["images", "Harbour.png", "8.8 MB", "12 Aug 2019"], ["images", "Lighthouse.png", "7.4 MB", "12 Aug 2019"]];
const SHORT = ["IMG_7.jpg", "20190810_175835.jpg", "a.txt", "20190810_175902-edited.jpg", "clip.mp4", "Harbour at dusk, second try.jpg", "x.raw"];
const LONG = ["Summer trip 2019 – the whole day at the lighthouse and the walk back along the shore (final, edited, for printing).jpg", "b.jpg",
  "PANORAMA_20190810_175835_stitched_from_14_frames_full_resolution_do_not_delete.tiff", "20190810_175835.jpg", "Interview with grandmother about the old house, part 3 of 7, sound cleaned up.wav"];
const COPIES = () => [
  { id: 0, verb: "Copying", past: "Copied", to: "Storage", from: "~/Pictures/Camera 2019", into: "/run/media/Storage/Photos", total: 214 * GB, done: 75 * GB, count: 3480, speed: 193e6, n: 1, net: true },
  { id: 1, verb: "Moving", past: "Moved", to: "Backup of the old computer", from: "~/Videos", into: "/mnt/nas/Backup of the old computer/Videos", total: 38 * GB, done: 3 * GB, count: 212, speed: 88e6, n: 4 },
];
// A network drive's second stage: what was copied is on this disk first and goes up in the background. The number is the
// whole drive's queue, not this copy's, so it has no Stop and no time left
const UPLOAD = c => ({ id: 9, up: true, to: c.to, total: c.count + 420, done: 0 });
const title = c => `${c.up ? "Uploading" : c.verb} to ${c.to}`;
const status = c => c.up ? `${Math.ceil(c.total - c.done).toLocaleString("en").replace(",", " ")} files left` : `${pct(c)} % · ${left(c)}`;
const size = b => b >= 100 * GB ? Math.round(b / GB) + " GB" : b >= GB ? (b / GB).toFixed(1) + " GB" : Math.round(b / 1e6) + " MB";
const pct = c => Math.floor(100 * c.done / c.total);
// In steps a glance can use: whole minutes, and under one only that
const left = c => { const s = (c.total - c.done) / c.speed; return s < 60 ? "under a minute left" : s < 3600 ? Math.ceil(s / 60) + " min left" : (s / 3600).toFixed(1) + " h left"; };
