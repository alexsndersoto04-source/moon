import { cpSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';

const root = resolve(fileURLToPath(new URL('..', import.meta.url)));
const src = join(root, 'src');
const outputs = [join(root, 'dist'), join(root, 'android/app/src/main/assets')];
const include = ['index.html', 'manifest.webmanifest', 'sw.js', 'styles', 'js'];

for (const output of outputs) {
  rmSync(output, { recursive: true, force: true });
  mkdirSync(output, { recursive: true });
  for (const entry of include) cpSync(join(src, entry), join(output, entry), { recursive: true });
  // Android WebView carga file://. Un bundle clásico evita restricciones CORS de módulos ES.
  const indexFile = join(output, 'index.html');
  const html = readFileSync(indexFile, 'utf8').replace(
    '<script type="module" src="js/main.js"></script>',
    '<script src="js/bundle.js"></script>',
  );
  writeFileSync(indexFile, html);
  mkdirSync(join(output, 'assets/runtime'), { recursive: true });
  for (const file of readdirSync(join(src, 'assets/runtime'))) {
    if (/\.(webp|png|json)$/.test(file)) cpSync(join(src, 'assets/runtime', file), join(output, 'assets/runtime', file));
  }
}
await build({
  entryPoints: [join(src, 'js/main.js')],
  outfile: join(root, 'dist/js/bundle.js'),
  bundle: true,
  format: 'iife',
  target: ['es2020', 'chrome80'],
  minify: true,
  legalComments: 'none',
});
cpSync(join(root, 'dist/js/bundle.js'), join(root, 'android/app/src/main/assets/js/bundle.js'));

writeFileSync(join(root, 'dist/build-info.json'), JSON.stringify({ game: 'NÉMORA', version: '1.0.0', builtAt: new Date().toISOString() }, null, 2));
console.log('Build web y assets Android generados.');
for (const output of outputs) {
  let bytes = 0;
  const walk = dir => { for (const f of readdirSync(dir)) { const p = join(dir, f); const s = statSync(p); s.isDirectory() ? walk(p) : bytes += s.size; } };
  walk(output);
  console.log(`${output}: ${(bytes / 1024 / 1024).toFixed(2)} MiB`);
}
