#!/usr/bin/env python3
"""Puts the Bet Scout website live on Cloudflare - run by the 'Website deploy' GitHub workflow, no PC needed.

Needs: CF_API_TOKEN (Workers Scripts, Workers KV, D1, Account Settings read; Zone DNS + Workers Routes for a domain),
RESEND_API_KEY (optional until emails are set up), GITHUB_REPOSITORY. Reads site/domain.txt (optional).
Steps: database + tables, worker upload with its settings, workers.dev address, own domain + Resend email
records when a domain is set. Writes site/site.json (address the cloud brain talks to)."""
import hashlib, json, os, sys, urllib.error, urllib.request, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
CF = os.environ.get('CF_BASE', 'https://api.cloudflare.com/client/v4')
RS = os.environ.get('RESEND_BASE', 'https://api.resend.com')
TOKEN = os.environ.get('CF_API_TOKEN', '').strip()
RESEND = os.environ.get('RESEND_API_KEY', '').strip()
REPO = os.environ.get('GITHUB_REPOSITORY', 'fluni05/flunis-bet-scout')
NAME = 'bet-scout'


def call(method, url, body=None, headers=None, raw=None):
    h = {'authorization': 'Bearer ' + (RESEND if url.startswith(RS) else TOKEN), **(headers or {})}
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        h['content-type'] = 'application/json'
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b'{}')
        except Exception:
            return e.code, {}


def cf(method, path, body=None, **kw):
    st, j = call(method, CF + path, body, **kw)
    if not j.get('success', st < 300):
        raise SystemExit(f'Cloudflare {method} {path}: {st} {json.dumps(j.get("errors", j))[:400]}')
    return j.get('result')


def main():
    if not TOKEN:
        print('No CF_API_TOKEN secret yet - add it in the repo settings (Secrets and variables > Actions). Nothing deployed.')
        return
    acc = cf('GET', '/accounts')[0]['id']
    sub = cf('GET', f'/accounts/{acc}/workers/subdomain')['subdomain']
    print('account ok, workers.dev subdomain:', sub)

    # database + tables
    dbs = cf('GET', f'/accounts/{acc}/d1/database?name={NAME}') or []
    db = next((d['uuid'] for d in dbs if d['name'] == NAME), None) or cf('POST', f'/accounts/{acc}/d1/database', {'name': NAME})['uuid']
    sql = open(os.path.join(HERE, 'schema.sql')).read()
    stmts = [s.strip() for s in '\n'.join(l for l in sql.splitlines() if not l.strip().startswith('--')).split(';') if s.strip()]
    for s in stmts:
        cf('POST', f'/accounts/{acc}/d1/database/{db}/query', {'sql': s})
    print('database ok:', len(stmts), 'statements')

    # the old website's KV (its PIN unlocks the first account)
    kvs = cf('GET', f'/accounts/{acc}/storage/kv/namespaces?per_page=100') or []
    oldkv = next((k['id'] for k in kvs if k['title'] == 'flunis-bet-scout-web'), None)

    # own domain + email records
    domain = ''
    p = os.path.join(HERE, 'domain.txt')
    if os.path.exists(p):
        domain = open(p).read().strip().lower().removeprefix('https://').removeprefix('www.').strip('/')
    zone = None
    if domain:
        zs = cf('GET', f'/zones?name={domain}') or []
        zone = zs[0] if zs else None
        if not zone:
            print(f'domain {domain}: not in this Cloudflare account yet (add the site in Cloudflare first)')
        elif zone.get('status') != 'active':
            print(f'domain {domain}: waiting for the nameservers to switch to Cloudflare (status {zone.get("status")})')
    zone_ok = bool(zone and zone.get('status') == 'active')
    app_url = f'https://{domain}' if zone_ok else f'https://{NAME}.{sub}.workers.dev'
    from_addr = "Fluni's Bet Scout <onboarding@resend.dev>"
    if zone_ok and RESEND:
        from_addr = setup_email(zone, domain) or from_addr
    print('address:', app_url, '| emails from:', from_addr)

    # the worker
    bindings = [{'type': 'd1', 'name': 'DB', 'id': db},
                {'type': 'secret_text', 'name': 'BRAIN_KEY', 'text': hashlib.sha256((TOKEN + ':bet-scout-brain').encode()).hexdigest()},
                {'type': 'plain_text', 'name': 'APP_URL', 'text': app_url},
                {'type': 'plain_text', 'name': 'FROM_EMAIL', 'text': from_addr},
                {'type': 'plain_text', 'name': 'REPO', 'text': REPO}]
    if RESEND:
        bindings.append({'type': 'secret_text', 'name': 'RESEND_API_KEY', 'text': RESEND})
    if oldkv:
        bindings.append({'type': 'kv_namespace', 'name': 'OLDKV', 'namespace_id': oldkv})
    meta = {'main_module': 'worker.js', 'compatibility_date': '2024-11-01', 'bindings': bindings}
    code = open(os.path.join(HERE, 'dist', 'worker.js'), 'rb').read()
    b = uuid.uuid4().hex
    body = (f'--{b}\r\nContent-Disposition: form-data; name="metadata"\r\nContent-Type: application/json\r\n\r\n{json.dumps(meta)}\r\n'
            f'--{b}\r\nContent-Disposition: form-data; name="worker.js"; filename="worker.js"\r\nContent-Type: application/javascript+module\r\n\r\n').encode() + code + f'\r\n--{b}--\r\n'.encode()
    cf('PUT', f'/accounts/{acc}/workers/scripts/{NAME}', raw=body, headers={'content-type': f'multipart/form-data; boundary={b}'})
    cf('POST', f'/accounts/{acc}/workers/scripts/{NAME}/subdomain', {'enabled': True, 'previews_enabled': False})
    print('worker uploaded')
    if zone_ok:
        cf('PUT', f'/accounts/{acc}/workers/domains', {'environment': 'production', 'hostname': domain, 'service': NAME, 'zone_id': zone['id']})
        print('domain attached:', domain)

    out = {'url': app_url, 'workers_dev': f'https://{NAME}.{sub}.workers.dev', 'from': from_addr, 'domain': domain if zone_ok else ''}
    old = open(os.path.join(HERE, 'site.json')).read() if os.path.exists(os.path.join(HERE, 'site.json')) else ''
    new = json.dumps(out, indent=2) + '\n'
    if old != new:
        open(os.path.join(HERE, 'site.json'), 'w').write(new)
        print('site.json updated')


def setup_email(zone, domain):
    """Adds the domain to Resend, puts its records in Cloudflare DNS, asks Resend to check. Returns the from
    address once Resend has verified the domain (until then emails use Resend's test address)."""
    st, j = call('GET', RS + '/domains')
    if st >= 300:
        print('resend: cannot list domains', st, j)
        return None
    d = next((x for x in j.get('data', []) if x.get('name') == domain), None)
    if not d:
        st, d = call('POST', RS + '/domains', {'name': domain})
        if st >= 300:
            print('resend: cannot add domain', st, d)
            return None
    st, d = call('GET', RS + f'/domains/{d["id"]}')
    if d.get('status') == 'verified':
        return f"Fluni's Bet Scout <scout@{domain}>"
    existing = cf('GET', f'/zones/{zone["id"]}/dns_records?per_page=200') or []
    have = {(r['type'], r['name'].lower(), r['content'].strip('"')) for r in existing}
    for r in d.get('records', []):
        name = r['name'] if r['name'].endswith(domain) else f'{r["name"]}.{domain}'
        key = (r['type'], name.lower(), r['value'].strip('"'))
        if key in have:
            continue
        rec = {'type': r['type'], 'name': name, 'content': r['value'], 'ttl': 1}
        if r['type'] == 'MX':
            rec['priority'] = int(r.get('priority') or 10)
        cf('POST', f'/zones/{zone["id"]}/dns_records', rec)
        print('dns record added:', r['type'], name)
    call('POST', RS + f'/domains/{d["id"]}/verify', {})
    print('resend: domain status', d.get('status'), '- asked Resend to check again')
    return None


if __name__ == '__main__':
    main()
