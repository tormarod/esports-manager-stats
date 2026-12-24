"""DSG stats: replays and save data -> dsg.sqlite. See README.md. Game files are only ever read."""
import sys, os, re, subprocess, urllib.request, urllib.error, glob, math, time, json, hashlib, shutil, sqlite3, tempfile, bisect, itertools, collections, datetime, csv, zipfile
from itertools import accumulate
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import emfiles as E
DB = os.path.join(HERE, 'dsg.sqlite'); SRC = os.path.join(HERE, 'sources')
_cfg = os.path.join(HERE, 'config.local.json'); CONFIG = json.load(open(_cfg, encoding='utf8')) if os.path.exists(_cfg) else {}   # this computer only, not in git
GAME = CONFIG.get('game_folder') or os.path.join(os.path.expanduser('~'), 'AppData', 'LocalLow', 'NeuronaGames', 'EsportsManager')
US = None; VERSION = 4      # US = the code of the team you manage, worked out from your own save (set_team)
SITES = {'inferno': ((38,-26),(0,38)), 'overpass': ((-4,40),(28,22)), 'dust': ((30,36),(-32,38)), 'mirage': ((6,-36),(-34,24)), 'ancient': ((-24,30),(34,10)),
         'anubis': ((24,16),(-36,-20)), 'train': ((24,0),(0,-40)), 'cache': ((-20.8,32.1),(-20,-38.4)), 'nuke': ((10,-34,-4.6),(54.1,29.9,-.1))}      # A, B. Nuke: A is the upper site, B the one underground
HIT_RADIUS = {('nuke',0): 10}     # how close an attacker must come to count, if not 20: the Nuke ramp room is right next to the upper site
MAPNO = {0:'dust',1:'inferno',2:'mirage',3:'nuke',4:'overpass',5:'ancient',6:'train',7:'anubis',8:'cache'}
PRICE = dict(glock=200,usp_silencer=200,hkp2000=200,p250=300,tec9=500,fiveseven=500,cz75a=500,elite=300,deagle=700,revolver=600,mac10=1050,mp9=1250,mp7=1500,mp5sd=1500,ump45=1200,p90=2350,bizon=1400,famas=1950,galilar=1800,ak47=2700,m4a1=2900,m4a1_silencer=2900,ssg08=1700,sg556=3000,aug=3300,awp=4750,g3sg1=5000,scar20=5000,nova=1050,xm1014=2000,mag7=1300,sawedoff=1100,negev=1700,m249=5200)
ITEM = dict(armor=650,armor_helmet=1000,flashbang=200,smokegrenade=300,hegrenade=300,molotov=400,incgrenade=500,decoy=50,defuser=400,defusekit=400,c4=0)
ATTR = [('skill','sure'),('awp','sure'),('rifle','sure'),('pistol','sure'),('grenades','sure'),('creativity','sure'),('clutch','sure'),('tactic','sure'),('leader','sure'),('teamwork','sure'),
        ('a10','unknown'),('a11','unknown'),('a12','unknown'),('a13','unknown'),('a14','unknown'),('reaction','likely'),('perception','likely'),('a17','unknown'),('a18','unknown'),('a19','unknown')]
BUYNO = {0:'Pistol',1:'FullBuy',2:'SemiBuy',3:'Force',4:'Eco'}; BUYCOL = {6:'Pistol',7:'FullBuy',8:'SemiBuy',9:'Force',10:'Eco'}
SCHEMA = """
create table if not exists meta(key text primary key, value text);
create table if not exists import_log(at text, kind text, source text, hash text, seconds real, note text);
create table if not exists replay_files(hash text primary key, name text, kind text, size int, fps real, game_version text, match_id text, used int);
create table if not exists matches(id text primary key, game_date text, played_at text, event text, stage text, best_of int, opponent text, opponent_name text, scrim int, our_maps int, opp_maps int, source text);
create table if not exists lineups(id integer primary key, players text unique, label text, period text);
create table if not exists maps(id integer primary key, match_id text, ord int, map text, our_score int, opp_score int, our_t text, our_ct text, rounds int, overtime int, start_side text, won int, lineup_id int, opp_players text, game_map_id text, mvp text, tactic_choice text default 'unknown', tactic_choice_source text, unique(match_id, map));
create table if not exists rounds(id integer primary key, map_id int, n int, overtime int, our_side text, our_tactic_id text, our_tactic text, opp_tactic_id text, opp_tactic text, our_equip int, opp_equip int, our_money int, opp_money int, our_left int, opp_left int, our_buy text, opp_buy text, won int, winner_side text, ending text,
 fk_ours int, fk_killer text, fk_victim text, fk_time real, fk_x real, fk_y real, plant_site text, plant_time real, plant_x real, plant_y real, planter text, our_alive_plant int, opp_alive_plant int, defuse_time real, defuser text, duration real, our_clutch text, our_clutch_vs int, opp_clutch text, opp_clutch_vs int,
 best_lead int, worst_lead int, hit_type text, hit_site text, hit_time real, hit_defenders int, hit_alive_ct int, hit_alive_t int, mvp text, after_plant_rule text, first_contact_after_plant real, attackers_alive_plant int, defenders_alive_plant int, attackers_alive_contact int, defenders_alive_contact int, unique(map_id, n));
create table if not exists kills(round_id int, seq int, time real, killer text, victim text, killer_ours int, weapon text, headshot int, assist text, killer_x real, killer_y real, killer_z real, victim_x real, victim_y real, victim_z real, victim_alone int, nearest_mate real, traded int, trade_kill int, after_plant int, team_kill int, primary key(round_id, seq));
create table if not exists damage(round_id int, time real, attacker text, victim text, attacker_ours int, dmg int, real_dmg int, headshot int, weapon text, attacker_x real, attacker_y real, attacker_z real, victim_x real, victim_y real, victim_z real);
create table if not exists player_rounds(round_id int, idx int, player text, ours int, side text, kills int, deaths int, assists int, flash_assists int, headshots int, damage int, weapon text, items text, equip int, money int, money_left int, survived int, death_time real, first_kill int, first_death int, alone_at_death int, traded int, start_x real, start_y real, start_slot int, start_dist real, primary key(round_id, idx));
create table if not exists player_maps(map_id int, player text, ours int, rounds int, kills int, deaths int, assists int, headshots int, damage int, adr real, kast_rounds int, first_kills int, first_deaths int, primary key(map_id, player));
create table if not exists arrivals(round_id int, idx int, site text, time real, primary key(round_id, idx, site));
create table if not exists site_hits(round_id int, site text, time real, attackers int, defenders int, alive_ct int, alive_t int, stack int, late int, planted_here int, max_at_site int, primary key(round_id, site));
create table if not exists events(round_id int, time real, type text, player text, other text, value text, item text);
create table if not exists player_positions(round_id int, idx int, half int, x int, y int, z int, facing int, health int, primary key(round_id, idx, half)) without rowid;
create table if not exists after_plant_positions(round_id int, step int, idx int, player text, ours int, side text, since_plant real, time real, x real, y real, z real, facing int, alive int, health int, weapon text, bomb_dist real, on_site int, primary key(round_id, step, idx)) without rowid;
create table if not exists plants(round_id int primary key, map text, planter text, site text, time real, bomb_x real, bomb_y real, bomb_z real, site_x real, site_y real, site_radius real);
create table if not exists defuses(round_id int, player text, start_time real, end_time real, result text);
create table if not exists sites(map text, site text, x real, y real, z real, radius_attack real, radius_defend real, primary key(map, site));
create table if not exists tactics(id text primary key, no text, title text, kind text, map text, side text, description text, in_set text, starts text, after_plant_rule text, detail text, present int);
create table if not exists tactic_sets(map text, side text, buy text, position int, tactic_id text, primary key(map, side, buy, position));
create table if not exists tactic_changes(at text, map text, side text, buy text, position int, old_id text, old_title text, new_id text, new_title text, reason text, backup text);
create table if not exists attribute_names(no int primary key, name text, confidence text);
create table if not exists attributes(game_date text, player text, team text, ours int, avg real, %s, form int, field9 int, joined text, contract_start text, contract_end text, wage int, last_fee int, birth text, nation text, primary key(game_date, player));
create table if not exists team_snapshots(game_date text, team text, name text, points real, rank int, avg real, lineup text, primary key(game_date, team));
create table if not exists usage_history(id integer primary key, tactic_id text, game_date text, opponent text, opp_tactic_id text, opp_tactic text, our_buy text, opp_buy text, won int, map text, side text, n int, ending text, match_id text, event text, played int, played_from text, lineup_id int, unique(match_id, map, n));
create table if not exists match_strength(match_id text primary key, game_date text, opponent text, scrim int, our_rank int, opp_rank int, our_avg real, opp_avg real, avg_gap real, rank_band text, snapshot_date text, days_off int, note text);
create table if not exists map_notes(match_id text, map text, tactic_choice text, source text, primary key(match_id, map));
create table if not exists source_files(path text primary key, applied_at text);
create table if not exists teams(id integer primary key, code text unique);
create table if not exists players(id integer primary key, name text unique);
create table if not exists league_maps(id integer primary key, game_map_id text unique, match_id text, game_date text, map text, team_a int, team_b int, score_a int, score_b int, played int);
create table if not exists league_players(map_id int, player int, team int, rounds int, kills int, deaths int, assists int, headshots int, damage int, primary key(map_id, player)) without rowid;
create index if not exists k1 on kills(killer); create index if not exists d1 on damage(round_id); create index if not exists e1 on events(round_id); create index if not exists u1 on usage_history(tactic_id); create index if not exists l1 on league_maps(match_id);
""" % ', '.join(n + ' real' for n, _ in ATTR)
VIEWS = """
create view if not exists v_positions as select p.round_id, p.idx, r.player, r.ours, r.side, p.half/2.0 as time, p.x/100.0 x, p.y/100.0 y, p.z/100.0 z, p.facing, p.health from player_positions p join player_rounds r on r.round_id=p.round_id and r.idx=p.idx;
create view if not exists after_plant_events as select k.round_id, 'kill' type, k.time, k.time-p.time since_plant, k.killer attacker, k.victim, k.killer_ours attacker_ours, k.weapon, null dmg, k.killer_x attacker_x, k.killer_y attacker_y, k.killer_z attacker_z, k.victim_x, k.victim_y, k.victim_z from kills k join plants p using(round_id) where k.time>p.time union all select d.round_id, 'damage', d.time, d.time-p.time, d.attacker, d.victim, d.attacker_ours, d.weapon, d.real_dmg, d.attacker_x, d.attacker_y, d.attacker_z, d.victim_x, d.victim_y, d.victim_z from damage d join plants p using(round_id) where d.time>p.time;
create view if not exists v_rounds as select r.*, m.match_id, m.map, m.lineup_id, x.opponent, x.game_date, x.event, x.stage, x.scrim, (r.our_buy='FullBuy' and r.opp_buy='FullBuy') as fvf, s.opp_rank, s.rank_band, s.avg_gap, s.days_off as strength_days_off, m.tactic_choice from rounds r join maps m on m.id=r.map_id join matches x on x.id=m.match_id left join match_strength s on s.match_id=x.id;
create view if not exists v_usage as select u.*, (our_buy='FullBuy' and opp_buy='FullBuy') as fvf, coalesce(t.title,u.tactic_id) as title, t.in_set, s.scrim, s.opp_rank, s.rank_band, s.avg_gap, s.days_off as strength_days_off, coalesce(o.tactic_choice,'unknown') as tactic_choice from usage_history u left join map_notes o on o.match_id=u.match_id and o.map=u.map left join tactics t on t.id=u.tactic_id left join match_strength s on s.match_id=u.match_id where played=1;
create view if not exists v_tactic_records as select map, side, tactic_id, title, in_set, sum(won) won, count(*) rounds, sum(won*fvf) fvf_won, sum(fvf) fvf_rounds from v_usage group by tactic_id, map, side;
create view if not exists v_tactic_records_lineup as select map, side, tactic_id, title, lineup_id, sum(won) won, count(*) rounds, sum(won*fvf) fvf_won, sum(fvf) fvf_rounds from v_usage group by tactic_id, map, side, lineup_id;
create view if not exists v_plants as select *, case when (our_side='T')=(our_alive_plant>opp_alive_plant) and our_alive_plant<>opp_alive_plant then 'attackers ahead' when our_alive_plant=opp_alive_plant then 'level' else 'attackers behind' end as state, (winner_side='CT') as retaken from v_rounds where plant_time is not null;
create view if not exists v_retakes as select lineup_id, map, our_side, state, sum(retaken) retaken, count(*) plants, sum(retaken*fvf) fvf_retaken, sum(fvf) fvf_plants from v_plants group by lineup_id, map, our_side, state;
create view if not exists v_first_kills as select lineup_id, map, our_side, sum(fk_ours) first_kills, count(*) rounds, sum(fk_ours*won) won_after, sum((1-fk_ours)*won) won_without from v_rounds where fk_ours is not null group by lineup_id, map, our_side;
create view if not exists v_stacks as select lineup_id, map, our_side, hit_site, hit_type, (hit_time>=45) late, sum(won) won, count(*) rounds, avg(hit_defenders) defenders from v_rounds where hit_type is not null group by 1,2,3,4,5,6;
create view if not exists v_player_maps as select x.game_date, x.opponent, m.map, m.lineup_id, x.scrim, p.*, round(1.0*p.kills/p.rounds,2) kpr, round(1.0*p.deaths/p.rounds,2) dpr from player_maps p join maps m on m.id=p.map_id join matches x on x.id=m.match_id;
create view if not exists v_buys as select lineup_id, our_side, our_buy, opp_buy, sum(won) won, count(*) rounds, round(avg(our_equip)) our_equip, round(avg(opp_equip)) opp_equip, round(avg(our_money)) our_money from v_rounds group by 1,2,3,4;
"""
DEFS = {
 'def_fps': 'Rate per replay is worked out from the time step between frames. Positions are read at the nearest stored frame.',
 'def_time': 'Seconds from the start of the recorded round, buy time included.',
 'def_full_buy': "The game's own label for the round (FullBuy, SemiBuy, Force, Eco, Pistol). fvf = both teams FullBuy.",
 'def_equip': 'Worked out: weapon plus items each player holds 14 s in, at standard prices. Not a number the game stores.',
 'def_money': 'Team money before buying; *_left = after buying, 14 s in.',
 'def_alive_plant': 'Players alive at the moment of the plant.',
 'def_hit': 'On a half-second grid from 8 s: attackers come within 20 units of the site centre (sites.radius_attack; 10 for Nuke A, which has the ramp room right next to it). Two or more within 5 s of each other = hit. 4 or more = stack. Largest group wins, then the earliest. Smaller hits take the site of the plant if there was one.',
 'def_late': 'Late stack = hit at 45 s or later.',
 'def_defenders': 'Defenders alive within 25 units of the site centre at the hit.',
 'def_alone': 'At death, no living team-mate within 14 units (0.15 s before the kill).',
 'def_team_kill': 'kills.team_kill = killer and victim on the same side; the scoreboard does not count these.',
 'def_trade': 'Death is traded if the killer dies within 5 s to any player of the victim team.',
 'def_real_dmg': 'Damage capped at the health left, as in ADR.',
 'def_start_slot': "Which of the tactic's five start points the player took: best overall match by distance between 8 s and the first kill (16 s at most). Only for our custom tactics with start points.",
 'def_lead': 'best_lead / worst_lead: largest and smallest difference in players alive, ours minus theirs.',
 'def_avg': 'attributes.avg = mean of 18 attributes, without awp and leader.',
 'def_played': "usage_history.played: 1 if a replay is here, or the career save marks the map as watched; if neither knows the map, no round has an ending that only simulated maps show. played_from says which.",
 'def_19k': 'Buy rule: full buy as CT needs about 19,000 team money; below that save. Shown in the report as rounds against it.',
 'def_strength': 'match_strength: ranks and average attributes from the save snapshot nearest in game time (snapshot_date, days_off; 0 = same day). avg_gap = opponent minus us, so negative = weaker opponent. Trust it only when days_off is small: v_usage and v_rounds carry strength_days_off for that. scrim = no event name.',
 'def_tactic_choice': "Who picked our tactics on the map: manual, auto (the game) or unknown. The game stores no mark for it, so it comes from sources/<career>/notes.json, with who said it. Leave auto maps out when judging a plan: tactic_choice<>'auto'.",
 'def_ids': 'Ids are worked out from the content, so they are the same on every computer and after every rebuild. Line-up: from the five sorted names. Map: from match id and map. Round: map id * 100 + round number; usage_history uses the same number for the same round. lineups.label says who was new in that five.',
 'def_wage': 'wage and last_fee come from the last transfer to the current team; wage is likely monthly, not confirmed.',
 'def_positions': 'player_positions: living players only, two per second (half = half-seconds from round start); x, y, z are stored times 100, v_positions gives them in units. facing = degrees, 0 = +x, counter-clockwise, the way the player looks.',
 'def_after_plant': 'after_plant_positions: all 10 players every 0.5 s from the plant to the end of the recording; step 0 = plant. A dead player keeps the last position, alive=0. on_site = within site_radius (20 units) of the site centre. The recording runs on for some seconds after the round is decided.',
 'def_contact': 'first_contact_after_plant = first damage or kill between the two teams after the plant; alive counts are just before it.',
 'def_rule': "after_plant_rule = the attackers' tactic's own rule for after the plant, as the tactic reads at import (a tactic edited later would show the new rule on old rounds loaded after the edit).",
 'def_sites': json.dumps(SITES)}

def hid(text, bits=40):
    """Ids come from what a row is, never from the order it was loaded in, so every computer and every rebuild gives the same ones."""
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], 'big') >> (64 - bits)
def map_id(match, mp): return hid('map|%s|%s' % (match, mp))
def round_id(match, mp, n):
    if not 0 < n < 100: raise ValueError('round number %s' % n)
    return map_id(match, mp) * 100 + n
def lineup_id(players): return hid('lineup|' + players, 32)
def sha(f):
    h = hashlib.sha256()
    with open(f, 'rb') as x:
        for b in iter(lambda: x.read(1 << 20), b''): h.update(b)
    return h.hexdigest()
def opendb():
    c = sqlite3.connect(DB); c.execute('pragma journal_mode=delete'); c.executescript(SCHEMA + VIEWS)
    for k, v in DEFS.items(): c.execute('insert or replace into meta values(?,?)', (k, v))
    c.execute("insert or replace into meta values('schema_version',?)", (str(VERSION),))
    c.executemany('insert or replace into sites values(?,?,?,?,?,?,25)', [(m, 'AB'[s], *p[:2], p[2] if len(p) > 2 else None, HIT_RADIUS.get((m, s), 20)) for m, z in SITES.items() for s, p in enumerate(z)])
    c.executemany('insert or replace into attribute_names values(?,?,?)', [(i, n, q) for i, (n, q) in enumerate(ATTR)]); return c
now = lambda: datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
def ins(c, t, d): return c.execute('insert into %s(%s) values(%s)' % (t, ','.join(d), ','.join('?' * len(d))), list(d.values())).lastrowid

# ---------------------------------------------------------------- replays
def near(m, p, s, rad):
    c = SITES[m][s]
    return math.dist(p[:2], c[:2]) < rad and (len(c) < 3 or abs(p[2] - c[2]) < 4)
def reach(m, s): return HIT_RADIUS.get((m, s), 20)
def parse(args):
    """One replay file -> plain data for the database."""
    f, starts, rules, us = args; t0 = time.time(); head, o = E.replay(f); info = o[0]
    ui = info[6].index(us) if us in info[6] else None
    if ui is None: return dict(skip='%s not in it' % us, f=f)
    names = info[9]; dt = collections.Counter(); maps = []
    for mi, m in enumerate(o[1]):
        mp = m[0]; score = {}; rds = []
        logs = collections.defaultdict(list); ln = 0
        for x in m[9]:
            if x[8] == 'simlog_round': ln = int(x[0]); continue
            if x[8] in ('simlog_grenade','simlog_blind','simlog_clutch','simlog_traded','simlog_bombPlanting','simlog_bombPlanted','simlog_bombDefusing','simlog_bombDefused','simlog_bombInterrupted'): logs[ln].append((round(x[4], 3), x[8][7:], x[0], x[1], x[2], x[3]))
        board = {r[0]: r[4] for r in m[8][4]}
        for r in m[5]:
            dt.update(r[3][0]); T = [x / 1000 for x in accumulate(r[3][0])]; ch = [list(accumulate(c)) for c in r[3][:6]]
            P = [[list(accumulate(r[4][q*13+k])) for k in (0,1,2,8,12,3,4)] for q in range(10)]
            ut = bool(r[1]) == (ui == 0); nm = list(names[0]) + list(names[1]) if r[1] else list(names[1]) + list(names[0]); uo = 0 if ut else 5   # index: attackers 0-4, defenders 5-9
            ours = lambda q: (q < 5) == ut
            def ix(t):
                i = bisect.bisect_left(T, t); return max(0, min(len(T)-1, i if i == 0 or (i < len(T) and T[i]-t < t-T[i-1]) else i-1))
            xyz = lambda q, i: (P[q][0][i]/100, P[q][1][i]/100, P[q][2][i]/100); alive = lambda q, i: P[q][3][i] > 0
            K = sorted((k for k in r[16] if k[1] in (0,1,2) or (k[1] > 6)), key=lambda k: k[0]); K = [k for k in K if k[3] and k[4]]
            kk = [(k[0], nm.index(k[3]), nm.index(k[4])) for k in K]; plant = r[20] if r[20] > 0 else None
            board_r = board.get(r[0], {}); d = dict(n=r[0], overtime=int(r[0] > 24), our_side='T' if ut else 'CT')
            a, b = ((r[11], r[12]), (r[13], r[14])) if ut else ((r[13], r[14]), (r[11], r[12]))
            d.update(our_tactic_id=a[0], our_tactic=a[1], opp_tactic_id=b[0], opp_tactic=b[1]); ob, tb = (r[9], r[10]) if ut else (r[10], r[9])
            i14 = ix(14); eq = []; wp = []; it = []
            for q in range(10):
                g = [s for s in r[15][q] if s[0] <= 14] or [[0, None, []]]; w, z = g[-1][1], g[-1][2]
                eq.append(PRICE.get(w, 0) + sum(ITEM.get(i, 0) for i in z)); wp.append(w); it.append(z)
            mon = [P[q][4][0] for q in range(10)]; left = [P[q][4][i14] for q in range(10)]; s5 = lambda l, off: sum(l[off:off+5]); to = 5 - uo
            d.update(our_equip=s5(eq,uo), opp_equip=s5(eq,to), our_money=s5(mon,uo), opp_money=s5(mon,to), our_left=s5(left,uo), opp_left=s5(left,to), our_buy=ob, opp_buy=tb)
            won = (r[19] == 'Attack') == ut; d.update(won=int(won), winner_side='T' if r[19] == 'Attack' else 'CT', ending=r[6], duration=round(T[-1], 2), mvp=r[7])
            if kk:
                t, x, v = kk[0]; p = xyz(v, ix(t-.15)); d.update(fk_ours=int(ours(x)), fk_killer=nm[x], fk_victim=nm[v], fk_time=round(t,3), fk_x=p[0], fk_y=p[1])
            site = None
            if plant:
                i = ix(plant); p = (ch[3][i]/100, ch[4][i]/100, ch[5][i]/100)
                if mp in SITES: site = min((0,1), key=lambda s: math.dist(p[:2], SITES[mp][s][:2]))
                al = [5, 5]
                for t, x, v in kk:
                    if t <= plant: al[v//5] -= 1
                who = next((k[3] for k in r[16] if k[1] == 3), None)
                d.update(plant_site=None if site is None else 'AB'[site], plant_time=round(plant,3), plant_x=p[0], plant_y=p[1], planter=who, our_alive_plant=al[0 if ut else 1], opp_alive_plant=al[1 if ut else 0])
            df = next((k for k in r[16] if k[1] == 4), None)
            if df: d.update(defuse_time=round(df[0],3), defuser=df[3])
            al = [5, 5]; bl = wl = 0; cl = {}
            dead = set()
            for t, x, v in kk:
                al[v//5] -= 1; dead.add(v); dd = (al[0]-al[1]) * (1 if ut else -1); bl = max(bl, dd); wl = min(wl, dd)
                for s in (0, 1):
                    if al[s] == 1 and al[1-s] >= 1 and s not in cl: cl[s] = (next(nm[q] for q in range(s*5, s*5+5) if q not in dead), al[1-s])
            us = 0 if ut else 1; d.update(best_lead=bl, worst_lead=wl)
            if us in cl: d.update(our_clutch=cl[us][0], our_clutch_vs=cl[us][1])
            if 1-us in cl: d.update(opp_clutch=cl[1-us][0], opp_clutch_vs=cl[1-us][1])
            d['after_plant_rule'] = rules.get(r[11]); face = lambda q, i: round(math.degrees(math.atan2(P[q][6][i], P[q][5][i])))
            # site hits
            arr = []; hits = {}
            if mp in SITES:
                N = int(T[-1]) * 2; I = [ix(h/2) for h in range(N+1)]; best = None
                for s in (0, 1):
                    first = {q: next((h for h in range(16, N) if alive(q, I[h]) and near(mp, xyz(q, I[h]), s, reach(mp, s) if q < 5 else 20)), None) for q in range(10)}
                    arr += [(q, 'AB'[s], h/2) for q, h in first.items() if h is not None]
                    e = sorted(first[q] for q in range(5) if first[q] is not None)
                    for k in (4, 3, 2):
                        c = [e[i] for i in range(len(e)-k+1) if e[i+k-1]-e[i] <= 10]
                        if c:
                            hits[s] = (k, c[0])
                            if best is None or k > best[0] or (k == best[0] and c[0] < best[2]): best = (k, s, c[0])
                            break
                def around(s, h): return dict(defenders=sum(alive(q, I[h]) and near(mp, xyz(q, I[h]), s, 25) for q in range(5, 10)), alive_ct=sum(alive(q, I[h]) for q in range(5, 10)), alive_t=sum(alive(q, I[h]) for q in range(5)))
                ht = hs = hh = None
                if best and best[0] == 4: ht, hs, hh = 'stack', best[1], best[2]
                elif best: ht, hs, hh = 'smaller', site if site is not None else best[1], best[2]
                elif site is not None: ht, hs, hh = 'smaller', site, min(int(2*plant), N)
                if ht:
                    z = around(hs, hh); d.update(hit_type=ht, hit_site='AB'[hs], hit_time=hh/2, hit_defenders=z['defenders'], hit_alive_ct=z['alive_ct'], hit_alive_t=z['alive_t'])
                H = []
                for s in (0, 1):
                    if s in hits:
                        k, h = hits[s]; mx = max(sum(alive(q, I[j]) and near(mp, xyz(q, I[j]), s, reach(mp, s)) for q in range(5)) for j in range(16, N))
                        att = sum(1 for q, ss, t in arr if q < 5 and ss == 'AB'[s] and h/2 <= t <= h/2+5); H.append(dict(site='AB'[s], time=h/2, attackers=att, stack=int(k == 4), late=int(h/2 >= 45), planted_here=int(site == s), max_at_site=mx, **around(s, h)))
                d['_hits'] = H
            d['_arr'] = arr
            # kills
            KL = []
            for j, k in enumerate(K):
                t, x, v = kk[j]; i = ix(t-.15); px, pv = xyz(x, i), xyz(v, i); off = v//5*5
                ds = [math.dist(pv[:2], xyz(q, i)[:2]) for q in range(off, off+5) if q != v and alive(q, i)]; nd = min(ds) if ds else None
                tr = any(b2 == x and a2//5 == v//5 and 0 <= t2-t < 5 for t2, a2, b2 in kk); tk = x//5 != v//5 and any(v == a2 and b2//5 == x//5 and b2 != x and 0 <= t-t2 < 5 for t2, a2, b2 in kk)
                KL.append((j+1, round(t,3), k[3], k[4], int(ours(x)), k[5], int(k[1] == 1), k[8], *px, *pv, int(nd is None or nd > 14), nd and round(nd,1), int(tr), int(tk), int(bool(plant and t > plant)), int(x//5 == v//5)))
            d['_kills'] = KL
            DM = []; hp = {}; dm = [0]*10
            for e in r[5]:
                if e[1] != 1 or e[3] is None or e[3] < 0: continue
                a1, v, x = e[2], e[3], e[5]; h = hp.get(v, 100); c = min(h, x); hp[v] = h - c; foe = a1 is not None and a1 >= 0 and a1//5 != v//5
                if foe: dm[a1] += c
                DM.append((round(e[0],3), nm[a1] if a1 is not None and a1 >= 0 else None, nm[v], None if a1 is None or a1 < 0 else int(ours(a1)), x, c, int(bool(e[4])), e[14], *(xyz(a1, ix(e[0]-.03)) if a1 is not None and a1 >= 0 else (None,)*3), *xyz(v, ix(e[0]-.03))))
            d['_dmg'] = DM
            if plant:
                fc = min([x[0] for x in DM if x[0] > plant and x[1] and (nm.index(x[1]) < 5) != (nm.index(x[2]) < 5)] + [t for t, _, _ in kk if t > plant], default=None)
                cnt = lambda s, t, inc: 5 - sum(v//5 == s and (z <= t if inc else z < t) for z, _, v in kk)
                d.update(attackers_alive_plant=cnt(0, plant, 1), defenders_alive_plant=cnt(1, plant, 1), first_contact_after_plant=fc)
                if fc: d.update(attackers_alive_contact=cnt(0, fc-.002, 0), defenders_alive_contact=cnt(1, fc-.002, 0))
                i = ix(plant); bz = ch[5][i]/100; cs = SITES[mp][site] if site is not None else (None, None)
                d['_plant'] = (mp, d['planter'], d['plant_site'], d['plant_time'], d['plant_x'], d['plant_y'], bz, cs[0], cs[1], 20 if site is not None else None)
                AP = []; deadt = {v: t for t, _, v in kk}; gt = [[s[0] for s in r[15][q]] for q in range(10)]
                for h in range(int((T[-1]-plant)*2)+1):
                    t = plant + h/2; i = ix(t)
                    for q in range(10):
                        p = xyz(q, i); al1 = not (q in deadt and deadt[q] <= t); g = bisect.bisect_right(gt[q], t)
                        AP.append((h, q, nm[q], int(ours(q)), 'T' if q < 5 else 'CT', h/2, round(t,3), *p, face(q, i), int(al1), P[q][3][i] if al1 else 0, r[15][q][g-1][1] if g and al1 else None, round(math.dist(p, (d['plant_x'], d['plant_y'], bz)), 1), int(near(mp, p, site, 20)) if site is not None else None))
                d['_ap'] = AP
            DF = []; op = None
            for t, ty, who, *_ in sorted(logs.get(r[0], [])):
                if ty == 'bombDefusing':
                    if op: DF.append((*op, None, 'broken off'))
                    op = (who, t)
                elif ty == 'bombDefused': DF.append((*(op or (who, None)), t, 'defused')); op = None
                elif ty == 'bombInterrupted' and op: DF.append((*op, t, 'broken off')); op = None
            if op: DF.append((*op, None, 'broken off'))
            d['_df'] = DF
            # starts
            slot = {}; sd = {}
            pts = starts.get(a[0])
            if pts and len(pts) == 5:
                te = min(kk[0][0] if kk else 16, 16); js = [ix(t/2) for t in range(16, max(17, int(te*2)+1))]
                C = [[min(math.dist(xyz(uo+q, j)[:2], p[:2]) for j in js) for p in pts] for q in range(5)]
                pm = min(itertools.permutations(range(5)), key=lambda z: sum(C[q][z[q]] for q in range(5)))
                for q in range(5): slot[uo+q] = pm[q]+1; sd[uo+q] = round(C[q][pm[q]], 1)
            PR = []; i12 = ix(12)
            for q in range(10):
                b1 = board_r.get(nm[q]); kd = next(((j, z) for j, z in enumerate(kk) if z[2] == q), None); p = xyz(q, i12)
                PR.append((q, nm[q], int(ours(q)), 'T' if q < 5 else 'CT', sum(z[1] == q for z in kk), int(kd is not None), sum(k[8] == nm[q] for k in K), b1[7][1] if b1 else None, sum(k[3] == nm[q] and k[1] == 1 for k in K), dm[q], wp[q], ','.join(it[q]), eq[q], mon[q], left[q], int(kd is None), kd and round(kd[1][0],3), int(bool(kk) and kk[0][1] == q), int(bool(kk) and kk[0][2] == q), KL[kd[0]][14] if kd else None, KL[kd[0]][16] if kd else None, p[0], p[1], slot.get(q), sd.get(q)))
            d['_pr'] = PR; d['_ev'] = logs.get(r[0], []); d['_pos'] = [(q, h, P[q][0][i], P[q][1][i], P[q][2][i], face(q, i), P[q][3][i]) for h, i in ((h, ix(h/2)) for h in range(int(T[-1]*2)+1)) for q in range(10) if alive(q, i)]
            rds.append(d)
        pmx = []
        for p, v in m[8][3].items():
            pmx.append((p, int(p in names[ui]), len(rds), v[14], v[15], v[16], v[17], v[18], round(v[18]/len(rds), 1), v[21], sum(d.get('fk_killer') == p for d in rds), sum(d.get('fk_victim') == p for d in rds)))
        w = sum(d['won'] for d in rds); side = lambda s: '%d:%d' % (sum(d['won'] for d in rds if d['our_side'] == s and not d['overtime']), sum(1-d['won'] for d in rds if d['our_side'] == s and not d['overtime']))
        maps.append(dict(ord=mi+1, map=mp, our_score=w, opp_score=len(rds)-w, our_t=side('T'), our_ct=side('CT'), rounds=len(rds), overtime=int(len(rds) > 24), start_side=rds[0]['our_side'], won=int(2*w > len(rds)), opp_players=', '.join(names[1-ui]), game_map_id=m[8][1], mvp=m[7][-1][5] if m[7] and len(m[7][-1]) > 5 else None, _rounds=rds, _pm=pmx, _five=sorted(names[ui])))
    fps = 1000 * sum(dt.values()) / max(1, sum(k*v for k, v in dt.items()))
    return dict(f=f, fps=round(fps, 1), version=head[0], played_at=E.date(head[1]), secs=time.time()-t0, maps=maps,
        match=dict(id=info[0], event=info[2], stage=info[3], best_of=len(info[12]), opponent=info[6][1-ui], opponent_name=info[7][1-ui], scrim=int('Scrim' in info[2]), our_maps=info[14][ui], opp_maps=info[14][1-ui], source='replay'))

def lineup(c, five):
    s = ', '.join(sorted(five)); c.execute('insert or ignore into lineups(id,players) values(?,?)', (lineup_id(s), s)); return lineup_id(s)
def store(c, r, files):
    m = r['match']; m['played_at'] = r['played_at']; ins(c, 'matches', m)
    for mp in r['maps']:
        mid = map_id(m['id'], mp['map']); ins(c, 'maps', dict({k: v for k, v in mp.items() if k[0] != '_'}, id=mid, match_id=m['id'], lineup_id=lineup(c, mp['_five'])))
        c.executemany('insert into player_maps values(%s)' % ','.join('?'*13), [(mid, *x) for x in mp['_pm']])
        for d in mp['_rounds']:
            rid = round_id(m['id'], mp['map'], d['n']); ins(c, 'rounds', dict({k: v for k, v in d.items() if k[0] != '_'}, id=rid, map_id=mid)); many = lambda t, l: l and c.executemany('insert into %s values(?%s)' % (t, ',?'*len(l[0])), [(rid, *x) for x in l])
            many('kills', d['_kills']); many('damage', d['_dmg']); many('player_rounds', d['_pr']); many('arrivals', d['_arr']); many('events', d['_ev']); many('player_positions', d['_pos']); many('after_plant_positions', d.get('_ap')); many('plants', d.get('_plant') and [d['_plant']]); many('defuses', d['_df'])
            for h in d.get('_hits', []): ins(c, 'site_hits', dict(round_id=rid, **h))
def import_replays(c, files, keep=None, only=None):
    """Reads replay files. keep(match, hash, path) stores a new one in the sources; only = match ids of this career, if several share the game folder."""
    starts = starts_of(c); rules = {i: x for i, x in c.execute('select id,after_plant_rule from tactics where after_plant_rule is not null')}
    have = {h for h, in c.execute('select hash from replay_files')}; new = []
    for f in files:
        h = sha(f)
        if h in have or any(h == x[1] for x in new): continue
        new.append((f, h))
    if not new: return 0
    known = {x for x, in c.execute('select id from matches')}; n = 0
    # saved copies first, so an automatic copy of the same match is only listed, not loaded twice
    if keep: new.sort(key=lambda x: os.path.basename(x[0]).startswith('Auto'))
    with ProcessPoolExecutor(min(6, os.cpu_count() or 2)) as ex:
        for (g, h), r in zip(new, ex.map(parse, [(g, starts, rules, US) for g, h in new])):
            b = os.path.basename(g); used = 0
            if 'skip' in r: print('skipped', b, r['skip']); continue
            mid = r['match']['id']
            if only is not None and mid not in only: print('left out (not known to be from this career):', b); continue
            if mid not in known:
                if keep: b = keep(r, h, g)
                store(c, r, None); known.add(mid); used = 1; n += 1
            c.execute('insert into replay_files values(?,?,?,?,?,?,?,?)', (h, b, 'auto' if b.startswith('Auto') else 'saved', os.path.getsize(g), r['fps'], r['version'], mid, used))
            c.execute('insert into import_log values(?,?,?,?,?,?)', (now(), 'replay', b, h, round(r['secs'], 1), 'loaded' if used else 'same match already loaded'))
            if used or keep: print('%s %s (%.1f s)' % ('loaded ' if used else 'listed ', b, r['secs']))
    c.commit(); return n

# ---------------------------------------------------------------- save data
def tactic_state(tac, sets):
    """What the database needs from the two tactic files."""
    T = [[x[0], x[1], x[4], int(bool(x[5])), x[3], [p[:3] for p in x[10] or []], dict(buys=x[6], start_points=x[9], push=x[11], watch=x[12], rules=x[15:20]), ', '.join(x[19]) or None] for x in E.read(tac)]; new = {}
    for s in E.read(sets):
        z = s[0].split('_')
        if s[0].startswith('default_strategy_') and s[0].endswith('_0'):
            for k, b in BUYCOL.items():
                for p, i in enumerate(s[k] or []): new['%s|%s|%s|%d' % (z[2], z[3].upper(), b, p+1)] = i
    return json.loads(json.dumps(dict(tactics=T, sets=new), default=str))
def apply_tactics(c, st):
    X = st['tactics']; at = st['at']; title = {x[0]: x[1] for x in X}
    for i, t in c.execute('select id,title from tactics'): title.setdefault(i, t)
    new = {}
    for k, i in st['sets'].items(): m, sd, b, p = k.split('|'); new[m, sd, b, int(p)] = i
    old = {tuple(r[:4]): r[4] for r in c.execute('select * from tactic_sets')}; n = 0
    if old:
        for k in sorted(set(old) | set(new)):
            if old.get(k) != new.get(k): n += 1; ins(c, 'tactic_changes', dict(at=at, map=k[0], side=k[1], buy=k[2], position=k[3], old_id=old.get(k), old_title=title.get(old.get(k), old.get(k)), new_id=new.get(k), new_title=title.get(new.get(k), new.get(k)), reason=st.get('reason') or 'found at import', backup=st.get('backup')))
    c.execute('delete from tactic_sets'); c.executemany('insert into tactic_sets values(?,?,?,?,?)', [(*k, i) for k, i in new.items()])
    c.execute('update tactics set in_set=null, present=0'); ins_in = collections.defaultdict(list)
    for (m, s, b, p), i in new.items(): ins_in[i].append('%s %d' % (b, p))
    for i, t, mp, ct, desc, starts, detail, after in X:
        c.execute('insert into tactics(id,no,title,kind,map,side,description,in_set,starts,detail,after_plant_rule,present) values(?,?,?,?,?,?,?,?,?,?,?,1) on conflict(id) do update set title=excluded.title, description=excluded.description, in_set=excluded.in_set, starts=excluded.starts, after_plant_rule=excluded.after_plant_rule, detail=excluded.detail, map=excluded.map, side=excluded.side, kind=excluded.kind, present=1',
            (i, i.split('#')[-1], t, 'custom', mp, 'CT' if ct else 'T', desc, ', '.join(ins_in.get(i, [])) or None, json.dumps(starts), json.dumps(detail), after))
    B = os.path.join(HERE, 'game_tactics.json')      # the game's own tactics, taken from its data once
    if os.path.exists(B):
        for i, b in json.load(open(B, encoding='utf8')).items():
            c.execute('insert into tactics(id,no,title,kind,map,side,description,after_plant_rule,detail,present) values(?,?,?,?,?,?,?,?,?,1) on conflict(id) do update set present=1, side=excluded.side, after_plant_rule=excluded.after_plant_rule', (i, i.split('_')[-1], b['name'], 'game', b['map'], 'CT' if b['teamSide'] else 'T', b['desc'], ', '.join(b['bombPlantedRules']) or None, json.dumps({k: v for k, v in b.items() if k.endswith('Rules') or k == 'startPoints'})))
    c.commit(); return n
def usage_rows(f): return [[x[0], (E.date(x[1]) or '')[:10], x[2], x[4], x[5], BUYNO.get(x[6]), BUYNO.get(x[7]), int(x[8]), x[9], 'CT' if x[10] else 'T', x[11], x[12], x[13], x[14]] for x in E.read(f)]
def apply_usage(c, rows):
    """Returns the rows that were new."""
    new = []
    for r in rows:
        if c.execute('insert or ignore into usage_history(id,tactic_id,game_date,opponent,opp_tactic_id,opp_tactic,our_buy,opp_buy,won,map,side,n,ending,match_id,event) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', [round_id(r[12], r[8], r[10]), *r]).rowcount > 0: new.append(r)
        c.execute("insert or ignore into tactics(id,no,title,kind,map,present) values(?,?,?,?,?,0)", (r[3], r[3].split('_')[-1], r[4], 'game', r[8]))
    return new
LKEY = "select substr(l.game_date,1,10)||'|'||case when a.code=? then b.code||'|'||l.score_a||':'||l.score_b else a.code||'|'||l.score_b||':'||l.score_a end,l.map,l.played,l.id from league_maps l join teams a on a.id=l.team_a join teams b on b.id=l.team_b where ? in (a.code,b.code)"
def set_team(c, usage=None):
    """Which team is yours: the one in the league results that played the opponents, dates and maps of your own use list."""
    global US; us = CONFIG.get('team')
    if not us:
        seen = set(usage if usage is not None else c.execute('select substr(game_date,1,10),map,opponent from usage_history')); n = collections.Counter()
        for d, m, a, b in c.execute('select substr(l.game_date,1,10),l.map,a.code,b.code from league_maps l join teams a on a.id=l.team_a join teams b on b.id=l.team_b'):
            if (d, m, a) in seen: n[b] += 1
            if (d, m, b) in seen: n[a] += 1
        if not n: stop('cannot tell which team is yours yet. Play a match, or put "team" in config.local.json, see README.md')
        us = n.most_common(1)[0][0]
    US = us; c.execute("insert or replace into meta values('team',?)", (us,))
def link(c):
    """Fill in what needs more than one source: in-game dates, watched or simulated, line-ups."""
    set_team(c)
    c.execute("update matches set game_date=coalesce((select game_date from usage_history u where u.match_id=matches.id limit 1),(select substr(game_date,1,10) from league_maps l where l.match_id=matches.id limit 1),game_date)")
    lm = {}
    for mid, mp, pl, i in c.execute(LKEY, (US, US)).fetchall(): lm[mid, mp] = (pl, i)
    rep = {(a, b): l for a, b, l in c.execute('select match_id,map,lineup_id from maps')}; us = c.execute('select id from teams where code=?', (US,)).fetchone()
    for mid, mp, bad, key in c.execute("select match_id,map,sum(ending in ('TimeUp','AttackKilledAllBombExploaded')),min(game_date)||'|'||min(opponent)||'|'||sum(won)||':'||(count(*)-sum(won)) from usage_history group by 1,2").fetchall():
        lu = rep.get((mid, mp)); z = lm.get((key, mp))
        if (mid, mp) in rep: pl, src = 1, 'replay'
        elif z: pl, src = z[0], 'career save'
        else: pl, src = int(bad == 0), 'round endings'
        if lu is None and z and us:
            five = [p for p, in c.execute('select p.name from league_players l join players p on p.id=l.player where l.map_id=? and l.team=?', (z[1], us[0]))]
            if len(five) == 5: lu = lineup(c, five)
        c.execute('update usage_history set played=?,played_from=?,lineup_id=? where match_id=? and map=?', (pl, src, lu, mid, mp))
    c.execute("update maps set tactic_choice=coalesce((select tactic_choice from map_notes o where o.match_id=maps.match_id and o.map=maps.map),'unknown'), tactic_choice_source=(select source from map_notes o where o.match_id=maps.match_id and o.map=maps.map)")
    # strength of both teams: the save snapshot nearest in game time
    snaps = [d for d, in c.execute('select distinct game_date from team_snapshots order by 1')]; day = lambda d: datetime.date.fromisoformat(d).toordinal(); c.execute('delete from match_strength')
    if snaps:
        for mid, gd, op, sc in c.execute("select match_id,min(game_date),min(opponent),max(event='') from usage_history where match_id<>'' group by 1").fetchall():
            d = min(snaps, key=lambda x: (abs(day(x)-day(gd)), x)); off = day(d) - day(gd)
            def team(t):
                q = c.execute('select rank,avg from team_snapshots where game_date=? and team=?', (d, t)).fetchone(); return q or (None, None)
            def five(names):
                v = [q[0] for q in (c.execute('select avg from attributes where game_date=? and player=?', (d, n)).fetchone() for n in names) if q]; return sum(v)/5 if len(v) == 5 else None
            (r1, a1), (r2, a2) = team(US), team(op); x = c.execute('select l.players,m.opp_players from maps m join lineups l on l.id=m.lineup_id where m.match_id=? order by ord limit 1', (mid,)).fetchone(); src = 'team list'
            if x:
                f1, f2 = five(x[0].split(', ')), five(x[1].split(', '))
                if f1 and f2: a1, a2, src = f1, f2, 'the ten who played'
            c.execute('insert into match_strength values(?,?,?,?,?,?,?,?,?,?,?,?,?)', (mid, gd, op, sc, r1, r2, a1 and round(a1,2), a2 and round(a2,2), a1 and a2 and round(a2-a1,2), None if r2 is None else 'top 5' if r2 <= 5 else '6-10' if r2 <= 10 else '11-20' if r2 <= 20 else 'below 20', d, off, ('current save, ' if d == snaps[-1] else '') + ('close to the day, ' if abs(off) <= 14 else 'NOT from the time, ') + src))
    c.execute("update lineups set label='simulated maps only', period=null"); fr = c.execute("select lineup_id,min(game_date),max(game_date),count(distinct match_id||map) from usage_history where lineup_id is not null and played=1 group by 1").fetchall()
    who = dict(c.execute('select id,players from lineups')); prev = set()
    for l, a, b, n in sorted(fr, key=lambda x: (x[1], x[2], who[x[0]])):
        p = set(who[l].split(', ')); new = sorted(p - prev, key=str.lower); lab = 'first five' if not prev else 'five with ' + ' and '.join(new) if new else 'back to an earlier five'; prev = p
        c.execute('update lineups set label=?,period=? where id=?', ('%s (from %s)' % (lab, a), '%s to %s, %d watched maps' % (a, b, n), l))
    c.commit()
def league_file(f):
    out = []
    for k, v in E.read(f).items():
        ts = list(v[2])
        if len(ts) != 2: continue
        ro = {p: t for t, x in v[2].items() for p in x[6]}; pl = v[4] or {}
        out.append((k, v[0], E.date(v[5]), MAPNO.get(v[1], str(v[1])), ts[0], ts[1], v[2][ts[0]][1], v[2][ts[1]][1], int(any(q[24] for q in pl.values())), [(p, ro.get(p), len(q[22]), q[14], q[15], q[16], q[17], q[18]) for p, q in pl.items()]))
    return out
def apply_league(c, rows):
    """rows: game map id, match id, date, map, team a, team b, scores, played, player lines. Returns the new ones."""
    T = dict((b, a) for a, b in c.execute('select * from teams')); P = dict((b, a) for a, b in c.execute('select * from players')); new = []
    def ident(D, t, col, x):
        if x is None: return None
        if x not in D: D[x] = hid(t + '|' + x); c.execute('insert into %s(id,%s) values(?,?)' % (t, col), (D[x], x))
        return D[x]
    have = {x for x, in c.execute('select game_map_id from league_maps')}
    for r in rows:
        k, sid, dt, mp, a, b, sa, sb, pl, ps = r
        if k in have: continue
        have.add(k); new.append(r); i = hid('league|' + k, 47); c.execute('insert into league_maps(id,game_map_id,match_id,game_date,map,team_a,team_b,score_a,score_b,played) values(?,?,?,?,?,?,?,?,?,?)', (i, k, sid, dt, mp, ident(T,'teams','code',a), ident(T,'teams','code',b), sa, sb, pl))
        c.executemany('insert into league_players values(?,?,?,?,?,?,?,?,?)', [(i, ident(P,'players','name',p), ident(T,'teams','code',t), *z) for p, t, *z in ps])
    return new
def slot_rows(args):
    f, met, seen = args; o = E.read(f); gd = (E.date(o[22][0]) or '')[:10]; P = {p[0]: p for p in o[9]}; T = {t[0]: t for t in o[10]}; ac = T[US][41] if US in T else None
    met = set(met) | {US, ac}; rows = []; full = {}
    for n, p in P.items():
        a = p[14][0] if p[14] else None
        if not a or len(a) < 20: continue
        v = [a[str(i)][0][-1] for i in range(20)]; full[n] = sum(x for i, x in enumerate(v) if i not in (1, 8)) / 18
        if p[6] not in met and n not in seen: continue
        ct = p[11] or [None]*6; tr = [t for t in (ct[5] or []) if t[5] == p[6]] if len(ct) > 5 else []
        team = US + ' academy' if p[6] == ac else p[6]
        rows.append((gd, n, team, int(p[6] == US), round(full[n], 3), *[round(x, 3) for x in v], p[22], p[9], E.date(p[25]), E.date(ct[1]), E.date(ct[2]), tr[-1][7] if tr else None, tr[-1][8] if tr else None, (E.date(p[10]) or '')[:10], p[5]))
    pts = {t: (x[13][0][-1] if x[13] and x[13][0] else 0) for t, x in T.items()}; rk = sorted(pts, key=lambda t: -pts[t])
    ts = [(gd, t, T[t][2], pts[t], rk.index(t)+1, (lambda l: round(sum(l)/len(l), 3) if len(l) == 5 else None)([full[p] for p in T[t][14] or [] if p in full]), ', '.join(T[t][14] or [])) for t in rk if t in met or rk.index(t) < 30]
    return dict(date=gd, players=rows, teams=ts)
def apply_slot(c, o):
    c.executemany('insert or replace into attributes values(%s)' % ','.join('?'*34), o['players']); c.executemany('insert or replace into team_snapshots values(?,?,?,?,?,?,?)', o['teams'])
def slot_args(c, f):
    met = [x for x, in c.execute('select distinct opponent from matches union select distinct opponent from usage_history')]; return f, met, {x for x, in c.execute('select distinct player from player_maps')}
def starts_of(c): return {i: json.loads(s) for i, s in c.execute('select id,starts from tactics where starts is not null')}

# ---------------------------------------------------------------- sources: append-only files the database is built from
KINDS = ('tactics', 'league', 'usage', 'replays', 'snapshots')
dump = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':'))
def put(folder, stem, obj):
    """Writes a new source file. The name ends in a hash of the content, so the same data gives the same file on any computer."""
    b = ('\n'.join(map(dump, obj)) + '\n' if isinstance(obj, list) else dump(obj) + '\n').encode(); name = '%s_%s.json%s' % (stem, hashlib.sha256(b).hexdigest()[:8], 'l' if isinstance(obj, list) else '')
    os.makedirs(folder, exist_ok=True); p = os.path.join(folder, name)
    if not os.path.exists(p):
        with open(p + '.tmp', 'wb') as f: f.write(b)
        os.replace(p + '.tmp', p)
    return p
def lines(p):
    with open(p, encoding='utf8') as f: return [json.loads(x) for x in f]
def one(p):
    with open(p, encoding='utf8') as f: return json.load(f)
def careers(): return sorted(d for d in os.listdir(SRC) if os.path.isdir(os.path.join(SRC, d)) and not d.startswith('.')) if os.path.isdir(SRC) else []
def main_career():
    p = os.path.join(SRC, 'main_career.json'); return one(p)['career'] if os.path.exists(p) else None
def use_career(k):
    """The main career is dsg.sqlite; any other career gets its own database, so rounds never mix."""
    global DB; DB = os.path.join(HERE, 'dsg.sqlite' if k in (None, main_career()) else 'dsg_%s.sqlite' % k)
rel = lambda p: os.path.relpath(p, SRC).replace(os.sep, '/')
def mark(c, p): c.execute('insert or ignore into source_files values(?,?)', (rel(p), now()))
def apply_sources(c, k):
    """Puts every source file into the database that isn't there yet."""
    base = os.path.join(SRC, k); done = {x for x, in c.execute('select path from source_files')}; n = 0
    c.execute("insert or replace into meta values('career',?)", (k,))
    for kind in KINDS:
        todo = [p for p in sorted(glob.glob(os.path.join(base, kind, '*'))) if rel(p) not in done and not p.endswith('.tmp')]; n += len(todo)
        if kind == 'replays' and todo: set_team(c); import_replays(c, todo)
        for p in todo:
            if kind == 'tactics': apply_tactics(c, one(p))
            elif kind == 'league': apply_league(c, lines(p))
            elif kind == 'usage': apply_usage(c, lines(p))
            elif kind == 'snapshots': apply_slot(c, one(p))
            mark(c, p)
        c.commit()
    c.execute('delete from map_notes'); p = os.path.join(base, 'notes.json')
    if os.path.exists(p): c.executemany('insert or replace into map_notes values(?,?,?,?)', [(x['match_id'], x['map'], x['tactic_choice'], x['source']) for x in one(p)['maps']])
    c.commit(); return n
def version_ok():
    if not os.path.exists(DB): return True
    c = sqlite3.connect(DB); v = c.execute("select value from meta where key='schema_version'").fetchone(); c.close(); return bool(v) and v[0] == str(VERSION)
def stop(*a): raise SystemExit(' '.join(map(str, a)))
def cmd_build(args):
    """Makes the database again from the sources alone. The old one is only replaced when the new one is finished."""
    global DB; ks = [args[0]] if args else careers(); t0 = time.time()
    if not ks: stop('there are no sources yet; run import on the computer with the game')
    for k in ks:
        if k not in careers(): stop('no such career in sources:', k)
        use_career(k); final = DB; DB = final + '.new'
        if os.path.exists(DB): os.remove(DB)
        c = opendb(); print('career', k, '-', apply_sources(c, k), 'source files'); link(c); ok = check(c) if k == main_career() else True; c.close(); os.replace(DB, final); DB = final; print(os.path.basename(final), 'built' + ('' if ok else ', but the self-check DIFFERS'), '%.0f s' % (time.time()-t0))
def career_slot():
    sv = os.path.join(GAME, 'Save')
    if not os.path.isdir(sv): stop('game folder not found. Put it in config.local.json, see README.md')
    s = sorted(d for d in os.listdir(sv) if os.path.exists(os.path.join(sv, d, 'SlotData.mpack')) and os.path.isdir(os.path.join(sv, d, 'MapOverallRecord')))
    if CONFIG.get('career_slot'): return str(CONFIG['career_slot']), len(s)
    if len(s) != 1: stop('there are %d careers in the game (%s). Put the one to use in config.local.json as "career_slot", see README.md' % (len(s), ', '.join(s)))
    return s[0], 1
def cmd_import(args):
    t0 = time.time(); tmp = tempfile.mkdtemp(prefix='dsg_')
    try:
        slot, nslots = career_slot(); sv = os.path.join(GAME, 'Save')
        def cp(*p): return shutil.copyfile(os.path.join(sv, *p), os.path.join(tmp, p[-1]))
        a, b, u, s = cp('TacticsData_AllCustomTactics.mpack'), cp('StrategiesData_AllStrategies.mpack'), cp('TacticsData_UsageStats.mpack'), cp(slot, 'SlotData.mpack')
        saved = datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(sv, slot, 'SlotData.mpack')), datetime.timezone.utc).strftime('%Y%m%dT%H%M%S')     # keeps two saves of one in-game day in order
        st = [cp(slot, 'MapOverallRecord', os.path.basename(f)) for f in glob.glob(os.path.join(sv, slot, 'MapOverallRecord', 'MapStats_*.mpack'))]
        month = lambda f: tuple(int(x) for x in os.path.basename(f)[:-6].split('_')[1:3]); st.sort(key=month)
        if not st: stop('this career has no played maps yet')
        # a career is known by the first maps ever played in it; those ids are made at random by the game
        first = sorted(league_file(st[0]), key=lambda x: (x[2], x[0])); k = 'career-' + hashlib.sha256('|'.join(x[0] for x in first if x[2] == first[0][2]).encode()).hexdigest()[:8]
        if k not in careers():
            print('new career:', k); os.makedirs(os.path.join(SRC, k))
            if not main_career():
                with open(os.path.join(SRC, 'main_career.json'), 'w', encoding='utf8', newline='\n') as f: f.write(dump({'career': k}) + '\n')
        use_career(k); base = os.path.join(SRC, k)
        if not version_ok(): print('the database has an older layout: building it again'); cmd_build([k])
        c = opendb(); n = apply_sources(c, k)
        if n: print('source files added to the database:', n)
        t1 = time.time()
        # league maps first: they show whether this save carries on from the one we know
        done = {h for h, in c.execute("select hash from import_log where kind='league'")}; todo = [(f, sha(f)) for f in st]; todo = [x for x in todo if x[1] not in done]; have = {x for x, in c.execute('select game_map_id from league_maps')}; last = c.execute('select max(game_date) from league_maps').fetchone()[0]
        with ProcessPoolExecutor(min(6, os.cpu_count() or 2)) as ex: rows = [r for out in ex.map(league_file, [f for f, h in todo]) for r in out if r[0] not in have]
        rows = json.loads(json.dumps(rows)); rows.sort(key=lambda r: (r[2], r[0])); late = [r for r in rows if last and r[2] < last]
        if late and '--accept-older-maps' not in args: stop('stopped, nothing was added: this save has %d maps dated before %s that the sources don\'t have. The two computers probably played on from different saves. See "Two computers" in README.md' % (len(late), last[:10]))
        if rows: mark(c, put(os.path.join(base, 'league'), rows[-1][2][:10], rows)); apply_league(c, rows)
        for f, h in todo: c.execute('insert into import_log values(?,?,?,?,?,?)', (now(), 'league', os.path.basename(f), h, None, None))
        # tactics: a new file only if something changed
        x = tactic_state(a, b); old = sorted(glob.glob(os.path.join(base, 'tactics', '*'))); y = one(old[-1]) if old else {}; nt = 0
        if (x['tactics'], x['sets']) != (y.get('tactics'), y.get('sets')):
            x = dict(at=now(), reason=None, backup=None, **x); mark(c, put(os.path.join(base, 'tactics'), x['at'].replace(' ', '_').replace(':', ''), x)); nt = apply_tactics(c, x)
        # the use list and the replays folder are shared by all careers of the game
        U = usage_rows(u); only = None; others = [d for d in careers() if d != k]
        set_team(c, {(r[1], r[8], r[2]) for r in U})
        if nslots > 1 or others:
            taken = {r[12] for d in others for p in glob.glob(os.path.join(SRC, d, 'usage', '*')) for r in lines(p)}; ours = {(q[0], q[1]) for q in c.execute(LKEY, (US, US))}; G = collections.defaultdict(list)
            for r in U: G[r[12], r[8]].append(r)
            good = {g for g, z in G.items() if g[0] and g[0] not in taken and ('%s|%s|%d:%d' % (min(r[1] for r in z), min(r[2] for r in z), sum(r[7] for r in z), sum(1-r[7] for r in z)), g[1]) in ours}
            only = {g[0] for g in good}; U = [r for r in U if (r[12], r[8]) in good]; print('several careers: only maps that this career\'s save knows are used')
        new = apply_usage(c, U)
        if new: mark(c, put(os.path.join(base, 'usage'), max(r[1] for r in new), new))
        date = {}
        for r in U: date.setdefault(r[12], r[1])
        def keep(r, h, f):
            m = r['match']; name = '%s_%s_%s.emtv' % (date.get(m['id']) or r['played_at'][:10], ''.join(ch for ch in m['opponent'] if ch.isalnum()), h[:8]); d = os.path.join(base, 'replays'); os.makedirs(d, exist_ok=True); shutil.copyfile(f, os.path.join(d, name)); mark(c, os.path.join(d, name)); return name
        rd = os.path.join(tmp, 'replays'); os.makedirs(rd); have = {(z, q) for z, q in c.execute('select name,size from replay_files')}; files = []
        for f in sorted(glob.glob(os.path.join(args[0] if args and not args[0].startswith('--') else CONFIG.get('replay_folder') or os.path.join(GAME, 'Replays'), '*.emtv'))): files.append(shutil.copyfile(f, os.path.join(rd, os.path.basename(f))))
        nr = import_replays(c, files, keep, only)
        h = sha(s); ns = 0
        if not c.execute("select 1 from import_log where kind='save' and hash=?", (h,)).fetchone():
            o = json.loads(json.dumps(slot_rows(slot_args(c, s)))); p = put(os.path.join(base, 'snapshots'), o['date'] + '_saved-' + saved, o); ns = 1; mark(c, p); apply_slot(c, o); c.execute('insert into import_log values(?,?,?,?,?,?)', (now(), 'save', rel(p), h, None, 'in-game date %s, %d players' % (o['date'], len(o['players']))))
        c.commit(); link(c); print('new: %d matches, %d tactic-use rows, %d league maps, %d set changes, %d snapshots (%.0f s)' % (nr, len(new), len(rows), nt, ns, time.time()-t1)); ok = check(c, False) if k == main_career() else True
        c.execute('insert into import_log values(?,?,?,?,?,?)', (now(), 'run', 'import', None, round(time.time()-t0, 1), 'self-check ' + ('ok' if ok else 'DIFFERS'))); c.commit(); c.close(); print('self-check', 'ok' if ok else 'DIFFERS: run "python dsg.py check"', '- total %.0f s' % (time.time()-t0)); return nr
    finally: shutil.rmtree(tmp, ignore_errors=True)
def git(*a, at=HERE):
    r = subprocess.run(['git', '-C', at, *a], capture_output=True, text=True, encoding='utf8', errors='replace'); return r.returncode, (r.stdout + r.stderr).strip()

# ---------------------------------------------------------------- backup: sources can be a git clone of your own PRIVATE repo
def backed_up(): return os.path.isdir(os.path.join(SRC, '.git'))
def repo_name(url):
    m = re.search(r'github\.com[/:]([^/\s]+/[^/\s]+?)(?:\.git)?/?$', url); return m and m[1]
def private_or_stop(url):
    """Asks GitHub without signing in: a private repo is not found, a public one is. Anything unclear counts as not private."""
    name = repo_name(url)
    if not name: stop('not done: only a private GitHub repo can hold your data, not', url)
    try: urllib.request.urlopen('https://api.github.com/repos/' + name, timeout=20).close()
    except urllib.error.HTTPError as e:
        if e.code == 404: return
        stop('not done: GitHub did not say whether %s is private (error %d). Try again later.' % (name, e.code))
    except OSError as e: stop('not done: could not reach GitHub to check that %s is private.' % name, e)
    stop('NOT DONE: %s is PUBLIC. Make it private on GitHub before any data goes there.' % name)
def data(*a, must=None):
    code, out = git(*a, at=SRC)
    if code and must: stop(must + '\n' + out)
    return out
def commit_data(msg):
    data('add', '-A', must='git could not add the files in sources.')
    if not git('diff', '--cached', '--quiet', at=SRC)[0]: return
    who = [] if git('config', 'user.email', at=SRC)[1] else ['-c', 'user.name=esports-manager', '-c', 'user.email=backup@users.noreply.github.com']
    data(*who, 'commit', '-q', '-m', msg, must='git could not commit. Nothing is lost, the files are in sources.')
def pull_data():
    if not git('ls-remote', '--exit-code', 'origin', 'main', at=SRC)[0]:
        who = [] if git('config', 'user.email', at=SRC)[1] else ['-c', 'user.name=esports-manager', '-c', 'user.email=backup@users.noreply.github.com']
        code, out = git(*who, 'pull', '-q', '--rebase', 'origin', 'main', at=SRC)
        if code: git('rebase', '--abort', at=SRC); stop('could not get the backup. Your files are as they were and nothing was forced.\n' + out)
def push_data():
    code, out = git('push', '-q', 'origin', 'HEAD:main', at=SRC)
    if code: pull_data(); code, out = git('push', '-q', 'origin', 'HEAD:main', at=SRC)     # the other computer pushed in the meantime: one more try, never forced
    if code: stop('git push did not work. Everything is committed on this computer; run sync again later.\n' + out)
def cmd_link(args):
    """link owner/name: keeps sources in your own private GitHub repo, so it is backed up and reaches your other computers."""
    if len(args) != 1: stop('use: link owner/name')
    url = 'https://github.com/%s.git' % args[0]; private_or_stop(url); os.makedirs(SRC, exist_ok=True)
    if not backed_up():
        data('init', '-q', must='git init did not work.'); data('symbolic-ref', 'HEAD', 'refs/heads/main'); data('config', 'core.autocrlf', 'false'); data('remote', 'add', 'origin', url, must='could not set the remote.')
    elif (repo_name(data('remote', 'get-url', 'origin')) or '').lower() != args[0].lower(): stop('sources is already linked to', data('remote', 'get-url', 'origin'))
    data('fetch', '-q', 'origin', must='could not read %s. Sign in to GitHub when git asks.' % args[0])
    if git('rev-parse', '--verify', '-q', 'HEAD', at=SRC)[0] and not git('rev-parse', '--verify', '-q', 'origin/main', at=SRC)[0]:
        data('reset', '-q', 'origin/main', must='git could not join the backup.')
        data('checkout', '--', '.', must='git could not take the files from the backup.')     # what the backup already has wins; files only here are kept and added
    for name, text in (('.gitattributes', '* -text\n'), ('.gitignore', '*.tmp\n')):
        p = os.path.join(SRC, name)
        if not os.path.exists(p):
            with open(p, 'w', newline='\n') as f: f.write(text)
    commit_data('Add sources'); pull_data()
    if not git('rev-parse', '--verify', '-q', 'HEAD', at=SRC)[0]: push_data()
    print('sources is backed up to', args[0], '- from now on run: python dsg.py sync')
def cmd_sync(args):
    """Gets the newest program, then imports from the game. If sources is linked to a private repo, gets and sends your data too."""
    if '--updated' not in args:
        if git('rev-parse', '--git-dir')[0]: stop('this folder is not a git repo; clone it first, see README.md')
        code, out = git('pull', '--ff-only', 'origin', 'main')
        if code: stop('git pull did not work, so nothing was changed.\n' + out)
        sys.stdout.flush(); raise SystemExit(subprocess.run([sys.executable, os.path.abspath(__file__), 'sync', '--updated']).returncode)     # a new process runs the new code
    if not backed_up(): cmd_import([]); return
    private_or_stop(data('remote', 'get-url', 'origin')); commit_data('Add files left from an earlier import'); pull_data(); cmd_import([])
    d = sqlite3.connect(DB); n, g = d.execute('select count(*),max(game_date) from matches').fetchone(); d.close()
    commit_data('Add stats up to %s (%d matches)' % (g, n)); push_data(); print('synced')
def cmd_publish(args):
    """Replaces the data copy on the release data-latest of your own private repo (the one sources is linked to, or data_repo). Needs gh, logged in."""
    repo = CONFIG.get('data_repo') or (backed_up() and repo_name(data('remote', 'get-url', 'origin')))
    if not repo: stop('not published: run link owner/name first (a private GitHub repo), see README.md')
    gh = lambda *a: subprocess.run(['gh', *a], capture_output=True, text=True)
    q = gh('repo', 'view', repo, '--json', 'isPrivate', '-q', '.isPrivate')
    if q.stdout.strip() != 'true': stop('not published: could not confirm that %s is private.' % repo, q.stderr.strip())
    cmd_export(['--no-csv']); f = os.path.join(HERE, 'export', 'dsg_shared.zip')
    q = gh('release', 'upload', 'data-latest', f, '-R', repo, '--clobber') if not gh('release', 'view', 'data-latest', '-R', repo).returncode else gh('release', 'create', 'data-latest', f, '-R', repo, '--title', 'Data copy', '--notes', 'Latest data copy.')
    if q.returncode: stop('upload did not work:', q.stderr.strip())
    print('data-latest replaced:', os.path.getsize(f), 'bytes, sha256', sha(f))
def cmd_note(args):
    """note <match words> <map> manual|auto|unknown <who said it>"""
    if len(args) < 4 or args[-2] not in ('manual', 'auto', 'unknown'): stop('use: note <match words> <map> manual|auto|unknown <who said it>')
    *w, mp, ch, who = args; c = opendb(); k = c.execute("select value from meta where key='career'").fetchone()[0]; m = c.execute("select x.id,x.opponent,x.game_date from matches x join maps m on m.match_id=x.id where m.map=? and %s order by x.game_date desc limit 1" % (' and '.join(["(x.opponent||' '||x.event||' '||x.game_date) like ?"]*len(w)) or '1'), (mp, *['%'+x+'%' for x in w])).fetchone()
    if not m: stop('no such map')
    p = os.path.join(SRC, k, 'notes.json'); o = one(p) if os.path.exists(p) else {'maps': []}; o['maps'] = sorted([x for x in o['maps'] if (x['match_id'], x['map']) != (m[0], mp)] + [dict(date=m[2], opponent=m[1], match_id=m[0], map=mp, tactic_choice=ch, source=who)], key=lambda x: (x['date'], x['map']))
    with open(p, 'w', encoding='utf8', newline='\n') as f: f.write(json.dumps(o, indent=1, ensure_ascii=False) + '\n')
    apply_sources(c, k); link(c); c.close(); print('noted:', m[1], m[2], mp, ch)

# ---------------------------------------------------------------- self-check
def check(c, show=True):
    q = lambda s, *a: tuple(c.execute(s, a).fetchone()); ok = True; T = []
    # checks that must hold for any data
    T += [('rounds without 1-10 kill rows', q('select count(*) from rounds r where (select count(*) from kills k where k.round_id=r.id) not between 1 and 10'), (0,)),
          ('player-map kills that differ from kill rows', q('select count(*) from player_maps p where kills<>(select count(*) from kills k join rounds r on r.id=k.round_id where r.map_id=p.map_id and k.killer=p.player and team_kill=0)'), (0,)),
          ('maps whose score is not in the round rows', q('select count(*) from maps m where our_score<>(select sum(won) from rounds where map_id=m.id)'), (0,)),
          ('rounds where replay and use history differ on result, tactic or buys', q('select count(*) from v_rounds r join usage_history u on u.match_id=r.match_id and u.map=r.map and u.n=r.n where (u.won<>r.won or u.tactic_id<>r.our_tactic_id or u.our_buy<>r.our_buy or u.opp_buy<>r.opp_buy)'), (0,))]
    # ids must follow from what a row is, not from the order of loading
    c.create_function('map_id', 2, map_id); c.create_function('round_id_', 3, round_id); c.create_function('lineup_id_', 1, lineup_id); c.create_function('hid', 1, hid); c.create_function('hid47', 1, lambda x: hid(x, 47))
    for n, w in (('line-up', 'lineups where id<>lineup_id_(players)'), ('map', 'maps where id<>map_id(match_id,map)'), ('round', 'rounds r join maps m on m.id=r.map_id where r.id<>round_id_(m.match_id,m.map,r.n)'), ('tactic-use', 'usage_history where id<>round_id_(match_id,map,n)'), ('team', "teams where id<>hid('teams|'||code)"), ('player', "players where id<>hid('players|'||name)"), ('league map', "league_maps where id<>hid47('league|'||game_map_id)")): T.append((n + ' ids that depend on loading order', q('select count(*) from ' + w), (0,)))
    for n, a, b in T:
        ok &= a == b
        if show: print(('ok      ' if a == b else 'DIFFERS ') + n, a, '' if a == b else 'expected %s' % (b,))
    return ok

# ---------------------------------------------------------------- report
def frac(a, b): return '%d/%d' % (a or 0, b or 0)
def cmd_report(args):
    if '--short' in args:
        import short_report; return short_report.run(sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True), [x for x in args if x != '--short'])
    c = opendb(); c.row_factory = sqlite3.Row; Q = lambda s, *a: c.execute(s, a).fetchall()
    k = ' '.join(args) or 'last'
    M = Q('select * from matches order by played_at desc limit 1') if k == 'last' else Q("select * from matches where id=? or opponent_name||' '||opponent||' '||event||' '||stage||' '||coalesce(game_date,'')||' '||played_at like ? order by played_at desc", k, '%' + k.replace(' ', '%') + '%')
    if not M: return print('no such match'); 
    m = M[0]; US = (Q("select value from meta where key='team'") or [['us']])[0][0]; print('# %s v %s, %s %s, in-game %s, maps %d:%d' % (US, m['opponent_name'], m['event'], m['stage'], m['game_date'], m['our_maps'], m['opp_maps'])); mt = {r['n']: 0 for r in []}
    maps = Q('select m.*,l.players,l.label from maps m join lineups l on l.id=m.lineup_id where match_id=? order by ord', m['id'])
    for g in maps:
        print('\n## %s %d:%d (T %s, CT %s, started %s)%s\nLine-up %d: %s | %s' % (g['map'].upper(), g['our_score'], g['opp_score'], g['our_t'], g['our_ct'], g['start_side'], ' overtime' if g['overtime'] else '', g['lineup_id'], g['players'], g['label']))
        R = Q('select * from v_rounds where map_id=? order by n', g['id']); print('\nROUNDS: n side result | our tactic v theirs | buys, equipment k | first kill | site hit | plant (us v them) | end')
        for r in R:
            hit = '%s%s %.0fs def %s' % ('STACK ' if r['hit_type'] == 'stack' else '', r['hit_site'], r['hit_time'], r['hit_defenders']) if r['hit_type'] else 'no hit'
            pl = 'plant %s %.0fs %dv%d' % (r['plant_site'], r['plant_time'], r['our_alive_plant'], r['opp_alive_plant']) if r['plant_time'] else 'no plant'
            print('%d %s %s | %s v %s | %s/%s %.1f/%.1f | %s | %s | %s | %s' % (r['n'], r['our_side'], 'W' if r['won'] else 'L', r['our_tactic'], r['opp_tactic'], r['our_buy'][:4], r['opp_buy'][:4], r['our_equip']/1000, r['opp_equip']/1000, '%s %s>%s %.0fs' % ('us' if r['fk_ours'] else 'them', r['fk_killer'], r['fk_victim'], r['fk_time']) if r['fk_killer'] else '-', hit, pl, r['ending']))
        print('\nTACTICS: here | all played | full v full | this line-up')
        for r in Q('select our_side s,our_tactic_id i,our_tactic t,sum(won) w,count(*) n from rounds where map_id=? group by 1,2 order by 1 desc,5 desc', g['id']):
            a = Q('select sum(won) w,count(*) n,sum(won*fvf) fw,sum(fvf) f,sum(won*(lineup_id=?)) lw,sum(lineup_id=?) l from v_usage where tactic_id=? and side=?', g['lineup_id'], g['lineup_id'], r['i'], r['s'])[0]
            print('%s %s | %s | %s | %s | %s' % (r['s'], r['t'], frac(r['w'], r['n']), frac(a['w'], a['n']), frac(a['fw'], a['f']), frac(a['lw'], a['l'])))
        for s in ('T', 'CT'):
            a = Q('select sum(fk_ours) f,count(*) n,sum(fk_ours*won) w,sum((1-fk_ours)*won) l,sum(fvf) v,sum(fvf*won) vw from v_rounds where map_id=? and our_side=?', g['id'], s)[0]
            print('%s: first kills %s, won after ours %s, after theirs %s, full v full %s' % (s, frac(a['f'], a['n']), frac(a['w'], a['f']), frac(a['l'], a['n']-(a['f'] or 0)), frac(a['vw'], a['v'])))
        print('PLANTS (retaken/planted)'); 
        for r in Q('select our_side s,state,sum(retaken) r,count(*) n from v_plants where map_id=? group by 1,2 order by 1 desc,2', g['id']): print('  %s, %s: %s' % ('ours' if r['s'] == 'T' else 'theirs', r['state'], frac(r['r'], r['n'])))
        print('STACKS AGAINST US'); 
        for r in Q("select n,hit_site,hit_time,hit_defenders,hit_alive_ct,hit_alive_t,won,our_tactic from rounds where map_id=? and our_side='CT' and hit_type='stack' order by n", g['id']): print('  %d %s %.0fs, %d defending, %dv%d (us first), %s, %s' % (r['n'], r['hit_site'], r['hit_time'], r['hit_defenders'], r['hit_alive_ct'], r['hit_alive_t'], 'won' if r['won'] else 'lost', r['our_tactic']))
        print('A PLANS ON T: four or more at A at once?')
        for r in Q("select r.*,(select max_at_site from site_hits h where h.round_id=r.id and h.site='A') a,(select max_at_site from site_hits h where h.round_id=r.id and h.site='B') b,(select count(*) from arrivals x where x.round_id=r.id and x.site='A' and x.idx<5 and x.time<=65) a65 from rounds r where map_id=? and our_side='T' and (' '||our_tactic||' ' like '% A %' or our_tactic like 'A %' or our_tactic like '%Long%') and our_tactic not like '%pincer on B%' order by n", g['id']): print('  %d %s: most at A %s, at B %s, reached A by 65 s: %d, planted %s, %s' % (r['n'], r['our_tactic'], r['a'] or 0, r['b'] or 0, r['a65'], r['plant_site'] or '-', 'won' if r['won'] else 'lost'))
        print('PLAYERS: k-d, damage per round, first kills-deaths, deaths alone | usual before this match (watched, here)')
        for r in Q('select p.*,(select sum(alone_at_death) from player_rounds x join rounds y on y.id=x.round_id where y.map_id=p.map_id and x.player=p.player) al from player_maps p where map_id=? order by ours desc,kills desc', g['id']):
            u = Q('select sum(p.kills) k,sum(p.deaths) d,sum(p.damage) x,sum(p.rounds) n from player_maps p join maps m on m.id=p.map_id join matches z on z.id=m.match_id where p.player=? and p.ours=? and z.played_at<?', r['player'], r['ours'], m['played_at'])[0]
            print('  %s%s %d-%d, %.0f, %d-%d, %s%s' % ('' if r['ours'] else '(opp) ', r['player'], r['kills'], r['deaths'], r['adr'], r['first_kills'], r['first_deaths'], frac(r['al'], r['deaths']), ' | kpr %.2f (usual %.2f), dpr %.2f (%.2f), damage usual %.0f' % (r['kills']/r['rounds'], u['k']/u['n'], r['deaths']/r['rounds'], u['d']/u['n'], u['x']/u['n']) if u['n'] else ' | no earlier maps here'))
        print('BUYS')
        for r in Q('select our_side s,our_buy b,sum(won) w,count(*) n,avg(our_equip) e,avg(opp_equip) f from rounds where map_id=? group by 1,2 order by 1 desc,4 desc', g['id']): print('  %s %s %s, equipment %.1f v %.1f' % (r['s'], r['b'], frac(r['w'], r['n']), r['e']/1000, r['f']/1000))
        z = Q("select n,our_side s,our_buy b,our_money m,won from rounds where map_id=? and n not in (1,13) and ((our_money<19000 and our_buy in ('FullBuy')) or (our_money>=19000 and our_buy in ('Eco','SemiBuy')))", g['id']); print('  Against the 19k rule:', '; '.join('%d %s %s with %.1fk %s' % (r['n'], r['s'], r['b'], r['m']/1000, 'won' if r['won'] else 'lost') for r in z) or 'none')

# ---------------------------------------------------------------- export
def cmd_export(args):
    out = os.path.join(HERE, 'export'); os.makedirs(out, exist_ok=True); f = os.path.join(out, 'dsg_shared.sqlite'); opendb().close()
    if os.path.exists(f): os.remove(f)
    a = sqlite3.connect(DB); b = sqlite3.connect(f); a.backup(b); a.close()
    if 'full' not in args:   # keep the shared file small: raw league player lines and positions stay in the master
        for t in ('league_players',): b.execute('delete from ' + t)
        b.execute("insert or replace into meta values('shared_copy','league_players (every player line of every league map) is left out here; the master has it')")
    b.commit(); b.execute('vacuum')
    import re; u = os.path.basename(os.path.expanduser('~')).lower(); steam = re.compile(r'(?<!\d)7656119\d{10}(?!\d)'); bad = 0
    for t, in b.execute("select name from sqlite_master where type='table'").fetchall():
        for r in b.execute('select * from ' + t):
            for x in r:
                if (isinstance(x, (str, int)) and steam.search(str(x))) or isinstance(x, str) and (':\\' in x or ':/' in x or '@' in x and '.' in x.split('@')[-1] and ' ' not in x or u in x.lower().replace('tormarod', u) and u in x.lower()): bad += 1; print('check:', t, str(x)[:60])
    z = os.path.join(out, 'dsg_csv.zip')
    if '--no-csv' not in args:
     with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as q:
        for t, in b.execute("select name from sqlite_master where type in ('table','view') and name<>'v_positions' order by 1").fetchall():
            import io
            s = io.StringIO(); w = csv.writer(s); cur = b.execute('select * from ' + t); w.writerow([d[0] for d in cur.description]); w.writerows(cur); q.writestr(t + '.csv', s.getvalue())
    b.close(); g = os.path.join(out, 'dsg_shared.zip')
    with zipfile.ZipFile(g, 'w', zipfile.ZIP_DEFLATED) as q: q.write(f, 'dsg_shared.sqlite'); q.write(os.path.join(HERE, 'README.md'), 'README.md')
    for x in (f, g, z)[:2 if '--no-csv' in args else 3]: print(os.path.basename(x), '%.1f MB' % (os.path.getsize(x)/1e6))
    print('possible personal data found:', bad)
    if bad: raise SystemExit('look at the rows above before sharing this copy')
def cmd_sql(args):
    c = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True); cur = c.execute(' '.join(args)); print(' | '.join(d[0] for d in cur.description)); [print(' | '.join('' if x is None else str(x) for x in r)) for r in cur]
if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8'); a = sys.argv[1:] or ['help']
    {'import': cmd_import, 'build': cmd_build, 'sync': cmd_sync, 'publish': cmd_publish, 'link': cmd_link, 'note': cmd_note, 'new': lambda x: (cmd_import(x), cmd_report(['--short', 'last'])), 'report': cmd_report, 'export': cmd_export, 'sql': cmd_sql, 'check': lambda x: check(opendb())}.get(a[0], lambda x: print('use: import | build | sync | link owner/name | publish | new | report [--short] [match or last] | note <match> <map> manual|auto|unknown <who> | sql "select ..." | check | export'))(a[1:])
