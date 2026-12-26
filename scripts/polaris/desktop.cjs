const fs = require('node:fs');
const asar = require('@electron/asar');
const file = 'runtime/resources/app.asar';
const temp = fs.mkdtempSync('.scratch/desktop-');
async function stage() {
  asar.extractAll(file, temp);
  const meta = JSON.parse(fs.readFileSync(temp + '/package.json'));
  if (meta.version !== '0.12.1022') throw Error('Wrong base release');
  fs.rmSync(temp + '/out', { recursive: true });
  fs.cpSync('apps/desktop/out', temp + '/out', { recursive: true });
  await asar.createPackage(temp, temp + '.asar');
  fs.copyFileSync(temp + '.asar', file);
  fs.unlinkSync(temp + '.asar');
  fs.rmSync(temp, { recursive: true });
}
stage().catch(err => { console.error(err); process.exitCode = 1; });
