import json, urllib.request
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as r: return json.load(r)
    except Exception as e: return {'error': str(e)}
B = 'https://site.api.espn.com/apis/site/v2/sports/soccer/'
for q in ['eng.1/scoreboard?dates=20261216-20261226&limit=200', 'eng.1/scoreboard?dates=20261216-20261226', 'eng.1/scoreboard?dates=20261219', 'eng.1/scoreboard', 'ger.1/scoreboard?dates=20261216-20261226', 'gre.1/scoreboard?dates=20261216-20261226']:
    d = get(B + q)
    ev = d.get('events', [])
    print(q, 'ERR ' + d['error'] if 'error' in d else '', len(ev), [(e['date'], e['name'], e['status']['type']['name']) for e in ev[:4]])
