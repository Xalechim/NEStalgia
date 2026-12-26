// Forgiving matching of game titles, shared by the title filter (app.js) and the search box (search.js).
// "mario 3", "punch out", "zelda 2", "megaman" and "dr mario" all find their game: punctuation, capitals, spaces and
// Roman numerals don't matter, and the words can be in any order. Typos are only considered when no title matches properly.
window.TitleMatch = (function () {
  var ROMAN = { ii: "2", iii: "3", iv: "4", vi: "6", vii: "7", viii: "8", ix: "9" };
  var ALIASES = { tmnt: "teenage mutant ninja turtles" };  // short names that people type for a longer title

  function words(s) {
    s = s.toLowerCase();
    if (s.normalize) s = s.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    s = s.replace(/['\u2018\u2019]/g, "").replace(/&/g, " and ").replace(/[^a-z0-9]+/g, " ").trim();
    return (s ? s.split(" ") : []).map(function (w) { return ALIASES[w] || ROMAN[w] || w; }).join(" ").split(" ").filter(Boolean);
  }

  // The number of single-letter changes (including swapping two neighbours) between two words.
  function distance(a, b) {
    var d = [], i, j;
    for (i = 0; i <= a.length; i++) d[i] = [i];
    for (j = 0; j <= b.length; j++) d[0][j] = j;
    for (i = 1; i <= a.length; i++) for (j = 1; j <= b.length; j++) {
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
    }
    return d[a.length][b.length];
  }

  function wordFits(q, t) { return /^\d+$/.test(q) ? t === q : t.indexOf(q) === 0; }  // "3" is not "3-D", "cast" is castlevania
  function wordClose(q, t) {
    if (wordFits(q, t)) return true;
    return q.length >= 5 && !/\d/.test(q) && distance(q, t) <= (q.length >= 8 ? 2 : 1);
  }
  function every(q, t, fits) { return q.every(function (a) { return t.some(function (b) { return fits(a, b); }); }); }

  // "megaman" and "duck tales": the same letters with the spaces in other places, starting where a word starts
  function joined(q, t) {
    var want = q.join("");
    return want.length >= 3 && t.some(function (_, i) { return t.slice(i).join("").indexOf(want) === 0; });
  }

  // titles: a list of names. Returns the positions of those that match, or failing that the next best thing.
  function find(term, titles) {
    var q = words(term), raw = term.trim().toLowerCase(), hits = [], inside = [], close = [];
    if (!raw) return hits;
    titles.forEach(function (name, i) {
      var t = words(name);
      if (q.length && (every(q, t, wordFits) || joined(q, t))) hits.push(i);
      else if (name.toLowerCase().indexOf(raw) !== -1) inside.push(i);  // letters in the middle of a word ("vania")
      else if (q.length && every(q, t, wordClose)) close.push(i);
    });
    return hits.length ? hits : inside.length ? inside : close;
  }

  return { find: find, words: words };
})();
