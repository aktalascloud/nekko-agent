const fs = require('node:fs');
const asar = require('@electron/asar');
const file = 'runtime/resources/app.asar';
const temp = fs.mkdtempSync('.scratch/desktop-');
async function stage() {
  asar.extractAll(file, temp);
  const meta = JSON.parse(fs.readFileSync(temp + '/package.json'));
  const version = fs.readFileSync('VERSION.txt', 'utf8').trim();
  if (!['0.12.1022', '0.12.1024', '0.12.1025', '0.12.1026', '0.12.1027', '0.12.1029', '0.12.1031', '0.12.1032', '0.12.1033', '0.12.1034', '0.12.1035', '0.12.1036', '0.12.1037', '0.12.1038', '0.12.1039', version].includes(meta.version)) throw Error('Wrong base release');
  fs.writeFileSync(temp + '/package.json', JSON.stringify({ ...meta, version, productName: 'Nekko Polaris' }));
  fs.rmSync(temp + '/out', { recursive: true });
  fs.cpSync('apps/desktop/out', temp + '/out', { recursive: true });
  await asar.createPackage(temp, temp + '.asar');
  fs.copyFileSync(temp + '.asar', file);
  fs.unlinkSync(temp + '.asar');
  fs.rmSync(temp, { recursive: true });
}
stage().catch(err => { console.error(err); process.exitCode = 1; });
