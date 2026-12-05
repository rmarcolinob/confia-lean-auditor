
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const base = 'app/confia_lean_auditor/static';
const css = fs.readFileSync(
  `${base}/tme/internal-typography.css`, 'utf8'
);
const html = fs.readFileSync(
  `${base}/tme/index.html`, 'utf8'
);

test('refinamento da estruturada está presente', () => {
  assert.match(css, /CONFIA_SPECIALIZED_TYPOGRAPHY_V1/);
  assert.match(css, /\.specialized-preparation h1/);
});

test('usa Manrope nos títulos e Inter nos textos', () => {
  const part = css.split('/* CONFIA_SPECIALIZED_TYPOGRAPHY_V1 */')[1];
  assert.match(part, /font-family: "Manrope"/);
  assert.match(part, /font-family: "Inter"/);
});

test('não altera layout nem cores dos cards', () => {
  const part = css.split('/* CONFIA_SPECIALIZED_TYPOGRAPHY_V1 */')[1];
  assert.doesNotMatch(
    part,
    /(?:^|[;{])\s*(?:width|height|margin|padding|background|border|display|grid-template)\s*:/m
  );
});

test('folha de estilos permanece carregada', () => {
  assert.match(html, /internal-typography\.css/);
});
