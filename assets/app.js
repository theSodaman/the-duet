/* The Duet website. Loads the JSON in /data and renders four views:
   Today, Episodes, Bets and Sheets. No build step and no dependencies. */
(function () {
  "use strict";

  var app = document.getElementById("app");
  var store = { episodes: null, bets: null, index: null, sheets: {} };
  var betFilter = "all";
  var firstRender = true;

  var DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  var MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
    "October", "November", "December"];
  var SOURCE = { mastercard: "Master Card", podcast: "Podcast best bets" };
  var STAMP = { "W": ["Won", "w"], "L": ["Lost", "l"], "P": ["Push", "p"], "Pending": ["Open", "o"],
    "No action": ["No action", "n"] };

  // ---------- helpers ----------
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function getJSON(path) {
    return fetch(path, { cache: "no-cache" }).then(function (r) {
      if (!r.ok) { throw new Error(path + " (" + r.status + ")"); }
      return r.json();
    });
  }
  function parts(iso) {
    var p = iso.split("-").map(Number);
    return { y: p[0], m: p[1], d: p[2], dow: new Date(Date.UTC(p[0], p[1] - 1, p[2])).getUTCDay() };
  }
  function longDate(iso) { var p = parts(iso); return DAYS[p.dow] + ", " + MONTHS[p.m - 1] + " " + p.d; }
  function midDate(iso) { var p = parts(iso); return MONTHS[p.m - 1] + " " + p.d; }
  function fullDate(iso) { var p = parts(iso); return MONTHS[p.m - 1] + " " + p.d + ", " + p.y; }
  function price(p) { return p == null ? "" : (p > 0 ? "+" : "") + p; }
  function signed(v, n) { return (v > 0 ? "+" : "") + Number(v).toFixed(n == null ? 2 : n); }
  function minutes(t) {
    var m = /(\d+):(\d+)\s*(AM|PM)/i.exec(t || "");
    if (!m) { return 9999; }
    return ((Number(m[1]) % 12) + (m[3].toUpperCase() === "PM" ? 12 : 0)) * 60 + Number(m[2]);
  }
  function units(b) {
    var p = b.price == null ? -110 : b.price;
    if (b.result === "W") { return p < 0 ? 100 / Math.abs(p) : p / 100; }
    if (b.result === "L") { return -1; }
    return 0;
  }
  function byTime(a, b) { return minutes(a.time) - minutes(b.time); }
  function set(html) { app.innerHTML = html; }

  // ---------- pieces ----------
  function episodeCard(e, small) {
    return '<article class="episode' + (small ? " small" : "") + '">' +
      "<h3>Episode " + e.n + ": " + esc(e.title) + "</h3>" +
      '<p class="meta">' + fullDate(e.date) + ", " + Math.round(e.seconds / 60) + " minutes</p>" +
      '<p class="summary">' + esc(e.summary) + "</p>" +
      '<audio controls preload="none" src="' + esc(e.file) + '">' +
      '<a href="' + esc(e.file) + '">Download the episode</a></audio>' +
      '<p class="dl"><a href="' + esc(e.file) + '" download>Download the MP3</a> (' +
      (e.bytes / 1e6).toFixed(1) + " MB)</p></article>";
  }

  function betRow(b, showDate) {
    var st = STAMP[b.result] || [b.result, "p"];
    var where = [b.game, b.sport];
    if (showDate) { where.push(midDate(b.date)); }
    if (b.time) { where.push(b.time + " Arizona"); }
    var notes = [];
    if (b.condition) { notes.push("Condition: " + b.condition + "."); }
    if (b.note && b.result === "Pending") { notes.push(b.note); }
    if (b.final) { notes.push("Result: " + b.final + "."); }
    if (b.settles && b.result === "Pending") { notes.push("Settles " + fullDate(b.settles) + "."); }
    var tag = b.source === "mastercard"
      ? "Master Card" + (b.tier ? ", " + b.tier + " tier" : "")
      : "Podcast best bet" + (b.episode ? ", episode " + b.episode : "");
    var u = (b.result === "W" || b.result === "L") ? '<span class="' + (units(b) >= 0 ? "pos" : "neg") + '">' +
      signed(units(b)) + " units</span>" : "";
    return '<li class="bet">' +
      '<div class="pick">' + esc(b.bet) + "</div>" +
      '<div class="price">' + (b.price == null ? "-110" : price(b.price)) + "</div>" +
      '<div class="where">' + esc(where.join(", ")) + "</div>" +
      '<div class="book">' + esc(b.price == null ? "assumed price" : (b.book || "quoted on the show")) + "</div>" +
      (notes.length ? '<div class="note">' + esc(notes.join(" ")) + "</div>" : "") +
      '<div class="foot-row"><span class="stamp ' + st[1] + '">' + st[0] + "</span>" +
      '<span class="tag">' + esc(tag) + "</span>" +
      (b.project ? "<span>" + esc(b.project) + "</span>" : "") + u + "</div></li>";
  }

  function betList(list, showDate, emptyText) {
    if (!list.length) { return '<p class="empty">' + esc(emptyText) + "</p>"; }
    return '<ul class="bets">' + list.map(function (b) { return betRow(b, showDate); }).join("") + "</ul>";
  }

  function edgeItem(e, date, league, plain) {
    var href = "#/sheets/" + date + "/" + league + "/" + encodeURIComponent(e.game);
    return "<li>" + (plain ? '<div class="row">' : '<a class="row" href="' + href + '">') +
      '<span class="who">' + esc(e.side) + "</span>" +
      '<span class="ctx">' + esc(e.area + ", " + e.matchup) + "</span>" +
      '<span class="val"><span class="mark ' + e.level + '">' + esc(e.label) + " " + signed(e.value) + "</span>" +
      (e.recent == null ? "" : '<span class="recent">Last 10: ' + signed(e.recent) + "</span>") +
      "</span>" + (plain ? "</div>" : "</a>") + "</li>";
  }

  function table(block) {
    var cols = block.columns;
    var head = "<thead><tr>" + cols.map(function (c) { return '<th scope="col">' + esc(c) + "</th>"; }).join("") +
      "</tr></thead>";
    var body = block.rows.map(function (r) {
      return "<tr>" + r.map(function (v, i) {
        if (i === 0) { return '<th scope="row">' + esc(v) + "</th>"; }
        var txt = cols[i] === "Status" || cols[i] === "Team" || cols[i] === "Result";
        return "<td" + (txt ? ' class="txt"' : "") + ">" + esc(v) + "</td>";
      }).join("") + "</tr>";
    }).join("");
    return '<div class="scroll"><table class="data">' + head + "<tbody>" + body + "</tbody></table></div>";
  }

  function chips(list) {
    if (!list || !list.length) { return ""; }
    return '<div class="chips">' + list.map(function (c) {
      return '<span class="mark ' + c.level + '">' + esc(c.text) + "</span>";
    }).join("") + "</div>";
  }

  // ---------- views ----------
  function latestDay() {
    var dates = [];
    store.index.days.forEach(function (d) { dates.push(d.date); });
    store.episodes.forEach(function (e) { dates.push(e.date); });
    store.bets.bets.forEach(function (b) { if (!b.future) { dates.push(b.date); } });
    return dates.sort().pop();
  }

  function viewToday() {
    var day = latestDay();
    var ep = store.episodes[0];
    var todays = store.bets.bets.filter(function (b) { return b.date === day && !b.future; });
    var mc = todays.filter(function (b) { return b.source === "mastercard"; }).sort(byTime);
    var pod = todays.filter(function (b) { return b.source === "podcast"; }).sort(byTime);
    var futures = store.bets.bets.filter(function (b) { return b.future && b.result === "Pending"; });
    var sheetDay = store.index.days.filter(function (d) { return d.date === day; })[0];

    var h = "<h1>" + longDate(day) + "</h1>" +
      '<p class="lede">The new episode, the day\'s bets and the sheets go up each morning.</p>' +
      "<h2>Latest episode</h2>" + (ep ? episodeCard(ep) : '<p class="empty">No episode yet.</p>') +
      '<a class="more" href="#/episodes">All ' + store.episodes.length + " episodes</a>";

    h += "<h2>Today's bets</h2>" +
      '<p class="sub">Only two kinds of bet are tracked here: plays on the Master Card, and the hosts\' best bets.</p>' +
      '<h3>Master Card <span class="count">' + mc.length + "</span></h3>" +
      betList(mc, false, "No Master Card plays posted for this day.") +
      '<h3>Podcast best bets <span class="count">' + pod.length + "</span></h3>" +
      betList(pod, false, "No best bets from the show for this day.");
    if (futures.length) {
      h += '<h3>Open futures <span class="count">' + futures.length + "</span></h3>" + betList(futures, true, "");
    }
    h += '<a class="more" href="#/bets">Full record and every graded bet</a>';

    h += "<h2>Biggest edges on the sheets</h2>";
    if (sheetDay) {
      h += '<p class="sub">The largest matchup gaps on today\'s research sheets. Tap one to open that game.</p>';
      sheetDay.leagues.forEach(function (lg) {
        h += "<h3>" + esc(lg.name) + ' <span class="count">' + lg.games + " games</span></h3>" +
          '<ul class="edges">' + lg.top.map(function (e) { return edgeItem(e, day, lg.league); }).join("") + "</ul>" +
          '<a class="more" href="#/sheets/' + day + "/" + lg.league + '">All ' + esc(lg.name) +
          " edges and full sheets</a>";
      });
    } else {
      h += '<p class="empty">No sheets posted for this day.</p>';
    }
    set(h);
  }

  function viewEpisodes() {
    set("<h1>Episodes</h1>" +
      '<p class="lede">Every show, newest first. Subscribe in a podcast app with the <a href="feed.xml">feed</a>.</p>' +
      store.episodes.map(function (e) { return episodeCard(e, true); }).join(""));
  }

  function recordRow(src) {
    var list = store.bets.bets.filter(function (b) { return b.source === src; });
    var w = 0, l = 0, p = 0, open = 0, u = 0;
    list.forEach(function (b) {
      if (b.result === "W") { w++; } else if (b.result === "L") { l++; } else if (b.result === "P") { p++; }
      else if (b.result === "Pending") { open++; }
      u += units(b);
    });
    var t = store.bets.tracking[src] || {};
    return "<tr><th scope=\"row\">" + SOURCE[src] +
      (t.since ? '<span class="since">since ' + midDate(t.since) + "</span>" : "") + "</th>" +
      '<td class="big">' + w + "-" + l + (p ? "-" + p : "") + "</td>" +
      '<td class="big ' + (u >= 0 ? "pos" : "neg") + '">' + signed(u) + "</td>" +
      "<td>" + open + "</td></tr>";
  }

  function viewBets() {
    var list = store.bets.bets.filter(function (b) { return betFilter === "all" || b.source === betFilter; });
    var days = {};
    list.forEach(function (b) { (days[b.date] = days[b.date] || []).push(b); });
    var h = "<h1>Bets</h1>" +
      '<p class="lede">Two kinds of bet are tracked here, one unit each at the listed price: plays on the ' +
      "Master Card, and the hosts' best bets from the show.</p>" +
      '<table class="record"><thead><tr><th scope="col">Tracked</th><th scope="col">Record</th>' +
      '<th scope="col">Units</th><th scope="col">Open</th></tr></thead><tbody>' +
      recordRow("mastercard") + recordRow("podcast") + "</tbody></table>" +
      '<p class="stampline">' + esc(store.bets.tracking.mastercard.note) + " " +
      esc(store.bets.tracking.podcast.note) + " Updated " + esc(store.bets.updated) + ".</p>" +
      '<div class="seg" role="group" aria-label="Show">' +
      [["all", "All"], ["mastercard", "Master Card"], ["podcast", "Podcast"]].map(function (f) {
        return '<button type="button" data-filter="' + f[0] + '" aria-pressed="' + (betFilter === f[0]) + '">' +
          f[1] + "</button>";
      }).join("") + "</div>";
    Object.keys(days).sort().reverse().forEach(function (d) {
      var rows = days[d].slice().sort(function (a, b) {
        return (a.source < b.source ? -1 : a.source > b.source ? 1 : 0) || byTime(a, b);
      });
      h += "<h2>" + longDate(d) + "</h2>" + betList(rows, false, "");
    });
    if (!list.length) { h += '<p class="empty">Nothing tracked yet.</p>'; }
    set(h);
    Array.prototype.forEach.call(app.querySelectorAll("[data-filter]"), function (btn) {
      btn.addEventListener("click", function () { betFilter = btn.getAttribute("data-filter"); viewBets(); });
    });
  }

  function viewSheets(date, league, gameId) {
    var days = store.index.days;
    if (!days.length) { set("<h1>Sheets</h1><p class=\"empty\">No sheets posted yet.</p>"); return; }
    var day = days.filter(function (d) { return d.date === date; })[0] || days[0];
    var lg = day.leagues.filter(function (x) { return x.league === league; })[0] || day.leagues[0];
    var key = day.date + "/" + lg.league;
    // the simulation file is optional: a day or league without one simply shows the sheet
    var simReady = fetch("data/sim/" + key + ".json", { cache: "no-cache" })
      .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
    var ready = (store.sheets[key] ? Promise.resolve(store.sheets[key])
      : getJSON("data/sheets/" + key + ".json").then(function (d) { store.sheets[key] = d; return d; }))
      .then(function (d) { return simReady.then(function (sim) { d.sim = sim; return d; }); });
    set("<h1>Sheets</h1><p class=\"loading\">Loading the " + esc(lg.name) + " sheet.</p>");
    ready.then(function (data) {
      var big = data.edges.filter(function (e) { return e.level === "big"; });
      var top = big.length >= 3 ? big : data.edges.slice(0, 5);
      var h = "<h1>" + esc(data.name) + " sheets</h1>" +
        '<p class="lede">' + longDate(day.date) + ". Research only: matchups, not picks.</p>";
      if (days.length > 1) {
        h += '<label class="skip" for="day">Day</label><select class="day" id="day">' + days.map(function (d) {
          return '<option value="' + d.date + '"' + (d.date === day.date ? " selected" : "") + ">" +
            longDate(d.date) + "</option>";
        }).join("") + "</select>";
      }
      h += '<div class="seg" role="group" aria-label="League">' + day.leagues.map(function (x) {
        return '<a href="#/sheets/' + day.date + "/" + x.league + '" aria-current="' + (x.league === lg.league) +
          '">' + esc(x.name) + "</a>";
      }).join("") + "</div>" +
        (data.stamp ? '<p class="stampline">' + esc(data.stamp) + ".</p>" : "");

      h += "<h2>Biggest edges</h2>" + '<p class="sub">' + esc(data.edgeNote) + "</p>" +
        '<ul class="edges">' + top.map(function (e) { return edgeItem(e, day.date, lg.league); }).join("") + "</ul>";

      var sim = data.sim;
      if (sim) {
        h += "<h2>" + esc(sim.title) + ' <span class="paper">' + esc(sim.status) + "</span></h2>" +
          '<p class="sub">' + esc(sim.method) + (sim.summary ? " " + esc(sim.summary) : "") +
          " Each game below has its numbers.</p>";
      }
      h += "<h2>All " + data.games.length + " games</h2>" +
        '<p class="sub">Open a game for every table on its sheet. Edges are marked in yellow.</p>';
      data.games.forEach(function (g) {
        var marked = g.edges.filter(function (e) { return e.level !== "even"; })
          .sort(function (a, b) { return Math.abs(b.value) - Math.abs(a.value); });
        var bigs = marked.filter(function (e) { return e.level === "big"; });
        h += '<details class="game" id="g-' + esc(g.id) + '"' + (g.id === gameId ? " open" : "") + ">" +
          "<summary><span class=\"teams\">" + esc(g.away + " at " + g.home) + "</span>" +
          '<span class="when">' + esc([g.time, g.line].filter(Boolean).join(". ")) + "</span>" +
          (sim && sim.games[g.id] && sim.games[g.id].line ? '<span class="when simline">' + esc(sim.games[g.id].line) + "</span>" : "") +
          (bigs.length ? '<span class="chips">' + bigs.map(function (e) {
            return '<span class="mark big">' + esc(e.area + ": " + e.label + " " + signed(e.value)) + "</span>";
          }).join("") + "</span>" : "") + "</summary>" +
          '<div class="game-body">' +
          (g.facts.length ? '<ul class="facts">' + g.facts.map(function (x) { return "<li>" + esc(x) + "</li>"; })
            .join("") + "</ul>" : "") +
          (sim && sim.games[g.id] ? '<div class="sim"><p class="paper">' + esc(sim.status) + "</p>" +
            sim.games[g.id].blocks.map(function (b) {
              return '<div class="block"><h4>' + esc(b.title) + "</h4>" + table(b) +
                (b.note ? '<p class="note">' + esc(b.note) + "</p>" : "") + "</div>";
            }).join("") + "</div>" : "") +
          (marked.length ? '<div class="block"><h4>Edges in this game</h4><ul class="edges">' +
            marked.map(function (e) { return edgeItem(e, day.date, lg.league, true); }).join("") + "</ul></div>" : "") +
          g.blocks.map(function (b) {
            return '<div class="block"><h4>' + esc(b.title) + "</h4>" + chips(b.chips) + table(b) +
              (b.note ? '<p class="note">' + esc(b.note) + "</p>" : "") + "</div>";
          }).join("") + "</div></details>";
      });

      if (data.downloads && data.downloads.length) {
        h += "<h2>Original sheets</h2>" +
          '<p class="sub">The complete printable sheets and the raw numbers behind them.</p>' +
          '<ul class="downloads">' + data.downloads.map(function (d) {
            return '<li><a href="' + esc(d.href) + '">' + esc(d.label) + "</a></li>";
          }).join("") + "</ul>";
      }
      set(h);
      var sel = document.getElementById("day");
      if (sel) { sel.addEventListener("change", function () { location.hash = "#/sheets/" + sel.value + "/" + lg.league; }); }
      if (gameId) {
        var el = document.getElementById("g-" + gameId);
        if (el) { el.scrollIntoView({ block: "start" }); }
      }
    }).catch(fail);
  }

  // ---------- router ----------
  function fail(err) {
    set("<h1>Could not load this page</h1><p class=\"empty\">" + esc(err && err.message ? err.message : err) +
      ". Check your connection and reload.</p>");
  }

  function route() {
    var seg = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
    var tab = ["today", "episodes", "bets", "sheets"].indexOf(seg[0]) >= 0 ? seg[0] : "today";
    Array.prototype.forEach.call(document.querySelectorAll(".tabs a"), function (a) {
      if (a.getAttribute("data-tab") === tab) { a.setAttribute("aria-current", "page"); }
      else { a.removeAttribute("aria-current"); }
    });
    if (tab === "today") { viewToday(); }
    else if (tab === "episodes") { viewEpisodes(); }
    else if (tab === "bets") { viewBets(); }
    else { viewSheets(seg[1], seg[2], seg[3]); }
    if (!firstRender && !(tab === "sheets" && seg[3])) { window.scrollTo(0, 0); app.focus({ preventScroll: true }); }
    firstRender = false;
  }

  document.addEventListener("play", function (ev) {
    Array.prototype.forEach.call(document.querySelectorAll("audio"), function (a) {
      if (a !== ev.target) { a.pause(); }
    });
  }, true);

  Promise.all([getJSON("data/episodes.json"), getJSON("data/bets.json"), getJSON("data/sheets/index.json")])
    .then(function (r) {
      store.episodes = r[0].episodes.slice().sort(function (a, b) { return b.n - a.n; });
      store.bets = r[1];
      store.index = r[2];
      window.addEventListener("hashchange", route);
      route();
    }).catch(fail);
})();
