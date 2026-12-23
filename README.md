# esports-manager-stats

A program that turns your own Esports Manager 2026 save files and replays into one SQLite database: replays, tactics, use history, league results and team strength.

The repo holds only the program. Your data is built on your computer from your game, in `sources` and `dsg.sqlite`, and neither is in git. The program only reads the game's files; it never writes to the game.

## Set up
1. Install [Git for Windows](https://git-scm.com/download/win) and Python 3.12 or newer (tested on 3.14). In the Python installer, tick "Add python.exe to PATH". Nothing else needs installing.
2. In PowerShell:

       git clone https://github.com/tormarod/esports-manager-stats.git
       cd esports-manager-stats

3. Optional, to back your data up and share it between computers: create an empty **private** repo on GitHub, then

       python dsg.py link you/your-private-repo

4. Run `python dsg.py sync`. From then on, run it after playing. `python dsg.py new` also imports and prints a short report.

## What it takes from your game
Everything personal is read from the game's folder:
- your career, and which team you manage
- your tactics and tactic sets
- the list of tactics used per round
- league results, and attributes, form and ranks on the day you import
- the replays in the game's `Replays` folder. To read another folder: `python dsg.py import "D:/my replays"`, or set `replay_folder` (below).

## Your data in `sources`
`sources/<career>` is the program's own archive, and the database is rebuilt from it. It only grows. Some of it can't be read from the game again: the game keeps only about 10 automatic replays, and a save shows only today's attributes and tactics.

Link it to a private repo (`link`, above) to keep it safe and to have it on every computer. `sync` then gets the other computer's files, imports, and sends yours. It checks that the repo is private first, and never forces. Without a link, back the folder up yourself.

One folder per career:
- `replays` - one file per match, named by in-game date, opponent and hash. About 4 MB each.
- `usage` - the game's list of our tactic per round.
- `league` - results and player lines of all league maps.
- `snapshots` - attributes, form and ranks on a date.
- `tactics` - your tactics and sets, a new file when they change.
- `notes.json` - what only a person knows, such as maps played on auto.

Career saves, logs and settings are never copied there.

## Commands
- `new` - import, then a short report on the newest match.
- `import` - adds what is new in the game to `sources` and the database.
- `sync` - gets the newest program from GitHub, then imports. With a linked repo it also gets and sends your data.
- `link you/your-private-repo` - keeps `sources` in that private repo.
- `build` - makes the database again from `sources` alone. No game needed.
- `report last`, `report SINERXI Scrim`, `report --short last` - review of one match.
- `note M80 Scrim cache auto Me` - records who picked your tactics on a map: manual, auto or unknown, and who said so.
- `sql "select ..."` - read-only query. `check` - self-check. `export` - a copy to share, in `export`.
- `publish` - puts that copy on the release `data-latest` of your linked private repo. Needs the GitHub program `gh`, signed in.

Put `python dsg.py` in front of each.

## Settings
Only needed if something can't be found. Make a file `config.local.json` next to `dsg.py`. It stays on your computer.

    {"game_folder": "D:/somewhere/EsportsManager", "career_slot": "12345", "team": "DSG", "replay_folder": "D:/my replays"}

Leave out the lines you don't need. `career_slot` is the name of the career's folder inside the game's `Save` folder. `team` is your team's code, and is worked out from your results if left out.

## Careers and computers
- The same replay has the same hash everywhere, and each match is stored once.
- A career is recognised by its first league maps. A different career gets its own folder in `sources` and its own database.
- Run `sync` before you change computers, and let the game bring over the save before you play on.
- If a save carries on from an older point than your `sources`, `import` stops, because the results would contradict each other. `import --accept-older-maps` adds them anyway; use it only if you know the maps are right.
- Ids of line-ups, maps and rounds come from the content, so saved queries work after every rebuild.

## Tables
- matches, maps, rounds, lineups: who, when, score, tactic of both sides, buys, money, how it ended.
- kills, damage: time, both positions, weapon, traded, alone, team kill.
- player_rounds, player_maps: per player and round / map.
- plants, defuses, after_plant_positions (all ten players, every 0.5 s after the plant), after_plant_events.
- player_positions: twice per second, as whole numbers x100. Use the view v_positions for normal units.
- arrivals, site_hits, sites, events: who reached which site and when.
- tactics, tactic_sets, tactic_changes: our tactics, where they sit, when they changed.
- usage_history: the game's own list of our tactic per round, watched and simulated.
- attributes, team_snapshots, match_strength: strength of players and teams by date.
- league_maps, league_players: all maps played in the league.
- meta: definitions (`select * from meta where key like 'def_%'`). Read these first.

Easier starting points: v_rounds, v_plants, v_retakes, v_usage, v_tactic_records, v_tactic_records_lineup, v_first_kills, v_stacks, v_player_maps, v_buys.

## Rules when using it
- Watched and simulated rounds are different things: `played=1` is watched. v_usage has watched rounds only.
- `fvf=1` means both teams had a full buy.
- Leave out maps the game played for us with `tactic_choice<>'auto'` when judging a plan.
- Filter weak opponents with `opp_rank`, `rank_band` or `avg_gap` (opponent minus us, negative = weaker). Trust them only when `strength_days_off` is small: before 2029-09 there is no save from the time.
- Positions, kills and plants exist only for matches with a replay (2029-07-12 on). Older rounds have only tactic, buys and result.
- Under about 10 rounds is a hint, not a result.

Example, plants we lost with 3 or more alive, against teams not clearly weaker than us:

    select our_alive_plant, count(*) plants, sum(retaken) lost
    from v_plants
    where our_side = 'T' and our_alive_plant >= 3 and avg_gap > -1
    group by 1
