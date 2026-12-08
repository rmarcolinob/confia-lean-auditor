// Generate Android launcher resources from the existing HTML wordmark and ribbons.
// These are build resources, not screenshots/evidence of running on Android.
import {readFile, writeFile, mkdir} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {chromium} from '@playwright/test';
const here = path.dirname(fileURLToPath(import.meta.url));
const staticRoot = path.resolve(here, '../../app/confia_lean_auditor/static');
const res = path.join(here, 'android/app/src/main/res');
const css = await Promise.all(['design-system.css', 'tme/tme-theme.css', 'tme/home.css'].map(f => readFile(path.join(staticRoot, f), 'utf8')));
const entry = await readFile(path.join(here, 'src/index.html'), 'utf8');
const wordmark = entry.match(/<a class="home-brand"[^>]*>(<strong>.*?<\/strong>)/)[1];
const ribbons = await readFile(path.join(staticRoot, 'tme/home-ribbons.svg'), 'utf8');
const browser = await chromium.launch({executablePath: process.env.CONFIA_MOBILE_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
try {
  for (const [density, scale] of Object.entries({mdpi:1, hdpi:1.5, xhdpi:2, xxhdpi:3, xxxhdpi:4})) {
    const folder = path.join(res, 'mipmap-' + density); await mkdir(folder, {recursive: true});
    for (const [file, foreground] of [['ic_launcher',false], ['ic_launcher_round',false], ['ic_launcher_foreground',true]]) {
      const context = await browser.newContext({viewport:{width:108,height:108}, deviceScaleFactor:(foreground ? 1 : 48/108)*scale});
      const page = await context.newPage();
      await page.setContent(`<style>${css.join('\n')}html,body{margin:0;width:108px;height:108px;background:${foreground?'transparent':'white'};overflow:hidden}.home-brand{position:absolute;left:0;top:34px;width:108px;justify-content:center;transform:scale(.56)}.ribbons{position:absolute;left:23px;top:56px;width:62px;height:23px}.ribbons svg{width:100%;height:100%}</style><div class="home-brand">${wordmark}</div><div class="ribbons">${ribbons}</div>`);
      await page.screenshot({path:path.join(folder, file+'.png'), omitBackground:foreground});
      await context.close();
    }
  }
} finally {await browser.close();}
await writeFile(path.join(res, 'values/ic_launcher_background.xml'), '<?xml version="1.0" encoding="utf-8"?><resources><color name="ic_launcher_background">#FFFFFF</color></resources>\n');
const token = name => {
  const value = css[1].match(new RegExp('--confia-' + name + ':\\s*(#[0-9A-Fa-f]{6})'))?.[1];
  if (!value) throw Error('Missing shared color token: ' + name);
  return value;
};
await writeFile(path.join(res, 'values/colors.xml'), '<?xml version="1.0" encoding="utf-8"?><resources>' +
  '<color name="colorPrimary">' + token('navy') + '</color>' +
  '<color name="colorPrimaryDark">' + token('navy') + '</color>' +
  '<color name="colorAccent">' + token('blue') + '</color></resources>\n');
console.log('Android branding rendered from existing public wordmark/styles/ribbons; no device validation.');
