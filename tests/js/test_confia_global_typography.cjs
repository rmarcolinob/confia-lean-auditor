const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const read = path => fs.readFileSync(path, 'utf8');

const base = 'app/confia_lean_auditor/static';
const design = read(`${base}/design-system.css`);
const home = read(`${base}/tme/home-typography.css`);
const internal = read(`${base}/tme/internal-typography.css`);
const login = read(`${base}/login-reference.css`);

const pages = [
  `${base}/index.html`,
  `${base}/login.html`,
  `${base}/tme/index.html`,
  `${base}/capture/tablet.html`
];

test('as quatro entradas carregam o design system', () => {
  for (const page of pages) {
    assert.match(read(page), /\/static\/design-system\.css/);
  }
});

test('Inter é preservada nos escopos docentes aprovados', () => {
  for (const css of [home, internal, login]) assert.match(css, /font-family:\s*"Inter"/);
  for (const page of pages.slice(1, 3)) assert.match(read(page), /home-typography\.css/);
});

test('Manrope é preservada nos títulos docentes aprovados', () => {
  for (const css of [home, internal, login]) assert.match(css, /font-family:\s*"Manrope"/);
  assert.match(internal, /\.dynamic-preparation h1/);
  assert.match(internal, /\.specialized-preparation h1/);
});

test('as fontes são locais e possuem os quatro subconjuntos', () => {
  for (const file of [
    'inter-latin.woff2',
    'inter-latin-ext.woff2',
    'manrope-latin.woff2',
    'manrope-latin-ext.woff2'
  ]) {
    assert.ok(fs.statSync(`${base}/fonts/${file}`).size > 1000);
  }

  assert.equal((home.match(/@font-face/g) || []).length, 4);
  assert.doesNotMatch(home, /fonts\.googleapis\.com|fonts\.gstatic\.com/);
});

test('licenças das fontes permanecem disponíveis', () => {
  for (const file of ['OFL-Inter.txt', 'OFL-Manrope.txt']) {
    assert.match(
      read(`${base}/fonts/${file}`),
      /SIL OPEN FONT LICENSE/
    );
  }
});

test('home preserva refinamento tipográfico específico', () => {
  assert.match(home, /font-family: "Inter"/);
  assert.match(home, /font-family: "Manrope"/);
  assert.match(home, /body\[data-view="home"\]/);
  assert.match(
    read(`${base}/tme/index.html`),
    /home-typography\.css/
  );
});

test('caderno digital utiliza Inter sem substituir a tipografia matemática', () => {
  assert.match(read(`${base}/capture/tablet.css`), /font-family: var\(--font-system\)/);
  assert.match(
    read(`${base}/capture/vendor/katex-0.18.9/katex.min.css`),
    /\.katex\{font:normal/
  );
});

test('área de login herda a família global', () => {
  assert.match(read(`${base}/auth.css`), /var\(--font-family/);
});

test('logotipo ConfIA mantém o IA azul na home docente', () => {
  assert.match(
    read(`${base}/tme/index.html`),
    /Conf<span class="home-brand-accent">IA<\/span>/
  );
  assert.match(
    read(`${base}/tme/home-reference.css`),
    /home-brand-accent/
  );
});
