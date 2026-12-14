# What free data does ESPN have for each sport? (fixtures, results, odds) - prints a short summary.
import json, urllib.request, datetime
UA = {'User-Agent': 'Mozilla/5.0'}
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r: return json.load(r)
    except Exception as e: return {'error': str(e)}
t = datetime.date.today(); f = lambda n: (t + datetime.timedelta(days=n)).strftime('%Y%m%d')
B = 'https://site.api.espn.com/apis/site/v2/sports/'
def desc(e):
    c = e['competitions'][0]
    names = ' v '.join((x.get('team') or x.get('athlete') or {}).get('displayName', '?') + ('(' + str(x.get('score')) + ')' if x.get('score') not in (None, '') else '') for x in c['competitors'])
    o = (c.get('odds') or [{}])[0]
    odds = {k: o.get(k) for k in ['details', 'overUnder', 'spread'] if o.get(k) is not None}
    if o.get('homeTeamOdds'): odds['ml'] = (o['homeTeamOdds'].get('moneyLine'), o.get('awayTeamOdds', {}).get('moneyLine'))
    if o.get('provider'): odds['by'] = o['provider'].get('name')
    return f"{e.get('date','')[:16]} {e['status']['type']['name'][:14]:14} {names[:60]} {json.dumps(odds)[:160]}"
for path in ['basketball/nba', 'football/nfl', 'hockey/nhl', 'mma/ufc', 'rugby-league/3', 'rugby/242041', 'rugby/164205', 'cricket/8044', 'basketball/nbl', 'soccer/eng.1']:
    d = get(B + path + '/scoreboard')
    lg = (d.get('leagues') or [{}])[0]
    print(f"== {path}: {lg.get('name','?')} | season {lg.get('season',{}).get('year')} {lg.get('season',{}).get('type',{}).get('name','')} | events {len(d.get('events',[]))}")
    for e in d.get('events', [])[:3]: print('   ', desc(e))
    for q in [f(1), f(-3), f(-3) + '-' + f(-1)]:
        x = get(B + path + '/scoreboard?dates=' + q)
        print(f"    dates={q}: " + ('ERR ' + x['error'][:40] if 'error' in x else f"{len(x.get('events',[]))} events"))
# a team's full schedule (history) - for ratings
x = get(B + 'basketball/nba/teams/13/schedule')
print('nba team schedule:', 'ERR' if 'error' in x else len(x.get('events', [])), 'events')
x = get('https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/events?dates=' + f(-30) + '-' + f(-1) + '&limit=1000')
print('core api range:', 'ERR ' + x['error'][:40] if 'error' in x else x.get('count'))
