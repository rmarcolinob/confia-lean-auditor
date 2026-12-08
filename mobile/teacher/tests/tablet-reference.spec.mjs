import {test, expect} from '@playwright/test';
import fs from 'node:fs/promises';
import path from 'node:path';
const root=path.resolve('../..');
const shots=path.join(root,`docs/mobile/capturas-${process.env.CONFIA_MOBILE_EVIDENCE||'intervencao-05'}`);
const credentials=JSON.parse(await fs.readFile(path.join(root,'runtime/mobile-teacher/local-test-account.json')));
async function layout(page) {
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
  const nav=page.locator('.home-bottom-nav:visible');
  await expect(nav).toHaveCSS('position','fixed');
  const box=await nav.boundingBox();
  expect(box.y+box.height).toBeLessThanOrEqual(page.viewportSize().height+1);
  expect(box.y+box.height).toBeGreaterThan(page.viewportSize().height-2);
  for(const button of await nav.locator('button').all())expect((await button.boundingBox()).height).toBeGreaterThanOrEqual(44);
}
for(const [name,width,height] of [['tablet-portrait',753,1204],['tablet-landscape',1204,753]]) {
 test(`consolidated presentation and persistent bottom navigation: ${name}`,async({page})=>{
  await fs.mkdir(shots,{recursive:true});await page.setViewportSize({width,height});
  await page.goto('/mobile/');await expect(page.locator('#mobile-welcome')).toBeVisible();
  await expect(page.locator('#mobile-welcome-illustration svg')).toBeVisible();
  await page.screenshot({path:path.join(shots,`${name}-welcome.png`),fullPage:true});
  await page.locator('.mobile-continue').click();await expect(page.locator('#mobile-login')).toBeVisible();
  await page.screenshot({path:path.join(shots,`${name}-login.png`),fullPage:true});
  await page.locator('#login').fill(credentials.login);await page.locator('#password').fill(credentials.password);
  await page.locator('#login-form button').click();await expect(page.locator('.tme-home')).toHaveAttribute('data-state','success');
  await expect(page.locator('.home-engine')).toHaveCount(2);await expect(page.locator('.home-action')).toHaveCount(4);
  await layout(page);await page.screenshot({path:path.join(shots,`${name}-home.png`),fullPage:true});
  for(const [selector,label] of [['.home-engine-specialized','specialized'],['.home-engine-dynamic','dynamic'],['[data-action="activities"]','activities'],['[data-action="cases"]','queue'],['[data-action="results"]','results'],['[data-action="received"]','received']]) {
   await page.locator(selector).click();await page.waitForLoadState('networkidle');await layout(page);
   await page.screenshot({path:path.join(shots,`${name}-${label}.png`),fullPage:true});
   await page.goto('/mobile/');await expect(page.locator('.tme-home')).toHaveAttribute('data-state','success');
  }
 });
}
