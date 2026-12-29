// The made-up library and how each side of it stands: { icon, tone, title, note, part }, as CloudWords.js and ICloudWords.js say it
"use strict";
const FIXED = 512, HERE = 700, FILES = "48 210";          // GB of videos and raw files, GB of originals in all
const ACCOUNT = "maija@example.com", PHONE = "••• •••••42", BOX = "Storage Box, folder Library";
const CLOUD = {
  ok:      { icon: "cloud-check", title: "Up to date", note: `${FILES} files in your ${BOX}` },
  first:   { icon: "cloud-check", title: "Up to date", note: `${FILES} files in your ${BOX}` },
  reading: { icon: "cloud", title: "Checking the cloud", note: "31 870 of 48 210 files to go", part: 34 },
  room:    { icon: "cloud-check", title: "Up to date", note: `${FILES} files in your ${BOX}` },
  error:   { icon: "cloud-alert", tone: "bad", title: "The cloud is full", note: "214 to upload. Make room in your Storage Box or get a larger one: they are then uploaded by themselves." },
};
const APPLE = {
  out:      { icon: "cloud", title: "Not signed in", note: "New photos from your iPhone can come to this computer by themselves." },
  choose:   { icon: "cloud", title: "Signed in", note: "Nothing comes before you pick what." },
  on:       { icon: "cloud-check", title: "Up to date", note: "Looked today at 14:40: 12 photos came, 37 in all" },
  fetching: { icon: "cloud-download", title: "Fetching photos", note: "128 photos so far, 640 MB", part: -1 },
  again:    { icon: "cloud-alert", tone: "warn", title: "Apple asks you to sign in again", note: "It does so every few months. New photos wait in iCloud until then." },
};
const STATES = {
  cloud: [["ok", "All well"], ["first", "No room yet"], ["reading", "Reading"], ["room", "Room on"], ["error", "Error"]],
  icloud: [["out", "Signed out"], ["password", "Password"], ["code", "Code"], ["choose", "What comes"], ["on", "All well"], ["fetching", "Fetching"], ["again", "Error"]],
};
