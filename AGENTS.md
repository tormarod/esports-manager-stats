# AGENTS.md

Context and rules for any AI agent working in this repo. `README.md` covers setup, commands and tables. This file covers what the project is for and how its owner wants the work done.

## The project
- The game is **Esports Manager 2026**, a manager game about a Counter-Strike style team. "The owner" below is the person playing the career on this computer.
- The goal is to help the owner make decisions in the game: map picks and bans, side choice, which tactics to use or change, buys, training and transfers.
- This repo holds only the program. It turns the owner's own save files and replays into a database. No personal data is in git. It does not edit the game.
- Which club the owner manages is worked out from the save: `select value from meta where key='team'`.

## Standing rules
1. **Name tactics by their exact in-game English title.** No nicknames or shortenings.
2. **Keep answers short and decisive.** Lead with the answer or the decision to make.
3. **Never edit game files without the owner's explicit OK for that change.** See "Changing tactics".
4. **Never write to the career save** (`SlotData.mpack`).
5. **The program only reads the game's files.** Keep it that way.
6. **Keep watched and simulated matches apart** (`played=1` is watched).
7. **Keep line-ups apart.** A change of one player is a new line-up. Don't quietly pool them.
8. **Under about 10 rounds is a hint, not a result.** Say so.
9. **Choose tactics by their win record, not by how the setup looks on paper.** Change few things at a time, so the effect can be seen.
10. **Say plainly what the data can't show.** Correct your own earlier claim if the data contradicts it.
11. **This repo is public. Never commit anything built from someone's game:** `sources/`, databases, replays, saves, logs, settings, account ids, emails, passwords or full user paths. `export` checks the data copy for personal details.
12. **Never force push** without the owner's OK for that push.

## After a match
The owner saves a replay. The game keeps only about 10 automatic ones, so import soon.

1. `python dsg.py new` imports and prints a short report.
2. **Give the owner those standard numbers straight away.** Long reviews were too slow. Dig deeper only if a flag looks important or the owner asks.
3. `python dsg.py publish` replaces the data copy on the `data-latest` release of the owner's private data repo (needs `gh`, signed in).

`python dsg.py sync` gets the newest program and imports. If `sources/` is linked to a private repo (`python dsg.py link owner/name`), it also gets and sends the data there, after checking that the repo is private. It never pushes anything to this public repo.

A map the owner played "on auto" (the game picks the tactics) is not a test of a plan. Record it with `python dsg.py note <match words> <map> auto <name>`. The game stores no mark for this.

## Where current numbers live
Don't copy records into notes or docs; they go stale. Query them:
- `v_tactic_records` and `v_tactic_records_lineup`: won and played per tactic.
- `v_rounds`, `v_plants`, `v_retakes`, `v_first_kills`, `v_stacks`, `v_buys`, `v_player_maps`.
- `lineups.players` and `lineups.label`: who played when. Read the current five from here.
- `match_strength`: how strong each opponent was. Check `strength_days_off` before trusting it.
- `select * from meta where key like 'def_%'`: the definition of every derived value (stack, trade, alone, played, ids). Use these, don't invent new ones.

When judging a plan, leave out auto maps (`tactic_choice<>'auto'`) and think about weak opponents (`avg_gap`, `opp_rank`).

## Game facts that matter
- Map pool in mid-2030 (in game): Dust, Inferno, Overpass, Ancient, Cache, Anubis, Nuke. Mirage and Train have left it. Check with the owner, as it can change.
- Best of 3: each team bans one map, each picks one (the other side chooses the starting side), each bans one more, and the last map decides.
- Overtime: first to 16, then 19, with 3 rounds per half. The first overtime half keeps the side you finished on.
- The in-game captain (IGL) gives the whole team a bonus from their Leader value in watched matches. The size is not known.
- **Buys:** don't eco on T with about 19,000 or more in team money. The short report flags eco or semi-buys with that much on T, and from 21,000 on CT.

## Tactics in the game
- Each map and side has 4 tactic sets. Set `_0` is the owner's custom set; the other three are built in. A custom set holds 2 pistol, 5 full buy, 5 semi-buy, 3 force and 3 eco tactics.
- Auto play draws from the custom sets.
- **Opponents can use these custom tactics too**, so an improved tactic may be used against DSG.
- Rules in use: on T, carrier set to Random and "All Hold Point" on the older custom tactics; on CT, "Allow Rotate" on nearly all. "Allow Rotate" also makes players leave their spots early.
- The mid-round rule "Split A" lets the group choose a site again, so an A tactic with it often ends at B. "Fake B" switches even more often.

## Changing tactics
Propose first: what changes, what it replaces, the evidence, and how to test it. Then, only after the owner says yes:
1. Check the game is closed. Don't close it yourself.
2. Make a new dated backup of both files. Never overwrite an older backup.
3. Build the change on a copy and check that only the intended records and set entries differ.
4. Write it, read it back and compare hashes.
5. Tell the owner how to undo it.

The files are in `%USERPROFILE%\AppData\LocalLow\NeuronaGames\EsportsManager\Save`: `TacticsData_AllCustomTactics.mpack` (the tactics) and `StrategiesData_AllStrategies.mpack` (the sets). Backups go in `Documents\EsportsManager-tactics-backup`. To add a tactic, reuse a record that was never used and is in no set; brand new ids are untested. This repo has no tool that writes these files.

## Working on the program
- Python standard library only. Ask before adding a dependency.
- `dsg.py` is the program, `emfiles.py` reads the game's formats, `short_report.py` is the quick review.
- `sources/` is append-only and is what counts. The database is rebuilt from it. Neither is in this repo. `sources/` may be its own git clone of the owner's private data repo.
- **Never delete `sources/`.** It may hold the only copies of older replays, attributes and tactics, because the game keeps only about 10 automatic replays and a save shows only today.
- Ids must follow from the content, never from loading order, so every rebuild and every computer agree. `check` tests this.
- After a change to parsing or tables, raise `VERSION` in `dsg.py`, then run `python dsg.py build` and `python dsg.py check`.
- Commit only code and docs.

## Not settled yet
- Whether replays saved at 15 fps give the same results as 60 fps. All replays so far are 60. Compare a real 15 fps one before relying on it.
- How the game decides when an opponent uses custom tactics.
- A second physical computer, two careers, and Python older than 3.14 are untested.
