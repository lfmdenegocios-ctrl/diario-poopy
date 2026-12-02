# Gera o data.json do Diário do Poopy Fictioneers a partir do Sleeper.
# Uso: python3 -I build_data.py --prev data.json --out data_novo.json [--fbb fbb.json] [--kick kickoffs.json]
#  --prev : data.json anterior (fonte de posições/contratos do FBB, cap, contagem e horários dos jogos)
#  --fbb  : só na 1ª vez (ou ao reconferir o FBB): arquivo com contratos do FBB
#  --kick : JSON {"semana": 13, "jogos": {"KC": "qui 03/12 22h15", ...}} com horários em Brasília
import json, sys, os, subprocess, tempfile, datetime, math, argparse
ap = argparse.ArgumentParser()
ap.add_argument('--prev'); ap.add_argument('--out', required=True)
ap.add_argument('--fbb'); ap.add_argument('--kick')
a = ap.parse_args()
LG = '1387891760289550336'; ME = 8; RIVAL = 14
BRT = datetime.timezone(datetime.timedelta(hours=-3))
tmp = tempfile.mkdtemp()
def get(url, name):
    p = os.path.join(tmp, name)
    subprocess.run(['curl', '-sS', '-m', '90', '-o', p, url], check=True)
    return json.load(open(p))
state = get('https://api.sleeper.app/v1/state/nfl', 'state.json')
W = int(state['week'])
L = get(f'https://api.sleeper.app/v1/league/{LG}', 'league.json')
R = get(f'https://api.sleeper.app/v1/league/{LG}/rosters', 'rosters.json')
U = get(f'https://api.sleeper.app/v1/league/{LG}/users', 'users.json')
P = get('https://api.sleeper.app/v1/players/nfl', 'players.json')
PR = get(f'https://api.sleeper.app/projections/nfl/2026/{W}?season_type=regular&position[]=QB&position[]=RB&position[]=WR&position[]=TE&position[]=K&position[]=DL&position[]=LB&position[]=DB', 'proj.json')
last_reg = 14
MS = {}
for w in range(1, last_reg + 1):
    try: MS[w] = get(f'https://api.sleeper.app/v1/league/{LG}/matchups/{w}', f'm{w}.json') or []
    except Exception: MS[w] = []
prev = json.load(open(a.prev)) if a.prev and os.path.exists(a.prev) else {}
sc = L['scoring_settings']
proj = {}
for e in PR:
    st = e.get('stats') or {}
    proj[e['player_id']] = (round(sum(st.get(k, 0) * v for k, v in sc.items() if k in st), 1), e.get('opponent'))
# FBB: posições e contratos
fbmap = {}
if a.fbb:
    fb = json.load(open(a.fbb))
    for p in fb['players']: fbmap[p[0].lower()] = {'pos': p[1], 'sal': p[2], 'anos': p[3], 'tipo': p[4]}
    cap, cont, fbup = fb['cap'], fb['contagem'], fb['updated']
else:
    for p in prev.get('elenco', []):
        if p.get('sal') is not None or p.get('fbb'): fbmap[p['n'].lower()] = {'pos': p['pos'], 'sal': p['sal'], 'anos': p['anos'], 'tipo': p['tipo']}
    cap, cont, fbup = prev.get('cap'), prev.get('contagem'), prev.get('fbb_atualizado')
# horários dos jogos
kick = {}
if a.kick: k = json.load(open(a.kick)); kick = k['jogos'] if int(k['semana']) == W else {}
elif prev.get('semana') == W: kick = prev.get('jogos', {})
names = {u['user_id']: (u.get('metadata') or {}).get('team_name') or u['display_name'] for u in U}
rown = {r['roster_id']: ('Poopy Fictioneers' if r['roster_id'] == ME else (names.get(r['owner_id']) or f"Time {r['roster_id']}").strip()) for r in R}
def nm(i): p = P.get(i, {}); return f"{p.get('first_name','')} {p.get('last_name','')}".strip() or i
def pl(i, m=None):
    p = P.get(i, {}); f = fbmap.get(nm(i).lower(), {})
    pts = (m.get('players_points') or {}).get(i) if m else None
    return {'id': i, 'n': nm(i), 'pos': f.get('pos') or p.get('position'), 'fbb': bool(f), 'team': p.get('team'),
            'st': p.get('injury_status'), 'proj': proj.get(i, (0, None))[0], 'opp': proj.get(i, (0, None))[1],
            'jogo': kick.get(p.get('team') or '', None), 'pts': pts,
            'sal': f.get('sal'), 'anos': f.get('anos'), 'tipo': f.get('tipo')}
M = MS.get(W, [])
def mrow(rid): return next((x for x in M if x['roster_id'] == rid), None)
me = mrow(ME)
op = next((x for x in M if x['matchup_id'] == me['matchup_id'] and x['roster_id'] != ME), None) if me else None
def lineup(m):
    out = []
    for i, slot in zip(m['starters'], L['roster_positions']):
        x = pl(i, m); x['slot'] = slot; out.append(x)
    return out
def expected(m):
    tot = 0
    for i in m['starters']:
        pts = (m.get('players_points') or {}).get(i) or 0
        tot += pts if pts else proj.get(i, (0,))[0]
    return round(tot, 1)
rme = next(r for r in R if r['roster_id'] == ME)
lin = lineup(me) if me else []
ros = []
for i in rme['players']:
    x = pl(i, me); x['onde'] = 'IR' if i in (rme.get('reserve') or []) else 'Taxi' if i in (rme.get('taxi') or []) else 'Titular' if me and i in me['starters'] else 'Banco'; ros.append(x)
eme, eop = (expected(me), expected(op)) if op else (0, 0)
sd = 40.0
wp = round(100 * 0.5 * (1 + math.erf((eme - eop) / (sd * math.sqrt(2)))))
# classificação
st = []
for r in R:
    s = r['settings']
    st.append({'rid': r['roster_id'], 'time': rown[r['roster_id']], 'div': s.get('division') or 6, 'v': s['wins'], 'd': s['losses'], 'e': s.get('ties', 0),
               'pf': round(s['fpts'] + s.get('fpts_decimal', 0) / 100, 2), 'pc': round(s.get('fpts_against', 0) + s.get('fpts_against_decimal', 0) / 100, 2),
               'seq': (r.get('metadata') or {}).get('streak')})
st.sort(key=lambda t: (-t['v'], -t['pf']))
for n, t in enumerate(st, 1): t['geral'] = n
mydiv = [t for t in st if t['div'] == next(t['div'] for t in st if t['rid'] == ME)]
divpos = [t['rid'] for t in mydiv].index(ME) + 1
# calendário
def cal(rid):
    out = []
    rec = ((next(r for r in R if r['roster_id'] == rid).get('metadata') or {}).get('record') or '')
    for w in range(1, last_reg + 1):
        ms = MS.get(w) or []
        m = next((x for x in ms if x['roster_id'] == rid), None)
        if not m or m.get('matchup_id') is None: out.append({'w': w}); continue
        o = next((x for x in ms if x['matchup_id'] == m['matchup_id'] and x['roster_id'] != rid), None)
        item = {'w': w, 'adv': rown.get(o['roster_id']) if o else None, 'advrid': o['roster_id'] if o else None}
        if w < W and o:
            item['nos'] = round(m['points'], 2); item['eles'] = round(o['points'], 2)
            pr = 'V' if m['points'] > o['points'] else 'D' if m['points'] < o['points'] else 'E'
            oficial = {'W': 'V', 'L': 'D', 'T': 'E'}.get(rec[w - 1]) if len(rec) >= w else None
            item['r'] = oficial or pr
            if oficial and oficial != pr: item['ajustado'] = True  # resultado oficial difere do placar (ex.: punição por formação inválida)
        out.append(item)
    return out
now = datetime.datetime.now(BRT)
data = {'atualizado': now.strftime('%d/%m/%Y %H:%M'), 'atualizado_iso': now.isoformat(timespec='minutes'), 'semana': W,
        'nos': {'nome': 'Poopy Fictioneers', 'pts': me['points'] if me else 0, 'proj': round(sum(x['proj'] for x in lin), 1), 'esperado': eme, 'lineup': lin},
        'adv': {'nome': rown.get(op['roster_id']) if op else '—', 'rid': op['roster_id'] if op else None, 'pts': op['points'] if op else 0,
                'proj': round(sum(proj.get(i, (0,))[0] for i in op['starters']), 1) if op else 0, 'esperado': eop},
        'chance': wp, 'chance_nota': 'Estimativa: projeção do Sleeper (ou pontos já feitos) com desvio de 40 pontos no placar.',
        'divpos': divpos, 'jogos': kick, 'elenco': ros, 'cap': cap, 'contagem': cont, 'fbb_atualizado': fbup,
        'classificacao': st, 'vagas': L['settings'].get('playoff_teams', 8), 'inicio_playoffs': L['settings'].get('playoff_week_start', 15),
        'calendario': cal(ME), 'rival': {'rid': RIVAL, 'nome': rown.get(RIVAL), 'cal': cal(RIVAL)}}
json.dump(data, open(a.out, 'w'), ensure_ascii=False)
print('ok', W, data['nos']['esperado'], data['adv'], wp)
