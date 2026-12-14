# Odds available on ESPN for upcoming games (scoreboard + game summary 'pickcenter').
import json, urllib.request, datetime
UA = {'User-Agent': 'Mozilla/5.0'}
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r: return json.load(r)
    except Exception as e: return {'error': str(e)}
t = datetime.date.today(); f = lambda n: (t + datetime.timedelta(days=n)).strftime('%Y%m%d')
B = 'https://site.api.espn.com/apis/site/v2/sports/'
for path, day in [('basketball/nba', 1), ('hockey/nhl', 1), ('football/nfl', 0), ('mma/ufc', None), ('cricket/8044', None)]:
    d = get(B + path + '/scoreboard' + (f'?dates={f(day)}' if day is not None else ''))
    ev = [e for e in d.get('events', []) if e.get('status', {}).get('type', {}).get('state') == 'pre']
    print(f'== {path}: {len(ev)} upcoming')
    if not ev: continue
    e = ev[0]; c = e['competitions'][0]
    print('   scoreboard odds:', json.dumps(c.get('odds'))[:300])
    s = get(B + path + '/summary?event=' + e['id'])
    if 'error' in s: print('   summary ERR', s['error'][:50]); continue
    pc = s.get('pickcenter') or []
    for p in pc[:2]:
        print('   pickcenter:', json.dumps({k: p.get(k) for k in ['provider', 'details', 'overUnder', 'spread', 'overOdds', 'underOdds']})[:200],
              '| home ml', (p.get('homeTeamOdds') or {}).get('moneyLine'), 'away ml', (p.get('awayTeamOdds') or {}).get('moneyLine'))
    if path == 'mma/ufc':
        for comp in e['competitions'][:3]:
            print('   bout:', ' v '.join(x.get('athlete', {}).get('displayName', '?') for x in comp['competitors']), json.dumps(comp.get('odds'))[:200])
    print('   summary keys:', list(s.keys())[:20])
