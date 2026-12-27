// Remembers where a listener stopped in an episode, in this browser only, and picks up from there the next time they press Play.
(function () {
  var host = document.querySelector(".ep"), audio = document.getElementById("player");
  if (!host || !audio) return;
  var KEY = "nestalgia-pos-" + (host.getAttribute("data-ep") || location.pathname);
  var START = 10, END = 30;  // the first and last seconds don't count as having stopped somewhere
  var saved = 0, lastSave = 0;
  try { saved = parseFloat(localStorage.getItem(KEY)) || 0; } catch (e) {}
  var waiting = saved > 0;  // there is a place to go back to, and nothing has been played yet

  function store(t) {
    try { if (t) localStorage.setItem(KEY, String(Math.floor(t))); else localStorage.removeItem(KEY); } catch (e) {}
  }
  function save() {
    if (waiting || !audio.duration) return;
    var t = audio.currentTime;
    store(t < START || t > audio.duration - END ? 0 : t);
    lastSave = Date.now();
  }
  function fmt(s) {
    s = Math.floor(s);
    var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
    return (h ? h + ":" + (m < 10 ? "0" : "") : "") + m + ":" + (sec < 10 ? "0" : "") + sec;
  }

  var line, text;
  if (waiting) {
    line = document.createElement("p");
    line.className = "resume";
    text = document.createElement("span");
    text.textContent = "You stopped at " + fmt(saved) + ". Play picks up from there. ";
    var again = document.createElement("button");
    again.type = "button";
    again.textContent = "Start from the beginning";
    again.addEventListener("click", function () {
      waiting = false;
      store(0);
      line.hidden = true;
      audio.focus();
      if (audio.readyState >= 1) audio.currentTime = 0;
      var p = audio.play();
      if (p && p.catch) p.catch(function () {});
    });
    line.appendChild(text);
    line.appendChild(again);
    audio.insertAdjacentElement("afterend", line);
  }

  function pickUp() {
    if (!waiting) return;
    waiting = false;
    if (audio.currentTime > 1) { line.hidden = true; return; }  // the listener already chose a place
    audio.currentTime = saved;
    text.textContent = "Picked up at " + fmt(saved) + ". ";
  }

  audio.addEventListener("play", function () {
    if (!waiting) return;
    if (audio.readyState >= 1) pickUp(); else audio.addEventListener("loadedmetadata", pickUp, { once: true });
  });
  document.addEventListener("click", function (e) {  // a transcript or Links timestamp says where to play from, so it wins
    if (waiting && e.target.closest("button[data-t]")) { waiting = false; line.hidden = true; }
  }, true);

  audio.addEventListener("timeupdate", function () { if (!audio.paused && Date.now() - lastSave > 5000) save(); });
  audio.addEventListener("pause", save);
  audio.addEventListener("ended", function () { store(0); });
  window.addEventListener("pagehide", save);
  document.addEventListener("visibilitychange", function () { if (document.hidden) save(); });
})();
