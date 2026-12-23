"""Short review of one match: python dsg.py report --short [match words | last]"""
import math, statistics as st, collections
FIT = (0.5154, 0.0667)      # share of rounds won = a + b * (our average - theirs); 60 watched maps, 2029-07 to 2030-06
fr = lambda a, b: '%d/%d' % (a or 0, b or 0)
def run(c, words):
    c.row_factory = None; Q = lambda s, *a: c.execute(s, a).fetchall(); w = [x for x in words if x != 'last']
    m = Q("select x.id,x.game_date,x.opponent,x.event,x.our_maps,x.opp_maps,s.our_rank,s.opp_rank,s.our_avg,s.opp_avg,s.days_off from matches x left join match_strength s on s.match_id=x.id where %s order by x.game_date desc,x.played_at desc limit 1" % (' and '.join(["(x.opponent||' '||x.opponent_name||' '||x.event||' '||x.game_date) like ?"]*len(w)) or '1'), *['%'+x+'%' for x in w])
    if not m: print('no such match'); return
    mid, gd, op, ev, om, tm, r1, r2, a1, a2, off = m[0]; flags = []; exp = None
    us = (Q("select value from meta where key='team'") or [['Us']])[0][0]
    print(f'{us} v {op}, {ev}, {gd}' + (f', maps {om}:{tm}' if om+tm > 1 else ''))
    if a1 and a2:
        exp = FIT[0] + FIT[1]*(a1-a2); print(f'Rank {r1} v {r2}, average {a1:.2f} v {a2:.2f}, expected share of rounds {exp:.0%} (rough)' + (f', strength {abs(off)} days off' if abs(off) > 14 else ''))
    cols = [d[1] for d in c.execute('pragma table_info(maps)')]
    for g, mp, us, th, lu in Q('select id,map,our_score,opp_score,lineup_id from maps where match_id=? order by ord', mid):
        R = Q('select n,our_side,our_tactic,our_tactic_id,our_buy,opp_buy,won,fk_ours,our_money,our_alive_plant,opp_alive_plant,winner_side,plant_time,hit_type,hit_site,hit_time,hit_defenders,opp_tactic,overtime from rounds where map_id=? order by n', g); n = us + th
        h = lambda s: '%d:%d' % (sum(r[6] for r in R if r[1] == s), sum(1-r[6] for r in R if r[1] == s))
        ch = c.execute('select tactic_choice from maps where id=?', (g,)).fetchone()[0] if 'tactic_choice' in cols else None
        n0 = len(flags)
        print(f'\n{mp.upper()} {us}:{th} (T {h("T")}, CT {h("CT")}, started {R[0][1]}), share {us/n:.0%}' + (f', tactics: {ch}' if ch and ch != 'unknown' else ''))
        if exp and abs(us/n-exp) > 2*math.sqrt(exp*(1-exp)/n + .08**2): flags.append(f'{mp}: result far from the expected {exp:.0%}')
        print('Tactics: here | all | full v full')
        T = collections.OrderedDict()
        for r in sorted(R, key=lambda r: r[1] == 'CT'): T.setdefault((r[1], r[3], r[2]), []).append(r[6])
        for (s, i, t), v in T.items():
            a = Q("select sum(won),count(*),sum(won*fvf),sum(fvf) from v_usage where tactic_id=? and game_date<=?", i, gd)[0]; print(f'  {s} {t}: {fr(sum(v),len(v))} | {fr(*a[:2])} | {fr(*a[2:])}')
            if a[1] >= 5 and a[0]/a[1] <= .25: flags.append(f'{s} {t} is {fr(*a[:2])} overall')
        f = []
        for s in ('T', 'CT'):
            z = [r for r in R if r[1] == s and r[7] is not None]; o = [r for r in z if r[7]]; f.append(f'{s} {fr(len(o),len(z))} (won {fr(sum(r[6] for r in o),len(o))} after ours, {fr(sum(r[6] for r in z if not r[7]),len(z)-len(o))} after theirs)')
        print('First kills: ' + '; '.join(f))
        for s, lab in (('T', 'Our plants lost, us v them alive'), ('CT', 'Their plants won back, us v them alive')):
            z = [r for r in R if r[1] == s and r[12] is not None]; k = collections.Counter((r[9], r[10]) for r in z); g2 = collections.Counter((r[9], r[10]) for r in z if r[11] == 'CT'); print(f'{lab}: {fr(sum(g2.values()),len(z))}' + (' - ' if z else '') + ', '.join('%dv%d %s' % (*x, fr(g2[x], k[x])) for x in sorted(k, reverse=True)))
            if s == 'T':
                b = [r for r in z if r[11] == 'CT' and r[9] >= 3 and r[9] > r[10]]
                if b: flags.append('lost a plant with 3+ alive and ahead: round ' + ', '.join(str(r[0]) for r in b))
        z = [r for r in R if r[1] == 'CT' and r[13] == 'stack']; print(f'Stacks against us: won {fr(sum(r[6] for r in z),len(z))}' + (' - ' if z else '') + ', '.join('r%d %s %.0fs %d def %s' % (r[0], r[14], r[15], r[16], 'W' if r[6] else 'L') for r in z))
        lim = {'T': 19000, 'CT': 21000}; z = [r for r in R if r[4] in ('Eco', 'SemiBuy') and r[8] >= lim[r[1]] and (r[0] not in (1, 13) or r[18])]
        print('Buy mistakes: ' + (', '.join('r%d %s %s with %.1fk %s' % (r[0], r[1], r[4], r[8]/1000, 'won' if r[6] else 'lost') for r in z) or 'none'))
        if z: flags.append('%d eco or semi buys with money for a full buy' % len(z))
        print('Players: k-d | damage per round | first kills-deaths | died alone')
        for p, rd, k, d, dm, fk, fd in Q('select player,rounds,kills,deaths,damage,first_kills,first_deaths from player_maps where map_id=? and ours=1 order by kills-deaths desc,kills desc', g):
            al = Q('select sum(alone_at_death) from player_rounds p join rounds r on r.id=p.round_id where r.map_id=? and p.player=?', g, p)[0][0]; print(f'  {p} {k}-{d} | {dm/rd:.0f} | {fk}-{fd} | {fr(al,d)}')
            e = Q('select 1.0*p.kills/p.rounds,1.0*p.deaths/p.rounds,1.0*p.damage/p.rounds from player_maps p join maps m on m.id=p.map_id join matches x on x.id=m.match_id where p.player=? and p.ours=1 and x.id<>? and x.game_date<=?', p, mid, gd)
            if len(e) >= 8:
                for i, (lab, v) in enumerate((('kills', k/rd), ('deaths', d/rd), ('damage', dm/rd))):
                    u = [x[i] for x in e]; q, sd = st.mean(u), st.stdev(u)
                    if abs(v-q) > 2*sd: flags.append(f'{p} {lab} per round {v:.2f}, usual {q:.2f}' if i < 2 else f'{p} damage {v:.0f}, usual {q:.0f}')
        us_t = [r for r in R if r[2] and r[1] == 'T']; fkT = sum(r[7] or 0 for r in us_t)
        for s in ('T', 'CT'):
            z = [r for r in R if r[1] == s and r[7] is not None]; base = Q('select avg(fk_ours) from v_rounds where our_side=? and match_id<>?', s, mid)[0][0]
            if len(z) >= 6 and base and abs(sum(r[7] for r in z)/len(z)-base) > 2*math.sqrt(base*(1-base)/len(z)): flags.append(f'{s} first kills {fr(sum(r[7] for r in z),len(z))}, usual {base:.0%}')
        if om+tm > 1: flags[n0:] = [mp + ' ' + x for x in flags[n0:]]
    print('\nFlags: ' + ('; '.join(flags) or 'nothing outside the usual range'))
