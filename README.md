# The Duet

The website for The Duet, a two-host sports betting show.

Live site: https://thesodaman.github.io/the-duet/

What is on it:

- **Today**: the newest episode, the day's tracked bets, and the biggest edges on the day's sheets.
- **Episodes**: every show with a player and a download. `feed.xml` is the podcast feed.
- **Bets**: the record and every graded bet. Only two kinds of bet are tracked: plays on the Master Card, and the hosts' best bets from the show.
- **Sheets**: the NBA and NHL research sheets for each day, game by game, with the matchup edges marked. The original PDFs and CSVs are in `downloads/`.

It is a static site with no build step. `index.html` loads the JSON in `data/` and renders it with `assets/app.js`.

See [UPDATING.md](UPDATING.md) for the daily update routine.

The Duet is AI voiced. It is entertainment, not betting advice.
