# UFC: free odds page + how much fight history ESPN gives
import json, urllib.request, re
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36'}
def raw(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r: return r.status, r.read().decode('utf-8', 'replace')
    except Exception as e: return 0, str(e)
for u in ['https://www.bestfightodds.com/robots.txt', 'https://www.bestfightodds.com/']:
    st, t = raw(u)
    print('==', u, st, len(t))
    if 'robots' in u: print(t[:600]); continue
    names = re.findall(r'<span class="t-b-fcc">([^<]+)</span>', t)[:10]
    print(' names', names)
    i = t.find('<table class="odds-table')
    print(' table snippet', re.sub(r'\s+', ' ', t[i:i+3000]))
    print(' events', re.findall(r'<a href="(/events/[^"]+)"', t)[:6])
B = 'https://site.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard?dates='
n = 0
for y in ['2024', '2025', '2026']:
    for a, b in [('0101', '0630'), ('0701', '1231')]:
        st, t = raw(B + y + a + '-' + y + b)
        try:
            d = json.loads(t); ev = d.get('events', [])
            fights = sum(len(e.get('competitions', [])) for e in ev)
            done = sum(1 for e in ev for c in e.get('competitions', []) if any(x.get('winner') for x in c['competitors']))
            print(y, a, 'events', len(ev), 'fights', fights, 'with winner', done)
        except Exception as e: print(y, a, 'ERR', st, t[:100])
