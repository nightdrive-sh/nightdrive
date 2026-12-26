.pragma library

// A task's number in words, "#6051", as Nightdrive Tasks makes it a link: in a conversation (Tasks' Thread.qml), in a
// task's note (LiveMarkdown.js) and in Companion's pages, which read this file as it is (web/taskrefs.js, #6058). Not
// inside a word (a page#12), nor six digits, which are a colour (#719800): the numbers are far from 100000. What is code,
// a link or an address is left out by each reader, which knows where they are. g: for replace(); exec() sets lastIndex.
const PATTERN = /\B(#\d{1,5})\b/g
