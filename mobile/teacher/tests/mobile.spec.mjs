import {test, expect} from '@playwright/test';
import fs from 'node:fs/promises';
import path from 'node:path';
const root = path.resolve('../..');
const screenshots = path.join(root, `docs/mobile/capturas-${process.env.CONFIA_MOBILE_EVIDENCE || 'intervencao-02'}`);
const credentials = JSON.parse(await fs.readFile(path.join(root,'runtime/mobile-teacher/local-test-account.json')));
await fs.mkdir(screenshots,{recursive:true});
async function login(page) {
  await page.goto('/mobile/#login');
  await page.reload();
  await page.locator('#mobile-login').waitFor({state:'visible'});
  await page.locator('#login').fill(credentials.login);
  await page.locator('#password').fill(credentials.password);
  await page.locator('#login-form button').click();
  await expect(page.locator('.tme-home')).toHaveAttribute('data-state','success');
}
async function noOverflow(page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
}
for (const [width,height] of [[360,800],[390,844],[430,932],[768,1024]]) {
  test(`real auth, six routes and viewport ${width}x${height}`, async ({page}) => {
    await page.setViewportSize({width,height});
    const errors=[]; page.on('pageerror',e=>errors.push(e.message));
    page.on('response',r=>{if (/\/(static|mobile\/assets)\//.test(r.url()) && r.status() >= 400) errors.push('Asset '+r.status()+' '+r.url());});
    await page.goto('/mobile/');
    await expect(page.locator('#mobile-welcome')).toBeVisible(); await noOverflow(page);
    await page.screenshot({path:path.join(screenshots,`abertura-${width}x${height}.png`),fullPage:true});
    await page.locator('.mobile-continue').click();
    await expect(page.locator('#mobile-login')).toBeVisible(); await noOverflow(page);
    await page.locator('#login').focus();
    expect(await page.locator('#login').evaluate(el=>getComputedStyle(el).fontSize)).toBe('16px');
    await page.screenshot({path:path.join(screenshots,`autenticacao-${width}x${height}.png`),fullPage:true});
    await login(page); await noOverflow(page);
    await expect(page.locator('.home-engine')).toHaveCount(2);
    await expect(page.locator('.home-action')).toHaveCount(4);
    await expect(page.locator('.home-primary')).toBeDisabled();
    const sizes=await page.locator('.home-engine').evaluateAll(nodes=>nodes.map(n=>({width:n.getBoundingClientRect().width,height:n.getBoundingClientRect().height})));
    expect(sizes[0]).toEqual(sizes[1]);
    for(const button of await page.locator('#mobile-bottom-nav button').all()) expect((await button.boundingBox()).height).toBeGreaterThanOrEqual(44);
    await page.screenshot({path:path.join(screenshots,`home-${width}x${height}.png`),fullPage:true});
    for(const [selector,target,name] of [
      ['.home-engine-specialized','mode=specialized','specialized'],['.home-engine-dynamic','mode=dynamic','dynamic'],
      ['[data-action="activities"]','#teacher/exams','atividades'],['[data-action="cases"]','view=queue','fila'],
      ['[data-action="results"]','view=results','resultados'],['[data-action="received"]','#teacher/submissions','turma']]) {
      await page.locator(selector).click(); await expect(page).toHaveURL(new RegExp(target));
      await page.waitForLoadState('networkidle'); await noOverflow(page);
      const nav = page.locator('.home-bottom-nav:visible');
      await expect(nav).toHaveCSS('position','fixed');
      await expect(nav).toHaveCSS('background-color','rgb(255, 255, 255)');
      if(['atividades','turma'].includes(name)) await expect(page.locator('#mobile-context-notice')).toContainText('não possui escola ou turma');
      await page.screenshot({path:path.join(screenshots,`${name}-${width}x${height}.png`),fullPage:true});
      await page.goBack(); await expect(page.locator('.tme-home')).toHaveAttribute('data-state','success');
    }
    await page.locator('#mobile-bottom-nav [data-view="cases"]').click();
    await expect(page).toHaveURL(/view=queue/);
    await page.locator('#home-bottom-nav [data-view="home"]').click();
    await expect(page.locator('.tme-home')).toHaveAttribute('data-state','success');
    await page.locator('#mobile-avatar').click(); await page.locator('#mobile-logout').click();
    await expect(page.locator('#login-message')).toHaveText('Sessão encerrada.');
    expect((await page.request.get('/auth/me')).status()).toBe(401);
    expect(errors).toEqual([]);
  });
}
test('invalid credentials, network failure and expired session',async({page,context})=>{
  await page.setViewportSize({width:390,height:844}); await page.goto('/mobile/#login');
  await page.locator('#login').fill(credentials.login); await page.locator('#password').fill('invalid');
  await page.locator('#login-form button').click(); await expect(page.locator('#login-message')).toContainText('inválidos');
  await page.screenshot({path:path.join(screenshots,'login-invalido.png'),fullPage:true});
  await page.route('**/auth/me',route=>route.abort()); await page.reload();
  await expect(page.locator('#mobile-status')).toContainText('Não foi possível conectar');
  await page.screenshot({path:path.join(screenshots,'servidor-indisponivel.png'),fullPage:true}); await page.unroute('**/auth/me');
  await login(page);
  await page.route('**/tme/home-summary?*',async route=>{await new Promise(r=>setTimeout(r,700));await route.continue();});
  await page.reload(); await expect(page.locator('.tme-home')).toHaveAttribute('data-state','loading');
  await page.screenshot({path:path.join(screenshots,'carregamento.png'),fullPage:true});
  await expect(page.locator('.tme-home')).toHaveAttribute('data-state','success'); await page.unroute('**/tme/home-summary?*');
  await page.route('**/tme/home-summary?*',route=>route.abort()); await page.reload();
  await expect(page.locator('.home-error')).toBeVisible(); await page.screenshot({path:path.join(screenshots,'indicadores-indisponiveis.png'),fullPage:true});
  await page.unroute('**/tme/home-summary?*'); await page.getByRole('button',{name:'Tentar novamente'}).click();
  await expect(page.locator('.tme-home')).toHaveAttribute('data-state','success');
  // Revoke the real session from the backend; no synthetic auth response.
  expect((await page.request.post('/auth/logout',{headers:{Origin:'http://localhost:8891'}})).status()).toBe(204);
  await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
  await expect(page.locator('#login-message')).toContainText('expirou');
  await expect(page.locator('#mobile-home')).toBeEmpty();
  await page.screenshot({path:path.join(screenshots,'sessao-expirada.png'),fullPage:true});
});
test('desktop document retains original presentation',async({page})=>{
  await page.setViewportSize({width:1440,height:1000});await login(page);
  await page.goto('/tme?view=home');await expect(page.locator('.tme-home')).toHaveAttribute('data-state','success');
  await expect(page.locator('body')).not.toHaveAttribute('data-mobile','true');
  expect(await page.locator('link[href*="/mobile/"]').count()).toBe(0);await noOverflow(page);
  await page.screenshot({path:path.join(screenshots,'desktop-1440x1000.png'),fullPage:true});
});
test('short visual area keeps login usable without horizontal overflow',async({page})=>{
  await page.setViewportSize({width:390,height:460});await page.goto('/mobile/#login');
  await page.locator('#login').fill(credentials.login);await page.locator('#password').focus();
  await page.locator('#login-form button').scrollIntoViewIfNeeded();
  await expect(page.locator('#login-form button')).toBeInViewport();await noOverflow(page);
  await page.screenshot({path:path.join(screenshots,'area-reduzida-390x460.png'),fullPage:true});
});
test('exam progress destinations preserve the real route and filter',async({page})=>{
  await login(page);await page.getByRole('button',{name:'Ver todas',exact:true}).click();
  await expect(page).toHaveURL(/\/mobile\/workspace\?view=exams/);
  await page.goto('/mobile/');await expect(page.locator('.tme-home')).toHaveAttribute('data-state','success');
  await page.evaluate(()=>window.ConfiaMobile.navigate('cases',{exam:'turma/2026'}));
  await expect(page).toHaveURL(/view=queue&exam=turma%2F2026/);
});
