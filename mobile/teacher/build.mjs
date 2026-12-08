// Deterministic public web resources. No backend import, data store or credentials.
import {cp, mkdir, readFile, writeFile, readdir, rm, lstat} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '../..');
const staticRoot = path.join(root, 'app/confia_lean_auditor/static');
const out = path.join(here, 'dist');
const nativeSessionEnabled = process.env.CONFIA_MOBILE_NATIVE_SESSION === '1';
const base = process.env.CONFIA_MOBILE_API_BASE_URL || 'http://localhost:8891';
if (process.env.CONFIA_MOBILE_BUILD_ENV && process.env.CONFIA_MOBILE_BUILD_ENV !== 'development') {
  throw Error('Distribution blocked: native authentication and Android validation are pending.');
}
const url = new URL(base);
if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.search || url.hash || url.pathname !== '/') throw Error('API base must be an HTTP(S) origin');
if (url.protocol === 'http:' && url.origin !== 'http://localhost:8891') throw Error('HTTP is restricted to localhost:8891 development configuration.');
const capacitor = JSON.parse(await readFile(path.join(here, 'capacitor.config.json')));
if (capacitor.server?.url || capacitor.server?.allowNavigation?.length || capacitor.server?.cleartext || capacitor.android?.allowMixedContent) throw Error('Remote loading or broad navigation/transport exceptions are not allowed.');
const python = process.env.CONFIA_MOBILE_PYTHON || path.join(root, '.venv/bin/python');
const exported = spawnSync(python, ['-B', path.join(root, 'scripts/mobile/export_documents.py')], {encoding: 'utf8', maxBuffer: 4 * 1024 * 1024});
if (exported.status !== 0) throw Error(exported.stderr || exported.error?.message || 'HTML export failed');
const docs = JSON.parse(exported.stdout);
const entry = await readFile(path.join(here, 'src/index.html'), 'utf8');
docs['index.html'] = entry;
docs['mobile/index.html'] = entry;
// Refuse symlinks before replacing this exclusively generated output directory.
const stat = await lstat(out).catch(() => null);
if (stat?.isSymbolicLink()) throw Error('dist cannot be a symlink');
await rm(out, {recursive: true, force: true});
await mkdir(out, {recursive: true});
for (const file of ['app.js', 'client.js', 'bridge.js', 'mobile.css', 'reference.css']) {
  await mkdir(path.join(out, 'mobile/assets'), {recursive: true});
  await cp(path.join(here, 'src', file), path.join(out, 'mobile/assets', file));
}
const pages = {'/mobile/': '/mobile/index.html', '/mobile/workspace': '/mobile/workspace.html', '/mobile/institutional': '/mobile/institutional.html'};
const pending = new Set();
function references(text, pathname) {
  for (const match of text.matchAll(/(?:src|href)=["'](\/static\/[^"']+)["']/g)) pending.add(new URL(match[1], 'https://localhost').pathname.slice(8));
  // Static references created by the shared JS (no dynamically constructed data paths).
  for (const match of text.matchAll(/["'`](\/static\/[^"'`\s${}]+\.(?:js|css|svg|png|jpg|webp|woff2?|ttf)(?:\?[^"'`\s]*)?)["'`]/g)) pending.add(new URL(match[1], 'https://localhost').pathname.slice(8));
  if (pathname.endsWith('.css')) {
    for (const match of text.matchAll(/url\(\s*["']?([^\s"')]+)["']?\s*\)/g)) {
      if (/^(data:|https?:|#)/.test(match[1])) continue;
      const resource = new URL(match[1], 'https://localhost/static/' + pathname).pathname;
      if (!resource.startsWith('/static/')) throw Error('Unexpected CSS dependency: ' + resource);
      pending.add(resource.slice(8));
    }
  }
}
for (const [file, html] of Object.entries(docs)) {
  references(html, file);
  await mkdir(path.dirname(path.join(out, file)), {recursive: true});
  // Direct brand links need a real file in the native virtual filesystem.
  await writeFile(path.join(out, file), html.replaceAll('href="/mobile/"', 'href="/mobile/index.html"'));
}
const copied = new Set();
while (pending.size) {
  const file = [...pending].sort()[0]; pending.delete(file);
  if (copied.has(file)) continue;
  if (file.includes('..') || !/\.(js|css|svg|png|jpg|webp|gif|ico|woff2?|ttf|otf)$/.test(file)) throw Error('Unexpected public dependency: ' + file);
  const src = path.join(staticRoot, file);
  if ((await lstat(src)).isSymbolicLink()) throw Error('Static dependency is a symlink: ' + file);
  const data = await readFile(src); copied.add(file);
  await mkdir(path.dirname(path.join(out, 'static', file)), {recursive: true});
  await writeFile(path.join(out, 'static', file), data);
  if (/\.(js|css)$/.test(file)) references(data.toString('utf8'), file);
}
await writeFile(path.join(out, 'mobile/config.js'), 'window.ConfiaMobileConfig=' + JSON.stringify({apiBaseUrl: url.origin, environment: 'development', transport: nativeSessionEnabled ? 'native-opaque-session' : 'same-origin-session', packaged: true, nativeRuntimeValidated: false, nativeSessionEnabled, pages}) + ';');
await writeFile(path.join(out, 'build-status.json'), JSON.stringify({webAssets: true, legacyWorkspacesBundled: true, nativeRuntimeValidated: false, nativeTransportImplemented: true, nativeSessionEnabled, androidBuildTested: false, releaseAllowed: false}, null, 2));
const hashes = {};
async function manifest(folder) {
  for (const item of (await readdir(folder, {withFileTypes: true})).sort((a,b) => a.name.localeCompare(b.name, 'en'))) {
    const file = path.join(folder, item.name);
    if (item.isDirectory()) await manifest(file);
    else hashes[path.relative(out, file)] = createHash('sha256').update(await readFile(file)).digest('hex');
  }
}
await manifest(out);
await writeFile(path.join(out, 'asset-manifest.json'), JSON.stringify(hashes, null, 2) + '\n');
console.log(`Prepared ${Object.keys(hashes).length} public assets, including shared workspace documents. Web assets generated; native transport opt-in=${nativeSessionEnabled}; this step does not compile an APK.`);

// The exact operation list is shared with the backend; native code never accepts an arbitrary URL.
const nativeRoutes = JSON.parse(await readFile(path.join(here, 'native-routes.json')));
for (const route of nativeRoutes) route.regex = route.path.replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\{[^}]+\}/g, '[A-Za-z0-9_:-]+');
await writeFile(path.join(here, 'android/app/src/main/assets/confia-native-routes.json'), JSON.stringify(nativeRoutes, null, 2) + '\n');
