// The made-up library and how each side of it stands: { icon, tone, title, note, part }, as CloudWords.js and ICloudWords.js say it
"use strict";
const FIXED = 512, HERE = 700, FILES = "48 210";          // GB of videos and raw files, GB of originals in all
const ACCOUNT = "maija@example.com", PHONE = "••• •••••42", BOX = "Storage Box, folder Library";
const CLOUD = {
  ok:      { icon: "cloud-check", title: "Up to date", note: `${FILES} files in your ${BOX}` },
  first:   { icon: "cloud-check", title: "Up to date", note: `${FILES} files in your ${BOX}` },
  reading: { icon: "cloud", title: "Checking the cloud", note: "31 870 files left. You can keep using Photos.", part: 34 },
  room:    { icon: "cloud-check", title: "Up to date", note: `${FILES} files in your ${BOX}` },
  error:   { icon: "cloud-alert", tone: "bad", title: "The cloud is full", note: "214 files could not be uploaded. Free up space in your Storage Box or get a bigger one. Photos then continues automatically." },
};
const APPLE = {
  out:      { icon: "cloud", title: "Not signed in", note: "Sign in to download new photos from your iPhone automatically." },
  choose:   { icon: "cloud", title: "Signed in", note: "Choose which photos to download." },
  on:       { icon: "cloud-check", title: "Up to date", note: "Last checked today at 14:40. 37 photos downloaded so far." },
  fetching: { icon: "cloud-download", title: "Downloading photos", note: "128 photos so far (640 MB)", part: -1 },
  again:    { icon: "cloud-alert", tone: "warn", title: "Sign in to iCloud again", note: "Apple asks for this every few months. New photos are not downloaded until you sign in." },
};
const STATES = {
  cloud: [["ok", "All well"], ["first", "Not checked"], ["reading", "Checking"], ["room", "Space freed"], ["error", "Error"]],
  icloud: [["out", "Signed out"], ["password", "Password"], ["code", "Code"], ["choose", "Which photos"], ["on", "All well"], ["fetching", "Downloading"], ["again", "Error"]],
};
