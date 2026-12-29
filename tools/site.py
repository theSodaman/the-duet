#!/usr/bin/env python3
"""Build tool for The Duet website. Standard library only.

Subcommands
  sheets   turn one day's NBA and NHL sheet files into the site's JSON and copy the downloads
  episode  add (or replace) an episode: re-encode the MP3 for the web and update data/episodes.json
  feed     rebuild feed.xml (podcast feed) from data/episodes.json
  check    validate every data file the site loads

Run from the repository root, for example:
  python3 tools/site.py sheets --date 2026-12-29 --src /path/to/day_files
  python3 tools/site.py episode --n 7 --title "The Birthday Card" --date 2026-12-29 \
      --mp3 "/path/The Duet - Episode 7.mp3" --summary "..."
  python3 tools/site.py feed
  python3 tools/site.py check

See UPDATING.md for the daily routine.
"""
import argparse, csv, datetime, html, json, os, re, shutil, subprocess, sys
from email.utils import format_datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_URL = "https://thesodaman.github.io/the-duet/"

NBA = {"ATL": "Hawks", "BOS": "Celtics", "BKN": "Nets", "CHA": "Hornets", "CHI": "Bulls", "CLE": "Cavaliers",
       "DAL": "Mavericks", "DEN": "Nuggets", "DET": "Pistons", "GS": "Warriors", "GSW": "Warriors",
       "HOU": "Rockets", "IND": "Pacers", "LAC": "Clippers", "LAL": "Lakers", "MEM": "Grizzlies",
       "MIA": "Heat", "MIL": "Bucks", "MIN": "Timberwolves", "NO": "Pelicans", "NOP": "Pelicans",
       "NY": "Knicks", "NYK": "Knicks", "OKC": "Thunder", "ORL": "Magic", "PHI": "76ers", "PHX": "Suns",
       "POR": "Trail Blazers", "SAC": "Kings", "SA": "Spurs", "SAS": "Spurs", "TOR": "Raptors",
       "UTAH": "Jazz", "UTA": "Jazz", "WSH": "Wizards", "WAS": "Wizards"}
NHL = {"ANA": "Ducks", "BOS": "Bruins", "BUF": "Sabres", "CGY": "Flames", "CAR": "Hurricanes",
       "CHI": "Blackhawks", "COL": "Avalanche", "CBJ": "Blue Jackets", "DAL": "Stars", "DET": "Red Wings",
       "EDM": "Oilers", "FLA": "Panthers", "LAK": "Kings", "LA": "Kings", "MIN": "Wild", "MTL": "Canadiens",
       "NSH": "Predators", "NJD": "Devils", "NJ": "Devils", "NYI": "Islanders", "NYR": "Rangers",
       "OTT": "Senators", "PHI": "Flyers", "PIT": "Penguins", "SJS": "Sharks", "SJ": "Sharks",
       "SEA": "Kraken", "STL": "Blues", "TBL": "Lightning", "TB": "Lightning", "TOR": "Maple Leafs",
       "UTA": "Mammoth", "VAN": "Canucks", "VGK": "Golden Knights", "WSH": "Capitals", "WPG": "Jets"}


# ---------- small helpers ----------
def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def f(x, n=1, sign=False):
    v = num(x)
    if v is None:
        return "" if x in (None, "") else str(x)
    s = f"{v:+.{n}f}" if sign else f"{v:.{n}f}"
    return s


def rk(x):
    v = num(x)
    return "" if v is None else f"{int(round(v))}"


def with_rank(val, rank, n=1):
    v, r = f(val, n), rk(rank)
    return f"{v} ({ordinal(int(r))})" if v and r else v


def ordinal(n):
    if 10 <= n % 100 <= 20:
        suf = "th"
    else:
        suf = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def page_text(path):
    raw = open(path, encoding="utf-8").read()
    t = html.unescape(re.sub(r"<[^>]+>", "|", raw))
    t = re.sub(r"\|+", "|", t)
    return re.sub(r"\s+", " ", t)


def clean(s):
    s = re.sub(r"\s*\|\s*", " ", s)
    return re.sub(r"\s+", " ", s).strip(" ·,")


def level_of(label):
    lab = (label or "").strip()
    if not lab or lab.lower() == "even":
        return "even"
    return "big" if lab.upper().startswith("BIG") else "edge"


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
        fh.write("\n")


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


# ---------- NBA ----------
NBA_SECTIONS = [("EFFICIENCY", "Efficiency"), ("REBOUNDING", "Rebounding"),
                ("TURNOVERS", "Turnovers"), ("THREES", "Threes")]
NBA_LABELS = {"BIG OFF edge": "Big offense edge", "OFF edge": "Offense edge", "Even": "Even",
              "DEF edge": "Defense edge", "BIG DEF edge": "Big defense edge"}


def nba_headers(html_path, date):
    """Spread, total, rest and pace lines printed on each game sheet."""
    out = {}
    if not html_path or not os.path.exists(html_path):
        return out
    t = page_text(html_path)
    for m in re.finditer(r"\|\s*(Spread[^|]*)\|", t):
        pre = t[max(0, m.start() - 160):m.start()]
        g = re.findall(r"([A-Z]{2,4}) @ ([A-Z]{2,4})", pre)
        if not g:
            continue
        key = f"{g[-1][0]}@{g[-1][1]}"
        if key in out:
            continue
        when = re.findall(r"\|\s*([A-Z][a-z]{2} [A-Z][a-z]{2} \d{1,2}, [^|·]*?(?:AM|PM) [A-Z]{2,4})", pre)
        post = t[m.end():m.end() + 360].split("Efficiency:")[0]
        rest, _, pace = post.partition("Projected pace:")
        parts = [x.strip() for x in clean(m.group(1)).split("·")]
        spread = parts[0].replace("Spread", "").strip() if parts else ""
        total = parts[1].replace("Total", "").strip() if len(parts) > 1 else ""
        src = parts[2] if len(parts) > 2 else ""
        if "not read" in spread and "not read" in total:
            line, short = "Line: not read when the sheet was built", ""
        else:
            short = f"{spread}, total {total}"
            line = f"Line: {short}" + (f" ({src})" if src else "")
        bits = re.split(r"\s*([A-Z]{2,4}) :\s*", clean(rest))
        rest = "; ".join(f"{bits[i]}: {bits[i + 1].strip(' ,')}" for i in range(1, len(bits) - 1, 2))
        rest = re.sub(r"\s+,", ",", rest)
        pace = clean(pace).replace(" season / ", " on the season, ").replace(" L10 (lg ", " over the last 10 (league ")
        out[key] = {"line": line, "short": short, "when": clean(when[-1]) if when else "",
                    "rest": rest, "pace": pace}
    return out


def build_nba(date, src):
    mpath, apath = os.path.join(src, "nba_matchups.csv"), os.path.join(src, "nba_averages.csv")
    if not (os.path.exists(mpath) and os.path.exists(apath)):
        return None
    rows, avgs = read_csv(mpath), read_csv(apath)
    dates = {r["date"] for r in rows}
    if dates != {date}:
        sys.exit(f"NBA matchups are dated {sorted(dates)}, not {date}. Refusing to publish a stale sheet.")
    summary = load_json(os.path.join(src, "nba_summary.json"), {})
    if summary and summary.get("date") != date:
        sys.exit(f"NBA summary.json is dated {summary.get('date')}, not {date}.")
    heads = nba_headers(os.path.join(src, "nba_day.html"), date)
    times = {}
    for g in summary.get("games", []):
        m = re.match(r"([A-Z]+) @ ([A-Z]+) (.*)", g)
        if m:
            times[f"{m.group(1)}@{m.group(2)}"] = m.group(3)
    order = []
    for r in rows:
        if r["game"] not in order:
            order.append(r["game"])
    games, edges = [], []
    for gid in order:
        away, home = gid.split("@")
        an, hn = NBA.get(away, away), NBA.get(home, home)
        grow = [r for r in rows if r["game"] == gid]
        head = heads.get(gid, {})
        facts = [x for x in (head.get("line"), ("Rest and travel: " + head["rest"]) if head.get("rest") else "",
                             ("Projected pace: " + head["pace"]) if head.get("pace") else "") if x]
        blocks, gedges = [], []
        sos = [r for r in grow if r["section"] == "SOS"]
        if sos:
            blocks.append({"title": "Team ratings",
                           "note": "Power is scoring margin adjusted for schedule. Rank 1 is the hardest schedule.",
                           "columns": ["Team", "Record", "Margin", "Power", "Schedule played", "Schedule left"],
                           "rows": [[NBA.get(r["offense"], r["offense"]), r["record"], f(r["mov"], 1, True),
                                     with_rank(r["power"], r["power_rank"], 2),
                                     with_rank(r["sos_played"], r["sos_played_rank"], 2),
                                     f(r["sos_left"], 2, True)] for r in sos]})
        for key, title in NBA_SECTIONS:
            for off, dfn in ((away, home), (home, away)):
                srows = [r for r in grow if r["section"] == key and r["offense"] == off]
                if not srows:
                    continue
                r0 = srows[0]
                on, dn = NBA.get(off, off), NBA.get(dfn, dfn)
                lab = NBA_LABELS.get(r0["label_season"], r0["label_season"])
                lab10 = NBA_LABELS.get(r0["label_l10"], r0["label_l10"])
                e = {"game": gid, "matchup": f"{an} at {hn}", "area": title,
                     "side": f"{on} offense vs {dn} defense",
                     "value": num(r0["composite_season"]), "label": lab, "level": level_of(r0["label_season"]),
                     "recent": num(r0["composite_l10"]), "recentLabel": lab10,
                     "recentLevel": level_of(r0["label_l10"])}
                gedges.append(e)
                blocks.append({
                    "title": f"{title}: {on} offense vs {dn} defense",
                    "chips": [{"text": f"Season: {lab} {f(r0['composite_season'], 2, True)}", "level": e["level"]},
                              {"text": f"Last 10: {lab10} {f(r0['composite_l10'], 2, True)}",
                               "level": e["recentLevel"]}],
                    "columns": ["Stat", f"{off} offense", f"{dfn} defense", "Gap (z)",
                                f"{off} last 10", f"{dfn} last 10", "Gap last 10"],
                    "rows": [[r["stat"], with_rank(r["off_season"], r["off_rank"]),
                              with_rank(r["def_season"], r["def_rank"]), f(r["z_season"], 2, True),
                              with_rank(r["off_l10"], r["off_rank_l10"]),
                              with_rank(r["def_l10"], r["def_rank_l10"]), f(r["z_l10"], 2, True)] for r in srows]})
        team = [a for a in avgs if a.get("kind") == "team" and a["game"] == gid]
        stats = []
        for a in team:
            if a["stat"] not in stats:
                stats.append(a["stat"])
        if stats:
            def tv(t, s):
                for a in team:
                    if a["team"] == t and a["stat"] == s:
                        return with_rank(a["value"], a["rank"])
                return ""
            blocks.append({"title": "Team per game", "columns": ["Stat", an, hn],
                           "rows": [[s, tv(away, s), tv(home, s)] for s in stats]})
        for t, tn in ((away, an), (home, hn)):
            pl = [a for a in avgs if a.get("kind") == "player" and a["game"] == gid and a["team"] == t]
            if pl:
                blocks.append({
                    "title": f"{tn} players", "note": "Top nine by minutes. L5 is the last five games.",
                    "columns": ["Player", "Status", "GP", "Min", "Pts", "Reb", "Ast", "3PM", "3PA", "Stl", "Blk",
                                "TO", "FG%", "Usage", "L5 Pts", "L5 Reb", "L5 Ast", "L5 3PM"],
                    "rows": [[a["player"], (a["tag"] + (" " + a["tag_detail"] if a["tag_detail"] else "")).strip(),
                              f(a["gp"], 0), f(a["min"]), f(a["pts"]), f(a["reb"]), f(a["ast"]), f(a["3pm"]),
                              f(a["3pa"]), f(a["stl"]), f(a["blk"]), f(a["tov"]), f(a["fg%"]), f(a["usg"]),
                              f(a["l5_pts"]), f(a["l5_reb"]), f(a["l5_ast"]), f(a["l5_3pm"])] for a in pl]})
        out = [a["player"] + " (" + (a["tag"] + " " + a["tag_detail"]).strip() + ")"
               for a in avgs if a.get("kind") == "player" and a["game"] == gid and a["tag"]]
        if out:
            facts.append("Injury tags: " + "; ".join(out))
        games.append({"id": gid, "away": an, "home": hn, "time": times.get(gid, head.get("when", "")),
                      "line": head.get("short", ""), "facts": facts, "edges": gedges, "blocks": blocks})
        edges += gedges
    stamp = [s for s in (
        f"Built {summary['built_at']}" if summary.get("built_at") else "",
        f"data through {summary['data_through']}" if summary.get("data_through") else "",
        "last night's games not included" if summary.get("has_yesterday") is False else "",
        f"lines from {summary['odds_src']}" if summary.get("odds_src") else "",
        f"injuries from {summary['injury_src']}" if summary.get("injury_src") else "") if s]
    return {"league": "nba", "name": "NBA", "date": date, "stamp": ", ".join(stamp),
            "edgeNote": "Each edge compares one team's offense with the other's defense, adjusted for opponents. "
                        "The number is the gap in standard deviations; 1.5 or more is marked big.",
            "games": games, "edges": rank_edges(edges),
            "downloads": downloads(date, "NBA", ["NBA_GAME_SHEETS.pdf", "NBA_AVERAGES.pdf",
                                                 "nba_matchups.csv", "nba_averages.csv"], src)}


# ---------- NHL ----------
NHL_LABELS = {"OFF edge": "Offense edge", "DEF edge": "Defense edge", "BIG OFF edge": "Big offense edge",
              "BIG DEF edge": "Big defense edge", "PP edge": "Power play edge", "PK edge": "Penalty kill edge",
              "BIG PP edge": "Big power play edge", "BIG PK edge": "Big penalty kill edge", "Even": "Even"}


def nhl_label(label):
    if label in NHL_LABELS:
        return NHL_LABELS[label]
    m = re.match(r"(BIG )?([A-Z]{2,3}) edge$", label or "")
    if m:
        return ("Big " if m.group(1) else "") + NHL.get(m.group(2), m.group(2)) + " edge"
    return label or ""


def nhl_headers(html_path, date):
    out = {}
    if not html_path or not os.path.exists(html_path):
        return out
    t = page_text(html_path)
    pat = re.compile(r"([A-Z]{2,3}) @ ([A-Z]{2,3})\s*\|\s*\|\s*([^|]*?) · " + re.escape(date)
                     + r"\s*\|(.*?)\|\s*1 · OFFENSE")
    for m in pat.finditer(t):
        key = f"{m.group(1)}@{m.group(2)}"
        if key in out:
            continue
        body = m.group(4)
        ml = re.search(r"ML ([^|(]*)", body)
        src = re.search(r"\(([^)]*)\)", body)
        rest = re.search(r"\)\s*\|(.*?)\|\s*Goalies", body)
        goal = re.search(r"Goalies\s*[—-]\s*(.*)$", body)
        short = ""
        if ml:
            a, _, tot = clean(ml.group(1)).partition("·")
            short = a.strip().replace(" / ", ", ") + (", total " + tot.replace("Total", "").strip() if tot else "")
        line = ("Moneyline and total: " + short + (f" ({clean(src.group(1))})" if src else "")) if short else ""
        rtxt = clean(rest.group(1)) if rest else ""
        rtxt = re.sub(r"\s*B2B", " (back to back)", rtxt).replace(" · ", "; ").strip(" ;·")
        gtxt = clean(goal.group(1)) if goal else ""
        gtxt = re.sub(r"\(projected; ([^,]*), updated DF (\d{4}-\d{2}-\d{2})T[^)]*\)", r"(projected by \1 on \2)", gtxt)
        gtxt = gtxt.replace(" · ", "; ")
        out[key] = {"time": clean(m.group(3)), "line": line, "short": short, "rest": rtxt, "goalies": gtxt}
    return out


def build_nhl(date, src):
    mpath, apath = os.path.join(src, "nhl_matchups.csv"), os.path.join(src, "nhl_averages.csv")
    if not (os.path.exists(mpath) and os.path.exists(apath)):
        return None
    rows, avgs = read_csv(mpath), read_csv(apath)
    dates = {r["date"] for r in rows}
    if dates != {date}:
        sys.exit(f"NHL matchups are dated {sorted(dates)}, not {date}. Refusing to publish a stale sheet.")
    heads = nhl_headers(os.path.join(src, "nhl_index.html"), date)
    order = []
    for r in rows:
        if r["game"] not in order:
            order.append(r["game"])
    games, edges = [], []
    for gid in order:
        away, home = gid.split("@")
        an, hn = NHL.get(away, away), NHL.get(home, home)
        grow = [r for r in rows if r["game"] == gid]
        head = heads.get(gid, {})
        facts = [x for x in (head.get("line"), ("Rest: " + head["rest"]) if head.get("rest") else "",
                             ("Goalies: " + head["goalies"]) if head.get("goalies") else "") if x]
        blocks, gedges = [], []

        def edge(area, side, r):
            e = {"game": gid, "matchup": f"{an} at {hn}", "area": area, "side": side,
                 "value": round(num(r["gap"]), 3), "label": nhl_label(r["label"]), "level": level_of(r["label"])}
            gedges.append(e)
            return e

        sos = [r for r in grow if r["section"] == "Strength of schedule"]
        if sos:
            blocks.append({"title": "Team ratings",
                           "note": "Power is goal difference per game adjusted for schedule.",
                           "columns": ["Team", "Record", "Goal diff per game", "Power", "Schedule played",
                                       "Schedule left", "Games left"],
                           "rows": [[NHL.get(r["side"], r["side"]), r["record"], f(r["GD_g"], 2, True),
                                     f(r["power"], 2, True), f(r["SOS_played"], 2, True),
                                     f(r["SOS_left"], 2, True), f(r["games_left"], 0)] for r in sos]})
        for r in [x for x in grow if x["section"] == "OFF vs DEF"]:
            m = re.match(r"([A-Z]+) off vs ([A-Z]+) def", r["side"])
            o, d = (m.group(1), m.group(2)) if m else (r["side"], "")
            e = edge("Offense vs defense", f"{NHL.get(o, o)} offense vs {NHL.get(d, d)} defense", r)
            blocks.append({
                "title": f"Offense vs defense: {NHL.get(o, o)} offense vs {NHL.get(d, d)} defense",
                "chips": [{"text": f"{e['label']} {f(r['gap'], 2, True)}", "level": e["level"]}],
                "note": "Per 60 minutes, adjusted for opponents.",
                "columns": ["Measure", f"{o} offense", f"{d} allows"],
                "rows": [["Goals", f(r["GF60_adj"], 2), f(r["GA60_adj_opp"], 2)],
                         ["Shots", f(r["SF60_adj"], 1), f(r["SA60_adj_opp"], 1)],
                         ["Shot attempt share %", f(r["CFpct_adj"], 1), f(r["CApct_adj_opp"], 1)],
                         ["Expected goals", f(r["xGF60_adj"], 2), f(r["xGA60_adj_opp"], 2)],
                         ["High-danger chances", f(r["HDF60_adj"], 2), f(r["HDA60_adj_opp"], 2)],
                         ["Composite", f(r["comp_off"], 2, True), f(r["comp_def"], 2, True)]]})
        for r in [x for x in grow if x["section"] == "PP vs PK"]:
            m = re.match(r"([A-Z]+) PP vs ([A-Z]+) PK", r["side"])
            o, d = (m.group(1), m.group(2)) if m else (r["side"], "")
            e = edge("Special teams", f"{NHL.get(o, o)} power play vs {NHL.get(d, d)} penalty kill", r)
            blocks.append({
                "title": f"Special teams: {NHL.get(o, o)} power play vs {NHL.get(d, d)} penalty kill",
                "chips": [{"text": f"{e['label']} {f(r['gap'], 2, True)}", "level": e["level"]}],
                "columns": ["Measure", "Value"],
                "rows": [[f"{o} power play %", f(r["PPpct"], 1)],
                         [f"{o} power plays per game", f(r["PPO_g"], 2)],
                         [f"{o} power play shots per 2 minutes", f(r["PPS_2min"], 2)],
                         [f"{d} penalty kill %", f(r["PKpct_opp"], 1)],
                         [f"{d} times shorthanded per game", f(r["TSH_g_opp"], 2)],
                         [f"{d} shots allowed per 2 minutes shorthanded", f(r["SHSA_2min_opp"], 2)],
                         [f"{o} penalty minutes drawn per game", f(r["PIMdrawn_g"], 1)],
                         [f"{d} penalty minutes taken per game", f(r["PIMtaken_g_opp"], 1)],
                         ["Composite: power play", f(r["comp_pp"], 2, True)],
                         ["Composite: penalty kill", f(r["comp_pk"], 2, True)]]})
        for r in [x for x in grow if x["section"] == "Blocks to turnovers"]:
            e = edge("Blocks and turnovers", f"{an} vs {hn}", r)
            blocks.append({
                "title": "Blocks and turnovers",
                "chips": [{"text": f"{e['label']} {f(r['gap'], 2, True)}", "level": e["level"]}],
                "columns": ["Per game", an, hn],
                "rows": [["Blocked shots", f(r["A_blk_g"], 1), f(r["H_blk_g"], 1)],
                         ["Giveaways", f(r["A_gv_g"], 1), f(r["H_gv_g"], 1)],
                         ["Takeaways", f(r["A_tk_g"], 1), f(r["H_tk_g"], 1)],
                         ["Blocks per giveaway", f(r["A_blk_gv"], 2), f(r["H_blk_gv"], 2)],
                         ["Own attempts blocked", f(r["A_attempts_blocked_g"], 1),
                          f(r["H_attempts_blocked_g"], 1)],
                         ["Composite", f(r["comp_A"], 2, True), f(r["comp_H"], 2, True)]]})
        gav = [a for a in avgs if a["game"] == gid]
        team = [a for a in gav if a["table"] == "team"]
        if team:
            blocks.append({"title": "Team per game", "columns": ["Stat", an, hn],
                           "rows": [[a["stat"], with_rank(a["away"], a["away_rank"], 2),
                                     with_rank(a["home"], a["home_rank"], 2)] for a in team]})
        goalies = [a for a in gav if a["table"] == "goalie"]
        if goalies:
            blocks.append({"title": "Goalies",
                           "note": "Expected starter is the sheet's projection. Check it before betting.",
                           "columns": ["Goalie", "Team", "Expected starter", "Starts", "Save %", "Goals against",
                                       "Goals saved above expected"],
                           "rows": [[a["player"], NHL.get(a["team"], a["team"]),
                                     "Yes" if a["expected"] == "True" else "", f(a["gs"], 0), f(a["sv_pct"], 3),
                                     f(a["gaa"], 2), f(a["gsax"], 1, True)] for a in goalies]})
        for t, tn in ((away, an), (home, hn)):
            sk = [a for a in gav if a["table"] == "skater" and a["team"] == t]
            if sk:
                blocks.append({
                    "title": f"{tn} skaters", "note": "Per game. L10 is the last ten games.",
                    "columns": ["Player", "Pos", "Status", "GP", "Ice time", "Goals", "Assists", "Points", "Shots",
                                "PP points", "Blocks", "Hits", "L10 shots", "L10 points"],
                    "rows": [[a["player"], a["pos"], a["status"], f(a["gp"], 0), f(a["toi_min"], 1),
                              f(a["g_pg"], 2), f(a["a_pg"], 2), f(a["pts_pg"], 2), f(a["sog_pg"], 1),
                              f(a["ppp_pg"], 2), f(a["blk_pg"], 1), f(a["hit_pg"], 1), f(a["l10_sog_pg"], 1),
                              f(a["l10_pts_pg"], 2)] for a in sk]})
        tagged = [f"{a['player']} ({a['status']})" for a in gav if a["table"] == "skater" and a["status"]]
        if tagged:
            facts.append("Status tags: " + "; ".join(tagged))
        games.append({"id": gid, "away": an, "home": hn, "time": head.get("time", ""),
                      "line": head.get("short", ""), "facts": facts, "edges": gedges, "blocks": blocks})
        edges += gedges
    t = page_text(os.path.join(src, "nhl_index.html")) if os.path.exists(os.path.join(src, "nhl_index.html")) else ""
    m = re.search(re.escape(date) + r"\s*\|\s*\|?\s*(\d+ games · data through [\d-]+)", t)
    stamp = clean(m.group(1)).replace(" · ", ", ") if m else ""
    return {"league": "nhl", "name": "NHL", "date": date, "stamp": stamp,
            "edgeNote": "Each edge compares one side with the other, adjusted for opponents. "
                        "The number is the gap in standard deviations; 1.5 or more is marked big.",
            "games": games, "edges": rank_edges(edges),
            "downloads": downloads(date, "NHL", ["NHL_GAME_SHEETS.pdf", "NHL_AVERAGES.pdf",
                                                 "nhl_matchups.csv", "nhl_averages.csv"], src)}


def rank_edges(edges):
    live = [e for e in edges if e["value"] is not None and e["level"] != "even"]
    return sorted(live, key=lambda e: -abs(e["value"]))


def downloads(date, league, names, src):
    out = []
    dest = os.path.join(ROOT, "downloads", date)
    for n in names:
        p = os.path.join(src, n)
        if os.path.exists(p):
            os.makedirs(dest, exist_ok=True)
            shutil.copyfile(p, os.path.join(dest, n))
            kind = "PDF" if n.lower().endswith(".pdf") else "CSV"
            what = "Game sheets" if "GAME" in n or "matchups" in n else "Averages"
            out.append({"label": f"{league} {what.lower()} ({kind})", "href": f"downloads/{date}/{n}"})
    return out


def cmd_sheets(a):
    made = []
    for league, fn in (("nba", build_nba), ("nhl", build_nhl)):
        data = fn(a.date, a.src)
        if data:
            write_json(os.path.join(ROOT, "data", "sheets", a.date, f"{league}.json"), data)
            made.append({"league": league, "name": data["name"], "games": len(data["games"]),
                         "bigEdges": sum(1 for e in data["edges"] if e["level"] == "big"),
                         "top": data["edges"][:4], "stamp": data["stamp"]})
            print(league, len(data["games"]), "games,", len(data["edges"]), "edges")
    if not made:
        sys.exit("No sheet files found in " + a.src)
    idx_path = os.path.join(ROOT, "data", "sheets", "index.json")
    idx = load_json(idx_path, {"days": []})
    idx["days"] = [d for d in idx["days"] if d["date"] != a.date] + [{"date": a.date, "leagues": made}]
    idx["days"].sort(key=lambda d: d["date"], reverse=True)
    write_json(idx_path, idx)


# ---------- episodes and feed ----------
def cmd_episode(a):
    path = os.path.join(ROOT, "data", "episodes.json")
    eps = load_json(path, {"episodes": []})
    name = f"the-duet-{a.n:03d}.mp3"
    out = os.path.join(ROOT, "audio", name)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", a.mp3, "-ac", "1", "-ar", "44100",
                    "-c:a", "libmp3lame", "-b:a", "64k", "-id3v2_version", "3",
                    "-metadata", f"title=Episode {a.n} - {a.title}", "-metadata", "artist=The Duet",
                    "-metadata", "album=The Duet", "-metadata", f"track={a.n}", out], check=True)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                "default=nw=1:nk=1", out], capture_output=True, text=True, check=True).stdout)
    ep = {"n": a.n, "title": a.title, "date": a.date, "seconds": round(dur), "file": f"audio/{name}",
          "bytes": os.path.getsize(out), "summary": a.summary}
    eps["episodes"] = [e for e in eps["episodes"] if e["n"] != a.n] + [ep]
    eps["episodes"].sort(key=lambda e: e["n"], reverse=True)
    write_json(path, eps)
    print("episode", a.n, f"{dur/60:.1f} min", f"{ep['bytes']/1e6:.1f} MB")


def cmd_feed(a):
    eps = load_json(os.path.join(ROOT, "data", "episodes.json"), {"episodes": []})["episodes"]
    x = html.escape
    items = []
    for e in eps:
        d = datetime.datetime.strptime(e["date"], "%Y-%m-%d").replace(hour=14, tzinfo=datetime.timezone.utc)
        d += datetime.timedelta(minutes=e["n"])
        items.append(f"""  <item>
    <title>{x(f"Episode {e['n']}: {e['title']}")}</title>
    <description>{x(e['summary'])}</description>
    <pubDate>{format_datetime(d)}</pubDate>
    <guid isPermaLink="false">the-duet-{e['n']:03d}</guid>
    <enclosure url="{BASE_URL}{e['file']}" length="{e['bytes']}" type="audio/mpeg"/>
    <itunes:duration>{e['seconds']}</itunes:duration>
    <itunes:episode>{e['n']}</itunes:episode>
  </item>""")
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
<channel>
  <title>The Duet</title>
  <link>{BASE_URL}</link>
  <language>en-us</language>
  <description>A two-host sports betting show. AI voiced. Entertainment, not betting advice.</description>
  <itunes:author>The Duet</itunes:author>
  <itunes:explicit>false</itunes:explicit>
{chr(10).join(items)}
</channel>
</rss>
"""
    with open(os.path.join(ROOT, "feed.xml"), "w", encoding="utf-8") as fh:
        fh.write(feed)
    print("feed.xml", len(eps), "episodes")


# ---------- check ----------
RESULTS = {"W", "L", "P", "Pending", "No action"}
SOURCES = {"mastercard", "podcast"}


def cmd_check(a):
    bad = []
    eps = load_json(os.path.join(ROOT, "data", "episodes.json"), {"episodes": []})["episodes"]
    for e in eps:
        if not os.path.exists(os.path.join(ROOT, e["file"])):
            bad.append(f"episode {e['n']}: missing {e['file']}")
    bets = load_json(os.path.join(ROOT, "data", "bets.json"), {"bets": []})["bets"]
    for i, b in enumerate(bets):
        for k in ("date", "source", "sport", "game", "bet", "result"):
            if not b.get(k):
                bad.append(f"bet {i}: missing {k}")
        if b.get("result") not in RESULTS:
            bad.append(f"bet {i}: result {b.get('result')!r}")
        if b.get("source") not in SOURCES:
            bad.append(f"bet {i}: source {b.get('source')!r} (only Master Card plays and podcast best bets)")
    idx = load_json(os.path.join(ROOT, "data", "sheets", "index.json"), {"days": []})
    for d in idx["days"]:
        for lg in d["leagues"]:
            p = os.path.join(ROOT, "data", "sheets", d["date"], lg["league"] + ".json")
            if not os.path.exists(p):
                bad.append(f"sheets {d['date']} {lg['league']}: missing JSON")
                continue
            for dl in load_json(p, {}).get("downloads", []):
                if not os.path.exists(os.path.join(ROOT, dl["href"])):
                    bad.append(f"missing download {dl['href']}")
    print(len(eps), "episodes,", len(bets), "bets,", len(idx["days"]), "sheet days")
    if bad:
        print("\n".join(bad))
        sys.exit(1)
    print("ok")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheets"); s.add_argument("--date", required=True); s.add_argument("--src", required=True)
    s.set_defaults(fn=cmd_sheets)
    e = sub.add_parser("episode"); e.add_argument("--n", type=int, required=True)
    e.add_argument("--title", required=True); e.add_argument("--date", required=True)
    e.add_argument("--mp3", required=True); e.add_argument("--summary", required=True)
    e.set_defaults(fn=cmd_episode)
    sub.add_parser("feed").set_defaults(fn=cmd_feed)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
