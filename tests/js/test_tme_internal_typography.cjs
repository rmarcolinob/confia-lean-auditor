
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const base = 'app/confia_lean_auditor/static';
const html = fs.readFileSync(`${base}/tme/index.html`, 'utf8');
const css = fs.readFileSync(
  `${base}/tme/internal-typography.css`, 'utf8'
);

test('carrega o refinamento após os estilos anteriores', () => {
  assert.ok(html.indexOf('internal-typography.css') >
            html.indexOf('home-typography.css'));
});

test('o logotipo conserva IA azul e alinhamento em linha', () => {
  assert.match(css, /home-brand-accent/);
  assert.match(css, /white-space:\s*nowrap/);
  assert.match(css, /color:\s*#0875DF/);
});

test('tipografia da preparação permanece isolada', () => {
  assert.match(css, /body\[data-view="new"\] #app \.dynamic-preparation/);
  assert.match(css, /font-family:\s*"Inter"/);
  assert.match(css, /font-family:\s*"Manrope"/);
});

test('não redefine o design system global', () => {
  const design = fs.readFileSync(
    `${base}/design-system.css`, 'utf8'
  );
  assert.match(design, /--font-system:\s*ui-sans-serif/);
});
