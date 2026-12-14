// Bet Scout website: the page, accounts (email + password, email checks, password resets, invite codes),
// each person's own bets and settings, and the emails. Runs on Cloudflare Workers with a D1 database.
// The cloud brain (GitHub Actions) sends the shared picks/fixtures here and settles everyone's bets.
//
// Bindings: DB (D1), OLDKV (old website KV - holds the old PIN, used as the first account's invite code),
// RESEND_API_KEY, BRAIN_KEY (secrets), APP_URL, FROM_EMAIL, REPO (plain), TEST_MODE (local tests only).

const PAGE = __PAGE__;
const LOGO = __LOGO__;

const SESSION_DAYS = 30;
const enc = new TextEncoder();
const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('');
const sha = async (s) => hex(await crypto.subtle.digest('SHA-256', enc.encode(s)));
const rand = (n = 32) => hex(crypto.getRandomValues(new Uint8Array(n)));
const nowS = () => Math.floor(Date.now() / 1000);
const iso = () => new Date().toISOString();
const NOSTORE = {'cache-control': 'no-store'};
const json = (v, s = 200, h = {}) => new Response(JSON.stringify(v), {status: s, headers: {'content-type': 'application/json', ...NOSTORE, ...h}});
const bad = (msg, s = 400) => json({ok: false, error: msg}, s);
const escH = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const okEmail = (e) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(e) && e.length <= 200;

async function hashPassword(pw, salt) {
  const key = await crypto.subtle.importKey('raw', enc.encode(pw), 'PBKDF2', false, ['deriveBits']);
  return hex(await crypto.subtle.deriveBits({name: 'PBKDF2', hash: 'SHA-256', salt: enc.encode(salt), iterations: 100000}, key, 256));
}
function sameStr(a, b) { // constant-time compare
  if (a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}
function cookie(req, name) {
  const m = (req.headers.get('cookie') || '').match(new RegExp('(?:^|;\\s*)' + name + '=([^;]+)'));
  return m ? m[1] : '';
}
const sessionCookie = (tok, maxAge) => `bs=${tok}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${maxAge}`;

// ---------------------------------------------------------------- small database helpers
const one = (env, sql, ...a) => env.DB.prepare(sql).bind(...a).first();
const all = async (env, sql, ...a) => (await env.DB.prepare(sql).bind(...a).all()).results || [];
const run = (env, sql, ...a) => env.DB.prepare(sql).bind(...a).run();
async function kvGet(env, k) { const r = await one(env, 'SELECT v FROM kv WHERE k = ?', k); return r ? r.v : null; }
const kvPut = (env, k, v) => run(env, 'INSERT INTO kv (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v', k, v);

// limit how often something can be tried (login, sign-up, emails) - true when allowed
async function allow(env, key, max, windowS) {
  const t = nowS();
  const r = await one(env, 'SELECT n, since FROM attempts WHERE k = ?', key);
  if (!r || t - r.since > windowS) { await run(env, 'INSERT INTO attempts (k, n, since) VALUES (?, 1, ?) ON CONFLICT(k) DO UPDATE SET n = 1, since = excluded.since', key, t); return true; }
  if (r.n >= max) return false;
  await run(env, 'UPDATE attempts SET n = n + 1 WHERE k = ?', key);
  return true;
}

// ---------------------------------------------------------------- shared pick settings
const CONFIG_DEFAULT = {min_odds: 1.5, max_odds: 1.9, window_hours: 24, notify_hour: 18};
async function getConfig(env) {
  const raw = await kvGet(env, 'config');
  if (raw) return JSON.parse(raw);
  let cfg = {...CONFIG_DEFAULT};
  try { // start from the old app's settings
    const r = await fetch('https://raw.githubusercontent.com/' + env.REPO + '/main/data/config.json');
    if (r.ok) { const c = await r.json(); for (const k of Object.keys(CONFIG_DEFAULT)) if (typeof c[k] === 'number') cfg[k] = c[k]; cfg.bankroll = c.bankroll; cfg.unit_pct = c.unit_pct; }
  } catch (e) {}
  await kvPut(env, 'config', JSON.stringify(cfg));
  return cfg;
}
const putConfig = (env, cfg) => kvPut(env, 'config', JSON.stringify(cfg));

// ---------------------------------------------------------------- email
function emailHTML(text, link, linkText) {
  const body = escH(text).replace(/\n/g, '<br>');
  const btn = link ? `<p style="margin:22px 0"><a href="${escH(link)}" style="background:#22c55e;color:#06130a;padding:11px 18px;border-radius:8px;text-decoration:none;font-weight:600">${escH(linkText)}</a></p><p style="color:#888;font-size:12px">Or open: ${escH(link)}</p>` : '';
  return `<div style="font-family:system-ui,-apple-system,sans-serif;font-size:15px;line-height:1.5;color:#111;max-width:520px">${body}${btn}<p style="color:#999;font-size:12px;margin-top:24px">Fluni's Bet Scout</p></div>`;
}
async function sendEmail(env, to, subject, text, link, linkText) {
  const full = link ? text + '\n\n' + linkText + ': ' + link : text;
  if (env.TEST_MODE) { await run(env, 'INSERT INTO outbox (to_addr, subject, body, at) VALUES (?, ?, ?, ?)', to, subject, full, iso()); return true; }
  if (!env.RESEND_API_KEY) return false;
  const r = await fetch('https://api.resend.com/emails', {method: 'POST', headers: {authorization: 'Bearer ' + env.RESEND_API_KEY, 'content-type': 'application/json'},
    body: JSON.stringify({from: env.FROM_EMAIL || "Fluni's Bet Scout <onboarding@resend.dev>", to: [to], subject, text: full, html: emailHTML(text, link, linkText)})});
  if (!r.ok) console.log('resend', r.status, await r.text());
  return r.ok;
}
async function emailLink(env, user, kind) {
  const tok = rand(24), ttl = kind === 'verify' ? 3 * 86400 : 3600;
  await run(env, 'DELETE FROM tokens WHERE user_id = ? AND kind = ?', user.id, kind);
  await run(env, 'INSERT INTO tokens (token_hash, user_id, kind, expires) VALUES (?, ?, ?, ?)', await sha(tok), user.id, kind, nowS() + ttl);
  const base = env.APP_URL || '';
  if (kind === 'verify') {
    return sendEmail(env, user.email, 'Confirm your email - Bet Scout', `Hi ${user.name || 'there'},\n\nTap the button to confirm your email and finish making your Bet Scout account.`, base + '/verify?t=' + tok, 'Confirm email');
  }
  return sendEmail(env, user.email, 'Reset your password - Bet Scout', `Hi ${user.name || 'there'},\n\nSomeone (hopefully you) asked to reset your Bet Scout password. The link works for 1 hour. If it wasn't you, ignore this email.`, base + '/#reset=' + tok, 'Choose a new password');
}
async function useToken(env, tok, kind) {
  if (!tok || tok.length > 100) return null;
  const h = await sha(tok);
  const r = await one(env, 'SELECT user_id, expires FROM tokens WHERE token_hash = ? AND kind = ?', h, kind);
  if (!r) return null;
  await run(env, 'DELETE FROM tokens WHERE token_hash = ?', h);
  return r.expires >= nowS() ? r.user_id : null;
}

// ---------------------------------------------------------------- accounts
async function currentUser(env, req) {
  const tok = cookie(req, 'bs');
  if (!tok || tok.length > 100) return null;
  return one(env, 'SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ? AND s.expires > ?', await sha(tok), nowS());
}
async function newSession(env, userId) {
  const tok = rand(32);
  await run(env, 'DELETE FROM sessions WHERE expires < ?', nowS());
  await run(env, 'INSERT INTO sessions (token_hash, user_id, expires) VALUES (?, ?, ?)', await sha(tok), userId, nowS() + SESSION_DAYS * 86400);
  return tok;
}
// daily: 'off' (scan yourself - the default), 'today' (games after daily_hour) or 'tomorrow' (tomorrow's games)
const userSettings = (u) => ({bankroll: 500, unit_pct: 5, daily: 'off', daily_hour: 18, email_results: true, ...JSON.parse(u.settings || '{}')});
const nzNow = () => { const p = Object.fromEntries(new Intl.DateTimeFormat('en-CA', {timeZone: 'Pacific/Auckland', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false}).formatToParts(new Date()).map((x) => [x.type, x.value])); return {date: p.year + '-' + p.month + '-' + p.day, hour: (+p.hour % 24) + (+p.minute) / 60}; };
const me = (u) => ({email: u.email, name: u.name, admin: !!u.admin});

async function firstAccountCodeOK(env, code) {
  if (env.BOOT_CODE) return code === env.BOOT_CODE;
  if (!env.OLDKV) return false;
  const want = await env.OLDKV.get('pin'); // the old website's PIN unlocks the first (owner) account
  return !!want && sameStr(await sha('flunis-bet-scout:' + code), want);
}

// the owner's bets and fund settings from the old one-person website
async function importOldBets(env, userId) {
  try {
    const r = await fetch('https://raw.githubusercontent.com/' + env.REPO + '/main/data/bets.json');
    if (!r.ok) return 0;
    const bets = (await r.json()).filter((b) => b && b.id && !b.deleted);
    for (const b of bets) {
      await run(env, 'INSERT OR IGNORE INTO bets (user_id, id, paper, data, result, kickoff, updated) VALUES (?, ?, ?, ?, ?, ?, ?)',
        userId, b.id, b.paper ? 1 : 0, JSON.stringify(b), b.result || null, b.kickoff || '', b.updated || iso());
    }
    const cfg = await getConfig(env);
    const s = {bankroll: cfg.bankroll || 500, unit_pct: cfg.unit_pct || 5, daily: 'tomorrow', daily_hour: cfg.notify_hour ?? 18};
    await run(env, 'UPDATE users SET settings = ? WHERE id = ?', JSON.stringify(s), userId);
    cfg.legacy_off = true; // the cloud stops settling the old bets file (they live here now)
    await putConfig(env, cfg);
    return bets.length;
  } catch (e) { return 0; }
}

async function auth(env, req, path, ip) {
  const b = await req.json().catch(() => ({}));
  const email = String(b.email || '').trim().toLowerCase();
  const pw = String(b.password || '');
  if (path === '/api/auth/signup') {
    if (!(await allow(env, 'signup:' + ip, 10, 3600))) return bad('Too many tries - wait an hour', 429);
    const name = String(b.name || '').trim().slice(0, 40), code = String(b.invite || '').trim();
    if (!name) return bad('Enter your name');
    if (!okEmail(email)) return bad('Enter a proper email address');
    if (pw.length < 8) return bad('Password needs at least 8 characters');
    if (pw.length > 200) return bad('Password is too long');
    const count = (await one(env, 'SELECT COUNT(*) AS n FROM users')).n;
    let invite = null;
    if (count === 0) {
      if (!(await firstAccountCodeOK(env, code))) return bad('Wrong invite code');
    } else {
      invite = await one(env, 'SELECT * FROM invites WHERE code = ? AND used_by IS NULL', code.toUpperCase());
      if (!invite) return bad('That invite code is wrong or already used');
    }
    if (await one(env, 'SELECT id FROM users WHERE email = ?', email)) return bad('There is already an account with that email - log in or reset your password');
    const salt = rand(16);
    const res = await run(env, 'INSERT INTO users (email, name, pass_hash, salt, admin, created) VALUES (?, ?, ?, ?, ?, ?)', email, name, await hashPassword(pw, salt), salt, count === 0 ? 1 : 0, iso());
    const id = res.meta.last_row_id;
    if (invite) await run(env, 'UPDATE invites SET used_by = ? WHERE code = ?', id, invite.code);
    if (count === 0) await importOldBets(env, id);
    const sent = await emailLink(env, {id, email, name}, 'verify');
    return json({ok: true, sent});
  }
  if (path === '/api/auth/login') {
    if (!(await allow(env, 'login:' + email, 10, 900)) || !(await allow(env, 'loginip:' + ip, 50, 900))) return bad('Too many tries - wait 15 minutes', 429);
    const u = email && await one(env, 'SELECT * FROM users WHERE email = ?', email);
    const h = await hashPassword(pw, u ? u.salt : 'no-user-salt');
    if (!u || !sameStr(h, u.pass_hash)) return bad('Wrong email or password', 401);
    if (!u.verified) return json({ok: false, unverified: true, error: 'Confirm your email first - check your inbox (and spam)'}, 403);
    await run(env, 'DELETE FROM attempts WHERE k = ?', 'login:' + email);
    const tok = await newSession(env, u.id);
    return json({ok: true, me: me(u)}, 200, {'set-cookie': sessionCookie(tok, SESSION_DAYS * 86400)});
  }
  if (path === '/api/auth/resend') {
    if (!(await allow(env, 'mail:' + ip, 6, 3600)) || !(await allow(env, 'mailto:' + email, 3, 3600))) return bad('Too many emails - wait an hour', 429);
    const u = await one(env, 'SELECT * FROM users WHERE email = ? AND verified = 0', email);
    if (u) await emailLink(env, u, 'verify');
    return json({ok: true});
  }
  if (path === '/api/auth/forgot') {
    if (!(await allow(env, 'mail:' + ip, 6, 3600)) || !(await allow(env, 'mailto:' + email, 3, 3600))) return bad('Too many emails - wait an hour', 429);
    const u = await one(env, 'SELECT * FROM users WHERE email = ?', email);
    if (u) await emailLink(env, u, 'reset');
    return json({ok: true}); // same answer either way, so emails can't be fished for
  }
  if (path === '/api/auth/reset') {
    if (pw.length < 8) return bad('Password needs at least 8 characters');
    if (pw.length > 200) return bad('Password is too long');
    const id = await useToken(env, String(b.token || ''), 'reset');
    if (!id) return bad('That reset link has expired or was already used - ask for a new one');
    const salt = rand(16);
    await run(env, 'UPDATE users SET pass_hash = ?, salt = ?, verified = 1 WHERE id = ?', await hashPassword(pw, salt), salt, id);
    await run(env, 'DELETE FROM sessions WHERE user_id = ?', id); // log out everywhere
    const tok = await newSession(env, id);
    const u = await one(env, 'SELECT * FROM users WHERE id = ?', id);
    return json({ok: true, me: me(u)}, 200, {'set-cookie': sessionCookie(tok, SESSION_DAYS * 86400)});
  }
  if (path === '/api/auth/logout') {
    const tok = cookie(req, 'bs');
    if (tok) await run(env, 'DELETE FROM sessions WHERE token_hash = ?', await sha(tok));
    return json({ok: true}, 200, {'set-cookie': sessionCookie('', 0)});
  }
  if (path === '/api/auth/change') {
    const u = await currentUser(env, req);
    if (!u) return bad('Log in first', 401);
    if (!(await allow(env, 'change:' + u.id, 10, 900))) return bad('Too many tries - wait 15 minutes', 429);
    if (!sameStr(await hashPassword(String(b.old || ''), u.salt), u.pass_hash)) return bad('Your current password is wrong');
    if (pw.length < 8) return bad('New password needs at least 8 characters');
    if (pw.length > 200) return bad('Password is too long');
    const salt = rand(16);
    await run(env, 'UPDATE users SET pass_hash = ?, salt = ? WHERE id = ?', await hashPassword(pw, salt), salt, u.id);
    const keep = await sha(cookie(req, 'bs'));
    await run(env, 'DELETE FROM sessions WHERE user_id = ? AND token_hash != ?', u.id, keep); // other phones get logged out
    await sendEmail(env, u.email, 'Your password was changed - Bet Scout', `Hi ${u.name},\n\nYour Bet Scout password was just changed. If that wasn't you, reset it straight away from the log-in screen.`);
    return json({ok: true});
  }
  return bad('not found', 404);
}

// ---------------------------------------------------------------- bets (same shapes as the old app)
const nzPlaced = () => { const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', {timeZone: 'Pacific/Auckland', day: '2-digit', month: '2-digit', year: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false}).formatToParts(new Date()).map((x) => [x.type, x.value])); return p.day + '/' + p.month + '/' + p.year + ' ' + p.hour + ':' + p.minute; };
function keyLabel(k, home, away) {
  if (k.startsWith('S:')) { // NBA / NFL / NHL
    const p = k.slice(2).split('::'), team = p[1] === 'AWAY' ? away : home, ln = parseFloat(p[2] || '0');
    if (p[0] === 'H2H') return team + ' to win';
    if (p[0] === 'LINE') return team + ' ' + (ln > 0 ? '+' : '') + ln + ' (line)';
    if (p[0] === 'TOT') return (p[1] === 'OVER' ? 'Over ' : 'Under ') + ln;
    return k;
  }
  if (!k.startsWith('G:')) return '';
  const p = k.slice(2).split('::'); if (p.length !== 2) return k;
  const rep = (x) => x.split('HOME').join(home).split('AWAY').join(away);
  const t = rep(p[0]), l = rep(p[1]);
  return t.toLowerCase() === 'match result' ? l : t + ': ' + l;
}
async function userBets(env, uid) {
  return (await all(env, 'SELECT data FROM bets WHERE user_id = ? ORDER BY updated', uid)).map((r) => JSON.parse(r.data));
}
function fundOf(bets, s, paper) {
  let f = s.bankroll || 500;
  for (const b of bets) if (!!b.paper === paper && b.profit != null) f += b.profit;
  return f;
}
async function betsReply(env, u) {
  const s = userSettings(u), cfg = await getConfig(env);
  return {ok: true, bets: await userBets(env, u.id), config: {...pickCfg(cfg), bankroll: s.bankroll, unit_pct: s.unit_pct}};
}
const pickCfg = (c) => ({min_odds: c.min_odds, max_odds: c.max_odds, window_hours: c.window_hours, notify_hour: c.notify_hour});

async function action(env, u, a) {
  const b = a.body || {}, now = iso();
  if (a.path === '/api/settings') {
    const s = userSettings(u);
    const num = (o, k, ok) => { const v = parseFloat(b[k]); if (!isNaN(v) && ok(v)) o[k] = v; };
    num(s, 'bankroll', (v) => v > 0 && v < 1e7); num(s, 'unit_pct', (v) => v > 0 && v <= 50);
    if (typeof b.email_results === 'boolean') s.email_results = b.email_results;
    if (['off', 'today', 'tomorrow'].includes(b.daily)) s.daily = b.daily;
    num(s, 'daily_hour', (v) => v >= 0 && v < 24);
    if (typeof b.name === 'string' && b.name.trim()) await run(env, 'UPDATE users SET name = ? WHERE id = ?', b.name.trim().slice(0, 40), u.id);
    await run(env, 'UPDATE users SET settings = ? WHERE id = ?', JSON.stringify(s), u.id);
    u.settings = JSON.stringify(s);
    if (u.admin) { // the shared pick settings are the owner's to change
      const cfg = await getConfig(env);
      num(cfg, 'min_odds', (v) => v > 1 && v < 100); num(cfg, 'max_odds', (v) => v > 1 && v < 1000);
      num(cfg, 'window_hours', (v) => v > 0 && v <= 168); num(cfg, 'notify_hour', (v) => v >= 0 && v < 24);
      cfg.updated = now;
      await putConfig(env, cfg);
    }
    return json(await betsReply(env, u));
  }
  if (a.path === '/api/place' || a.path === '/api/bet') {
    let id = String(b.id || '').slice(0, 300); if (id.split('|').length === 4) id += '|BTTS_Y';
    const odds = parseFloat(b.odds), stake = parseFloat(b.stake), paper = !!b.paper;
    if (!id || id.split('|').length < 5 || !(odds > 1 && odds < 10000) || !(stake > 0 && stake < 1e6)) return bad('Enter odds and a stake first');
    const row = await one(env, 'SELECT data FROM bets WHERE user_id = ? AND id = ? AND paper = ?', u.id, id, paper ? 1 : 0);
    if (row) {
      const ex = JSON.parse(row.data);
      if (ex.result) return bad('That bet is already settled');
      ex.odds = odds; ex.stake = stake; ex.updated = now;
      await run(env, 'UPDATE bets SET data = ?, updated = ? WHERE user_id = ? AND id = ? AND paper = ?', JSON.stringify(ex), now, u.id, id, paper ? 1 : 0);
    } else {
      const mk = id.split('|').slice(4).join('|') || 'BTTS_Y';
      const str = (v, n) => String(v || '').slice(0, n);
      const s = userSettings(u), bets = await userBets(env, u.id);
      const unit = Math.max(1, Math.round(fundOf(bets, s, paper) * (s.unit_pct || 5) / 100));
      const nb = {id, div: id.split('|')[0], home: str(b.home, 60), away: str(b.away, 60), kickoff: str(b.kickoff, 40), odds, stake,
        p: typeof b.p === 'number' ? b.p : null, placed: nzPlaced(), market: mk, label: keyLabel(mk, str(b.home, 60), str(b.away, 60)), updated: now,
        units: Math.round(stake / unit * 100) / 100};
      if (paper) nb.paper = true;
      if (b.rank) nb.rank = +b.rank || 0;
      await run(env, 'INSERT INTO bets (user_id, id, paper, data, result, kickoff, updated) VALUES (?, ?, ?, ?, NULL, ?, ?)', u.id, id, paper ? 1 : 0, JSON.stringify(nb), nb.kickoff, now);
    }
    return json(await betsReply(env, u));
  }
  if (a.path === '/api/bet/delete') {
    await run(env, 'DELETE FROM bets WHERE user_id = ? AND id = ? AND paper = ?', u.id, String(b.id || ''), b.paper ? 1 : 0);
    return json(await betsReply(env, u));
  }
  return json({ok: true, ignored: true}); // PC-only actions (rescans etc.) - the cloud does these on its own
}

// ---------------------------------------------------------------- the cloud brain
async function brain(env, req, path) {
  if (!env.BRAIN_KEY || !sameStr(req.headers.get('x-brain-key') || '', env.BRAIN_KEY)) return bad('no', 401);
  if (path === '/api/brain/config' && req.method === 'GET') return json(await getConfig(env));
  if (path === '/api/brain/users' && req.method === 'GET') { // everyone with a bet still to settle, with all their bets (for the fund maths)
    const users = await all(env, 'SELECT DISTINCT u.* FROM users u JOIN bets b ON b.user_id = u.id WHERE b.result IS NULL AND u.verified = 1');
    const out = [];
    for (const u of users) out.push({id: u.id, name: u.name, settings: userSettings(u), bets: await userBets(env, u.id)});
    return json(out);
  }
  const b = await req.json().catch(() => ({}));
  if (path === '/api/brain/state') {
    if (b.state) await kvPut(env, 'state', JSON.stringify(b.state));
    if (b.tables) await kvPut(env, 'tables', JSON.stringify(b.tables));
    return json({ok: true});
  }
  if (path === '/api/brain/settled') { // results for one person: save them and email them
    const u = await one(env, 'SELECT * FROM users WHERE id = ?', b.user_id);
    if (!u) return bad('no user', 404);
    let n = 0;
    for (const x of b.bets || []) {
      if (!x || !x.id || !x.result) continue;
      const r = await run(env, 'UPDATE bets SET data = ?, result = ?, updated = ? WHERE user_id = ? AND id = ? AND paper = ? AND result IS NULL',
        JSON.stringify(x), x.result, iso(), u.id, x.id, x.paper ? 1 : 0);
      n += r.meta.changes || 0;
    }
    if (n && userSettings(u).email_results && b.subject) await sendEmail(env, u.email, b.subject, b.text || '', (env.APP_URL || '') + '/#bets', 'Open My bets');
    return json({ok: true, saved: n});
  }
  if (path === '/api/brain/daily') { // each person's daily picks email, once a day at their own time (sent every brain run)
    const t = nzNow();
    let n = 0;
    for (const u of await all(env, 'SELECT * FROM users WHERE verified = 1')) {
      const s = userSettings(u);
      if (s.daily === 'off' || s.daily_sent === t.date || t.hour < s.daily_hour) continue;
      const today = s.daily === 'today';
      if (!today && !b.tomorrow_ready) continue; // tomorrow's picks aren't made yet
      const subject = today ? b.subject_today : b.subject, text = today ? b.text_today : b.text;
      if (!subject) continue;
      s.daily_sent = t.date;
      await run(env, 'UPDATE users SET settings = ? WHERE id = ?', JSON.stringify(s), u.id);
      if (await sendEmail(env, u.email, subject, text || '', (env.APP_URL || '') + (today ? '/' : '/#today'), 'Open the picks')) n++;
    }
    return json({ok: true, sent: n});
  }
  return bad('not found', 404);
}

// ---------------------------------------------------------------- the page
function page(env) {
  const head = `<head>\n<script>window.__API = location.origin + '/api'; window.__ACCT = true;</script>
<link rel="apple-touch-icon" href="/logo.png"><meta name="apple-mobile-web-app-title" content="Bet Scout"><meta name="theme-color" content="#0f1115">`;
  return new Response(PAGE.replace('<head>', head).replace('href="/favicon.ico"', 'href="/logo.png"'),
    {headers: {'content-type': 'text/html; charset=utf-8', ...NOSTORE, 'x-frame-options': 'DENY', 'referrer-policy': 'no-referrer'}});
}

export default {
  async fetch(req, env) {
    const u = new URL(req.url), p = u.pathname;
    const ip = req.headers.get('cf-connecting-ip') || 'local';
    try {
      if (p === '/logo.png' || p === '/favicon.ico') return new Response(Uint8Array.from(atob(LOGO), (c) => c.charCodeAt(0)), {headers: {'content-type': 'image/png', 'cache-control': 'max-age=86400'}});
      if (p === '/verify') {
        const id = await useToken(env, u.searchParams.get('t') || '', 'verify');
        if (id) await run(env, 'UPDATE users SET verified = 1 WHERE id = ?', id);
        return Response.redirect(u.origin + '/#login=' + (id ? 'verified' : 'expired'), 302);
      }
      if (!p.startsWith('/api/')) return page(env);
      if (p.startsWith('/api/brain/')) return brain(env, req, p);
      if (req.method === 'POST' && !(req.headers.get('content-type') || '').includes('application/json')) return bad('bad request'); // blocks cross-site form posts
      if (env.TEST_MODE && p === '/api/test/outbox') return json(await all(env, 'SELECT * FROM outbox ORDER BY id DESC LIMIT 20'));
      if (p.startsWith('/api/auth/')) return req.method === 'POST' ? auth(env, req, p, ip) : bad('not found', 404);
      const user = await currentUser(env, req);
      if (!user) return json({ok: false, error: 'login'}, 401);
      if (p === '/api/me') return json({...me(user), settings: userSettings(user)});
      if (p === '/api/state') {
        const st = JSON.parse((await kvGet(env, 'state')) || '{}');
        const cfg = await getConfig(env), s = userSettings(user);
        delete st.bets; delete st.fund;
        st.settings = {...(st.settings || {}), ...pickCfg(cfg), bankroll: s.bankroll, unit_pct: s.unit_pct, daily: s.daily, daily_hour: s.daily_hour, email_results: s.email_results};
        st.me = me(user);
        st.web = {acked: []};
        if (!st.updated) { st.status = 'Waiting for the first picks from the cloud…'; }
        return json(st);
      }
      if (p === '/api/table') {
        const t = JSON.parse((await kvGet(env, 'tables')) || '{}');
        return json(t[u.searchParams.get('div')] || []);
      }
      if (p === '/api/bets') return json(await betsReply(env, user));
      if (p === '/api/action' && req.method === 'POST') {
        const a = await req.json().catch(() => null);
        if (!a || !a.path) return bad('bad request');
        return action(env, user, a);
      }
      if (p === '/api/invites') {
        if (!user.admin) return bad('not allowed', 403);
        if (req.method === 'POST') {
          const abc = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';
          const code = [...crypto.getRandomValues(new Uint8Array(8))].map((x) => abc[x % abc.length]).join('');
          await run(env, 'INSERT INTO invites (code, created_by, created) VALUES (?, ?, ?)', code, user.id, iso());
        }
        const list = await all(env, 'SELECT i.code, i.created, u.name AS used_name, u.email AS used_email FROM invites i LEFT JOIN users u ON u.id = i.used_by ORDER BY i.created DESC LIMIT 30');
        const people = await all(env, 'SELECT name, email, verified, created FROM users ORDER BY id');
        return json({ok: true, invites: list, people});
      }
      return bad('not found', 404);
    } catch (e) {
      console.log('error', p, e && e.stack || e);
      return bad('Something went wrong - try again', 500);
    }
  },
};
