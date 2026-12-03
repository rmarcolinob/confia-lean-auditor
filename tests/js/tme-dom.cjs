const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { File } = require('node:buffer');
const Scan = require('../../app/confia_lean_auditor/static/tme/scan-model.js');
const { flush } = require('./capture-dom.cjs');
function element(tag) {
  return { tag, children: [], style: { setProperty(name, value) { this[name] = value; } }, dataset: {}, attributes: {}, handlers: {}, textContent: '', className: '', value: '',
    prepend(...items) { items.forEach(item => { if (item && typeof item === 'object') item.parentNode = this; }); this.children.unshift(...items); },
    append(...items) { items.forEach(item => { if (item && typeof item === 'object') item.parentNode = this; }); this.children.push(...items); }, appendChild(item) { this.append(item); return item; },
    before(...items) {
      const parent = this.parentNode;
      if (!parent) return; // Detached DOM node: native Element.before is a no-op.
      const index = parent.children.indexOf(this);
      if (index < 0) return;
      items.forEach(item => { if (item && typeof item === 'object') item.parentNode = parent; });
      parent.children.splice(index, 0, ...items);
    },
    removeChild(item) { const index = this.children.indexOf(item); if (index >= 0) { this.children.splice(index,1); if (item && typeof item === 'object') item.parentNode = null; } },
    replaceChildren(...items) { this.children.forEach(item => { if (item && typeof item === 'object') item.parentNode = null; }); this.children = []; this.append(...items); },
    addEventListener(event, handler) { this.handlers[event] = handler; },
    setAttribute(name, value) { this.attributes[name] = value; },
    getAttribute(name) { return this.attributes[name]; }, focus() { this.focused = true; },
    querySelectorAll(selector) { return walk(this).filter(e => selector.split(',').includes(e.tag)); },
    checkValidity() { return true; }, reportValidity() { return true; }, scrollIntoView() {},
    classList: { add() {}, remove() {}, toggle() {} },
    setPointerCapture() {}, getBoundingClientRect() { return { left: 0, width: 1000 }; },
    async click() { if (!this.disabled) await this.handlers.click?.(); },
  };
}
function walk(root) { return [root, ...root.children.flatMap(walk)]; }
function text(root) { return walk(root).map(e => e.textContent).join(' '); }
const json = data => ({ ok: true, json: async () => data });

async function pilot({ auditRun = null, mode = 'IMAGE_SCAN', automatic = false, pendingAudit = false, initialStorage = [], pageCount = 1, startHome = false, desktop = false, homeCases = null, homeSummary = null, homeError = false, deepLink = false, catalog = null, presentationError = false, decisionError = false, initialSearch = null, listingError = false, fullExam = false, mockFetch = null, legacyPreparation = false } = {}) {
  const root = element('main'), calls = [], rendered = [], reports = [], statements = [];
  let existingDecision = null, revisionNumber = 1, editedText = 'x = 2', accepted = Boolean(auditRun) && !pendingAudit, hasAudit = Boolean(auditRun) && !pendingAudit;
  let current = { case_id: 'case_' + 'a'.repeat(32), source_mode: mode,
    submission_id: 'sub_' + 'b'.repeat(32), problem_id: 'ITA2025F2Q1', external_candidate_ref: 'PROVA-1' };
  let feedback = { state: auditRun || automatic ? 'RECOGNIZED' : 'WAITING' }, attempts = 0, recognized = Boolean(auditRun || automatic);
  const snapshot = { ...current };
  const acceptedAt = '2026-10-19T10:00:00Z';
  const shell = Object.fromEntries(['sidebar-toggle', 'sidebar', 'session-label', 'session-detail', 'logout', 'recent-cases', 'home-bottom-nav', 'evaluator-avatar', 'home-session', 'platform-session-status'].map(id => [id, element('div')]));
  shell['sidebar-toggle'].attributes['aria-expanded'] = 'true';
  const nav = ['cases', 'new', 'results', 'home'].map(view => { const el = element('button'); el.dataset.view = view; return el; });
  const platformLinks=['home','specialized','dynamic','exit'].map(mode=>{const e=element('a');e.dataset=mode==='exit'?{platformExit:''}:{correctionView:mode==='home'?'home':'new',mode:mode==='home'?undefined:mode};return e;});
  const events = {};
  const ctx = { console, document: { body: element('body'), querySelector: selector => selector === '#app' ? root : shell[selector.slice(1)], querySelectorAll: selector => selector==='[data-correction-view]'?platformLinks.slice(0,3):selector==='[data-platform-exit]'?platformLinks.slice(3):nav, createElement: element },
    URLSearchParams, Blob, File, URL: { createObjectURL: () => 'blob:preserved', revokeObjectURL() {} },
    FileReader: class { readAsDataURL(file) { file.arrayBuffer().then(bytes => { this.result = 'data:image/png;base64,' + Buffer.from(bytes).toString('base64'); this.onload(); }); } },
    createImageBitmap() {},
    fetch: async (url, options = {}) => {
      calls.push({ url, options });
      const mock = await mockFetch?.(url,options); if(mock !== undefined)return mock;
      const base = `/tme/cases/${current.case_id}`;
      if (url === '/auth/me') return json({ display_name: 'Avaliador de teste' });
      if (url.endsWith('/audits')) { if (options.method === 'POST') { hasAudit = true; return json(auditRun); } return json(hasAudit ? [auditRun] : []); }
      if (url.endsWith('/decision')) {
        if (options.method === 'POST' && decisionError) throw new Error('internal error');
        if (options.method === 'POST') existingDecision = { ...JSON.parse(options.body), decided_at: acceptedAt };
        return json(existingDecision);
      }
      if (url === '/tme/cases' && options.method === 'POST') {
        current = { ...current, ...JSON.parse(options.body), case_id: 'case_' + 'c'.repeat(32), submission_id: null };
        return json(current);
      }
      if (url.startsWith('/tme/home-summary?')) {
        if (homeError) throw new Error('private stack trace');
        const period = url.split('period=')[1];
        return json(typeof homeSummary === 'function' ? homeSummary(period) : homeSummary || {
          period, counts: {pending:0,in_progress:1,inconclusive:0,finalized:0},
          priority_cases:[{...current,exam_code:current.external_candidate_ref,question_label:'Q1',operational_status:'in_progress'}],
          exam_progress:[{exam_code:current.external_candidate_ref,known_items:1,completed_items:0,percent:0}],
          generated_at:acceptedAt,
        });
      }
      if (url.startsWith('/tme/cases?')) {
        if(listingError||homeError)throw new Error('private stack trace');
        const q=new URLSearchParams(url.split('?')[1]), view=q.get('view');
        let items=(homeCases||[current]).map(c=>({...c,exam_code:c.external_candidate_ref,operational_status:c.operational_status||(c.status==='DECIDED'?'finalized':hasAudit&&auditRun?.result?.score==null?'inconclusive':c.submission_id?'in_progress':'pending'),suggested_score:auditRun?.result?.score,max_score:auditRun?.result?.max_score,suggestion_available:hasAudit,updated_at:acceptedAt}));
        const questions=[...new Set(items.map(c=>c.problem_id))];
        if(view==='results') {const counts={pending:0,in_progress:0,inconclusive:0,finalized:0},groups={};for(const c of items){counts[c.operational_status]++;const g=groups[c.problem_id]||={problem_id:c.problem_id,pending:0,in_progress:0,inconclusive:0,finalized:0};g[c.operational_status]++;}return json({summary:{counts},questions:Object.values(groups)});}
        items=items.filter(c=>(!q.get('exam')||c.exam_code===q.get('exam'))&&(!q.get('question')||c.problem_id===q.get('question'))&&(!q.get('source')||c.source_mode===q.get('source'))&&(!q.get('status')||c.operational_status===q.get('status'))&&c.exam_code.toLowerCase().includes((q.get('search')||'').toLowerCase()));
        if(view==='exams'){const groups={};for(const c of items)(groups[c.exam_code]||=[]).push(c);items=Object.entries(groups).map(([exam_code,questions])=>({exam_code,questions,known_items:questions.length,completed_items:questions.filter(c=>c.operational_status==='finalized').length,latest_update:acceptedAt}));}
        const total=items.length,size=Number(q.get('size')||50),page=Math.min(Number(q.get('page')||1),Math.max(1,Math.ceil(total/size)));
        return json({items:items.slice((page-1)*size,page*size),total,page,size,questions});
      }
      if (url === '/tme/cases') { if (homeError) throw new Error('private stack trace'); return json(homeCases || [current]); }
      if (url === '/static/problem-presentations/registry.json') { if(presentationError) throw new Error('unavailable'); return json(JSON.parse(fs.readFileSync(path.join(__dirname, '../../app/confia_lean_auditor/static/problem-presentations/registry.json'), 'utf8'))); }
      if (url === '/tme/problems') return json(catalog || [{ problem_id: 'ITA2025F2Q1', title: 'Questão 1' }]);
      if (url.endsWith('/scan-manifest')) return json({ pages: [{ index: 0, original_mime: 'image/png', captured_at: acceptedAt, rotation_degrees: 90 }] });
      if (url.endsWith('/originals/0')) return { ok: true, blob: async () => new Blob(['original-bytes'], { type: 'image/png' }) };
      if (url.endsWith('/scan') && options.method === 'POST') { current.submission_id = 'sub_' + 'd'.repeat(32); return json({ submission_id: current.submission_id }); }
      if (url.endsWith('/recognize')) {
        assert.match(text(root), /Reconhecendo/);
        assert.ok(walk(root).find(e => e.tag === 'button' && ['Tentar novamente', 'Reconhecer'].includes(e.textContent)).disabled);
        attempts++;
        if (attempts === 1) {
          feedback = { state: 'FAILED', error_code: 'PROVIDER_RATE_LIMITED', message: 'O limite do serviço de reconhecimento foi atingido. As páginas foram preservadas.' };
          return json({ status: 'FAILED', error_code: feedback.error_code });
        }
        recognized = true; feedback = { state: 'RECOGNIZED', message: 'Transcrição automática disponível.' };
        return json({ status: 'NEEDS_REVIEW' });
      }
      if (url.endsWith('/recognition-status')) return json(feedback);
      if (url.endsWith('/submission')) return json({ submission: { page_images: Array.from({ length: pageCount }, (_, page_index) => ({ page_index })) } });
      if (url.endsWith('/revisions')) { revisionNumber++; editedText = JSON.parse(options.body).segments[0].text; accepted = false; return json({ revision_number: revisionNumber }); }
      if (url.endsWith('/accept')) { accepted = true; return json({ acceptance: { revision_number: revisionNumber, acceptance_id: 'accept_auto' } }); }
      const revision = { revision_number: revisionNumber, segments: [{ page_index: 0, order: 0, kind: 'mixed', text: editedText, latex: editedText }] };
      if (url.endsWith('/transcriptions')) return json(recognized ? [{ transcription: { transcription_id: 'tr_demo' } }] : []);
      if (url.endsWith('/transcriptions/tr_demo')) return json({ transcription: { transcription_id: 'tr_demo' }, revisions: [revision],
        acceptances: accepted ? [{ revision_number: revisionNumber, acceptance_id: auditRun?.acceptance_id || 'accept_auto' }] : [] });
      if (url === base) return json({ ...current });
      const sibling = homeCases?.find(c => url === `/tme/cases/${c.case_id}`); if(sibling) return json({...sibling});
      throw new Error('Unexpected route: ' + url);
    },
  };
  const storage = new Map(initialStorage);
  ctx.window = { crypto:require('node:crypto').webcrypto, localStorage: { getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value) }, ConfiaTMEScan: { ...Scan, derive: async () => ({ derived_png_base64: 'ZGVyaXZlZA==', derived_width: 10, derived_height: 20 }) },
    ConfiaRecognitionView: { renderMathText(node, content) { node.textContent = content; rendered.push(content); } },
    ConfiaProblemMath: { renderContent(node,source,options) { node.textContent=source;statements.push({source,options}); } },
    matchMedia: () => ({ matches: desktop }),
    scrollTo() {}, addEventListener(name,fn) { events[name]=fn; }, location: { origin: 'http://test', search: initialSearch ?? (deepLink ? `?case_id=${current.case_id}` : '') }, history: {} };
  const historyEntries=[];let historyIndex=-1;
  const history=ctx.window.history;
  const applyHistory=entry=>{history.url=entry.url;history.state=entry.state;ctx.window.location.search=entry.url.includes('?')?'?'+entry.url.split('?')[1]:'';};
  history.replaceState=(state,_title,url)=>{if(historyIndex<0)historyIndex=0;historyEntries[historyIndex]={state,url};applyHistory(historyEntries[historyIndex]);};
  history.pushState=(state,_title,url)=>{historyEntries.splice(historyIndex+1);historyEntries.push({state,url});historyIndex++;applyHistory(historyEntries[historyIndex]);};
  history.back=async()=>{if(historyIndex>0){historyIndex--;applyHistory(historyEntries[historyIndex]);await events.popstate?.();await flush();}};
  history.forward=async()=>{if(historyIndex<historyEntries.length-1){historyIndex++;applyHistory(historyEntries[historyIndex]);await events.popstate?.();await flush();}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../../app/confia_lean_auditor/static/audit-view.js'), 'utf8'), ctx);
  for (const file of ['workspace-controls.js', 'workspace-report.js', 'home.js', 'correction-workspace.js', 'secondary-views.js']) vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../../app/confia_lean_auditor/static/tme/' + file), 'utf8'), ctx);
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../../app/confia_lean_auditor/static/teacher-direct.js'), 'utf8'), ctx);
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../../app/confia_lean_auditor/static/dynamic-direct.js'), 'utf8'), ctx);
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../../app/confia_lean_auditor/static/dynamic-correction.js'), 'utf8'), ctx);
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../../app/confia_lean_auditor/static/dynamic.js'), 'utf8'), ctx);
  if(legacyPreparation)ctx.window.ConfIADynamicDirect=ctx.window.ConfIADynamic;
  if(fullExam)vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../../app/confia_lean_auditor/static/tme/full-exam.js'), 'utf8'), ctx);
  const render = ctx.window.ConfIAReport.render;
  ctx.window.ConfIAReport.render = (data, target, options) => {
    reports.push({ data, target, options }); return render(data, target, options);
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../../app/confia_lean_auditor/static/tme/tme.js'), 'utf8'), ctx);
  await flush();
  if (!startHome && !deepLink && initialSearch===null) { await nav[0].click(); await flush(); }
  async function click(label) { const item = walk(root).find(e => e.tag === 'button' && (e.textContent === label || e.attributes['aria-label'] === label || label === 'Abrir' && (e.textContent === 'PROVA-1'||e.attributes['aria-label']?.startsWith('Abrir correção PROVA-1')))); assert.ok(item, `Missing button ${label}`); await item.click(); await flush(); }
  return { root, calls, rendered, reports, statements, snapshot, click, acceptedAt, shell, nav, platformLinks, storage, window: ctx.window };
}

module.exports = { pilot, walk, text };
