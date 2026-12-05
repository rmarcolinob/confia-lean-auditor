const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const base = path.resolve(__dirname, '../../app/confia_lean_auditor/static/tme');
const css = fs.readFileSync(path.join(base, 'header-unified.css'), 'utf8');
const html = fs.readFileSync(path.join(base, 'index.html'), 'utf8');
const scope = 'body[data-tme-shell="modern"]:not([data-view="home"])';
test('approved home keeps its existing header, all other TME views share one override', () => {
  assert.match(css, /CONFIA_TME_HEADER_UNIFIED_V1/);
  assert.ok(css.includes(scope));
  assert.ok(css.includes('.home-header'));
  assert.ok(css.includes('.home-brand > strong'));
  assert.ok(css.includes('.home-brand > span'));
  assert.ok(css.includes('.home-bottom-nav'));
  assert.ok(css.includes('.home-avatar'));
  assert.match(html, /data-tme-shell="modern"/);
  assert.match(html, /\/static\/tme\/header-unified\.css\?v=header-unified-20261205-v1/);
  const matches = html.match(/\/static\/tme\/header-unified\.css/g) || [];
  assert.equal(matches.length, 1);
});
test('nav icons and brand match desktop Home reference without changing the engine', () => {
  assert.match(css, /font-size:\s*36px/);
  assert.match(css, /font-size:\s*16px/);
  assert.match(css, /width:\s*24px;\s*height:\s*24px/);
  assert.match(css, /width:\s*26px;\s*height:\s*26px/);
  assert.match(css, /width:\s*27px;\s*height:\s*27px/);
  assert.match(css, /home-brand-accent/);
  assert.match(css, /#0875DF/);
});
test('tablet and mobile retain approved responsive navigation', () => {
  assert.match(css, /min-width:\s*768px/);
  assert.match(css, /max-width:\s*1099px/);
  assert.match(css, /max-width:\s*767px/);
  assert.match(css, /grid-template-columns:\s*repeat\(4,minmax\(0,1fr\)\)/);
  assert.match(css, /position:\s*fixed/);
  assert.match(css, /max-width:\s*520px/);
});
