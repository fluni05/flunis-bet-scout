import { chromium } from 'playwright';
const b = await chromium.launch();
const p = await b.newPage({ locale: 'en-NZ', timezoneId: 'Pacific/Auckland' });
for (const u of ['https://www.tab.co.nz/sports/soccer/uk-ireland/premier-league', 'https://www.betcha.co.nz/sports/soccer/uk-ireland/premier-league']) {
  try {
    const r = await p.goto(u, { waitUntil: 'domcontentloaded', timeout: 45000 });
    await p.waitForTimeout(8000);
    const cards = await p.$$eval('[data-testid="team-vs-team"]', e => e.map(x => x.innerText.replace(/\n/g, ' ')).slice(0, 5));
    const txt = (await p.innerText('body')).slice(0, 400).replace(/\n/g, ' | ');
    console.log('STATUS', r && r.status(), 'TITLE', await p.title());
    console.log('CARDS', JSON.stringify(cards));
    console.log('TEXT', txt);
  } catch (e) { console.log('ERR', String(e)); }
}
await b.close();
