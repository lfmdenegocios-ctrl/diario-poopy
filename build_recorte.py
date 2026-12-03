"""Gera recorte.json: pontos semana a semana (pontuação da liga) + projeções das próximas semanas,
para a aba Recorte (comparar jogadores por intervalo de rodadas).
Uso: python3 -I build_recorte.py --data data.json --out recorte.json"""
import json, sys, urllib.request, time, argparse

ap = argparse.ArgumentParser()
ap.add_argument('--data', default='data.json')
ap.add_argument('--out', default='recorte.json')
a = ap.parse_args()

LG = '1387891760289550336'
UA = {'User-Agent': 'Mozilla/5.0 (diario-pf)'}


def get(url, tries=3):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return json.loads(r.read().decode())
        except Exception:
            if k == tries - 1: raise
            time.sleep(3)


state = get('https://api.sleeper.app/v1/state/nfl')
ANO = int(state.get('season') or 2026)
W = int(state.get('week') or 1)
if state.get('season_type') != 'regular': W = 18
L = get(f'https://api.sleeper.app/v1/league/{LG}')
sc = L['scoring_settings']
P = get('https://api.sleeper.app/v1/players/nfl')
pts_of = lambda st: round(sum(st.get(k, 0) * v for k, v in sc.items() if k in st), 2)

# posição pelo FBB para o nosso elenco (fonte oficial); demais pela posição/depth do Sleeper
FBB = {}
try:
    D = json.load(open(a.data, encoding='utf-8'))
    for x in D.get('elenco', []): FBB[x['id']] = x['pos']
except Exception:
    pass


def posicao(pid):
    if pid in FBB: return FBB[pid], True
    p = P.get(pid) or {}
    pos = p.get('position') or ''
    dc = (p.get('depth_chart_position') or '').upper()
    if pos == 'DB':
        return ('S' if dc in ('FS', 'SS', 'S') else 'CB' if dc else 'DB'), False
    if pos == 'DL':
        return ('DT' if dc in ('DT', 'NT', 'LDT', 'RDT') else 'DE' if dc else 'DL'), False
    return pos, False


GRUPO = {'QB': 'QB', 'RB': 'RB', 'WR': 'WR', 'TE': 'TE', 'K': 'K', 'DE': 'DL', 'DT': 'DL', 'DL': 'DL',
         'LB': 'LB', 'CB': 'DB', 'S': 'DB', 'DB': 'DB'}

ULT = W - 1  # última semana jogada
J = {}
CEDE = {}  # time -> semana -> grupo -> [pontos dos adversários]


def reg(pid):
    if pid not in J:
        p = P.get(pid) or {}
        pos, fbb = posicao(pid)
        g = GRUPO.get(pos.split('/')[0])
        if not g: return None
        J[pid] = {'n': f"{p.get('first_name', '')} {p.get('last_name', '')}".strip(), 'pos': pos, 'g': g, 'fbb': fbb,
                  'team': p.get('team'), 'st': p.get('injury_status'),
                  'pts': [None] * 17, 'snap': [None] * 17, 'opp': [None] * 17, 'proj': [None] * 17,
                  'tgt': [None] * 17, 'car': [None] * 17, 'tkl': [None] * 17, 'tm': [None] * 17}
    return J[pid]


for w in range(1, min(ULT, 17) + 1):
    for e in get(f'https://api.sleeper.app/stats/nfl/{ANO}/{w}?season_type=regular') or []:
        st = e.get('stats') or {}
        if not st.get('gp'): continue
        j = reg(e['player_id'])
        if not j: continue
        j['pts'][w - 1] = pts_of(st)
        if st.get('off_snp') and st.get('tm_off_snp'): j['snap'][w - 1] = round(100 * st['off_snp'] / st['tm_off_snp'])
        elif st.get('def_snp') and st.get('tm_def_snp'): j['snap'][w - 1] = round(100 * st['def_snp'] / st['tm_def_snp'])
        j['opp'][w - 1] = e.get('opponent')
        j['tm'][w - 1] = e.get('team')
        j['tgt'][w - 1] = int(st.get('rec_tgt', 0)) if j['g'] in ('RB', 'WR', 'TE') else None
        j['car'][w - 1] = int(st.get('rush_att', 0)) if j['g'] in ('QB', 'RB') else None
        if j['g'] == 'QB': j['tgt'][w - 1] = int(st.get('pass_att', 0))
        if j['g'] in ('DL', 'LB', 'DB'): j['tkl'][w - 1] = round(st.get('idp_tkl_solo', 0) + st.get('idp_tkl_ast', 0), 1)
        CEDE.setdefault(e.get('opponent'), {}).setdefault(w, {}).setdefault(j['g'], []).append(pts_of(st))

POS = ['QB', 'RB', 'WR', 'TE', 'K', 'DL', 'LB', 'DB']
for w in range(max(W, 1), 18):
    q = '&'.join(f'position[]={x}' for x in POS)
    for e in get(f'https://api.sleeper.app/projections/nfl/{ANO}/{w}?season_type=regular&{q}') or []:
        st = e.get('stats') or {}
        v = pts_of(st)
        if v <= 0 and e['player_id'] not in J: continue
        j = reg(e['player_id'])
        if not j: continue
        j['proj'][w - 1] = round(v, 1)
        j['opp'][w - 1] = e.get('opponent') or j['opp'][w - 1]

# dono de cada jogador na liga
ros = get(f'https://api.sleeper.app/v1/league/{LG}/rosters')
users = {u['user_id']: u for u in get(f'https://api.sleeper.app/v1/league/{LG}/users')}
def tname(r):
    u = users.get(r.get('owner_id')) or {}
    return (u.get('metadata') or {}).get('team_name') or u.get('display_name') or f"Time {r['roster_id']}"
DONO = {}
for r in ros:
    for pid in (r.get('players') or []): DONO[pid] = tname(r)
TN = {r['roster_id']: tname(r) for r in ros}

# confronto da semana
conf = None
try:
    M = get(f'https://api.sleeper.app/v1/league/{LG}/matchups/{W}')
    eu = next(m for m in M if m['roster_id'] == 8)
    ele = next(m for m in M if m['matchup_id'] == eu['matchup_id'] and m['roster_id'] != 8)
    slots = L['roster_positions']
    hist = []
    for w in range(1, min(ULT, 17) + 1):
        MW = get(f'https://api.sleeper.app/v1/league/{LG}/matchups/{w}')
        x = next((m for m in MW if m['roster_id'] == ele['roster_id']), None)
        if x: hist.append(round(x.get('points') or 0, 1))
    conf = {'semana': W, 'adv': TN.get(ele['roster_id']), 'adv_rid': ele['roster_id'], 'slots': slots[:len(eu['starters'])],
            'nos': eu['starters'], 'eles': ele['starters'], 'pts_nos': eu.get('points'), 'pts_eles': ele.get('points'), 'hist_eles': hist}
    for pid in eu['starters'] + ele['starters']:
        if pid and pid != '0': reg(pid)
except Exception as ex:
    print('confronto: falhou', ex)

# calendário (adversário por semana)
CAL = {}
try:
    for g in get(f'https://api.sleeper.com/schedule/nfl/regular/{ANO}') or []:
        w = int(g['week'])
        if w > 17: continue
        CAL.setdefault(g['home'], [None] * 17)[w - 1] = g['away']
        CAL.setdefault(g['away'], [None] * 17)[w - 1] = '@' + g['home']
except Exception as ex:
    print('calendario: falhou', ex)

# pontos cedidos: média por titular (QB1, RB2, WR3, TE1, K1, DL2, LB3, DB3) por time e semana
TOPN = {'QB': 1, 'RB': 2, 'WR': 3, 'TE': 1, 'K': 1, 'DL': 2, 'LB': 3, 'DB': 3}
cede = {}
for t, ws in CEDE.items():
    if not t: continue
    cede[t] = {}
    for w, gs in ws.items():
        cede[t][w] = {g: round(sum(sorted(v, reverse=True)[:TOPN[g]]) / TOPN[g], 1) for g, v in gs.items() if g in TOPN and len(v) >= TOPN[g]}

out = {}
for pid, j in J.items():
    tot = sum(x for x in j['pts'] if x)
    pj = sum(x for x in j['proj'] if x)
    if tot < 1 and pj < 1 and not (conf and (pid in conf['nos'] or pid in conf['eles'])): continue
    j['dono'] = DONO.get(pid)
    j['pts'] = [round(x, 1) if x is not None else None for x in j['pts']]
    out[pid] = j

json.dump({'ano': ANO, 'ultima': ULT, 'semana_atual': W, 'gerado': time.strftime('%Y-%m-%dT%H:%M'),
           'jogadores': out, 'confronto': conf, 'calendario': CAL, 'cede': cede}, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('recorte:', len(out), 'jogadores, semanas jogadas', ULT)
