// Agents panel rows: the title has its line to itself, and one three-dot button opens the row's menu.
// NEKKO_FIXTURE=agent-title-fixture.tsx NEKKO_SANDBOX=agent-title-sandbox.cjs node apps/desktop/scripts/chat-search-integration.cjs
// Add NEKKO_TEST_REVISION=<base> for the before captures.
const { app, BrowserWindow, session } = require('electron');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const out = process.env.NEKKO_INTEGRATION_OUT;
const before = !!process.env.NEKKO_TEST_REVISION;
const phase = before ? 'before' : 'after';
app.setPath('userData', path.join(out, 'profile-' + phase));
app.disableHardwareAcceleration();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const report = { phase, captures: [], checks: [], errors: [] };
/** A value as source for the page's scripts, with what could end a script or a line escaped. */
const literal = (value) => JSON.stringify(value).replace(/[<>\u2028\u2029]/g, (c) => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));

app.whenReady().then(async () => {
  session.defaultSession.webRequest.onBeforeRequest((d, done) => done({ cancel: !/^(file:|data:|blob:)/.test(d.url) }));
  session.defaultSession.setPermissionRequestHandler((_w, _p, done) => done(false));
  const win = new BrowserWindow({ width: 900, height: 560, useContentSize: true, show: false, focusable: false, skipTaskbar: true, webPreferences: { offscreen: true, sandbox: true, contextIsolation: true, backgroundThrottling: false } });
  win.webContents.on('console-message', (e) => { if (e.level === 'error') report.errors.push(e.message.slice(0, 300)); });
  const run = (s) => win.webContents.executeJavaScript(s, true);
  const check = (name, ok) => report.checks.push({ name, ok: !!ok });
  const shot = async (name, width = 620) => {
    win.webContents.invalidate(); await sleep(250);
    const file = path.join(out, `${phase}-${name}.png`);
    fs.writeFileSync(file, (await win.capturePage({ x: 0, y: 0, width, height: 480 }, { stayHidden: true })).toPNG());
    report.captures.push(file);
  };
  const row = "[data-agent-card='chat:d2'] .agent-chip";
  const point = (sel) => run(`(() => { const r = [...document.querySelectorAll(${literal(sel)})].find((e) => e.getBoundingClientRect().height).getBoundingClientRect(); return { x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2) }; })()`);
  const move = (at) => win.webContents.sendInputEvent({ type: 'mouseMove', ...at });
  const press = async (sel) => { const at = await point(sel); move(at); await sleep(60); for (const type of ['mouseDown', 'mouseUp']) win.webContents.sendInputEvent({ type, ...at, button: 'left', clickCount: 1 }); await sleep(260); };
  const menuOpen = () => run("!!document.querySelector('.context-menu')");
  try {
    await win.loadFile(path.join(out, 'index.html'));
    for (let i = 0; i < 80 && !await run(`!!document.querySelector(${literal(row)})`); i++) await sleep(80);
    await sleep(500);
    for (const theme of ['dark', 'light']) {
      await run(`document.documentElement.dataset.theme = '${theme}'; document.documentElement.dataset.preset = '${theme === 'dark' ? 'x-plum-dark' : 'light-nekko'}'`);
      move({ x: 880, y: 540 }); await sleep(200);
      await shot(theme + '-rows');
      move(await point(row)); await sleep(200);
      await shot(theme + '-hover');
      if (before) continue;
      await press(row + ' [data-agent-menu]');
      check(theme + ': the three dots open the menu', await menuOpen());
      check(theme + ': under the button', await run("(() => { const b = document.querySelector('[data-agent-menu][aria-expanded=true]').getBoundingClientRect(), m = document.querySelector('.context-menu').getBoundingClientRect(); return m.top >= b.bottom && m.top - b.bottom < 8; })()"));
      check(theme + ': Rename and Archive are in it', await run("['Rename', 'Archive', 'Delete permanently'].every((t) => [...document.querySelectorAll('.context-menu [role=menuitem]')].some((e) => e.textContent === t))"));
      await shot(theme + '-menu');
      await press(row + ' [data-agent-menu]');
      check(theme + ': a second press closes it', !await menuOpen());
    }
    if (!before) {
      check('the time is on the second line', await run(`!!document.querySelector(${literal(row + ' .agent-chip-model time')})`));
      await run(`document.querySelector(${literal(row + ' [data-agent-menu]')}).focus()`);
      for (const type of ['keyDown', 'char', 'keyUp']) win.webContents.sendInputEvent({ type, keyCode: type === 'char' ? '\r' : 'Enter' });
      await sleep(260);
      check('Enter opens the menu, not the chat', await menuOpen() && !(await run('window.opened ?? 0')));
      win.webContents.sendInputEvent({ type: 'keyDown', keyCode: 'Escape' }); await sleep(200);
      check('Escape gives the focus back to the button', await run("!document.querySelector('.context-menu') && document.activeElement.hasAttribute('data-agent-menu')"));
      await press(row + ' [data-agent-menu]');
      await run("[...document.querySelectorAll('.context-menu [role=menuitem]')].find((e) => e.textContent === 'Rename').click()"); await sleep(200);
      check('Rename turns the title into a field that holds the focus', await run(`document.activeElement === document.querySelector(${literal(row + ' input')})`));
      win.webContents.sendInputEvent({ type: 'keyDown', keyCode: 'Escape' }); await sleep(150);
    }
    await run("document.activeElement?.blur(); document.documentElement.dataset.themeDensity = 'compact'"); move({ x: 880, y: 540 }); await sleep(400);
    await shot('compact');
    if (!before) {
      check('compact keeps the time beside the title', await run(`document.querySelector(${literal(row + ' .agent-chip-time-compact')}).getBoundingClientRect().width > 0`));
      check('compact rows stay inside the panel', await run(`(() => { const r = document.querySelector(${literal(row)}).getBoundingClientRect(), p = document.querySelector('[data-agent-panel]').getBoundingClientRect(); return r.right <= p.right; })()`));
    }
    assert.equal(win.isVisible(), false);
  } catch (e) { report.errors.push(String(e.stack || e)); }
  fs.writeFileSync(path.join(out, phase + '-report.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
  app.exit(report.errors.length || report.checks.some((c) => !c.ok) ? 1 : 0);
});
