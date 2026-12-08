import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile, access} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {createServer} from 'node:http';
import {spawnSync} from 'node:child_process';
import vm from 'node:vm';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {chromium} from '@playwright/test';
const here = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const root = path.resolve(here, '../..');
const out = path.join(here, 'dist');
const read = (file) => readFile(path.join(out,file), 'utf8');

test('bundle is deterministic and static references resolve to public packaged files', async () => {
  const before = await read('asset-manifest.json');
  const result = spawnSync(process.execPath, ['build.mjs'], {cwd:here, encoding:'utf8'});
  assert.equal(result.status, 0, result.stderr);
  assert.equal(await read('asset-manifest.json'), before);
  const files = JSON.parse(before);
  for (const [file, hash] of Object.entries(files)) {
    const bytes = await readFile(path.join(out,file));
    assert.equal(createHash('sha256').update(bytes).digest('hex'), hash, file);
    assert.match(file, /^(index\.html|build-status\.json|mobile\/|static\/)/);
    assert.doesNotMatch(file, /(?:runtime|\.env|keystore|local-test-account|\.db|\.sqlite)/);
    if (/\.(html|css)$/.test(file)) {
      const text = bytes.toString('utf8');
      const refs = file.endsWith('.html') ? [...text.matchAll(/(?:src|href)=["']([^"']+)["']/g)].map(m=>m[1]) : [...text.matchAll(/url\(\s*["']?([^\s"')]+)["']?\s*\)/g)].map(m=>m[1]);
      for (const ref of refs) {
        if (/^(data:|#|https?:)/.test(ref)) continue;
        const target = new URL(ref, 'https://localhost/'+file).pathname.slice(1);
        // API/navigation links remain dynamic; linked scripts/styles/images/fonts must exist.
        if (/\.(js|css|svg|png|woff2?|ttf|html)$/.test(target)) await access(path.join(out,target));
      }
    }
  }
});

test('six route mappings retain queries and hashes without leaving the bundle origin', async () => {
  const context = {window:{location:{origin:'https://localhost',href:'https://localhost/index.html',assign(v){this.last=v;}},fetch(){throw Error('Unexpected network');}}, URL, AbortController,setTimeout,clearTimeout};
  vm.createContext(context);
  vm.runInContext(await read('mobile/config.js'), context);
  vm.runInContext(await read('mobile/assets/client.js'), context);
  const api = context.window.ConfiaMobile;
  const expected = {specialized:'/mobile/workspace.html?view=new&mode=specialized',dynamic:'/mobile/workspace.html?view=new&mode=dynamic',activities:'/mobile/institutional.html#teacher/exams',cases:'/mobile/workspace.html?view=queue',results:'/mobile/workspace.html?view=results',received:'/mobile/institutional.html#teacher/submissions'};
  for(const [key,value] of Object.entries(expected)) {api.navigate(key); assert.equal(context.window.location.last,value); await access(path.join(out,value.split(/[?#]/)[0]));}
  api.navigate('cases',{exam:'local exam/1'}); assert.equal(new URL(context.window.location.last,'https://localhost').searchParams.get('exam'),'local exam/1');
  assert.equal(api.page('/mobile/?reason=expired#login'),'/mobile/index.html?reason=expired#login');
});

test('native-origin transport fails closed before any network or credential transfer', async () => {
  let calls=0;
  const context = {window:{location:{origin:'https://localhost',href:'https://localhost/index.html'},fetch(){calls++;}},URL,AbortController,setTimeout,clearTimeout};
  vm.createContext(context); vm.runInContext(await read('mobile/config.js'),context); vm.runInContext(await read('mobile/assets/client.js'),context);
  await assert.rejects(context.window.ConfiaMobile.request('/auth/me'),/mesma origem/);
  assert.equal(calls,0);
});

test('distribution build is rejected and development transport stays constrained', async () => {
  const result = spawnSync(process.execPath,['build.mjs'],{cwd:here,env:{...process.env,CONFIA_MOBILE_BUILD_ENV:'production'},encoding:'utf8'});
  assert.notEqual(result.status,0); assert.match(result.stderr,/Distribution blocked/);
  const badBase = spawnSync(process.execPath,['build.mjs'],{cwd:here,env:{...process.env,CONFIA_MOBILE_API_BASE_URL:'http://example.invalid'},encoding:'utf8'});
  assert.notEqual(badBase.status,0); assert.match(badBase.stderr,/HTTP is restricted/);
  const config=JSON.parse(await readFile(path.join(here,'capacitor.config.json'),'utf8'));
  assert.equal(config.server.url,undefined); assert.equal(config.server.allowNavigation,undefined);
  assert.equal(config.plugins.CapacitorHttp.enabled,false); assert.equal(config.android.allowMixedContent,false);
  const manifest=await readFile(path.join(here,'android/app/src/main/AndroidManifest.xml'),'utf8');
  assert.deepEqual([...manifest.matchAll(/<uses-permission android:name="([^"]+)"/g)].map(m=>m[1]),['android.permission.INTERNET']);
});

test('local test secrets do not enter dist, Android assets or versionable files', async () => {
  const credentials=JSON.parse(await readFile(path.join(root,'runtime/mobile-teacher/local-test-account.json'),'utf8'));
  const files=Object.keys(JSON.parse(await read('asset-manifest.json')));
  for(const file of files) {
    for(const base of [out,path.join(here,'android/app/src/main/assets/public')]) {
      const bytes=await readFile(path.join(base,file));
      assert.ok(!bytes.includes(Buffer.from(credentials.password)), 'Secret scan failed (content suppressed)');
    }
  }
  const ignored=spawnSync('git',['check-ignore','runtime/mobile-teacher/local-test-account.json','mobile/teacher/dist/index.html','mobile/teacher/android/app/src/main/assets/public/index.html'],{cwd:root,encoding:'utf8'});
  assert.equal(ignored.status,0); assert.equal(ignored.stdout.trim().split('\n').length,3);
});

test('desktop Chrome serves bundled entry and shows the native session blocker without API traffic', async () => {
  const requests=[];
  const server=createServer(async(req,res)=>{
    const filename=new URL(req.url,'http://localhost').pathname;
    requests.push(filename);
    const target=path.join(out,filename==='/'?'index.html':filename);
    if(!target.startsWith(out+path.sep)) {res.writeHead(403);res.end();return;}
    try {const data=await readFile(target); res.setHeader('Content-Type',target.endsWith('.js')?'text/javascript':target.endsWith('.css')?'text/css':target.endsWith('.svg')?'image/svg+xml':'text/html');res.end(data);}
    catch{res.writeHead(404);res.end();}
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  let browser;
  try {
    browser=await chromium.launch({executablePath:process.env.CONFIA_MOBILE_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
    const page=await browser.newPage({viewport:{width:390,height:844}});
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    await page.goto('http://127.0.0.1:'+server.address().port+'/index.html');
    await page.getByText('Este ambiente exige aplicativo e API na mesma origem.',{exact:false}).waitFor();
    assert.equal(await page.locator('#mobile-home').isVisible(),false);
    assert.equal(requests.some(p=>p.startsWith('/auth/')||p.startsWith('/tme/')),false);
    assert.deepEqual(errors,[]);
  } finally {await browser?.close(); await new Promise(resolve=>server.close(resolve));}
});
