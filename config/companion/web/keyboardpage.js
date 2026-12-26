// A page in a view's column with a conversation and its field (a task's, taskpage.js, #5887; a project manager's,
// taskpm.js, #4982) while the keyboard is up: the class pm-kb puts it in the part of the screen that shows
// (taskpage.css), where it was across, so the thread's end and the field stay above the keyboard and the bar at the
// top. Left in the page, iOS moved the whole screen to the field and again with each line written, and the thread
// jumped with it. Also when iOS only moved the part that shows to the field (a hardware keyboard's shortcut bar,
// keyboard.js's moved, #4994).
import { onViewport } from "./keyboard.js";

// box: the page's element; open(): whether it shows; pin(): its thread to its end, when it was there (toend.js).
// Returns fit(), for a page that opens or closes
export function keyboardPage(box, { open, pin }) {
  let wide = 0;        // the screen's width when the page's place was measured: another once turned (#6041)
  function fit() {
    const was = box.classList.contains("pm-kb"), turned = was && wide !== innerWidth;
    // Its own field's keyboard: a sheet's over it (its title, its note) leaves the page as it is. Once fitted it stays
    // so until the keyboard has gone, as the field loses the focus first
    const on = open() && document.documentElement.classList.contains("moved") && (was || box.contains(document.activeElement));
    if (on && (!was || turned)) {
      box.classList.remove("pm-kb");
      box.style.left = box.style.width = "";
      wide = innerWidth;
      const r = box.getBoundingClientRect();
      box.style.left = `${r.left}px`;
      box.style.width = `${r.width}px`;
    }
    box.classList.toggle("pm-kb", on);
    if (!on) box.style.left = box.style.width = "";
    pin();
  }
  onViewport(fit);
  box.addEventListener("focusin", fit);      // the keyboard was up already, another field's
  return fit;
}
