# What free data does ESPN have for each sport? (fixtures, results, odds) - prints a short summary.
import json, urllib.request, datetime
UA = {'User-Agent': 'Mozilla/5.0'}
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r: return json.load(r)
    except Exception as e: return {'error': str(e)}
today = datetime.date.today()
rng = lambda a, b: (today + datetime.timedelta(days=a)).strftime('%Y%m%d') + '-' + (today + datetime.timedelta(days=b)).strftime('%Y%m%d')
B = 'https://site.api.espn.com/apis/site/v2/sports/'
for path in ['soccer/eng.1', 'basketball/nba', 'football/nfl', 'hockey/nhl', 'mma/ufc', 'rugby-league/3', 'rugby/242041', 'rugby/164205', 'rugby/267979', 'cricket/8044', 'basketball/nbl', 'australian-football/afl', 'baseball/mlb', 'tennis/atp', 'soccer/aus.1']:
    for label, dates in [('next 7d', rng(0, 7)), ('past 30d', rng(-30, -1))]:
        d = get(B + path + '/scoreboard?dates=' + dates)
        if 'error' in d:
            d = get(B + path + '/scoreboard?limit=100&dates=' + dates)
        if 'error' in d:
            d2 = get(B + path + '/scoreboard')
            print(path, label, 'ERROR', d['error'][:60], '| plain scoreboard:', 'ok events=' + str(len(d2.get('events', []))) if 'error' not in d2 else d2['error'][:40]); continue
        ev = d.get('events', [])
        lg = (d.get('leagues') or [{}])[0].get('name', '?')
        odds = [e for e in ev if (e.get('competitions') or [{}])[0].get('odds')]
        ex = ''
        if odds:
            o = odds[0]['competitions'][0]['odds'][0]
            ex = json.dumps({k: o.get(k) for k in ['provider', 'details', 'overUnder', 'spread', 'homeTeamOdds', 'awayTeamOdds', 'moneyline'] if k in o})[:400]
        names = ''
        if ev:
            c = ev[0]['competitions'][0]['competitors']
            names = ' v '.join((x.get('team') or x.get('athlete') or {}).get('displayName', '?') for x in c) + ' ' + ev[0].get('date', '')
        print(f'{path:24} {lg[:28]:28} {label:9} events={len(ev):4} with_odds={len(odds):4} | {names[:70]}')
        if ex and label == 'next 7d': print('    odds example:', ex)
