const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const {element,descendants}=require('./ui-dom.cjs');
const source=name=>fs.readFileSync(`app/confia_lean_auditor/static/${name}`,'utf8');
function page({login=false,profile=null}={}) {
 const make=tag=>{
  const n=element(tag);n.append=(...items)=>items.forEach(x=>n.appendChild(x));
  Object.defineProperty(n,'lastChild',{get(){return n.children.at(-1);}});
  n.querySelector=s=>descendants(n).find(x=>s.startsWith('.')?x.className?.split(' ').includes(s.slice(1)):x.tag===s);
  return n;
 };
 const ids=['platform-home','platform-header','platform-navigation','platform-home-styles','platform-avatar','platform-logout','auth-logout','platform-session','platform-brand-context','student-home-name','student-institutional-context','student-home','management-home'];
 if(login)ids.push('login-form','login','institutional-login');
 const nodes=Object.fromEntries(ids.map(id=>[id,make('div')]));nodes['platform-header'].append(make('details'));
 if(login)nodes['institutional-login'].append(nodes['login-form'],nodes.login);
 nodes['student-home-name'].textContent='Aluno';nodes['student-institutional-context'].textContent='Escola da sessão';
 const routes=[],body=make('body'),window={ConfIAShell:{navigate:(...args)=>routes.push(args)}};
 body.classList.contains = cls => String(body.className || '').split(/\s+/).includes(cls);
 if(profile){window.ConfIAAuthUser={display_name:'Pessoa de teste'};window.ConfIAAuthProfile=profile;}
 const ctx={window,document:{body,querySelector:s=>nodes[s.slice(1)],createElement:make},fetch:()=>{throw Error('presentation must not fetch or mutate data');}};
 vm.createContext(ctx);vm.runInContext(source('tme/home.js'),ctx);vm.runInContext(source('platform-presentation.js'),ctx);
 return {nodes,body,window,routes,show:window.ConfIAPlatformPresentation?.show,
  actions:id=>descendants(nodes[id]).filter(x=>x.className==='home-action')};
}
test('local platform entry uses TME cards and existing routes without granting roles',async()=>{
 const ui=page();ui.show('platform','home');
 assert.match(ui.nodes['platform-home'].textContent,/Ambiente de demonstração local/);
 const actions=ui.actions('platform-home');assert.equal(actions.length,3);
 for(const b of actions)await b.click();
 assert.deepEqual(ui.routes,[['student','home'],['teacher','home'],['management','home']]);
 assert.equal(ui.window.ConfIAAuthUser,undefined);
});
test('authenticated entry exposes only the server authorized module',async()=>{
 for(const profile of ['student','teacher','management']) {
  const ui=page({profile});ui.show('platform','home');
  const cards=ui.actions('platform-home');assert.equal(cards.filter(x=>!x.disabled).length,1);
  for(const b of cards)await b.click();assert.deepEqual(ui.routes,[[profile,'home']]);
  assert.match(ui.nodes['platform-home'].textContent,/Sessão institucional/);
 }
});
test('unauthenticated institutional module cards focus existing login without assigning a role',async()=>{
 const ui=page({login:true});
 for(const b of ui.actions('platform-home'))await b.click();
 assert.equal(ui.nodes.login.focused,true);assert.deepEqual(ui.routes,[]);
 assert.equal(ui.window.ConfIAAuthProfile,undefined);assert.match(ui.nodes['platform-home'].textContent,/Acesso institucional/);
});
test('student home preserves live identity and enrollment nodes and routes to existing learning features',async()=>{
 const ui=page({profile:'student'}),name=ui.nodes['student-home-name'],context=ui.nodes['student-institutional-context'];
 ui.show('student','home');ui.show('platform','home');ui.show('student','home');
 const content=descendants(ui.nodes['student-home']);assert(content.includes(name));assert(content.includes(context));
 assert.equal(content.filter(x=>x===context).length,1);
 assert.equal(ui.actions('student-home').length,7);
 assert(content.some(x=>x.dataset?.action==='student/study'));
 await content.find(x=>x.className==='home-primary').click();
 assert.deepEqual(ui.routes,[['student','tutoria/practice']]);
});
test('management presentation does not fabricate metrics or replace the operational panel',()=>{
 const ui=page({profile:'management'});ui.show('management','home');
 assert.match(ui.nodes['management-home'].textContent,/Uma visão clara/);
 assert(!descendants(ui.nodes['management-home']).some(x=>x.className?.startsWith('home-metric')));
});
test('approved Teacher disables the new presentation and logout delegates to existing handler',async()=>{
 const ui=page({profile:'student'});let count=0;ui.nodes['auth-logout'].addEventListener('click',()=>count++);
 ui.show('student','home');await ui.nodes['platform-logout'].click();assert.equal(count,1);
 ui.show('teacher','home');assert.equal(ui.nodes['platform-header'].hidden,true);
 assert.equal(ui.nodes['platform-home-styles'].media,'not all');assert.equal(ui.body.dataset.platformProfile,'');
});


test('shared cards keep a single flexible copy wrapper and exactly two outline icons',()=>{
 for(const options of [{login:true},{},{profile:'student'}]) {
  const ui=page(options);if(!options.login)ui.show('platform','home');
  for(const card of ui.actions('platform-home')) {
   assert.deepEqual(card.children.map(n=>n.className),['home-action-icon','home-action-divider','home-action-copy','home-icon']);
   const copy=card.children[2];
   assert.equal(copy.children.length,2);assert.equal(copy.children[0].tag,'strong');
   assert.equal(copy.children[1].className,'home-action-caption');
   const icons=descendants(card).filter(n=>n.className==='home-icon');
   assert.equal(icons.length,2);
   for(const icon of icons){assert.equal(icon.getAttribute('aria-hidden'),'true');assert.match(icon.innerHTML,/<svg/);}
  }
 }
});

test('entry preserves the original login controls outside the introductory sections',()=>{
 const ui=page({login:true}),entry=ui.nodes['platform-home'].children[0];
 assert.equal(entry.children[3].className,'platform-panel-grid');
 assert(!descendants(entry).includes(ui.nodes['login-form']));
 assert.equal(ui.nodes['institutional-login'].children[0],ui.nodes['login-form']);
 assert.equal(ui.nodes['institutional-login'].children[1],ui.nodes.login);
 const html=source('login.html');
 for(const id of ['login-form','login','password','login-error','login-title','institutional-login'])
  assert.equal((html.match(new RegExp('id="'+id+'"','g'))||[]).length,1);
 assert.match(html,/autocomplete="username" required maxlength="80"/);
 assert.match(html,/type="password" autocomplete="current-password" required/);
 assert.match(html,/id="login-error" role="alert" aria-live="polite"/);
 assert.match(html,/<button type="submit">Entrar<\/button>/);
});

test('entry reuses decorative ribbons without importing the teacher reference layout',()=>{
 const css=source('platform-presentation.css');
 assert.equal((css.match(/home-ribbons\.svg/g)||[]).length,1);
 assert.match(css,/\.home-banner::after[\s\S]*?pointer-events: none/);
 assert.match(source('tme/home-ribbons.svg'),/aria-hidden="true"/);
 for(const html of [source('login.html'),source('index.html')]) {
  assert.doesNotMatch(html,/home-reference\.css/);
  assert.match(html,/platform-presentation\.css\?v=entry-direction-20261203/);
  assert.match(html,/platform-presentation\.js\?v=entry-direction-20261203/);
 }
 const ui=page({login:true});
 assert.equal(descendants(ui.nodes['platform-home']).filter(n=>n.className==='home-illustration').length,1);
 assert.doesNotMatch(source('tme/home.js'),/class="hero-(green|yellow|red)"/);
});


test('teacher login opens the correction dashboard directly while existing shell routes remain available',()=>{
 assert.match(source('login.js'),/TEACHER: "\/tme\?view=home"/);
 assert.match(source('shell.js'),/location.hash === "#platform\/home"/);
 assert.match(source('index.html'),/teacher-presentation\.js/);
 assert.doesNotMatch(source('index.html'),/home-reference\.css/);
 assert.match(source('tme/index.html'),/home-reference\.css\?v=teacher-hero-alignment-20261203/);
 assert.match(source('tme/index.html'),/tme\.js/);
 assert.doesNotMatch(source('platform-presentation.js'),/page.append\(loginPanel\)/);
});
