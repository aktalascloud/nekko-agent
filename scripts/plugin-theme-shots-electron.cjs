// Hidden, non-focusable, off-screen window; capturePage with stayHidden. Never shown over the desktop.
// Run by plugin-theme-shots.cjs: one picture per theme (images/<id>.png) and images/preview.png.
const { app, BrowserWindow, session, screen, protocol, net } = require('electron');
const fs = require('node:fs'), path = require('node:path'), { pathToFileURL } = require('node:url');
const dir = process.env.NEKKO_SHOTS_DIR, out = process.env.NEKKO_SHOTS_OUT, manifest = JSON.parse(process.env.NEKKO_SHOTS_MANIFEST), own = manifest.contributes.themes ?? [], panel = manifest.contributes.panels?.[0], themes = own.length ? own.map((t) => t.id) : ['dark', 'light'];
const plugin = path.resolve(process.env.NEKKO_SHOTS_PLUGIN), previewed = process.env.NEKKO_SHOTS_PREVIEW || themes[0];
if (!themes.includes(previewed)) { console.error(`no theme ${previewed}: use one of ${themes.join(', ')}`); process.exit(2); }
protocol.registerSchemesAsPrivileged([{ scheme: 'nekko-mod', privileges: { standard: true, secure: true } }]);
const profile = fs.mkdtempSync(path.join(dir, 'profile-')); app.setPath('userData', profile); app.setPath('sessionData', profile);
const report = { checks: [], errors: [], captures: [] };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const W = 1280, H = 800;
app.whenReady().then(async () => {
  // The plugin's own files, as the app serves them to its frame.
  protocol.handle('nekko-mod', (r) => {
    const file = path.resolve(plugin, '.' + decodeURIComponent(new URL(r.url).pathname));
    return file.startsWith(plugin + path.sep) ? net.fetch(pathToFileURL(file).href) : new Response('', { status: 404 });
  });
  session.defaultSession.webRequest.onBeforeRequest((r, done) => done({ cancel: !/^(file:|data:|blob:|nekko-mod:)/.test(r.url) }));
  session.defaultSession.setPermissionRequestHandler((w, p, d) => d(false)); session.defaultSession.setPermissionCheckHandler(() => false);
  const left = Math.min(...screen.getAllDisplays().map((d) => d.bounds.x));
  const win = new BrowserWindow({ width: W, height: H, useContentSize: true, show: false, focusable: false, skipTaskbar: true, x: left - 5000, y: -3000, title: 'Isolated theme pictures', webPreferences: { contextIsolation: true, sandbox: true, backgroundThrottling: false } });
  win.on('focus', () => report.errors.push('OS focus taken'));
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  win.webContents.on('console-message', (e) => { if (e.level === 'error') report.errors.push(e.message); });
  const run = (s) => win.webContents.executeJavaScript(s, true);
  const stable = () => run(`(async()=>{await document.fonts.ready;let last='',n=0;for(let i=0;i<180;i++){await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));const x=JSON.stringify([document.documentElement.dataset.theme,document.documentElement.dataset.preset,innerWidth,innerHeight,document.body.innerText.length]);n=x===last?n+1:0;last=x;if(n>=8)return true}throw Error('unstable frames')})()`);
  const check = async (name, s) => { try { report.checks.push({ name, passed: !!(await run(s)) }); } catch (e) { report.checks.push({ name, passed: false, error: String(e) }); } };
  const grab = async () => { await stable(); await win.capturePage(undefined, { stayHidden: true, stayAwake: true }); await stable(); const image = await win.capturePage(undefined, { stayHidden: true, stayAwake: true }); if (image.isEmpty()) throw Error('empty capture'); return image; };
  try {
    fs.mkdirSync(out, { recursive: true });
    for (const id of themes) {
      const t = own.find((x) => x.id === id) ?? { mode: id };
      await win.loadFile(path.join(dir, 'index.html'), { query: { theme: id } });
      // Never shown: on macOS showInactive moves an off-screen window onto a display (visual-evidence runbook).
      await sleep(1200); await stable();
      if (own.length) await check(`${id}: the plugin theme is applied`, `document.documentElement.dataset.preset===${JSON.stringify(manifest.id + ':' + id)}&&document.documentElement.dataset.theme===${JSON.stringify(t.mode)}`);
      else await check(`${id}: Nekko's own theme is applied`, `document.documentElement.dataset.theme===${JSON.stringify(id)}`);
      if (own.length) await check(`${id}: its paper colour is on the page`, `document.documentElement.style.getPropertyValue('--paper').trim()===${JSON.stringify(t.paper)}`);
      await check(`${id}: the chat is shown`, `document.body.innerText.includes('withRetry')`);
      if (panel) {
        const frame = win.webContents.mainFrame.frames.find((f) => f.url.startsWith(`nekko-mod://${manifest.id}/`));
        const text = frame ? await frame.executeJavaScript('document.body.innerText') : '';
        report.checks.push({ name: `${id}: the panel is drawn`, passed: text.trim().length > 0 && !/Loading|Couldn't/.test(text), text });
      }
      if (t.arrangement === 'editor') {
        await check(`${id}: chats are tabs`, `!!document.querySelector('[role="tab"], [data-chat-tab]')`);
        await check(`${id}: the message box is a panel`, `!!document.querySelector('[data-composer-style="panel"]')`);
        await check(`${id}: the status bar is shown`, `(()=>{const r=document.querySelector('[data-status-bar]')?.getBoundingClientRect();return !!r&&r.height>0&&r.top<innerHeight-12&&/cpu/.test(document.querySelector('[data-status-bar]').innerText)})()`);
      }
      await check(`${id}: no horizontal overflow`, `document.documentElement.scrollWidth<=innerWidth+1`);
      const image = await grab();
      const file = path.join(out, `screenshot-${id}.png`); fs.writeFileSync(file, image.toPNG()); report.captures.push({ file, size: image.getSize() });
      if (id === previewed) { // A panel is one strip of the window, unreadable in a small card: its preview is the part around it.
        let shown = image;
        if (panel) {
          const r = await run(`(()=>{const r=document.querySelector('[data-plugin-surface]').getBoundingClientRect();return {left:r.left,right:r.right,bottom:r.bottom}})()`);
          const k = image.getSize().width / W, w = Math.round(r.right - r.left) + 24, h = Math.round(w * 10 / 16);
          shown = image.crop({ x: Math.round((r.left - 12) * k), y: Math.round(Math.max(0, Math.min(H, r.bottom + 12) - h) * k), width: w * k, height: h * k });
        }
        const small = shown.resize({ width: 960, height: 600, quality: 'best' }); const p = path.join(out, 'preview.png'); fs.writeFileSync(p, small.toPNG()); report.captures.push({ file: p, size: small.getSize() }); }
    }
    report.background = { focused: win.isFocused(), bounds: win.getBounds() };
  } catch (e) { report.errors.push(String(e)); try { fs.writeFileSync(path.join(dir, 'failure.png'), (await grab()).toPNG()); } catch {} }
  finally {
    fs.writeFileSync(path.join(dir, 'status.json'), JSON.stringify(report, null, 2));
    console.log(JSON.stringify({ checks: report.checks.length, failed: report.checks.filter((x) => !x.passed), errors: report.errors, captures: report.captures }, null, 2));
    win.destroy(); app.exit(report.errors.length || report.checks.some((c) => !c.passed) ? 1 : 0);
  }
});
