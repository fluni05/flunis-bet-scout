import urllib.request
t = urllib.request.urlopen(urllib.request.Request('https://flunis-bet-scout.pages.dev/', headers={'User-Agent': 'Mozilla/5.0'}), timeout=30).read().decode()
print('NEW BOOT' if 'DOMParser' in t else 'OLD BOOT', len(t))
