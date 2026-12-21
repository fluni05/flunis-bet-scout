import json, urllib.request
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as r: return json.load(r)
    except Exception as e: return {'error': str(e)}
for lg in ['esp.1', 'esp.copa_del_rey', 'esp.2']:
    for d in ['20261220', '20261221']:
        sb = get(f'https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/scoreboard?dates={d}')
        for e in sb.get('events', []):
            if 'Madrid' in e['name'] or 'Deportivo' in e['name'] or 'Coru' in e['name']:
                c = e['competitions'][0]
                print(lg, d, e['id'], e['name'], e['date'], e['status']['type']['name'], [(x['team']['displayName'], x.get('score')) for x in c['competitors']])
                s = get(f'https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/summary?event=' + e['id'])
                print('  header comp', json.dumps(s.get('header', {}).get('competitions', [{}])[0].get('competitors', [{}])[0].get('linescores'))[:300])
