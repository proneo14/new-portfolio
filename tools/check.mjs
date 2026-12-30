// Does the page behave, join up and stay readable? Usage: node check.mjs URL SHOTS_DIR
// Needs playwright-core, pngjs and Edge; NODE_MODULES_DIR says where the modules are.
import { createRequire } from 'node:module';
import assert from 'node:assert';
const need = createRequire(process.env.NODE_MODULES_DIR + '/');
const { chromium } = need('playwright-core'), { PNG } = need('pngjs');
const [url, dir] = process.argv.slice(2);
const json = name => fetch(url + name).then(r => r.ok ? r.json() : null);
const { frames, intro: PARKED } = await json('marks.json'), LAST = frames.length - 1, OUTRO = (await json('outro.json'))?.frames?.length ?? 0;
const browser = await chromium.launch({ channel: 'msedge' });
let bad = 0;
function report(name, tests, info = '') {
  const failed = Object.keys(tests).filter(k => !tests[k]); bad += failed.length;
  console.log(failed.length ? 'FAILED' : 'ok    ', name, info, failed.length ? '\n         ' + failed.join('; ') : '');
}

// Opens the page with a recorder inside: every frame painted, the time between screen updates, and the memory held in decoded frames.
async function open(width, height, options = {}, before = async () => {}) {
  const context = await browser.newContext({ viewport: { width, height }, ...options }), page = await context.newPage(), errors = [];
  page.on('pageerror', e => errors.push(e.message)); page.on('response', r => r.status() >= 400 && errors.push(r.url()));
  await page.addInitScript(() => {
    const log = window.log = { painted: [], gaps: [], peak: 0 }; let then = 0, live = 0;
    const tick = now => {
      const f = document.querySelector('#pin canvas')?.dataset.frame; log.gaps.push(now - then); then = now;
      if (f !== undefined && +f !== log.painted.at(-1)?.[0]) log.painted.push([+f, now]); requestAnimationFrame(tick);
    }; requestAnimationFrame(tick);
    const make = window.createImageBitmap;
    window.createImageBitmap = async file => {
      const p = await make(file), size = p.width * p.height * 4, close = p.close.bind(p);
      live += size; log.peak = Math.max(log.peak, live); p.close = () => { live -= size; close(); }; return p;
    };
  });
  await before(page); await page.goto(url); return { page, errors, close: () => context.close() };
}
const frame = (page, pin = '#pin') => page.evaluate(s => +(document.querySelector(s + ' canvas').dataset.frame ?? -1), pin);
const parkedUp = page => page.waitForFunction(f => +document.querySelector('#pin canvas').dataset.frame >= f, PARKED, { timeout: 30000, polling: 50 });
async function scrub(page, share, pin = '#pin') {               // scroll to a share of a pin and wait for its picture
  const [first, last] = pin === '#pin' ? [PARKED, LAST] : [0, OUTRO - 1], want = first + share * (last - first);
  await page.evaluate(([s, p]) => { const e = document.querySelector(s); scrollTo(0, e.getBoundingClientRect().top + scrollY + p * (e.offsetHeight - innerHeight)); }, [pin, share]);
  await page.waitForFunction(([s, want]) => Math.abs(document.querySelector(s + ' canvas').dataset.frame - want) < .6, [pin, want], { timeout: 8000, polling: 50 }).catch(() => {});
  await page.waitForTimeout(250); return frame(page, pin);
}
const shot = async (page, options) => PNG.sync.read(await page.screenshot(options));
const linear = v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4;
const luminance = (r, g, b) => .2126 * linear(r) + .7152 * linear(g) + .0722 * linear(b);
const INK = luminance(0xf1, 0xf0, 0xea);

// For each selector, the lowest contrast between the ink and what is really behind its lines, in blocks of 4 px, ignoring the brightest 0.5%.
async function contrast(page, ...selectors) {
  const { width, height } = page.viewportSize(), lines = await page.evaluate(list => list.map(s => [...document.querySelectorAll(s)].flatMap(e => {
    const range = document.createRange(); range.selectNodeContents(e); return [...range.getClientRects()].map(r => [r.left, r.top, r.right, r.bottom]);
  }).filter(r => r[3] > 0 && r[1] < innerHeight)), selectors), bottom = Math.min(height, Math.ceil(Math.max(...lines.flat().map(r => r[3]))));
  const tag = await page.addStyleTag({ content: 'h1, h2, p, a { color: transparent !important; }' }), png = await shot(page, { clip: { x: 0, y: 0, width, height: bottom } }), d = png.width / width;
  await tag.evaluate(e => e.remove());
  return lines.map(rects => {
    const blocks = [];
    for (const [l, t, r, b] of rects) for (let y = Math.max(0, Math.ceil(t * d)); y + 4 <= Math.min(b * d, png.height); y += 4) for (let x = Math.max(0, Math.ceil(l * d)); x + 4 <= Math.min(r * d, png.width); x += 4) {
      let sum = 0; for (let n = 0; n < 16; n++) { const i = ((y + (n >> 2)) * png.width + x + n % 4) * 4; sum += luminance(png.data[i], png.data[i + 1], png.data[i + 2]); }
      blocks.push(sum / 16);
    }
    blocks.sort((a, b) => a - b); return (INK + .05) / (blocks[Math.floor((blocks.length - 1) * .995)] + .05);
  });
}

async function join(page, shift) {                              // rows either side of the line between the last frame and the page
  const tag = await page.addStyleTag({ content: `header { visibility: hidden } #marks { transform: translateX(${shift}px) }` }), png = await shot(page); await tag.evaluate(e => e.remove());
  const W = png.width, d = W / page.viewportSize().width, seam = Math.round(await page.evaluate(() => document.querySelector('#pin').getBoundingClientRect().bottom) * d);
  const band = (from, to) => Array.from({ length: W }, (_, x) => { let t = 0; for (let y = from; y < to; y++) { const i = (y * W + x) * 4; t += png.data[i] + png.data[i + 1] + png.data[i + 2]; } return t / (to - from) / 3; });
  const above = band(seam - 8 * d, seam - d), below = band(seam + d, seam + 8 * d), tracks = [];
  for (const [from, to] of [[0, W >> 1], [W >> 1, W]]) {
    const read = b => {
      const flat = b.slice(from, to).sort((p, q) => p - q)[W >> 2], dark = b.slice(from, to).map(v => Math.max(0, flat - v - 5)), sum = dark.reduce((p, q) => p + q, 0);
      return { dark, sum, at: dark.reduce((t, v, x) => t + v * x, 0) / sum, wide: dark.filter(v => v > 5).length };
    };
    const a = read(above), b = read(below), dot = (p, q) => p.reduce((t, v, i) => t + v * q[i], 0);
    tracks.push({ shift: Math.abs(a.at - b.at) / d, ratio: b.sum / a.sum, wide: b.wide / a.wide, alike: dot(a.dark, b.dark) / Math.sqrt(dot(a.dark, a.dark) * dot(b.dark, b.dark)), found: a.sum / d });
  }
  const steps = above.map((v, x) => v > 40 && below[x] > 40 ? Math.abs(v - below[x]) : 0).sort((a, b) => a - b), flat = steps[Math.floor(W * .98)];
  return { flat, shift: Math.max(...tracks.map(t => t.shift)), alike: Math.min(...tracks.map(t => t.alike)), found: Math.min(...tracks.map(t => t.found)), ratio: tracks.map(t => t.ratio), wide: tracks.map(t => t.wide) };
}
// The steepest loss of darkness over 10 px down a strip of rubber, as a share of its darkest part: near 1 where it is cut off, small where it fades.
async function cutOff(page) {
  const [x, wide, bottom] = await page.evaluate(() => { const r = document.querySelector('#marks i:last-child').getBoundingClientRect(); return [r.x, r.width, Math.min(r.bottom + 20, innerHeight)]; });
  const png = await shot(page, { clip: { x, y: 0, width: wide, height: bottom } }), d = png.height / bottom, rows = [];
  for (let y = 0; y < png.height; y++) { let t = 0; for (let i = y * png.width * 4; i < (y + 1) * png.width * 4; i += 4) t += png.data[i + 1]; rows.push(t / png.width); }
  const clean = rows.at(-1), step = Math.round(10 * d), even = rows.slice(0, -step).map((_, y) => clean - rows.slice(y, y + step).reduce((a, b) => a + b) / step), peak = Math.max(...even);
  return { peak, drop: Math.max(...even.slice(step).map((v, y) => even[y] - v)) / peak };
}
// How much red light there is around the first contact link.
async function red(page) {
  const r = await page.locator('footer li a').first().boundingBox(), png = await shot(page, { clip: { x: r.x - 20, y: r.y - 10, width: r.width + 40, height: r.height + 30 } });
  let t = 0; for (let i = 0; i < png.data.length; i += 4) t += Math.max(0, png.data[i] - png.data[i + 1] - 50);   // more than road paint has
  return t / (png.data.length / 4);
}
const near1 = (list, by) => list.every(v => Math.abs(v - 1) < by);

async function viewport(width, height, deviceScaleFactor = 1) {
  const { page, errors, close } = await open(width, height, { deviceScaleFactor }), snap = name => page.screenshot({ path: `${dir}/${width}-${name}.png` });
  await parkedUp(page); await page.waitForLoadState('networkidle'); await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));   // the recorder is a screen update behind
  const arrival = (await page.evaluate(() => log.painted)).map(p => p[0]), heading = await page.evaluate(() => new DOMMatrix(getComputedStyle(document.querySelector('h1')).transform).e);
  await snap('parked');
  // The heading over the parked car, then over the drive-in, painted by hand because it does not stop for screenshots.
  let [title, text] = await contrast(page, 'h1', 'header p');
  for (let i = 0; i < PARKED; i += 11) {
    await page.evaluate(async n => {
      const c = document.querySelector('#pin canvas'), img = await createImageBitmap(await (await fetch(`f/${c.dataset.size}/${String(n).padStart(4, '0')}.webp`)).blob());
      const h = Math.max(c.width / 1600, c.height / 900) * 900, w = h * img.width / img.height; c.getContext('2d').drawImage(img, (c.width - w) / 2, (c.height - h) / 2, w, h); img.close();
    }, frames[i]);
    const now = await contrast(page, 'h1', 'header p'); title = Math.min(title, now[0]); text = Math.min(text, now[1]);
  }
  const seen = []; for (const p of [.1, .3, .5, .7, 1]) { seen.push(await scrub(page, p)); if (p !== 1) await snap(p * 100); }
  const pinned = await page.evaluate(() => document.querySelector('#pin .stage').getBoundingClientRect().top), gone = await page.evaluate(() => getComputedStyle(document.querySelector('header')).opacity);
  const back = [await scrub(page, .3), await scrub(page, 0)];
  await page.addStyleTag({ content: 'nav { visibility: hidden }' });      // on phones it covers what is measured below; menu() looks at it
  // Put the join mid-screen.
  await scrub(page, 1); await page.evaluate(() => scrollTo(0, document.querySelector('#pin').offsetHeight - Math.round(innerHeight / 2))); await page.waitForTimeout(300); await snap('join');
  const real = await join(page, 0), control = await join(page, 6);
  const hits = await page.evaluate(() => {
    const strips = [...document.querySelectorAll('#marks i')].map(e => e.getBoundingClientRect());
    return [...document.querySelectorAll('main section :is(h2, h3, p)')].filter(e => { const r = document.createRange(); r.selectNodeContents(e); return strips.some(s => s.right > r.getBoundingClientRect().left - 4 || s.left < 0); }).length;
  });
  // An entry is blank until the tip of the marks (80% down the screen) has passed it, then there in full.
  const ink = async at => {
    await page.evaluate(at => { const e = document.querySelector('article'); scrollTo(0, scrollY + e.getBoundingClientRect()[at > .5 ? 'top' : 'bottom'] - innerHeight * at); }, at); await page.waitForTimeout(300);
    const r = await page.evaluate(() => { const r = document.querySelector('article').getBoundingClientRect(); return { x: r.x, y: r.y, width: r.width, height: Math.min(r.height, innerHeight - r.y) }; }), png = await shot(page, { clip: r });
    let n = 0; for (let i = 0; i < png.data.length; i += 4) n += png.data[i] > 150; return n;
  };
  const inkBefore = await ink(.84), inkAfter = await ink(.45); await snap('experience'); const tip = await cutOff(page);
  // The headlights cross the cards once: hidden before, brighter while they pass, plain afterwards and for good.
  const cards = async () => { const png = await shot(page, { clip: await page.locator('.lot').boundingBox() }); let n = 0, light = 0; for (let i = 0; i < png.data.length; i += 4) { n += png.data[i] > 225 && png.data[i + 2] > 215; light += png.data[i + 2]; } return { ink: n, light: light / png.data.length }; };
  const sweeping = () => page.evaluate(() => document.getAnimations().filter(a => /^(sweep|uncover)$/.test(a.animationName)).length), bring = at => page.evaluate(at => scrollTo(0, scrollY + document.querySelector('.lot').getBoundingClientRect().top - innerHeight * at), at);
  await bring(.75); await page.waitForTimeout(200); const dark = await cards(), early = await sweeping();
  await bring(.3); await page.waitForFunction(() => document.querySelector('.lit')); await page.evaluate(() => document.getAnimations().forEach(a => { if (/^(sweep|uncover)$/.test(a.animationName)) { a.pause(); a.currentTime = 1100; } }));
  const passing = await cards(); await snap('sweep'); await page.evaluate(() => document.getAnimations().forEach(a => /^(sweep|uncover)$/.test(a.animationName) && a.finish()));
  const lit = await cards(); await snap('projects'); await scrub(page, 0); await bring(.3); await page.waitForTimeout(200); const again = await sweeping();
  await page.evaluate(() => scrollTo(0, scrollY + document.querySelector('main').getBoundingClientRect().bottom - innerHeight * .75)); await page.waitForTimeout(200); await snap('marks-end'); const end = await cutOff(page);
  const tests = {
    'drives in by itself and parks': arrival[0] < 5 && arrival.length > PARKED / 4 && arrival.every((n, i) => !i || n > arrival[i - 1]) && arrival.at(-1) === PARKED,
    'heading has arrived': heading === 0, 'scroll moves it to the end': seen.every((n, i) => n > (seen[i - 1] ?? PARKED)) && seen.at(-1) === LAST,
    'scroll up rewinds, but not into the drive-in': back[0] === seen[1] && back[1] === PARKED, 'stage stays put': Math.abs(pinned) < 1, 'heading gives way': +gone === 0,
    'heading readable (3:1)': title >= 3, 'intro readable (4.5:1)': text >= 4.5, 'marks within 1.5px': real.found > 100 && real.shift <= 1.5, 'marks equally dark': near1(real.ratio, .2), 'marks equally wide': near1(real.wide, .2),
    'same streaks': real.alike > .95, 'check notices a 6px shift': control.shift >= 4 && control.alike < .95, 'ground meets page': real.flat <= 4, 'marks clear of text': !hits,
    'marks fade in at the tip': tip.peak > 8 && tip.drop < .6, 'marks wear off at the end': end.drop < .6, 'cards wait for the light': dark.ink < lit.ink * .05 && !early, 'headlights cross once': passing.light > lit.light * 1.05 && lit.ink > 300 && !again,
    'entries appear with the marks': inkBefore < inkAfter * .02 && inkAfter > 200, 'no sideways scroll': await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no errors': !errors.length };
  const two = list => list.map(v => v.toFixed(2)).join('/');
  let info = `${await page.evaluate(() => document.querySelector('#pin canvas').dataset.size)} | join ${real.shift.toFixed(2)}px dark x${two(real.ratio)} wide x${two(real.wide)} alike ${real.alike.toFixed(3)} ground ${real.flat.toFixed(1)} | fades ${two([tip.drop, end.drop])} | contrast h1 ${title.toFixed(1)} text ${text.toFixed(1)}`;
  if (OUTRO) {
    const at = []; let low = 99, contactSeen;
    for (const p of [0, .4, 1]) { at.push(await scrub(page, p, 'footer')); low = Math.min(low, ...await contrast(page, 'footer :is(h2, a)')); if (!p) contactSeen = await page.evaluate(() => [...document.querySelectorAll('footer li a')].every(a => { const r = a.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight * .6 && a.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); })); await snap('outro' + p * 100); }
    Object.assign(tests, { 'contact in view from the start': contactSeen, 'outro follows the scroll': at[0] === 0 && at[1] > 0 && at[2] === OUTRO - 1, 'contact readable (4.5:1)': low >= 4.5 });
    info += ` contact ${low.toFixed(1)}`;
    await page.evaluate(() => scrollTo(0, scrollY + document.querySelector('footer').getBoundingClientRect().top - Math.round(innerHeight / 2))); await page.waitForTimeout(300); await snap('outro-join');
    const png = await shot(page), W = png.width, seam = Math.round(await page.evaluate(() => document.querySelector('footer').getBoundingClientRect().top) * W / width);
    const level = y => { const row = Array.from({ length: W }, (_, x) => png.data[((seam + y) * W + x) * 4 + 1]).sort((a, b) => a - b); return row[W >> 1]; };
    tests['outro meets the page'] = Math.abs(level(-4) - level(4)) <= 4;
  }
  if (!tests['drives in by itself and parks']) info += ' arrival ' + arrival;
  report(`${width}x${height}@${deviceScaleFactor}`, tests, info); await close();
}

async function handOver() {                                     // scrolling while the car is still driving in
  const { page, close } = await open(1440, 900); await page.waitForFunction(() => +document.querySelector('#pin canvas').dataset.frame > 15, null, { polling: 20, timeout: 30000 });
  await page.evaluate(() => { log.from = performance.now(); }); const end = await scrub(page, .4);
  const { painted, from } = await page.evaluate(() => log), f = painted.map(p => p[0]), jump = Math.max(...f.slice(1).map((n, i) => n - f[i])), took = painted.find(p => p[0] >= PARKED)[1] - from;
  report('scrolling early', { 'hurries': took < 1300, 'no jump, no step back': jump <= 12 && f.every((n, i) => !i || n > f[i - 1]), 'ends where the scroll is': Math.abs(end - PARKED - .4 * (LAST - PARKED)) <= 1 }, `parked ${Math.round(took)} ms after the scroll, largest step ${jump} frames`); await close();
}
async function blinkers() {                                     // they flash while the car waits, stop on the first scroll and start again back at the top
  const { page, close } = await open(1440, 900); await parkedUp(page); await page.waitForLoadState('networkidle');
  const watch = ms => page.evaluate(ms => new Promise(done => {
    const seen = [], end = performance.now() + ms, c = document.querySelector('#pin canvas'); const look = now => { seen.push(+c.dataset.blink); now < end ? requestAnimationFrame(look) : done({ low: Math.min(...seen), high: Math.max(...seen), flashes: seen.filter((v, i) => i && v > .5 && seen[i - 1] <= .5).length }); }; requestAnimationFrame(look);
  }), ms);
  const waiting = await watch(3500); await page.waitForFunction(() => document.querySelector('#pin canvas').dataset.blink === '1.00'); await page.screenshot({ path: `${dir}/blink-on.png` });
  await page.waitForFunction(() => document.querySelector('#pin canvas').dataset.blink === '0.00'); await page.screenshot({ path: `${dir}/blink-off.png` });
  await page.evaluate(() => scrollTo(0, 60)); await page.waitForTimeout(100); const moving = await watch(1500); await scrub(page, 0); const back = await watch(1500);
  report('blinkers', { 'flash while it waits': waiting.low === 0 && waiting.high === 1 && waiting.flashes >= 4 && waiting.flashes <= 6, 'off once scrolling': moving.high === 0, 'on again at the top': back.high === 1 }, `${waiting.flashes} flashes in 3.5 s`); await close();
}
async function weather() {                                      // rain keeps falling while nothing scrolls, is over where the page's plain ground takes on, and falls again in the closing scene
  const { page, close } = await open(1440, 900); await parkedUp(page); await page.waitForLoadState('networkidle');
  const wet = pin => page.evaluate(async pin => {
    const c = document.querySelector(pin + ' .rain'), read = () => c.getContext('2d').getImageData(0, 0, c.width, c.height).data.filter((_, i) => i % 4 === 3), a = read(); await new Promise(done => setTimeout(done, 200)); const b = read();
    return { drawn: b.filter(v => v).length / b.length, moved: a.filter((v, i) => !v !== !b[i]).length / b.length };
  }, pin);
  const waiting = await wet('#pin'); await scrub(page, .6); const low = await wet('#pin'); await scrub(page, 1); const end = await wet('#pin'); await scrub(page, .5, 'footer'); const road = await wet('footer');
  report('rain', { 'falls while it waits': waiting.drawn > .001 && waiting.moved > .001, 'stays light': waiting.drawn < .05 && low.drawn < .05, 'and at the launch': low.moved > .001, 'over by the last frame': end.drawn === 0, 'falls on the road out': road.moved > .001 }, `covers ${[waiting, low, road].map(r => (r.drawn * 100).toFixed(1)).join('/')}% of the picture`); await close();
}
async function closing() {                                      // the skip link, the tail-lamp links, and the drive-off under a flick and a nudge
  const { page, close } = await open(1440, 900); await parkedUp(page); await page.click('nav a[href="#contact"]'); await page.waitForTimeout(600);
  const seen = await page.locator('footer li a').first().boundingBox(); await page.waitForLoadState('networkidle');
  const rest = await red(page); await page.hover('footer li a'); await page.waitForTimeout(300); const hover = await red(page); await page.screenshot({ path: `${dir}/link-hover.png` }); await page.mouse.down(); await page.waitForTimeout(300); const pressed = await red(page), y = await page.evaluate(() => scrollY); await page.screenshot({ path: `${dir}/link-pressed.png` });
  await page.mouse.up(); const stayed = await page.evaluate(() => scrollY) === y; await page.mouse.move(5, 5); await page.evaluate(() => { document.activeElement.blur(); document.querySelector('.card:last-child a').focus({ preventScroll: true }); }); await page.keyboard.press('Tab'); await page.waitForTimeout(300); const focus = await red(page);
  if (OUTRO) {
    // How long the picture takes to catch up with a scroll, and its largest step on the way as a share of the whole.
    const chase = by => page.evaluate(by => new Promise(done => {
      const f = document.querySelector('footer'), c = f.querySelector('canvas'), room = f.offsetHeight - innerHeight, start = performance.now(); scrollBy(0, by === 'end' ? 1e6 : by);
      const want = Math.min(-f.getBoundingClientRect().top / room, 1), seen = [+c.dataset.frame];
      const look = () => { const n = +c.dataset.frame, ms = performance.now() - start; if (n !== seen.at(-1)) seen.push(n); if (ms > 9000 || Math.abs(n - want * (window.total - 1)) < .6) done({ ms, step: Math.max(0, ...seen.slice(1).map((v, i) => v - seen[i])), n: seen.length }); else requestAnimationFrame(look); }; look();
    }), by);
    await page.evaluate(n => { window.total = n; scrollTo(0, document.querySelector('footer').offsetTop + innerHeight); }, OUTRO); await page.waitForTimeout(1500);
    const nudge = await chase(240); await page.evaluate(() => scrollTo(0, document.querySelector('footer').offsetTop)); await page.waitForTimeout(1500); const flick = await chase('end');
    report('drive-off', { 'a flick does not race': flick.ms > 2200 && flick.ms < 5000 && flick.step <= Math.max(3, OUTRO * .09), 'a nudge does not lag': nudge.ms < 600 }, `flick to the end ${Math.round(flick.ms)} ms, ${flick.n} frames, largest step ${flick.step}; two wheel ticks ${Math.round(nudge.ms)} ms`);
  }
  report('contact links', { 'menu shows them': seen.y > 0 && seen.y < 540, 'glow on hover': hover > rest * 1.4, 'and on focus': focus > rest * 1.4, 'brighter pressed': pressed > hover * 1.25, 'placeholders stay put': stayed }, `red ${[rest, hover, focus, pressed].map(v => v.toFixed(1)).join(' / ')} at rest / hover / focus / pressed`); await close();
}
async function menu(width, height) {                            // every entry leads to its heading, clear of the menu itself, and is marked while its section is on screen
  const { page, close } = await open(width, height); await parkedUp(page); const bad = [];
  for (const [i, id] of ['work', 'projects', 'contact'].entries()) {
    await page.click(`nav a[href="#${id}"]`); await page.waitForTimeout(500);
    const r = await page.evaluate(([i, id]) => {
      const box = e => { const r = document.createRange(); r.selectNodeContents(e); return e.matches('h2') ? r.getBoundingClientRect() : e.getBoundingClientRect(); }, t = document.getElementById(id), h = box(t.matches('h2') ? t : t.querySelector('h2')), nav = box(document.querySelector('nav')), hit = e => { const b = box(e); return b.bottom > nav.top && b.top < nav.bottom && b.right > nav.left && b.left < nav.right; };
      return { seen: h.top >= 0 && h.bottom < innerHeight * .6, clear: !hit(t.matches('h2') ? t : t.querySelector('h2')) && ![...document.querySelectorAll('footer li a')].some(e => id === 'contact' && hit(e)), marked: [...document.querySelectorAll('nav a')].map(a => a.ariaCurrent === 'true').join() === [0, 1, 2].map(n => n === i).join(), tall: Math.min(...[...document.querySelectorAll('nav a, .contact li a')].map(a => box(a).height)) };
    }, [i, id]);
    if (!r.seen) bad.push(id + ' not in view'); if (!r.clear) bad.push(id + ' under the menu'); if (!r.marked) bad.push(id + ' not marked'); if (width < 1000 && r.tall < 40) bad.push('small targets ' + r.tall);
    await page.screenshot({ path: `${dir}/menu-${width}-${id}.png` });
  }
  report(`menu ${width}x${height}`, { ['works: ' + [...new Set(bad)].join(', ')]: !bad.length }); await close();
}
async function paper() {                                        // printed: every word, dark on white, on a page or two
  const { page, close } = await open(1440, 900); await parkedUp(page); await page.emulateMedia({ media: 'print' }); await page.setViewportSize({ width: 794, height: 1123 }); await page.waitForTimeout(300);
  await page.screenshot({ path: `${dir}/print.png`, fullPage: true });
  const r = await page.evaluate(() => ({ tall: document.documentElement.scrollHeight, hidden: [...document.querySelectorAll('h1, h2, h3, main p, .contact a')].filter(e => !e.closest('.credit') && !e.getBoundingClientRect().height).length, ink: getComputedStyle(document.querySelector('article p:last-child')).color, still: document.querySelector('header').getBoundingClientRect().top }));
  report('print', { 'no empty pages': r.tall < 1123 * 1.6, 'all text there': !r.hidden, 'black': r.ink === 'rgb(0, 0, 0)' }, `${r.tall} px`); await close();
}
async function reload() {
  const { page, close } = await open(1440, 900); await parkedUp(page); await page.evaluate(() => scrollTo(0, 300)); await page.waitForTimeout(300); await page.reload(); await page.waitForFunction(() => log.painted.length); await page.waitForTimeout(800);
  const f = await page.evaluate(() => log.painted.map(p => p[0])); report('reload part-way', { 'no replay': Math.min(...f) >= PARKED }, 'painted ' + f.slice(0, 4)); await close();
}
async function reduced() {
  const { page, errors, close } = await open(1440, 900, { reducedMotion: 'reduce' }); await page.waitForFunction(() => log.painted.length); await page.waitForLoadState('networkidle'); await page.screenshot({ path: `${dir}/reduced.png` });
  const r = await page.evaluate(() => ({ files: performance.getEntriesByType('resource').filter(e => e.name.includes('/f/')).length, room: document.querySelector('#pin').offsetHeight - innerHeight, moving: document.getAnimations().length }));
  report('reduced motion', { 'one still': r.files === 1 && await frame(page) === LAST, 'nothing to scrub': r.room === 0, 'no animations': !r.moving, 'cards plain': await page.evaluate(() => getComputedStyle(document.querySelector('.cards')).maskImage === 'none'), 'readable': (await contrast(page, 'header p'))[0] >= 4.5, 'no errors': !errors.length }); await close();
}
async function plain(name, options, before) {                   // no script, or no marks.json: a normal page of text
  const { page, close } = await open(1440, 900, options, before); await page.waitForLoadState('networkidle'); await page.screenshot({ path: `${dir}/${name.replaceAll(' ', '-')}.png`, fullPage: true });
  const box = s => page.locator(s).first().boundingBox(); const [title, work, contact] = [await box('h1'), await box('#work'), await box('.contact')];
  report(name, { 'text follows on': title.y < 100 && title.x > 20 && work.y < 500 && contact.y > work.y, 'cards readable': await page.locator('.card p').last().isVisible() && await page.evaluate(() => getComputedStyle(document.querySelector('.cards')).maskImage === 'none').catch(() => true), 'stage hidden': !await page.locator('#pin .stage').isVisible() }); await close();
}
async function noOutro() {
  const { page, errors, close } = await open(1440, 900, {}, page => page.route('**/outro.json', r => r.fulfill({ status: 404 }))); await parkedUp(page); await page.evaluate(() => scrollTo(0, 1e6)); await page.waitForTimeout(400);
  const height = await page.evaluate(() => document.querySelector('footer').offsetHeight); await page.screenshot({ path: `${dir}/no-outro.png` });
  report('outro.json missing', { 'plain footer': height < 450 && !await page.locator('footer .stage').isVisible(), 'contact visible': await page.locator('.contact li').first().isVisible(), 'no script errors': errors.every(e => e.endsWith('outro.json')) }, `footer ${height}px`); await close();
}
async function slow() {
  const { page, close } = await open(1440, 900, { deviceScaleFactor: 2 }, async page => {
    const cdp = await page.context().newCDPSession(page); await cdp.send('Network.enable');
    await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 40, downloadThroughput: 1.25e6, uploadThroughput: 1.25e6 });
  });
  await parkedUp(page); const p = await page.evaluate(() => log.painted), f = p.map(x => x[0]);
  report('10 Mbps', { 'a picture within 1.5 s': p[0][1] < 1500, 'parked within 8 s': p.at(-1)[1] < 8000, 'drive-in is smooth': f.length > PARKED / 2 }, `first picture ${Math.round(p[0][1])} ms, drive-in ${Math.round(p[1][1])}-${Math.round(p.at(-1)[1])} ms, ${f.length} frames shown`); await close();
}
async function smooth() {                                       // both ways through the burnout, 2.5 s each, on a 2x screen
  const { page, close } = await open(1440, 900, { deviceScaleFactor: 2 }); await parkedUp(page); await page.waitForLoadState('networkidle');
  const r = await page.evaluate(() => new Promise(done => {
    const drive = log.gaps.slice(20); log.gaps = []; log.painted = [];
    const room = document.querySelector('#pin').offsetHeight - innerHeight, start = performance.now(), order = a => a.sort((p, q) => p - q), p95 = a => order(a)[Math.floor(a.length * .95)];
    const step = () => { const t = (performance.now() - start) / 2500; scrollTo(0, Math.max(0, t < 1 ? t : 2 - t) * room); t < 2 ? requestAnimationFrame(step) : done({ drive: p95(drive), p95: p95(log.gaps), worst: log.gaps.at(-1), frames: log.painted.length, peak: log.peak / 1e6 }); };
    step();
  }));
  report('smoothness', { 'screen keeps up': r.p95 < 25 && r.drive < 25, 'most frames shown': r.frames > (LAST - PARKED) * .8, 'bounded memory': r.peak < 200 }, `95% of updates within ${r.p95.toFixed(1)} ms (drive-in ${r.drive.toFixed(1)}), worst ${r.worst.toFixed(0)}, ${r.frames} frames painted, ${r.peak.toFixed(0)} MB decoded at most`); await close();
}
try {
  await slow(); await smooth(); await handOver(); await blinkers(); await weather(); await closing();                                 // timed, so on their own
  await Promise.all([reload(), reduced(), noOutro(), plain('no script', { javaScriptEnabled: false }), plain('no marks.json', {}, page => page.route('**/marks.json', r => r.fulfill({ status: 404 })))]);
  await Promise.all([paper(), ...[[320, 640], [390, 844], [844, 390], [1000, 700], [1440, 900], [2560, 1440]].map(a => menu(...a))]);
  await Promise.all([[390, 844, 2], [768, 1024], [1440, 900], [1920, 1080], [2560, 1080]].map(a => viewport(...a)));
} finally { await browser.close(); }
assert(!bad, `${bad} checks failed`); console.log('PASS');
