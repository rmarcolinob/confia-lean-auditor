const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const html = fs.readFileSync(
  'app/confia_lean_auditor/static/tme/index.html',
  'utf8'
);

const tme = fs.readFileSync(
  'app/confia_lean_auditor/static/tme/tme.js',
  'utf8'
);

test('Logo ConfIA retorna à home moderna', () => {
  assert.ok(html.includes(
    '<a class="home-brand" href="/tme?view=home" data-platform-exit>'
  ));
});

test('Início do Professor retorna à home moderna', () => {
  assert.ok(html.includes(
    'href="/tme?view=home" data-platform-exit data-home-icon="school"'
  ));
});

test('Cabeçalho não mantém links para a home antiga', () => {
  assert.equal(
    (html.match(/href="\/#teacher\/home"/g) || []).length,
    0
  );
});

test('Proteção contra saída durante edição não salva permanece', () => {
  assert.ok(tme.includes('data-platform-exit'));
  assert.ok(tme.includes('s.readingDirty'));
  assert.ok(tme.includes('state.busy'));
});

test('Atividades da turma mantém o módulo existente', () => {
  assert.ok(html.includes(
    'href="/#teacher/exams" data-platform-exit'
  ));
});
