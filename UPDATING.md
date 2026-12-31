# Daily update

Run from the repository root. Python 3 and ffmpeg are the only requirements.

## 1. Add the episode

```
python3 tools/site.py episode --n 8 --date 2026-12-30 --title "Episode title" \
    --mp3 "/path/to/The Duet - Episode 8.mp3" --summary "Two sentences on what the show covers."
```

This writes a 64 kbps mono copy to `audio/` (about 7 MB for 15 minutes) and updates `data/episodes.json`.

## 2. Add the day's sheets

Put the day's files in one folder with these names, then run the command.

| File | Where it comes from |
| --- | --- |
| `nba_summary.json` | NBA sheets `latest/summary.json`. Its `date` must be the day being published. |
| `nba_matchups.csv`, `nba_averages.csv` | NBA sheets `latest/` |
| `nba_day.html` | NBA sheets `days/<date>.html` (used for the spread, total, rest and pace lines) |
| `NBA_GAME_SHEETS.pdf`, `NBA_AVERAGES.pdf` | NBA sheets `latest/` |
| `nhl_matchups.csv`, `nhl_averages.csv` | NHL sheets `days/<date>/` |
| `nhl_index.html` | NHL sheets `index.html` (used for moneylines, totals, rest and goalies) |
| `NHL_GAME_SHEETS.pdf`, `NHL_AVERAGES.pdf` | NHL sheets `days/<date>/` |

```
python3 tools/site.py sheets --date 2026-12-30 --src /path/to/day_files
```

The command refuses to run if a sheet is dated any other day. A league with no files is skipped.
It writes `data/sheets/<date>/nba.json` and `nhl.json`, copies the PDFs and CSVs to `downloads/<date>/`,
and updates `data/sheets/index.json`, including the top edges shown on the Today page.

## 3. Update the bets

Edit `data/bets.json` by hand.

- Grade yesterday's open bets: set `result` to `W`, `L` or `P` and add a short `final`.
- Add today's bets with `result` set to `Pending`.
- Set `updated` to the current time.

Only two sources are allowed, and `tools/site.py check` rejects anything else:

- `"source": "mastercard"` for every play on the Master Card's morning card (Verdict FIRE), at the card's book and price.
- `"source": "podcast"` for the hosts' best bets from the show. Leans, trials and passes are not tracked.

Fields: `date`, `source`, `sport`, `game`, `bet`, `book`, `price` (American odds as a number, or `null` when
the show quoted no price, which grades at -110), `time` (Arizona), `result`, and optionally `tier`, `project`,
`episode`, `note`, `condition`, `final`. A future also takes `"future": true` and `settles`.

## 4. Rebuild the feed, check and publish

```
python3 tools/site.py feed
python3 tools/site.py check
git add -A && git commit -m "Dec 30: episode 8, sheets, bets" && git push origin main main:gh-pages
```

GitHub Pages serves the `gh-pages` branch, so every update pushes `main` to both. The live page updates a
minute or two after the push. To serve `main` directly instead, change the branch under Settings, Pages.

## Simulation numbers (NBA, on paper)

The sim engine lives outside this repository (in the working session, `/home/claude/work/sim`, see its README).
After the day's sheets are built here, run the engine on `data/sheets/<date>/nba.json` and export:

    python3 export_site.py runs/sim_<date>.json --graded runs/graded.json --site <this repository>

It writes `data/sim/<date>/nba.json`. The sheets page shows a "Simulation" block inside each NBA game when that file
exists, and nothing when it does not. Sim flags are paper only: never add them to `data/bets.json`.
