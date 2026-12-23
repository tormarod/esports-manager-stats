# esports-manager-stats

Match data for DeathSquad Gaming in Esports Manager 2026: replays, tactics, use history, league results and team strength, in one SQLite database.

The files in `sources` are what counts. They are only ever added to. The database `dsg.sqlite` is built from them on each computer and is not in git, so two computers never have a database conflict. The program only reads the game's files; it never writes to the game.

## Set up a second computer
1. Install [Git for Windows](https://git-scm.com/download/win) and Python 3.12 or newer (tested on 3.14). In the Python installer, tick "Add python.exe to PATH". Nothing else needs installing.
2. In PowerShell, clone the repo. Git opens the browser once to sign in to GitHub.

       git clone https://github.com/tormarod/esports-manager-stats.git
       cd esports-manager-stats

3. Tell git who you are, for this repo only. This is GitHub's no-reply address, so no private email is shown.

       git config user.name tormarod
       git config user.email 28228468+tormarod@users.noreply.github.com

4. Build the database. It takes about a minute.

       python dsg.py build

5. From then on, after playing:

       python dsg.py sync

## Commands
- `sync` - gets the other computer's files, imports from the game, commits and pushes. Stops with a message if git reports a conflict. It never forces.
- `new` - import, then a short report on the newest match.
- `import` - adds what is new in the game to `sources` and the database.
- `build` - makes the database again from `sources` alone. No game needed.
- `report last`, `report SINERXI Scrim`, `report --short last` - review of one match.
- `note M80 Scrim cache auto Rodrigo` - records who picked our tactics on a map: manual, auto or unknown, and who said so.
- `sql "select ..."` - read-only query. `check` - self-check. `export` - a copy to share, in `export`.
- `publish` - replaces the data copy on the private release `data-latest`. Needs the GitHub program `gh`, signed in.

Put `python dsg.py` in front of each.

## If the game folder is somewhere else, or there are several careers
Make a file `config.local.json` next to `dsg.py`. It stays on that computer.

    {"game_folder": "D:/somewhere/EsportsManager", "career_slot": "12345"}

Leave out the line you don't need. `career_slot` is the name of the career's folder inside the game's `Save` folder.

## Two computers
- The same replay has the same hash everywhere, and each match is stored once.
- Run `sync` before you change computers, and let the game bring over the save before you play on.
- A career is recognised by its first league maps. A different career gets its own folder in `sources` and its own database.
- If both computers played on from the same old save, `import` stops, because the results would contradict each other. Decide which save is the real one and play on from that. `import --accept-older-maps` adds them anyway; use it only if you know the maps are right.
- Ids of line-ups, maps and rounds come from the content, so saved queries work on both computers and after every rebuild.

## What is in sources
One folder per career:
- `replays` - one file per match, named by in-game date, opponent and hash. About 4 MB each.
- `usage` - the game's list of our tactic per round.
- `league` - results and player lines of all league maps.
- `snapshots` - attributes, form and ranks on a date.
- `tactics` - our tactics and sets, a new file when they change.
- `notes.json` - what only a person knows, such as maps played on auto.

Career saves, logs and settings are never copied here.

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
