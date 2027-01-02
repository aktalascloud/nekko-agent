// Hidden evidence for the model picker's Local and Cloud parts (#6415): apart, tinted, and one press between them.
// NEKKO_PICKER_SANDBOX=model-picker-parts-sandbox.cjs node apps/desktop/scripts/model-picker-viewport-integration.cjs before|after
const { app, BrowserWindow, session } = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const { outputDir, useProfile, isolate, sleep } = require('./evidence-runtime.cjs');
const out = outputDir();
useProfile(app, out);
app.whenReady().then(async () => {
  isolate(session);
  const win = new BrowserWindow({ width: 560, height: 620, useContentSize: true, show: false, focusable: false, skipTaskbar: true, webPreferences: { offscreen: true, sandbox: true, contextIsolation: true, backgroundThrottling: false } });
  const report = { checks: [], errors: [] };
  win.webContents.on('console-message', (e) => { if (e.level === 'error') report.errors.push(e.message.slice(0, 300)); });
  const run = (code) => win.webContents.executeJavaScript(code, true);
  const shot = async (name) => { win.webContents.invalidate(); await sleep(400); fs.writeFileSync(path.join(out, `${name}.png`), (await win.capturePage(undefined, { stayHidden: true })).toPNG()); };
  const at = (id) => `Math.round(document.querySelector('[data-model-part=${id}]').getBoundingClientRect().top - document.querySelector('[data-model-scroll]').getBoundingClientRect().top)`;
  try {
    await win.loadFile(path.join(out, 'index.html'));
    await sleep(900);
    for (const theme of ['dark', 'light']) {
      await run(`document.documentElement.dataset.theme = '${theme}'`);
      if (!(await run("!!document.querySelector('[data-model-picker]')"))) await run("document.querySelector('[data-model-trigger]').click()");
      await sleep(600);
      await run("document.querySelector('[data-model-scroll]').scrollTop = 0"); await shot(`${theme}-top`);
      await run("document.querySelector('[data-model-scroll]').scrollTop = 150"); await shot(`${theme}-between`);
      if (process.env.NEKKO_PICKER_STAGE === 'before') continue; // It has no jump row.
      await run("document.querySelectorAll('[data-model-jump] button')[1].click()"); await sleep(900); await shot(`${theme}-cloud`);
      report.checks.push({ name: `${theme}: Cloud at the top, or as far as the list goes`, ok: await run(`Math.abs(${at('cloud')}) <= 1 || (() => { const l = document.querySelector('[data-model-scroll]'); return l.scrollTop + l.clientHeight >= l.scrollHeight - 2; })()`) });
      report.checks.push({ name: `${theme}: Cloud is lit`, ok: await run("document.querySelectorAll('[data-model-jump] button')[1].getAttribute('aria-current') === 'true'") });
      await run("document.querySelectorAll('[data-model-jump] button')[0].click()"); await sleep(900);
      report.checks.push({ name: `${theme}: back at Local`, ok: await run(`Math.abs(${at('local')}) <= 1 && document.querySelectorAll('[data-model-jump] button')[0].getAttribute('aria-current') === 'true'`) });
    }
    if (win.isVisible()) throw Error('fixture became visible');
  } catch (e) { report.errors.push(String(e.stack || e)); }
  fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report));
  app.exit(report.errors.length || report.checks.some((c) => !c.ok) ? 1 : 0);
});
