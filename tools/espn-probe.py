# UFC odds page structure on bestfightodds
import urllib.request, re
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36'}
def raw(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r: return r.read().decode('utf-8', 'replace')
t = raw('https://www.bestfightodds.com/')
ev = re.findall(r'href="(/events/ufc[^"]+)"', t)
print('ufc events on front page', ev[:6])
i = t.find(ev[0]) if ev else 0
print('FRONT around ufc event:', re.sub(r'\s+', ' ', t[i-300:i+200]))
u = 'https://www.bestfightodds.com' + ev[0]
e = raw(u); print('== event page', u, len(e))
print(' title', re.findall(r'<title>([^<]+)', e))
print(' date', re.findall(r'class="table-header-date">([^<]+)', e)[:3])
tabs = [m.start() for m in re.finditer(r'<table class="odds-table', e)]
print(' tables', len(tabs))
for k in tabs[:2]:
    print(' ---- TABLE', re.sub(r'\s+', ' ', e[k:k+3500]))
print(' books header', re.findall(r'<a href="/out/\d+"[^>]*>([^<]*)</a>', e)[:20])
print(' th headers', re.sub(r'\s+', ' ', e[tabs[1]:tabs[1]+200]) if len(tabs) > 1 else '')
