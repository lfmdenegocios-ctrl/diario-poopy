# Busca notícias em feeds RSS confiáveis e publica no news.json só o que cita
# jogadores do nosso elenco, do adversário da semana ou livres do radar (Mercado).
# Uso: python3 -I news_rss.py data.json news.json
import urllib.parse, json, sys, re, html, datetime, urllib.request, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

DATA, NEWS = sys.argv[1], sys.argv[2]
FEEDS = [
    ('ESPN', 'https://www.espn.com/espn/rss/nfl/news'),
    ('RotoWire', 'https://www.rotowire.com/rss/news.php?sport=NFL'),
    ('CBS Sports', 'https://www.cbssports.com/rss/headlines/nfl/'),
    ('Yahoo Sports', 'https://sports.yahoo.com/nfl/rss/'),
    ('ProFootballTalk', 'https://www.nbcsports.com/profootballtalk.rss'),
    ('NFL.com', 'https://www.nfl.com/rss/rsslanding?searchString=home'),
]
BRT = datetime.timezone(datetime.timedelta(hours=-3))
d = json.load(open(DATA))
try: news = json.load(open(NEWS))
except Exception: news = []

alvo = {}
for x in d.get('elenco', []):
    alvo[x['n']] = ('nosso', f"Impacto: {x['n']} ({x.get('pos')}) está no nosso elenco — {x.get('onde','').lower()}.")
for g, lst in (d.get('mercado', {}).get('alvos') or {}).items():
    for x in lst:
        alvo.setdefault(x['n'], ('liga', f"Impacto: {x['n']} ({x.get('pos')}, {x.get('team')}) está livre na liga e aparece no radar do Mercado."))
for nome in d.get('adv_titulares', []):
    alvo.setdefault(nome, ('liga', f"Impacto: {nome} é titular do {d.get('adv', {}).get('nome')}, nosso adversário da semana."))

def clean(t):
    t = html.unescape(re.sub(r'<[^>]+>', ' ', t or ''))
    return re.sub(r'\s+', ' ', t).strip()

def first_sentence(t, n=170):
    t = clean(t)
    m = re.match(r'(.{40,}?[.!?])\s', t + ' ')
    s = m.group(1) if m else t
    return (s[:n].rsplit(' ', 1)[0] + '…') if len(s) > n else s

def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (DiarioPF RSS reader)'})
    return urllib.request.urlopen(req, timeout=25).read()


# ---- tradução para português (Google Translate gratuito; se falhar, fica em inglês) ----
TIMES = ['Cardinals','Falcons','Ravens','Bills','Panthers','Bears','Bengals','Browns','Cowboys','Broncos','Lions','Packers','Texans','Colts','Jaguars','Chiefs','Raiders','Chargers','Rams','Dolphins','Vikings','Patriots','Saints','Giants','Jets','Eagles','Steelers','49ers','Niners','Seahawks','Buccaneers','Bucs','Titans','Commanders']
TERMOS = ['tight ends','wide receivers','running backs','quarterbacks','linebackers','cornerbacks','safeties','edge rushers','defensive ends','defensive tackles','kickers','tight end','wide receiver','running back','quarterback','linebacker','cornerback','safety','edge rusher','defensive end','defensive tackle','kicker','practice squad','injured reserve','Thursday Night Football','Sunday Night Football','Monday Night Football','TNF','SNF','MNF','Pro Bowl','All-Pro','snap','snaps','IR','PUP']
CORRIGE = [(r'\bfinal apertado\b', 'tight end'), (r'\bextremidade apertada\b', 'tight end'), (r'\bcostas correndo\b', 'running back'), (r'\bzagueiros\b', 'quarterbacks'), (r'\bzagueiro\b', 'quarterback'), (r'\bchutador\b', 'kicker')]
def traduz(txt, nomes=()):
    if not txt: return txt
    prot = {}
    def guarda(m):
        k = f'QX{len(prot)}Z'; prot[k] = m.group(0); return k
    t = txt
    for n in sorted(set(nomes) | set(TIMES) | set(TERMOS), key=len, reverse=True):
        t = re.sub(r'\b' + re.escape(n) + r'\b', guarda, t)
    try:
        q = urllib.parse.quote(t)
        raw = fetch(f'https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=pt&dt=t&q={q}')
        out = ''.join(seg[0] for seg in json.loads(raw)[0] if seg and seg[0])
    except Exception:
        return txt
    for k, v in prot.items(): out = re.sub(re.escape(k), v, out, flags=re.I)
    if re.search(r'QX\d+Z', out, re.I): return txt
    for a, b in CORRIGE: out = re.sub(a, b, out, flags=re.I)
    return out
novas = []
seen = {n.get('url') for n in news}
def recente(jog, dt):
    for n in news + novas:
        if n.get('jogador') == jog:
            try:
                if abs((datetime.datetime.fromisoformat(n['ts']) - dt).total_seconds()) < 18 * 3600: return True
            except Exception: pass
    return False
status = []
for fonte, url in FEEDS:
    try:
        root = ET.fromstring(fetch(url))
    except Exception as e:
        status.append(f'{fonte}: falhou ({type(e).__name__})'); continue
    items = root.iter('item')
    k = 0
    for it in items:
        k += 1
        tit = clean(it.findtext('title'))
        link = (it.findtext('link') or '').strip()
        desc = it.findtext('description') or ''
        pub = it.findtext('pubDate')
        if not tit or not link or link in seen: continue
        try: dt = parsedate_to_datetime(pub).astimezone(BRT)
        except Exception: dt = None
        if dt and (datetime.datetime.now(BRT) - dt).days > 3: continue
        texto_busca = f'{tit} {clean(desc)}'
        hit = next((n for n in alvo if re.search(r'\b' + re.escape(n) + r'\b', texto_busca, re.I)), None)
        if not hit: continue
        if recente(hit, dt or datetime.datetime.now(BRT)): continue
        tag, impacto = alvo[hit]
        resumo = first_sentence(desc) if clean(desc) and clean(desc) != tit else ''
        tit_en, resumo_en = tit, resumo
        tit = traduz(tit, alvo.keys()); resumo = traduz(resumo, alvo.keys())
        novas.append({'id': (dt or datetime.datetime.now(BRT)).strftime('%Y-%m-%d') + '-' + re.sub(r'\W+', '-', hit.lower())[:30],
                      'tag': tag, 'titulo': tit, 'texto': (resumo + ' ' if resumo else '') + impacto,
                      'quando': dt.strftime('%d/%m/%Y %H:%M') if dt else 'hora não informada na fonte',
                      'ts': dt.isoformat(timespec='minutes') if dt else datetime.datetime.now(BRT).isoformat(timespec='minutes'),
                      'fonte': fonte, 'url': link, 'auto': True, 'jogador': hit, 'titulo_en': tit_en, 'pt': tit != tit_en})
        seen.add(link)
    status.append(f'{fonte}: ok ({k} itens)')

k2 = 0
for n in news:
    if n.get('auto') and 'titulo_en' not in n and k2 < 20:
        k2 += 1; en = n['titulo']; pt = traduz(en, alvo.keys())
        if pt == en: continue
        n['titulo_en'] = en; n['titulo'] = pt; n['pt'] = True
        partes = n.get('texto', '').split(' Impacto:', 1)
        if len(partes) == 2 and partes[0].strip(): n['texto'] = traduz(partes[0].strip(), alvo.keys()) + ' Impacto:' + partes[1]
news = sorted(novas + news, key=lambda n: n.get('ts', ''), reverse=True)[:60]
json.dump(news, open(NEWS, 'w'), ensure_ascii=False, indent=0)
print('novas:', len(novas)); print(' | '.join(status))
