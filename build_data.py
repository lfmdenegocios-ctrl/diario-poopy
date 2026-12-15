# Gera o data.json do Diário do Poopy Fictioneers a partir do Sleeper.
# Uso: python3 -I build_data.py --prev data.json --out data_novo.json [--fbb fbb.json] [--kick kickoffs.json]
#  --prev : data.json anterior (fonte de posições/contratos do FBB, cap, contagem e horários dos jogos)
#  --fbb  : só na 1ª vez (ou ao reconferir o FBB): arquivo com contratos do FBB
#  --kick : JSON {"semana": 13, "jogos": {"KC": "qui 03/12 22h15", ...}} com horários em Brasília
import json, sys, os, subprocess, tempfile, datetime, math, argparse, re, itertools
ap = argparse.ArgumentParser()
ap.add_argument('--prev'); ap.add_argument('--out', required=True)
ap.add_argument('--fbb'); ap.add_argument('--kick'); ap.add_argument('--plano')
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
SEASON = get('https://api.sleeper.app/stats/nfl/2026?season_type=regular', 'season.json')
WK = {}
for w in range(max(1, W - 3), W):
    try: WK[w] = get(f'https://api.sleeper.app/stats/nfl/2026/{w}?season_type=regular', f'wk{w}.json')
    except Exception: WK[w] = []
last_reg = 14
MS = {}
for w in range(1, last_reg + 1):
    try: MS[w] = get(f'https://api.sleeper.app/v1/league/{LG}/matchups/{w}', f'm{w}.json') or []
    except Exception: MS[w] = []
if W > last_reg:
    try: MS[W] = get(f'https://api.sleeper.app/v1/league/{LG}/matchups/{W}', f'm{W}.json') or []
    except Exception: MS[W] = []
prev = json.load(open(a.prev)) if a.prev and os.path.exists(a.prev) else {}
sc = L['scoring_settings']
proj = {}
for e in PR:
    st = e.get('stats') or {}
    proj[e['player_id']] = (round(sum(st.get(k, 0) * v for k, v in sc.items() if k in st), 1), e.get('opponent'))
def fpts(st): return round(sum(st.get(k, 0) * v for k, v in sc.items() if k in st), 2)
ST = {}
for e in SEASON:
    st = e.get('stats') or {}; gp = st.get('gp') or 0
    ST[e['player_id']] = {'ppg': round(fpts(st) / gp, 1) if gp else None, 'gp': int(gp)}
for w, arr in WK.items():
    for e in arr:
        st = e.get('stats') or {}
        if not st.get('gp'): continue
        d = ST.setdefault(e['player_id'], {'ppg': None, 'gp': 0}); d.setdefault('wk', {})[w] = fpts(st)
        ts = st.get('tm_def_snp') if st.get('def_snp') else st.get('tm_off_snp')
        sn = st.get('def_snp') or st.get('off_snp')
        if sn and ts: d.setdefault('snap', {})[w] = round(100 * sn / ts)
def ult(i):
    d = ST.get(i) or {}; v = list((d.get('wk') or {}).values())
    return round(sum(v) / len(v), 1) if v else None
def snap(i):
    d = (ST.get(i) or {}).get('snap') or {}
    return d[max(d)] if d else None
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
            'sal': f.get('sal'), 'anos': f.get('anos'), 'tipo': f.get('tipo'),
            'ppg': (ST.get(i) or {}).get('ppg'), 'gp': (ST.get(i) or {}).get('gp'), 'ult3': ult(i), 'snap': snap(i),
            'ult': [((ST.get(i) or {}).get('wk') or {}).get(w) for w in sorted(WK)],
            'dc': f"{p.get('depth_chart_position') or ''}{p.get('depth_chart_order') or ''}" or None}
M = MS.get(W, [])
def mrow(rid): return next((x for x in M if x['roster_id'] == rid), None)
me = mrow(ME)
op = next((x for x in M if x['matchup_id'] == me['matchup_id'] and x['roster_id'] != ME), None) if me else None
if me and W >= int(L['settings'].get('playoff_week_start', 15)):
    # playoffs: o matchup_id do Sleeper não indica o adversário; usa a chave (winners/losers bracket)
    op = None
    rnd = W - int(L['settings'].get('playoff_week_start', 15)) + 1
    for bk in ('winners_bracket', 'losers_bracket'):
        try: B = get(f'https://api.sleeper.app/v1/league/{LG}/{bk}', f'{bk}.json') or []
        except Exception: B = []
        g = next((b for b in B if b.get('r') == rnd and ME in (b.get('t1'), b.get('t2'))), None)
        if g:
            oid = g['t2'] if g.get('t1') == ME else g['t1']
            op = mrow(oid) if oid else None
            break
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

# ---------------- MERCADO ----------------
plano = json.load(open(a.plano)) if a.plano and os.path.exists(a.plano) else {}
excl = set(n.lower() for n in plano.get('excluir_escalacao', []))
FORMS = {'4-3': {'DT': 2, 'DE': 2, 'LB': 3, 'CB': 2, 'S': 2}, '4-4': {'DT': 2, 'DE': 2, 'LB': 4, 'CB': 2, 'S': 1},
         '3-4': {'DT': 1, 'DE': 2, 'LB': 4, 'CB': 2, 'S': 2}, '3-3-5': {'DT': 1, 'DE': 2, 'LB': 3, 'CB': 3, 'S': 2}}
IDPPOS = {'DT', 'DE', 'LB', 'CB', 'S', 'DL', 'DB'}
BAD = re.compile(r'Out|IR|PUP|Sus|Doubtful|NA')
def jogavel(x):
    if x['n'].lower() in excl: return False
    if x.get('jogo') == 'bye' or x['opp'] is None: return False
    if x['st'] and BAD.search(x['st']): return False
    return True
ativos = [x for x in ros if x['onde'] in ('Titular', 'Banco')]
cand = [x for x in ativos if jogavel(x)]
def val(x):
    u = x.get('ult3'); pp = x.get('ppg')
    v = x['proj'] if u is None else 0.5 * x['proj'] + 0.25 * (pp if pp is not None else u) + 0.25 * u
    if x.get('snap') is not None and x['snap'] < 30: v *= 0.85
    return round(v, 2)
def opts(x):
    p = str(x['pos'] or '')
    m = {'DL': ['DT', 'DE'], 'DB': ['CB', 'S']}
    return m.get(p, p.split('/'))
idp = [x for x in cand if set(opts(x)) & {'DT', 'DE', 'LB', 'CB', 'S'}]
best = None
duals = [x for x in idp if len(opts(x)) > 1]
for combo in itertools.product(*[opts(x) for x in duals]):
    asg = {x['id']: c for x, c in zip(duals, combo)}
    for fn, F in FORMS.items():
        tot = 0; pick = []; ok = True
        for pos, k in F.items():
            pool = sorted([x for x in idp if (asg.get(x['id']) or opts(x)[0]) == pos], key=lambda x: -val(x))
            if len(pool) < k: ok = False; break
            pick += [(x, pos) for x in pool[:k]]; tot += sum(val(x) for x in pool[:k])
        if ok and (best is None or tot > best[0]): best = (round(tot, 1), fn, pick)
def topn(pos, n, used):
    pool = sorted([x for x in cand if x['pos'] in pos and x['id'] not in used], key=lambda x: -val(x))
    return pool[:n]
used = set(); of = []
for slot, pos, n in [('QB', {'QB'}, 1), ('RB', {'RB'}, 1), ('WR', {'WR'}, 2), ('TE', {'TE'}, 1), ('FLEX', {'RB', 'WR', 'TE'}, 2), ('K', {'K'}, 1)]:
    for x in topn(pos, n, used): used.add(x['id']); of.append({'slot': slot, 'id': x['id'], 'n': x['n'], 'pos': x['pos'], 'team': x['team'], 'opp': x['opp'], 'jogo': x['jogo'], 'st': x['st'], 'proj': x['proj'], 'valor': val(x), 'ult3': x['ult3'], 'snap': x['snap']})
sug_def = [{'slot': pos, 'id': x['id'], 'n': x['n'], 'pos': x['pos'], 'team': x['team'], 'opp': x['opp'], 'jogo': x['jogo'], 'st': x['st'], 'proj': x['proj'], 'valor': val(x), 'ult3': x['ult3'], 'snap': x['snap']} for x, pos in (best[2] if best else [])]
atual_ids = set(me['starters']) if me else set()
sug_ids = {x['id'] for x in of + sug_def}
atual_proj = round(sum(x['proj'] for x in lin), 1)
sug_proj = round(sum(x['proj'] for x in of + sug_def), 1)
entra = [x for x in of + sug_def if x['id'] not in atual_ids]
sai = [{'n': x['n'], 'proj': x['proj'], 'valor': val(x), 'motivo': ('bye' if x.get('jogo') == 'bye' else (x['st'] or '') if x['st'] and BAD.search(x['st'] or '') else 'sem projeção (provável fora)' if not x['proj'] else 'rende menos que quem entra')} for x in lin if x['id'] not in sug_ids]
# livres
rostered = set(p for r in R for p in (r['players'] or []))
grp = {'QB': {'QB'}, 'RB': {'RB'}, 'WR': {'WR'}, 'TE': {'TE'}, 'K': {'K'}, 'DL': {'DL', 'DE', 'DT'}, 'LB': {'LB'}, 'DB': {'DB', 'CB', 'S'}}
def g_of(pos):
    for g, ss in grp.items():
        if pos in ss: return g
    for part in str(pos).split('/'):
        for g, ss in grp.items():
            if part in ss: return g
    return None
# titulares machucados por time/posição de depth chart
holes = {}
for pid, p in P.items():
    if p.get('team') and p.get('depth_chart_order') == 1 and p.get('injury_status') and BAD.search(p['injury_status']):
        holes[(p['team'], p.get('depth_chart_position'))] = f"{p.get('first_name','')} {p.get('last_name','')}".strip() + f" ({p['injury_status']})"
nosso_pior = {}
for x in ativos:
    g = g_of(x['pos'])
    if not g: continue
    v = x['ult3'] if x['ult3'] is not None else (x['ppg'] or 0)
    if g not in nosso_pior or v < nosso_pior[g][1]: nosso_pior[g] = (x['n'], v)
livres = []
for pid, (pj, opp) in proj.items():
    p = P.get(pid) or {}
    if pid in rostered or not p.get('team') or not p.get('active', True): continue
    if p.get('injury_status') and BAD.search(p['injury_status']): continue
    g = g_of(p.get('position'))
    if not g: continue
    if pj < (5 if g == 'K' else 3): continue
    dco0 = p.get('depth_chart_order')
    if dco0 is None or dco0 > 3: continue
    u3 = ult(pid); ppg = (ST.get(pid) or {}).get('ppg')
    base = u3 if u3 is not None else (ppg or 0)
    sinal = []
    dcp, dco = p.get('depth_chart_position'), p.get('depth_chart_order')
    if dco == 1: sinal.append('titular no depth chart')
    h = holes.get((p.get('team'), dcp)) if dco and dco > 1 else None
    if h and dco == 2: sinal.append('herda vaga de ' + h)
    sn = snap(pid)
    if sn is not None and sn >= 60: sinal.append(f'{sn}% dos snaps')
    score = 0.4 * base + 0.45 * pj + 0.15 * (ppg or 0) + (3 if h and dco == 2 else 0) + (1.5 if (sn or 0) >= 60 else 0)
    livres.append({'id': pid, 'n': f"{p.get('first_name','')} {p.get('last_name','')}".strip(), 'g': g, 'pos': p.get('position'), 'team': p.get('team'), 'opp': opp,
                   'jogo': kick.get(p.get('team') or ''), 'proj': pj, 'ppg': ppg, 'ult3': u3, 'snap': sn, 'dc': f"{dcp or ''}{dco or ''}" or None,
                   'sinais': sinal, 'score': round(score, 2),
                   'vs': ({'n': nosso_pior[g][0], 'v': nosso_pior[g][1]} if g in nosso_pior else None)})
alvos = {}
for g in grp:
    pool = sorted([x for x in livres if x['g'] == g], key=lambda x: -x['score'])[:4]
    for x in pool: x['melhora'] = bool(x['vs'] and (x['ult3'] or x['ppg'] or 0) > (x['vs']['v'] or 0) + 1)
    alvos[g] = pool
# cortes
def multa_prox(x):
    anos = x.get('anos') or 1; sal = (x.get('sal') or [0])[0] or 0
    pct = {2: 40, 3: 60, 4: 80}.get(anos, 0)
    return pct, round(sal * pct / 100, 1)
cortes = []
for x in ativos:
    if x['pos'] in ('QB',): continue
    v = x['ult3'] if x['ult3'] is not None else (x['ppg'] or 0)
    pct, m = multa_prox(x)
    motivo = []
    if x['n'].lower() in excl: motivo.append('decisão do grupo (regra QB/K)')
    if (x['snap'] or 0) < 35 and x['snap'] is not None: motivo.append(f"só {x['snap']}% dos snaps")
    if v < 4 and (x['ult3'] is not None or x['ppg'] is not None): motivo.append(f"média recente {str(v).replace('.', ',')}")
    if x['onde'] == 'Titular' or x['id'] in sug_ids: continue
    if v >= 6 and x['n'].lower() not in excl: continue
    cortes.append({'n': x['n'], 'pos': x['pos'], 'team': x['team'], 'ult3': x['ult3'], 'ppg': x['ppg'], 'snap': x['snap'], 'sal': (x.get('sal') or [None])[0],
                   'anos': x.get('anos'), 'multa_pct': pct, 'multa_2027': m, 'motivo': motivo, 'v': v, 'prio': (x['n'].lower() in excl, -v - m * 3)})
cortes.sort(key=lambda c: c['prio'], reverse=True)
for c in cortes: c.pop('prio')

# cortes da liga (últimas 3 rodadas) que estão livres agora, por média de pontos
cortados = {}
for w in range(max(1, W - 2), W + 1):
    try: TX = get(f'https://api.sleeper.app/v1/league/{LG}/transactions/{w}', f'tx{w}.json') or []
    except Exception: TX = []
    for t in TX:
        if t.get('status') != 'complete': continue
        for pid, rid in (t.get('drops') or {}).items():
            if pid in rostered: continue
            quando = t.get('status_updated') or t.get('created') or 0
            if pid in cortados and cortados[pid]['ts'] >= quando: continue
            p = P.get(pid) or {}
            if not p.get('team') or p.get('position') in (None, 'DEF'): continue
            pj, opp = proj.get(pid, (None, None))
            ppg = (ST.get(pid) or {}).get('ppg'); gp = (ST.get(pid) or {}).get('gp')
            g = g_of(p.get('position'))
            u3 = ult(pid); base = u3 if u3 is not None else (ppg or 0)
            cortados[pid] = {'n': nm(pid), 'pos': p.get('position'), 'team': p.get('team'), 'opp': opp, 'jogo': kick.get(p.get('team') or ''),
                             'proj': pj, 'ppg': ppg, 'gp': gp, 'ult3': u3, 'snap': snap(pid), 'st': p.get('injury_status'),
                             'dc': f"{p.get('depth_chart_position') or ''}{p.get('depth_chart_order') or ''}" or None,
                             'por': rown.get(rid), 'nosso': rid == ME, 'ts': quando,
                             'quando': datetime.datetime.fromtimestamp(quando / 1000, BRT).strftime('%d/%m %Hh%M') if quando else None,
                             'melhora': bool(p.get('position') not in ('QB', 'K') and (pj or 0) >= 3 and g in nosso_pior and base > (nosso_pior[g][1] or 0) + 1 and not (p.get('injury_status') and BAD.search(p['injury_status'])))}
cortados = sorted(cortados.values(), key=lambda x: -(x['ppg'] or 0))[:30]
for x in cortados: x.pop('ts')

# regra 7.3.1: só 1 QB e 1 K titulares saudáveis no roster principal
regra_qbk = []
for posq in ('QB', 'K'):
    tit = [x for x in ativos if x['pos'] == posq and x.get('team') and (posq == 'K' or str(x.get('dc') or '').endswith(posq + '1')) and not (x.get('st') and BAD.search(x['st']))]
    if len(tit) > 1:
        regra_qbk.append({'tipo': 'regra', 'certeza': 'certo', 'texto': f"REGRA 7.3.1 — temos {len(tit)} {posq}s titulares saudáveis no elenco ({', '.join(x['n'] + ' ' + (x.get('team') or '') for x in tit)}). Só pode 1: cortar um já, senão é multa e infração."})
mercado = {'escalacao': {'formacao': best[1] if best else None, 'proj': sug_proj, 'proj_atual': atual_proj, 'ataque': of, 'defesa': sug_def,
                         'entra': [{'n': x['n'], 'slot': x['slot'], 'proj': x['proj'], 'valor': x['valor'], 'ult3': x['ult3'], 'snap': x['snap']} for x in entra], 'sai': sai,
                         'nota': plano.get('nota_escalacao')},
           'alvos': alvos, 'cortes': cortes[:6], 'cortados_liga': cortados, 'plano': regra_qbk + plano.get('avisos', []),
           'elenco_ocupado': len(ativos), 'elenco_max': 34}

def pos_sleeper(x):
    p = P.get(x['id'], {}); dc = (p.get('depth_chart_position') or '').upper(); pos = p.get('position')
    if pos == 'DL': return 'DT' if dc in ('DT', 'NT', 'LDT', 'RDT') else 'DE'
    if pos == 'DB': return 'S' if dc in ('FS', 'SS', 'S') else 'CB'
    return pos
advlin = []
if op:
    for x in lineup(op):
        advlin.append({k: x[k] for k in ('id', 'n', 'team', 'st', 'proj', 'opp', 'jogo', 'pts', 'slot')} | {'pos': pos_sleeper(x), 'fbb': False})
now = datetime.datetime.now(BRT)
data = {'atualizado': now.strftime('%d/%m/%Y %H:%M'), 'atualizado_iso': now.isoformat(timespec='minutes'), 'semana': W,
        'nos': {'nome': 'Poopy Fictioneers', 'pts': me['points'] if me else 0, 'proj': round(sum(x['proj'] for x in lin), 1), 'esperado': eme, 'lineup': lin},
        'adv': {'nome': rown.get(op['roster_id']) if op else '—', 'rid': op['roster_id'] if op else None, 'pts': op['points'] if op else 0,
                'proj': round(sum(proj.get(i, (0,))[0] for i in op['starters']), 1) if op else 0, 'esperado': eop, 'lineup': advlin},
        'chance': wp, 'chance_nota': 'Estimativa: projeção do Sleeper (ou pontos já feitos) com desvio de 40 pontos no placar.',
        'divpos': divpos, 'jogos': kick, 'elenco': ros, 'cap': cap, 'contagem': cont, 'fbb_atualizado': fbup,
        'classificacao': st, 'vagas': L['settings'].get('playoff_teams', 8), 'inicio_playoffs': L['settings'].get('playoff_week_start', 15),
        'calendario': cal(ME), 'mercado': mercado, 'adv_titulares': [nm(i) for i in op['starters']] if op else [], 'rival': {'rid': RIVAL, 'nome': rown.get(RIVAL), 'cal': cal(RIVAL)}}
json.dump(data, open(a.out, 'w'), ensure_ascii=False)
print('ok', W, data['nos']['esperado'], data['adv'], wp)
