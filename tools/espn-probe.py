# Standings / rankings feeds on ESPN.
import json, urllib.request
UA = {'User-Agent': 'Mozilla/5.0'}
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r: return json.load(r)
    except Exception as e: return {'error': str(e)}
for path in ['basketball/nba', 'football/nfl', 'hockey/nhl']:
    d = get('https://site.api.espn.com/apis/v2/sports/' + path + '/standings')
    if 'error' in d: print(path, 'ERR', d['error']); continue
    print('==', path, 'top keys', list(d.keys()))
    for ch in d.get('children', [])[:2]:
        print('  group', ch.get('name'), ch.get('abbreviation'), 'sub-children', [c.get('name') for c in ch.get('children', [])])
        st = ch.get('standings') or (ch.get('children') or [{}])[0].get('standings') or {}
        es = st.get('entries', [])
        print('  entries', len(es))
        if es:
            e = es[0]
            print('  team', e['team'].get('displayName'), e['team'].get('abbreviation'))
            print('  stats', [(s.get('name'), s.get('abbreviation'), s.get('displayValue')) for s in e.get('stats', [])])
for u in ['https://site.api.espn.com/apis/site/v2/sports/mma/ufc/rankings',
          'https://sports.core.api.espn.com/v2/sports/mma/leagues/ufc/rankings',
          'https://site.web.api.espn.com/apis/site/v2/sports/mma/ufc/rankings']:
    d = get(u)
    print('== UFC', u, json.dumps(d)[:600])
    if 'items' in d and d['items']:
        r = get(d['items'][0]['$ref'])
        print('   first item', json.dumps(r)[:1500])
    if 'rankings' in d and d['rankings']:
        r = d['rankings'][0]
        print('   first ranking', json.dumps(r)[:1500])
# UFC fights: card, results, odds
B = 'https://site.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard'
d = get(B)
print('== UFC scoreboard keys', list(d.keys()), 'events', len(d.get('events', [])))
for e in d.get('events', [])[:1]:
    print(' event', e.get('id'), e.get('name'), e.get('date'), 'comps', len(e.get('competitions', [])))
    for c in e['competitions'][:3]:
        print('  bout', c.get('id'), c.get('date'), c.get('type'), json.dumps(c.get('status'))[:150])
        for x in c['competitors']:
            print('    ', x.get('id'), x.get('athlete', {}).get('displayName'), x.get('winner'), json.dumps(x.get('records'))[:120])
        print('    odds', json.dumps(c.get('odds'))[:300])
        o = get(f"https://sports.core.api.espn.com/v2/sports/mma/leagues/ufc/events/{e['id']}/competitions/{c['id']}/odds")
        print('    core odds', json.dumps(o)[:900])
d = get(B + '?dates=20261101-20261215')
print('== UFC range', 'error' in d, len(d.get('events', [])))
d = get(B + '?dates=20261206')
print('== UFC 6 Dec', [(e.get('name'), len(e.get('competitions', []))) for e in d.get('events', [])])
for e in d.get('events', [])[:1]:
    c = e['competitions'][0]
    print('   ', json.dumps(c)[:1500])
d = get('https://site.api.espn.com/apis/site/v2/sports/mma/ufc/calendar')
print('== calendar', json.dumps(d)[:400])
d = get('https://sports.core.api.espn.com/v2/sports/mma/leagues/ufc/calendar/ondays')
print('== core calendar', json.dumps(d)[:600])
