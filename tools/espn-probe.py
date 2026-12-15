import urllib.request, re
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36'}
def raw(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r: return r.read().decode('utf-8', 'replace')
e = raw('https://www.bestfightodds.com/events/ufc-vegas-125-4477')
k = [m.start() for m in re.finditer(r'<table class="odds-table', e)][1]
th = re.findall(r'<th scope="col" data-b="(\d+)"><a [^>]*>([^<]+)</a>', e[k:e.find('</thead>', k)])
print('books', th)
b = e.find('<tbody>', k)
print(re.sub(r'\s+', ' ', e[b:b+3000]))
# the front page: are UFC events and their dates listed in a parseable way?
t = raw('https://www.bestfightodds.com/')
for m in re.finditer(r'<a href="(/events/[^"]+)"><h1>([^<]+)</h1></a><span class="table-header-date">([^<]+)</span>', t):
    print('EV', m.groups())
