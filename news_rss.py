# Busca notícias em feeds RSS confiáveis e publica no news.json só o que cita
# jogadores do nosso elenco, do adversário da semana ou livres do radar (Mercado).
# Uso: python3 -I news_rss.py data.json news.json
import json, sys, re, html, datetime, urllib.request, xml.etree.ElementTree as ET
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
        novas.append({'id': (dt or datetime.datetime.now(BRT)).strftime('%Y-%m-%d') + '-' + re.sub(r'\W+', '-', hit.lower())[:30],
                      'tag': tag, 'titulo': tit, 'texto': (resumo + ' ' if resumo else '') + impacto,
                      'quando': dt.strftime('%d/%m/%Y %H:%M') if dt else 'hora não informada na fonte',
                      'ts': dt.isoformat(timespec='minutes') if dt else datetime.datetime.now(BRT).isoformat(timespec='minutes'),
                      'fonte': fonte, 'url': link, 'auto': True, 'jogador': hit})
        seen.add(link)
    status.append(f'{fonte}: ok ({k} itens)')

news = sorted(novas + news, key=lambda n: n.get('ts', ''), reverse=True)[:60]
json.dump(news, open(NEWS, 'w'), ensure_ascii=False, indent=0)
print('novas:', len(novas)); print(' | '.join(status))
