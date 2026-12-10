// Records a ~2 min walkthrough of the map using CDP screencast (JPEG q92) with in-page captions + cursor.
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path');
const OUT = process.argv[2]; fs.mkdirSync(OUT + '/frames', { recursive: true });
const PAGE = 'file://' + require('path').resolve(__dirname, '../output/orphan_well_map.html') + '';
const W = 1920, H = 1080;
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: W, height: H } });
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto(PAGE); await p.waitForTimeout(1500);
  // overlay: caption bar, fake cursor, title card
  await p.addStyleTag({ content: `
    #vcap{position:fixed;left:50%;bottom:34px;transform:translateX(-50%);z-index:99999;max-width:1250px;background:rgba(17,17,16,.88);color:#fff;
      font:500 25px/1.4 Inter,system-ui,sans-serif;padding:14px 26px;border-radius:14px;text-align:center;opacity:0;transition:opacity .35s;box-shadow:0 8px 30px rgba(0,0,0,.25)}
    #vcur{position:fixed;z-index:100000;width:22px;height:22px;margin:-3px 0 0 -3px;pointer-events:none;left:-50px;top:-50px}
    #vcur svg{filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))}
    .vrip{position:fixed;z-index:99998;width:14px;height:14px;margin:-7px 0 0 -7px;border-radius:50%;border:3px solid #2a78d6;pointer-events:none;animation:vr .5s ease-out forwards}
    @keyframes vr{to{transform:scale(3.2);opacity:0}}
    #vcard{position:fixed;inset:0;z-index:100001;background:#111110;color:#f0efec;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px;
      font-family:Inter,system-ui,sans-serif;opacity:0;transition:opacity .6s;pointer-events:none}
    #vcard h1{font-size:58px;font-weight:600;margin:0;letter-spacing:-.02em}#vcard p{font-size:26px;color:#c3c2b7;margin:0}` });
  await p.evaluate(() => {
    const c = document.createElement('div'); c.id = 'vcap'; document.body.appendChild(c);
    const k = document.createElement('div'); k.id = 'vcur';
    k.innerHTML = '<svg width="22" height="22" viewBox="0 0 22 22"><path d="M3 2 L3 18 L7.5 14 L10.5 20.5 L13 19.4 L10 13 L16 13 Z" fill="#fff" stroke="#111" stroke-width="1.4" stroke-linejoin="round"/></svg>';
    document.body.appendChild(k);
    document.addEventListener('mousemove', e => { k.style.left = e.clientX + 'px'; k.style.top = e.clientY + 'px' }, true);
    document.addEventListener('mousedown', e => { const r = document.createElement('div'); r.className = 'vrip'; r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px'; document.body.appendChild(r); setTimeout(() => r.remove(), 600) }, true);
    const v = document.createElement('div'); v.id = 'vcard'; document.body.appendChild(v);
  });
  // screencast
  const cdp = await ctx.newCDPSession(p); const frames = [];
  cdp.on('Page.screencastFrame', async f => {
    const i = frames.length; fs.writeFileSync(`${OUT}/frames/f${String(i).padStart(5, '0')}.jpg`, Buffer.from(f.data, 'base64'));
    frames.push(f.metadata.timestamp); cdp.send('Page.screencastFrameAck', { sessionId: f.sessionId }).catch(() => {});
  });
  const T0 = Date.now(); const marks = [];
  const SLOW = 1.25; const wait = ms => p.waitForTimeout(ms >= 400 ? ms * SLOW : ms);
  const cap = async (t, ms) => { marks.push([(Date.now() - T0) / 1000, t]); await p.evaluate(t => { const c = document.getElementById('vcap'); if (!t) { c.style.opacity = 0; return } c.textContent = t; c.style.opacity = 1 }, t); if (ms) await wait(ms) };
  let mx = W / 2, my = H / 2;
  const move = async (x, y, steps = 42) => { for (let i = 1; i <= steps; i++) { const e = i / steps, s = e < .5 ? 2 * e * e : 1 - Math.pow(-2 * e + 2, 2) / 2; await p.mouse.move(mx + (x - mx) * s, my + (y - my) * s); await wait(12) } mx = x; my = y };
  const center = async sel => { const bb = await p.locator(sel).first().boundingBox(); return [bb.x + bb.width / 2, bb.y + bb.height / 2] };
  const moveTo = async sel => { const [x, y] = await center(sel); await move(x, y) };
  const click = async sel => { await moveTo(sel); await wait(150); await p.mouse.down(); await wait(70); await p.mouse.up(); await wait(250) };
  const pick = async (sel, val) => { await moveTo(sel); await wait(250); await p.mouse.down(); await wait(60); await p.mouse.up(); await p.selectOption(sel, val); await wait(200) };
  const card = async (h, sub, show) => p.evaluate(([h, sub, show]) => { const v = document.getElementById('vcard'); if (h) v.innerHTML = `<h1>${h}</h1><p>${sub}</p>`; v.style.opacity = show ? 1 : 0 }, [h, sub, show]);

  await card('Colorado Orphaned Well Priority Map', 'Frontend walkthrough · Orphan Well Project, CS 590', true);
  await p.mouse.move(mx, my);
  await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 92, maxWidth: W, maxHeight: H, everyNthFrame: 1 });
  await wait(3000); await card(null, null, false); await wait(700);

  // 1 overview
  await cap('A single web page, no server needed. Each point is an orphaned site from Colorado’s July 2025 ranked list, joined to ECMC inspection, well and MIT records.', 0);
  await move(700, 230); await moveTo('#tiles .tile:nth-child(1)'); await wait(1500); await moveTo('#tiles .tile:nth-child(4)'); await wait(3000);

  // 2 clusters
  await cap('Zoomed out, nearby sites group into bubbles. The number is the site count; the ring shows the mix of priority ranks.', 0);
  // the bubble nearest the Denver area (center of the DJ basin)
  const big = await p.evaluate(() => { const c = map.latLngToContainerPoint([39.95, -104.6]); const m = document.getElementById('map').getBoundingClientRect();
    const cl = [...document.querySelectorAll('.cl')].map(e => ({ n: +e.textContent.replace(/\D/g, ''), r: e.getBoundingClientRect() })).filter(o => o.n >= 20)
      .map(o => ({ ...o, d: Math.hypot(o.r.x + o.r.width / 2 - m.x - c.x, o.r.y + o.r.height / 2 - m.y - c.y) })).sort((a, b) => a.d - b.d)[0];
    return [cl.r.x + cl.r.width / 2, cl.r.y + cl.r.height / 2] });
  await move(big[0] - 160, big[1] - 90); await wait(800); await move(big[0], big[1]); await wait(4200);
  await cap('Hover for the breakdown, click to zoom in, and the bubbles split into individual sites.', 0); await wait(1600);
  await p.mouse.down(); await wait(60); await p.mouse.up(); await wait(3200);
  await p.evaluate(() => { map.flyTo([40.0, -104.45], 12, { duration: 1.2 }) }); await wait(1800);
  // 3 color modes
  await cap('“Color by” changes what the colors mean. This is Colorado’s official Low / Medium / High Priority Rank.', 0);
  await moveTo('#legend'); await wait(4200);
  await cap('Model-predicted rank: our random forest’s prediction, made out of fold, so the model never saw the site it is scoring.', 0);
  await pick('#colorBy', 'pred'); await move(900, 640); await wait(4400);
  await cap('“Model vs. official” shows disagreements. Orange means the model ranks a site lower than staff did, the ones worth a second look.', 0);
  await pick('#colorBy', 'err'); await moveTo('#legend'); await wait(5000);

  // 4 site panel
  await cap('Click a site to open its panel: official rank, model prediction, and the model’s probability for each class…', 0);
  await p.evaluate(() => { const w = SETS.sites.find(s => s.loc === 319845); map.setView([w.lat + 0.004, w.lon - 0.02], 13) }); await wait(1500);
  const site = await p.evaluate(() => { const w = SETS.sites.find(s => s.loc === 319845); const pt = map.latLngToContainerPoint([w.lat, w.lon]); const r = document.getElementById('map').getBoundingClientRect(); return [r.x + pt.x, r.y + pt.y] });
  await move(site[0], site[1]); await wait(500); await p.mouse.down(); await wait(60); await p.mouse.up(); await wait(1200);
  if (!(await p.locator('#detail .sec').count())) { console.log('fallback select'); await p.evaluate(() => select(SETS.sites.find(s => s.loc === 319845))); await wait(600) }
  await moveTo('#detail .sec'); await wait(3800);
  await cap('…plus Colorado’s work on the site and its inspection history: corrective actions, spills, Bradenhead tests and MIT.', 0);
  await p.evaluate(() => document.getElementById('detail').scrollTo({ top: 420, behavior: 'smooth' })); await move(1720, 700); await wait(5200);
  await p.evaluate(() => document.getElementById('detail').scrollTo({ top: 0, behavior: 'smooth' }));

  // 5 work
  await cap('“FY2024-25 work type” shows what Colorado is doing on each site: well plugging, equipment removal, or reclamation.', 0);
  await pick('#colorBy', 'wtype'); await p.evaluate(() => { map.setView([39.1, -105.5], 7) }); await wait(4300);
  await pick('#colorBy', 'rank'); await wait(300);

  // 6 search
  await cap('Search works by Location ID, operator, or API. Typing shows suggestions labeled by type.', 0);
  await click('#search'); for (const ch of 'omimex') { await p.keyboard.type(ch); await wait(120) } await wait(2400);
  await cap('Picking an operator filters the map to all its sites and lists staff rank next to model rank.', 0);
  await p.keyboard.press('Enter'); await wait(2000); await moveTo('#detail .oplist'); await wait(3600);
  await click('#opClear'); await wait(500);
  // 8 upload
  await cap('“Upload new site” takes a JSON file. The model runs right in the browser and places the new site on the map with its predicted rank.', 0);
  await moveTo('#uplBtn'); await wait(500); await p.mouse.down(); await wait(60); await p.mouse.up();
  await p.setInputFiles('#uplFile', require('path').resolve(__dirname, '../data/example_new_site.json')); await wait(1500); await moveTo('#detail h2'); await wait(4500);

  await cap('', 300);
  await card('Decision support only', 'Final prioritization stays with Colorado’s staff', true); await wait(3000);
  await cdp.send('Page.stopScreencast'); await wait(300);
  fs.writeFileSync(OUT + '/frames.json', JSON.stringify(frames)); fs.writeFileSync(OUT + '/captions.json', JSON.stringify(marks));
  console.log('frames', frames.length, 'duration', ((frames[frames.length - 1] - frames[0])).toFixed(1), 's; errors', errs);
  await b.close();
})();
