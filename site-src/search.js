// The search box (home page and Search page). Pagefind looks for the exact phrase in notes, transcripts and articles; on top of that:
//  - episodes whose game title matches what was typed are listed first (titles.json, see titles.js for what counts as a match)
//  - when no title and no phrase matches, the search runs once more for the separate words
window.addEventListener("DOMContentLoaded", function () {
  var box = document.getElementById("search");
  if (!box || !window.PagefindUI) return;
  var MAX = 6;
  var base = box.dataset.base, titles = null, asked = false, loose = null;

  function clean(t) { return t.replace(/"/g, "").trim(); }

  var ui = new PagefindUI({
    element: "#search", showImages: false, showSubResults: box.dataset.sub === "1", resetStyles: false,
    processTerm: function (t) {
      t = clean(t);
      if (t !== loose) loose = null;
      return t && t !== loose ? '"' + t + '"' : t;
    },
    translations: { zero_results: "No matches for [SEARCH_TERM] in our notes, transcripts and articles" }
  });

  var input = box.querySelector(".pagefind-ui__search-input"), drawer = box.querySelector(".pagefind-ui__drawer");
  if (!input || !drawer) return;
  var list = document.createElement("div");
  list.className = "title-hits";
  list.hidden = true;
  drawer.parentNode.insertBefore(list, drawer);
  var note = document.createElement("p");
  note.className = "note";
  note.textContent = "Nothing matches that exact phrase, so these results match the separate words.";
  note.hidden = true;
  drawer.parentNode.insertBefore(note, drawer);

  function rank(term, name) {  // the game called exactly that comes first; the rest stay in episode order
    return TitleMatch.words(name).join("") === TitleMatch.words(term).join("") ? 0 : 1;
  }

  function hitsFor(term) {
    if (!titles || (term.length < 2 && !/^\d$/.test(term))) return [];
    var found = TitleMatch.find(term, titles.map(function (e) { return e.title; })).map(function (i) { return titles[i]; });
    titles.forEach(function (e) { if (e.num && String(e.num) === term && found.indexOf(e) === -1) found.unshift(e); });
    return found.map(function (e, i) { return { e: e, i: i, r: String(e.num) === term ? -1 : rank(term, e.title) }; })
      .sort(function (a, b) { return a.r - b.r || a.i - b.i; }).map(function (x) { return x.e; });
  }

  function showNote() { note.hidden = loose === null || clean(input.value) !== loose || !drawer.querySelector(".pagefind-ui__result"); }

  function showTitles() {
    var term = clean(input.value), hits = hitsFor(term);
    list.textContent = "";
    list.hidden = !hits.length;
    showNote();
    if (!hits.length) return;
    var head = document.createElement("p");
    head.className = "th-h";
    head.textContent = hits.length === 1 ? "Episode" : "Episodes";
    list.appendChild(head);
    hits.slice(0, MAX).forEach(function (e) {
      var a = document.createElement("a");
      a.href = base + "/episodes/" + e.key + "/";
      var n = document.createElement("span");
      n.className = "n";
      n.textContent = e.label;
      a.appendChild(n);
      a.appendChild(document.createTextNode(e.title));
      list.appendChild(a);
    });
    if (hits.length > MAX) {
      var all = document.createElement("a");
      all.href = base + "/episodes/?q=" + encodeURIComponent(term);
      all.textContent = "See all " + hits.length;
      list.appendChild(all);
    }
  }

  function load() {
    if (asked) return;
    asked = true;
    fetch(box.dataset.titles).then(function (r) { return r.json(); }).then(function (d) { titles = d; showTitles(); loosen(); })
      .catch(function () { titles = []; loosen(); });
  }

  // Pagefind has said it found nothing for the phrase. A trailing space makes it search again; processTerm then leaves out the quotes.
  function loosen() {
    var term = clean(input.value), msg = drawer.querySelector(".pagefind-ui__message");
    if (!titles || !msg || loose === term || term.indexOf(" ") === -1 || hitsFor(term).length) return;
    if (msg.textContent.trim().indexOf("No matches for " + term + " in ") !== 0) return;
    loose = term;
    ui.triggerSearch(term + " ");
  }

  input.addEventListener("focus", load);
  input.addEventListener("input", function () { load(); showTitles(); });
  box.addEventListener("click", function () { setTimeout(showTitles, 0); });  // the Clear button
  new MutationObserver(function () { loosen(); showNote(); }).observe(drawer, { childList: true, subtree: true, characterData: true });
});
