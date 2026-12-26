// Top menu: when the links don't fit on one line, the ones that don't fit move into a "More" dropdown.
// Episodes and Search stay in view the longest; Home goes before them, because the logo is a link home too.
(function () {
  var nav = document.getElementById("nav");
  if (!nav) return;
  var linksEl = nav.querySelector(".links"), more = nav.querySelector(".more");
  var btn = more.querySelector(".morebtn"), menu = more.querySelector(".menu");
  var links = Array.prototype.slice.call(linksEl.querySelectorAll("a"));
  var pending = false;
  function keep(a) { var p = a.getAttribute("href"); return /\/episodes\/$/.test(p) ? 3 : /\/search\/$/.test(p) ? 2 : a === links[0] ? 1 : 0; }
  var leaving = links.slice().reverse().sort(function (a, b) { return keep(a) - keep(b); });  // the first to move is first

  function close() { menu.hidden = true; btn.setAttribute("aria-expanded", "false"); }

  function fit() {
    pending = false;
    close();
    links.forEach(function (a) { linksEl.appendChild(a); });  // start from "everything visible"
    more.hidden = true;
    if (linksEl.scrollWidth <= linksEl.clientWidth + 1) return;
    more.hidden = false;                                       // the button takes room too
    for (var i = 0; i < leaving.length && linksEl.scrollWidth > linksEl.clientWidth + 1; i++) leaving[i].remove();
    links.forEach(function (a) { if (!a.parentNode) menu.appendChild(a); });  // in their usual order
    if (menu.querySelector("[aria-current]")) btn.setAttribute("aria-current", "page"); else btn.removeAttribute("aria-current");
  }

  function schedule() { if (!pending) { pending = true; requestAnimationFrame(fit); } }

  btn.addEventListener("click", function (e) {
    e.stopPropagation();
    var open = menu.hidden;
    menu.hidden = !open;
    btn.setAttribute("aria-expanded", open ? "true" : "false");
  });
  document.addEventListener("click", function (e) { if (!more.contains(e.target)) close(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") { close(); btn.focus(); } });
  window.addEventListener("resize", schedule);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(schedule);
  fit();
})();
