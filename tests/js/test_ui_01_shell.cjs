const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { element, descendants, flush } = require("./ui-dom.cjs");
const { summary, history: transcriptionHistory, revision } = require("./teacher-dom.cjs");
const staticDir = path.join(__dirname, "../../app/confia_lean_auditor/static");
const html = fs.readFileSync(path.join(staticDir, "index.html"), "utf8");
const submissionId = "sub_" + "a".repeat(32);
const record = { submission_id: submissionId, problem_id: "ITA2025Q1", snapshot_id: "snapshot:test",
  received_at: "2026-10-03T12:00:00Z", status: "RECEIVED", source: "tablet", capture_schema_version: "1.0",
  page_images: [{ filename: "page_1.png", page_index: 0 }] };
async function page({ platformPresentation = false, hash = "", search = "", records = [], authRole = null, demoRoles = false, teacherReview = false,
  contextSchools = [{ school_id: 'school-a', name: 'Escola A' }],
  classroomsBySchool = { 'school-a': [{ classroom_id: 'class-a', school_id: 'school-a', name: 'Turma A' }] },
  recordsByClass = null, assessmentsByClass = {}, studentsByClass = {},
  summariesBySubmission = {}, historiesByTranscription = {}, progressByAssessment = {} } = {}) {
  const nodes = new Map(), workspaceLinks = [], links = [], menus = [], tabs = [], modes = [], calls = [], events = {}, store = new Map();
  let accepted = false;
  const acceptance = { submission_id: submissionId, transcription_id: summary.transcription.transcription_id,
    revision_number: 1, acceptance_id: 'acc_' + 'c'.repeat(32), accepted_at: revision.created_at,
    accepted_revision_sha256: 'd'.repeat(64) };
  function create(tag) {
    const n = element(tag);
    n.isConnected = true;
    n.remove = () => {
      n.isConnected = false;
      if (n.attributes.class === 'profile-switch') for (const tab of tabs) tab.isConnected = false;
    };
    n.removeAttribute = key => { delete n.attributes[key]; };
    n.getAttribute = key => n.attributes[key] ?? null;
    n.closest = () => n.inNav ? {} : null;
    return n;
  }
  let inNav = false;
  for (const match of html.matchAll(/<(\w+)([^>]*?)>/g)) {
    const [, tag, raw] = match;
    const attrs = Object.fromEntries([...raw.matchAll(/([\w-]+)="([^"]*)"/g)].map(m => [m[1], m[2]]));
    const n = create(tag);
    n.attributes = attrs; n.id = attrs.id; n.hidden = /\bhidden\b/.test(raw);
    if (attrs.id) nodes.set(`#${attrs.id}`, n);
    if (attrs.id === "profile-navigation") inNav = true;
    if (tag === "p" && attrs.class === "sidebar-note") inNav = false;
    if (/\bdata-teacher-workspace\b/.test(raw)) workspaceLinks.push(n);
    if (/\bdata-shell-link\b/.test(raw)) { n.inNav = inNav; links.push(n); }
    if (attrs['data-profile-menu']) { n.dataset.profileMenu = attrs['data-profile-menu']; menus.push(n); }
    if (attrs['data-tab-target']) { n.dataset.tabTarget = attrs['data-tab-target']; tabs.push(n); nodes.set(`[data-tab-target="${n.dataset.tabTarget}"]`, n); }
    if (attrs['data-student-mode']) { n.dataset.studentMode = attrs['data-student-mode']; modes.push(n); }
    if (attrs.class) nodes.set(`.${attrs.class}`, n);
  }
  const get = selector => nodes.get(selector);
  const panels = ['student-area', 'teacher-area', 'management-area'].map(id => get(`#${id}`));
  const location = { hash, search, replace(url) { this.redirected = url; } };
  const bodyClasses = new Set(authRole ? ['auth-enabled', 'auth-loading'] : []);
  if (demoRoles) bodyClasses.add('confia-local-multi-role');
  const body = { classList: { contains: value => bodyClasses.has(value), remove: value => bodyClasses.delete(value) } };
  const history = Object.fromEntries(['pushState', 'replaceState'].map(method => [method, (_a, _b, url) => { location.hash = url; }]));
  const window = { addEventListener: (name, handler) => { events[name] = handler; } };
  if (platformPresentation) window.ConfIAPlatformPresentation = {show(profile,view) { window.presented = {profile,view}; }};
  const context = vm.createContext({ document: { body,
    querySelector: get, createElement: create,
    querySelectorAll: selector => ({ '[data-tab-target]': tabs, '.tab-panel': panels, '[data-student-mode]': modes,
      '[data-teacher-workspace]': workspaceLinks, '[data-shell-link]': links, '[data-profile-menu]': menus })[selector] || [],
  }, location, history, window, URLSearchParams, console,
    katex: { render(latex, target) { target.textContent = `rendered:${latex}`; } },
    localStorage: { getItem: key => store.get(key), setItem: (key, value) => store.set(key, value) },
    fetch: async (url, options) => {
      calls.push({ url, options });
      assert.notEqual(url, '/audit', 'Shell navigation must never trigger an audit');
      let data;
      if (url === '/auth/me') data = { user_id: 'usr_test', display_name: 'Pessoa Demo', role: authRole };
      else if (url === '/institutional/me/context') data = { academic_year: 2026,
        schools: contextSchools, classrooms: Object.values(classroomsBySchool).flat() };
      else if (url.startsWith('/institutional/schools/') && url.endsWith('/classrooms'))
        data = classroomsBySchool[url.split('/')[3]] || [];
      else if (/^\/institutional\/classrooms\/[^/]+\/students$/.test(url))
        data = studentsByClass[url.split('/')[3]] || [{ user_id: 'usr_student', display_name: 'Aluno da turma A' }];
      else if (url.startsWith('/assessments?'))
        data = assessmentsByClass[new URLSearchParams(url.split('?')[1] || '').get('classroom_id')] || [];
      else if (url.endsWith('/progress')) data = progressByAssessment[url.split('/')[2]] || { students: [] };
      else if (url.endsWith('/teacher-decision')) data = null;
      else if (teacherReview && url.endsWith('/accept') && options?.method === 'POST') {
        accepted = true;
        data = { revision: { ...revision, status: 'ACCEPTED' }, acceptance };
      }
      else if (url === '/problems') data = [{ problem_id: 'ITA2025Q1', title: 'Questão de teste', statement: 'Enunciado', examples: [{ key: 'correct', label: 'Exemplo' }] }];
      else if (url === '/submissions' || url.startsWith('/submissions?'))
        data = recordsByClass ? (recordsByClass[new URLSearchParams(url.split('?')[1] || '').get('classroom_id')] || []) : records;
      else if (/^\/submissions\/sub_[0-9a-f]{32}\/transcriptions$/.test(url)
        && Object.hasOwn(summariesBySubmission, url.split('/')[2]))
        data = summariesBySubmission[url.split('/')[2]];
      else if (Object.hasOwn(historiesByTranscription, url.split('/')[2]))
        data = historiesByTranscription[url.split('/')[2]];
      else if (/^\/submissions\/sub_[0-9a-f]{32}$/.test(url)) {
        const candidate = (recordsByClass ? Object.values(recordsByClass).flat() : records)
          .find(entry => entry.submission_id === url.split('/')[2]) || record;
        data = { submission: candidate, receipt: candidate, integrity: [
          { filename: 'snapshot.json', matches: true }, { filename: 'page_1.png', matches: true },
        ] };
      }
      else if (teacherReview && url.endsWith('/transcriptions')) data = [{ ...summary,
        latest_revision: { ...revision, status: accepted ? 'ACCEPTED' : 'NEEDS_REVIEW' } }];
      else if (teacherReview && url.startsWith('/transcriptions/')) data = { ...transcriptionHistory,
        revisions: [{ ...revision, status: accepted ? 'ACCEPTED' : 'NEEDS_REVIEW' }],
        acceptances: accepted ? [acceptance] : [] };
      else if (url === '/submissions/recognition-providers' || /\/(transcriptions|audits)$/.test(url)) data = [];
      else data = { submission: record, integrity: [{ filename: 'snapshot.json', matches: true }, { filename: 'page_1.png', matches: true }] };
      return { ok: true, json: async () => data };
    },
  });
  for (const file of ['recognition-view.js', 'audit-view.js','app.js', 'submissions/decisions.js', 'submissions/teacher.js', 'shell.js']) vm.runInContext(fs.readFileSync(path.join(staticDir, file), 'utf8'), context);
  await flush();
  const visit = async href => {
    const link = links.find(link => link.inNav && link.getAttribute('href') === href);
    assert(link, `missing menu link ${href}`);
    await link.emit('click', { button: 0, preventDefault() {} }); await flush();
  };
  return { get, links, workspaceLinks, menus, tabs, modes, visit, location, window, events, calls, store, bodyClasses };
}

test('authenticated shell locks navigation to the server role and exposes logout', async () => {
  const student = await page({ hash: '#teacher/submissions', authRole: 'STUDENT' });
  assert.equal(student.location.hash, '#student/home');
  assert.equal(student.get('#auth-identity').textContent, 'Pessoa Demo / Aluno');
  assert.equal(student.get('#student-home-name').textContent, 'Pessoa Demo');
  assert.equal(student.get('#student-institutional-context').textContent, 'Escola: Escola A · Turma: Turma A');
  assert.equal(student.get('#auth-logout').hidden, false);
  assert.equal(student.get('#active-profile').textContent, 'Pessoa Demo / Aluno');
  assert.deepEqual(student.menus.filter(menu => menu.isConnected).map(menu => menu.dataset.profileMenu), ['student']);
  assert(student.links.some(link => link.isConnected && /^#student\//.test(link.getAttribute('href'))));
  assert(student.links.filter(link => link.isConnected).every(link => !/^#(teacher|management)\//.test(link.getAttribute('href'))));
  assert.equal(student.get('.profile-switch').isConnected, false);
  assert(student.tabs.every(tab => !tab.isConnected));
  assert.equal(student.get('#demo-profile-label').isConnected, false);
  assert.equal(student.get('.sidebar-note').isConnected, false);
  assert(student.calls.some(call => call.url === '/auth/me'));
  assert.equal(student.calls.filter(call => call.url === '/problems').length, 1);
  assert(student.calls.findIndex(call => call.url === '/auth/me') < student.calls.findIndex(call => call.url === '/problems'));
  student.location.hash = '#student/resolve'; await student.events.hashchange();
  assert.equal(student.location.hash, '#student/tutoria/practice');
  student.location.hash = '#student/feedback'; await student.events.hashchange();
  assert.equal(student.location.hash, '#student/tutoria/feedback');
  assert.equal(student.get('#student-feedback').hidden, true);
  student.location.hash = '#management/overview'; await student.events.hashchange();
  assert.equal(student.location.hash, '#student/home');
  assert.equal(student.window.ConfIAShell.navigate('teacher', 'submissions'), true);
  assert.equal(student.location.hash, '#student/home');
  assert.equal(student.get('#teacher-area').hidden, true);
  await student.get('#auth-logout').click();
  assert.equal(student.calls.at(-1).url, '/auth/logout');
  assert.equal(student.location.redirected, '/');

  const teacher = await page({ hash: '#teacher/submissions', authRole: 'TEACHER' });
  assert.equal(teacher.location.hash, '#teacher/submissions');
  assert.equal(teacher.calls.filter(call => call.url === '/problems').length, 1);
  assert.deepEqual(teacher.menus.filter(menu => menu.isConnected).map(menu => menu.dataset.profileMenu), ['teacher']);
  assert(teacher.links.some(link => link.isConnected && /^#teacher\//.test(link.getAttribute('href'))));
  assert(teacher.links.filter(link => link.isConnected).every(link => !/^#(student|management)\//.test(link.getAttribute('href'))));
  assert.equal(teacher.get('.profile-switch').isConnected, false);
  assert(teacher.tabs.every(tab => !tab.isConnected));
  teacher.location.hash = '#student/resolve'; await teacher.events.hashchange();
  assert.equal(teacher.location.redirected, '/tme?view=home');
  const manager = await page({ authRole: 'SCHOOL_MANAGER' });
  assert.equal(manager.calls.filter(call => call.url === '/problems').length, 0);
  assert.equal(manager.location.hash, '#management/overview');
  assert.deepEqual(manager.menus.filter(menu => menu.isConnected).map(menu => menu.dataset.profileMenu), ['management']);
  assert(manager.links.some(link => link.isConnected && /^#management\//.test(link.getAttribute('href'))));
  assert(manager.links.filter(link => link.isConnected).every(link => !/^#(student|teacher)\//.test(link.getAttribute('href'))));
  assert.equal(manager.get('.profile-switch').isConnected, false);
  assert(manager.tabs.every(tab => !tab.isConnected));
  manager.location.hash = '#teacher/analysis'; await manager.events.hashchange();
  assert.equal(manager.location.hash, '#management/home');
  const network = await page({ authRole: 'NETWORK_MANAGER' });
  assert.equal(network.location.hash, '#management/overview');
  assert.deepEqual(network.menus.filter(menu => menu.isConnected).map(menu => menu.dataset.profileMenu), ['management']);
  assert(network.links.filter(link => link.isConnected).every(link => !/^#(student|teacher)\//.test(link.getAttribute('href'))));
});

test('authenticated teacher opens the original and recognized transcription, then enables analysis after acceptance', async () => {
  const ui = await page({ hash: '#teacher/submissions', authRole: 'TEACHER', records: [record], teacherReview: true });
  await ui.get('#manuscript-list').children[0].click();
  let tree = descendants(ui.get('#manuscript-detail'));
  const workspace = tree.find(node => node.className === 'transcription-workspace');
  assert.equal(ui.get('#manuscript-detail').hidden, false);
  assert.deepEqual(workspace.children.map(node => node.className), ['original-manuscript-panel', 'transcription-panel']);
  assert(tree.some(node => node.tag === 'img' && node.src === `/submissions/${submissionId}/pages/0`));
  assert(tree.some(node => node.textContent === 'rendered:2 + 2 = 5'));
  assert.equal(tree.find(node => node.tag === 'button' && node.textContent === 'Executar Análise ConfIA').disabled, true);
  assert(ui.calls.some(call => call.url === '/submissions/recognition-providers'));
  await tree.find(node => node.tag === 'button' && node.textContent === 'Conferir transcrição').click();
  tree = descendants(ui.get('#manuscript-detail'));
  assert.equal(tree.find(node => node.tag === 'button' && node.textContent === 'Executar Análise ConfIA').disabled, false);
  assert(tree.some(node => node.className === 'transcription-history'));
});

test('teacher changes school and classroom without leaving the previous queue or detail visible', async () => {
  const other = { ...record, submission_id: 'sub_' + 'b'.repeat(32) };
  const ui = await page({ hash: '#teacher/submissions', authRole: 'TEACHER',
    contextSchools: [{ school_id: 'school-a', name: 'Escola A' }, { school_id: 'school-b', name: 'Escola B' }],
    classroomsBySchool: {
      'school-a': [{ classroom_id: 'class-a', school_id: 'school-a', name: 'Turma A' }],
      'school-b': [{ classroom_id: 'class-b', school_id: 'school-b', name: 'Turma B' }],
    }, recordsByClass: { 'class-a': [record], 'class-b': [other] } });
  assert.equal(ui.get('#teacher-school-select').value, '');
  ui.get('#teacher-school-select').value = 'school-a';
  await ui.get('#teacher-school-select').emit('change'); await flush();
  assert.equal(ui.get('#teacher-classroom-select').value, 'class-a');
  assert.equal(ui.get('#manuscript-list').children.length, 1);
  ui.get('#teacher-school-select').value = 'school-b';
  const changing = ui.get('#teacher-school-select').emit('change');
  assert.equal(ui.get('#manuscript-list').children.length, 0);
  assert.equal(ui.get('#manuscript-detail').hidden, true);
  await changing; await flush();
  assert.equal(ui.get('#teacher-classroom-select').value, 'class-b');
  assert.equal(ui.get('#manuscript-list').children.length, 1);
  assert(ui.calls.some(call => call.url === '/submissions?school_id=school-b&classroom_id=class-b'));
});

test('teacher Alunos view lists only the selected classroom and hides manuscript detail', async () => {
  const ui = await page({ hash: '#teacher/submissions', authRole: 'TEACHER', records: [record] });
  await ui.get('#manuscript-list').children[0].click();
  await ui.visit('#teacher/students'); await flush();
  assert.equal(ui.get('#teacher-students-panel').hidden, false);
  assert.equal(ui.get('#manuscript-detail').hidden, true);
  assert.equal(ui.get('#manuscript-queue').hidden, true);
  assert.equal(ui.get('#teacher-queue-header').hidden, true);
  assert.match(ui.get('#teacher-students-panel').textContent, /Aluno da turma A/);
  assert(ui.calls.some(call => call.url === '/institutional/classrooms/class-a/students'));
});

test('teacher Alunos groups real Assessment items, statuses and legacy deliveries in its classroom', async () => {
  const exam1 = 'asmt_' + '1'.repeat(32), exam2 = 'asmt_' + '2'.repeat(32);
  const item11 = 'ait_' + '1'.repeat(32), item12 = 'ait_' + '2'.repeat(32);
  const item21 = 'ait_' + '3'.repeat(32), item22 = 'ait_' + '4'.repeat(32);
  const sent1 = 'sub_' + '1'.repeat(32), sent2 = 'sub_' + '2'.repeat(32);
  const sent3 = 'sub_' + '3'.repeat(32), legacyId = 'sub_' + '4'.repeat(32);
  const view = (assessmentId, title, items, classroomId = 'class-a') => ({
    assessment: { assessment_id: assessmentId, title, status: 'PUBLISHED', school_id: 'school-a', classroom_id: classroomId },
    items,
  });
  const item = (assessmentItemId, problemId, order, points) => ({
    assessment_item_id: assessmentItemId, problem_id: problemId, order, points,
  });
  const bound = (submissionId, assessmentId, assessmentItemId, problemId) => ({
    ...record, submission_id: submissionId, submitted_by_user_id: 'usr_student',
    school_id: 'school-a', classroom_id: 'class-a', assessment_id: assessmentId,
    assessment_item_id: assessmentItemId, problem_id: problemId,
  });
  const exams = [
    view(exam1, 'Avaliação 1', [item(item11, 'ITA2025F2Q1', 1, 5), item(item12, 'ITA2025F2Q3', 2, 5)]),
    view(exam2, 'Avaliação 2', [item(item21, 'ITA2025F2Q5', 1, 5), item(item22, 'ITA2025F2Q8', 2, 5)]),
    view('asmt_' + '9'.repeat(32), 'Avaliação fora da turma', [item('ait_' + '9'.repeat(32), 'ITA2025F2Q8', 1, 5)], 'class-b'),
  ];
  const records = [
    bound(sent1, exam1, item11, 'ITA2025F2Q1'),
    bound(sent2, exam2, item21, 'ITA2025F2Q5'),
    bound(sent3, exam2, item22, 'ITA2025F2Q8'),
    { ...bound(legacyId, null, null, 'ITA2025Q1'), assessment_id: null },
    { ...bound('sub_' + '8'.repeat(32), exam1, item12, 'ITA2025F2Q3'), classroom_id: 'class-b' },
  ];
  const ui = await page({ hash: '#teacher/students', authRole: 'TEACHER',
    assessmentsByClass: { 'class-a': exams }, recordsByClass: { 'class-a': records },
    progressByAssessment: { [exam2]: { students: [{ submissions: { [item21]: sent2, [item22]: sent3 },
      correction_statuses: { [item21]: 'DECISION_FINALIZED', [item22]: 'RESULT_RELEASED' } }] } },
    summariesBySubmission: {
      [sent1]: [{ transcription: { ...summary.transcription, submission_id: sent1 },
        latest_revision: { ...revision, submission_id: sent1, status: 'NEEDS_REVIEW' } }],
      [sent2]: [{ transcription: { ...summary.transcription, submission_id: sent2 },
        latest_revision: { ...revision, submission_id: sent2, status: 'ACCEPTED' } }],
      [sent3]: [], [legacyId]: [],
    },
    historiesByTranscription: {
      [summary.transcription.transcription_id]: { ...transcriptionHistory,
        transcription: { ...summary.transcription, submission_id: sent1 },
        revisions: [{ ...revision, submission_id: sent1, status: 'NEEDS_REVIEW' }] },
    },
  });
  await ui.visit('#teacher/students'); await flush();
  const panel = ui.get('#teacher-students-panel');
  const card = descendants(panel).find(node => node.tag === 'article');
  assert(card);
  assert.equal(card.children[0].textContent, 'Aluno da turma A');
  const groups = card.children.filter(node => node.tag === 'section');
  assert.deepEqual(groups.map(group => group.children[0].textContent), [
    'Avaliação 1', 'Avaliação 2', 'Envios anteriores / sem avaliação vinculada',
  ]);
  assert.match(groups[0].textContent, /Questão 1 · ITA2025F2Q1 · 5 pontos.*Enviada.*Transcrição em conferência.*Abrir solução/);
  assert.match(groups[0].textContent, /Questão 2 · ITA2025F2Q3 · 5 pontos.*Não enviada/);
  assert.equal(groups[0].textContent.match(/Abrir solução/g).length, 1);
  assert.match(groups[1].textContent, /Questão 1 · ITA2025F2Q5 · 5 pontos.*Decisão finalizada/);
  assert.doesNotMatch(groups[1].textContent, /Análise disponível/); // Acceptance alone is not an audit.
  assert.match(groups[1].textContent, /Questão 2 · ITA2025F2Q8 · 5 pontos.*Enviada.*Resultado liberado/);
  assert.match(groups[2].textContent, /Questão ITA2025Q1.*Enviada/);
  assert.doesNotMatch(panel.textContent, /2ª Fase|Avaliação fora da turma/);
  const open = descendants(groups[0]).find(node => node.tag === 'button' && node.textContent === 'Abrir solução');
  await open.click(); await flush();
  assert.equal(ui.location.hash, '#teacher/submissions');
  assert(ui.calls.some(call => call.url === `/submissions/${sent1}`));
  assert.equal(ui.get('#manuscript-detail').hidden, false);
  assert.match(ui.get('#manuscript-detail').textContent, /Manuscrito original.*Transcrição reconhecida/s);
  assert(ui.calls.some(call => call.url === '/assessments?school_id=school-a&classroom_id=class-a'));
  assert(ui.calls.some(call => call.url === '/submissions?school_id=school-a&classroom_id=class-a'));
});

test('initial shell explicitly selects Aluno and shows only its home and menu', async () => {
  const ui = await page();
  assert.equal(ui.location.hash, '#student/home');
  assert.equal(ui.get('#active-profile').textContent, 'Perfil de demonstração: Aluno');
  assert.equal(ui.get('#student-home').hidden, false);
  assert.equal(ui.get('#student-workspace').hidden, true);
  assert.equal(ui.get('#teacher-area').hidden, true);
  assert.equal(ui.tabs[0].getAttribute('aria-pressed'), 'true');
  assert.equal(ui.menus.filter(m => !m.hidden).length, 1);
});

test('every existing destination stays reachable, and profile/current-page semantics follow navigation', async () => {
  const ui = await page();
  const routes = ['#student/tutoria', '#student/exams', '#student/submissions', '#teacher/home', '#teacher/submissions',
    '#teacher/transcriptions', '#teacher/analysis', '#management/home', '#management/overview'];
  for (const route of routes) {
    await ui.visit(route);
    assert.equal(ui.location.hash, route);
    const active = ui.links.filter(link => link.getAttribute('aria-current') === 'page');
    assert.equal(active.length, 1); assert.equal(active[0].getAttribute('href'), route);
    assert.equal(ui.tabs.filter(tab => tab.getAttribute('aria-pressed') === 'true').length, 1);
    assert.equal(ui.get('#page-title').focused, true);
  }
  assert.equal(ui.get('#management-overview').hidden, false);
  assert.match(ui.get('#page-description').textContent, /Dados agregados/);
});

test('teacher routes converge on the same solution and keep the local text demonstration separate', async () => {
  const ui = await page({ records: [record] });
  await ui.visit('#teacher/submissions');
  await ui.get('#manuscript-list').children[0].click();
  const originalDetail = ui.get('#manuscript-detail').children;
  await ui.visit('#teacher/transcriptions');
  assert.equal(ui.get('#manuscript-detail').hidden, false);
  assert.equal(ui.get('#manuscript-detail').children, originalDetail);
  assert(descendants(ui.get('#manuscript-detail')).some(n => n.className === 'transcription-workspace'));
  await ui.visit('#teacher/analysis');
  assert.equal(ui.get('#manuscript-inbox').hidden, false);
  assert.equal(ui.get('#teacher-text-prototype').hidden, true);
  assert.equal(ui.get('#manuscript-detail').children, originalDetail);
  await ui.get('#show-text-prototype').click(); await flush();
  assert.equal(ui.location.hash, '#teacher/text');
  assert.equal(ui.get('#manuscript-inbox').hidden, true);
  assert.equal(ui.get('#teacher-text-prototype').hidden, false);
});

test('UI-P0 dirty editor protects profile switches, shell links and browser history', async () => {
  const ui = await page({ records: [record] });
  await ui.visit('#teacher/transcriptions');
  await ui.get('#manuscript-list').children[0].click();
  const editor = descendants(ui.get('#manuscript-detail')).find(n => n.className === 'transcription-source');
  editor.value = 'Leitura ainda não salva'; await editor.emit('input');
  await ui.tabs[0].click();
  assert.equal(ui.get('#teacher-area').hidden, false);
  assert.equal(ui.location.hash, '#teacher/transcriptions');
  await ui.visit('#teacher/analysis');
  assert.equal(ui.get('#teacher-text-prototype').hidden, true);
  assert.match(ui.get('#manuscript-message').textContent, /Alterações não salvas/);
  ui.location.hash = '#management/overview'; await ui.events.hashchange();
  assert.equal(ui.location.hash, '#teacher/transcriptions');
  assert.equal(editor.value, 'Leitura ainda não salva');
  const discard = descendants(ui.get('#manuscript-detail')).find(n => n.tag === 'button' && n.textContent === 'Cancelar');
  await discard.click(); await ui.visit('#teacher/analysis');
  assert.equal(ui.location.hash, '#teacher/analysis');
});

test('Envios exposes session receipts and no legacy local submission editor', async () => {
  const ui = await page(); await ui.visit('#student/submissions');
  assert.equal(ui.get('#student-session-envios').hidden, false);
  assert.equal(ui.get('#student-workspace').hidden, true);
  assert.equal(ui.modes.length, 0);
  assert.equal(ui.calls.some(call => call.options?.method === 'POST'), false);
  ui.window.ConfIAShell.navigate('student', 'feedback');
  assert.equal(ui.get('#student-feedback').hidden, false);
  assert.equal(ui.get('#student-workspace').hidden, true);
});

test('capture return query, deep links, invalid links and skip link preserve consistent state', async () => {
  const ui = await page({ search: '?area=teacher' });
  assert.equal(ui.location.hash, '#teacher/submissions');
  assert.equal(ui.get('#manuscript-inbox').hidden, false);
  const direct = await page({ hash: '#management/overview' });
  assert.equal(direct.get('#management-overview').hidden, false);
  const invalid = await page({ hash: '#teacher/classes' });
  assert.equal(invalid.location.hash, '#student/home');
  ui.location.hash = '#app-root'; await ui.events.hashchange();
  assert.equal(ui.location.hash, '#app-root'); assert.equal(ui.get('#teacher-area').hidden, false);
});

test('teacher cross-page modes preserve edits and cannot grant another role access',async()=>{
 const teacher=await page({authRole:'TEACHER',hash:'#teacher/submissions'});
 assert(teacher.workspaceLinks.some(l=>l.getAttribute('href').includes('mode=specialized')));
 assert(teacher.workspaceLinks.some(l=>l.getAttribute('href').includes('mode=dynamic')));
 let blocked=false;teacher.window.ConfIATeacher.canLeave=()=>false;
 await teacher.workspaceLinks[0].emit('click',{preventDefault(){blocked=true;}});assert(blocked);
 const student=await page({authRole:'STUDENT'});blocked=false;
 await student.workspaceLinks[0].emit('click',{preventDefault(){blocked=true;}});assert(blocked);
 assert.equal(student.location.hash,'#student/home');
});


test('teacher entry redirects before displaying the old institutional home or loading its data',async()=>{
 for(const hash of ['', '#', '#platform/home', '#teacher/home']) {
  const ui=await page({platformPresentation:true,authRole:'TEACHER',hash});
  assert.equal(ui.location.redirected,'/tme?view=home');
  assert.equal(ui.window.presented,undefined);
  assert(ui.bodyClasses.has('auth-loading'));
  assert.deepEqual(ui.calls.map(call=>call.url),['/auth/me']);
 }
});
test('existing teacher internal destinations remain accessible and both home links preserve edits',async()=>{
 for(const view of ['exams','students','submissions','transcriptions','analysis']) {
  const ui=await page({platformPresentation:true,authRole:'TEACHER',hash:'#teacher/'+view});
  assert.equal(ui.location.redirected,undefined);
  assert.equal(ui.window.ConfIAShell.current.view,view);
  assert(!ui.bodyClasses.has('auth-loading'));
  for(const destination of ['teacher','platform']) {
   ui.window.ConfIATeacher.canLeave=()=>false;
   assert.equal(ui.window.ConfIAShell.navigate(destination,'home'),false);
   assert.equal(ui.location.redirected,undefined);
   assert.equal(ui.location.hash,'#teacher/'+view);
  }
  ui.window.ConfIATeacher.canLeave=()=>true;
  assert.equal(ui.window.ConfIAShell.navigate('platform','home'),true);
  assert.equal(ui.location.redirected,'/tme?view=home');
  assert.notEqual(ui.window.presented.profile,'platform');
 }
 const ui=await page({authRole:'TEACHER',hash:'#teacher/submissions'});
 assert.equal(ui.window.ConfIAShell.navigate('teacher','home'),true);
 assert.equal(ui.location.redirected,'/tme?view=home');
});
test('local multi-role demonstration retains its existing institutional entry',async()=>{
 const ui=await page({platformPresentation:true,authRole:'TEACHER',demoRoles:true});
 assert.equal(ui.location.redirected,undefined);
 assert.equal(ui.location.hash,'#platform/home');
 ui.window.ConfIAShell.navigate('teacher','home');
 assert.equal(ui.location.hash,'#teacher/home');
 assert.equal(ui.location.redirected,undefined);
});
test('other profiles retain institutional entry and authenticated module role restrictions',async()=>{
 for(const role of ['STUDENT','SCHOOL_MANAGER','NETWORK_MANAGER']) {
  const ui=await page({platformPresentation:true,authRole:role});
  assert.equal(ui.location.hash,'#platform/home');
  assert.equal(ui.window.ConfIAShell.current.profile,'platform');
  for(const id of ['student-area','teacher-area','management-area']) assert.equal(ui.get('#'+id).hidden,true);
  ui.window.ConfIAShell.navigate('teacher','home');
  const authorized={STUDENT:'student',TEACHER:'teacher',SCHOOL_MANAGER:'management',NETWORK_MANAGER:'management'}[role];
  assert.equal(ui.window.ConfIAShell.current.profile,authorized);
  ui.window.ConfIAShell.navigate('platform','home');
  assert.equal(ui.location.hash,'#platform/home');
  assert.equal(ui.get('#auth-logout').hidden,false);
 }
});
test('entry preserves bookmarks and capture destinations and supports hash history',async()=>{
 const direct=await page({platformPresentation:true,hash:'#teacher/submissions'});
 assert.equal(direct.location.hash,'#teacher/submissions');
 const capture=await page({platformPresentation:true,search:'?area=teacher'});
 assert.equal(capture.location.hash,'#teacher/submissions');
 const ui=await page({platformPresentation:true});assert.equal(ui.location.hash,'#platform/home');
 ui.location.hash='#student/tutoria';await ui.events.hashchange();assert.equal(ui.window.ConfIAShell.current.view,'tutoria');
 ui.location.hash='#platform/home';await ui.events.hashchange();assert.equal(ui.window.ConfIAShell.current.profile,'platform');
});
test('returning to platform entry cannot bypass the unsaved teacher edit guard',async()=>{
 const ui=await page({platformPresentation:true,hash:'#teacher/submissions'});
 ui.window.ConfIATeacher.canLeave=()=>false;
 assert.equal(ui.window.ConfIAShell.navigate('platform','home'),false);
 assert.equal(ui.location.hash,'#teacher/submissions');
 assert.equal(ui.window.ConfIAShell.current.profile,'teacher');
});
