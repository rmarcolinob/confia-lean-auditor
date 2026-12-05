const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const html = fs.readFileSync(
  'app/confia_lean_auditor/static/tme/index.html', 'utf8'
);
const css = fs.readFileSync(
  'app/confia_lean_auditor/static/tme/home-typography.css', 'utf8'
);

test('tipografia é carregada depois dos estilos existentes', () => {
  const base = html.indexOf('preparation-reference.css');
  const typography = html.indexOf('home-typography.css');
  assert.ok(base >= 0 && typography > base);
});

test('Manrope e Inter são declaradas localmente', () => {
  assert.match(css, /font-family:\s*"Inter"/);
  assert.match(css, /font-family:\s*"Manrope"/);
  assert.doesNotMatch(css, /fonts\.googleapis\.com|fonts\.gstatic\.com/);
});

test('fontes incluem caracteres latinos e acentuados', () => {
  const dir = 'app/confia_lean_auditor/static/fonts';
  for (const file of [
    'inter-latin.woff2',
    'inter-latin-ext.woff2',
    'manrope-latin.woff2',
    'manrope-latin-ext.woff2'
  ]) {
    assert.ok(fs.statSync(`${dir}/${file}`).size > 1000, file);
  }
});

test('licenças das duas famílias acompanham os arquivos', () => {
  const dir = 'app/confia_lean_auditor/static/fonts';
  for (const file of ['OFL-Inter.txt', 'OFL-Manrope.txt']) {
    assert.match(fs.readFileSync(`${dir}/${file}`, 'utf8'), /SIL OPEN FONT LICENSE/);
  }
});

test('tipografia fica restrita à home do professor', () => {
  assert.match(css, /body\[data-view="home"\]/);
});

test('não altera dimensões ou geometria dos componentes', () => {
  assert.doesNotMatch(
    css,
    /(?:^|[;{])\s*(?:font-size|margin|padding|width|height|display|gap|grid-template|background|color|border|box-shadow)\s*:/m
  );
});
