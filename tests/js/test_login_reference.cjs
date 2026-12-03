const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../../app/confia_lean_auditor/static');
const html = fs.readFileSync(path.join(root, 'login.html'), 'utf8');
const css = fs.readFileSync(path.join(root, 'login-reference.css'), 'utf8');

// Structural regressions; computed geometry is checked separately in a browser.
test('login opts into its own reference after auth.css, without loading the TME layout', () => {
  assert.equal((html.match(/data-entry-style="teacher"/g) || []).length, 1);
  assert.equal((html.match(/login-reference\.css\?v=entry-teacher-style-20261203/g) || []).length, 1);
  assert.ok(html.indexOf('login-reference.css') > html.indexOf('auth.css'));
  assert.doesNotMatch(html, /home-reference\.css|correction-dashboard\.css/);
});

test('all reference selectors require the login opt-in; no global or workspace theme', () => {
  const rules = css.replace(/\/\*[\s\S]*?\*\//g, '');
  for (const match of rules.matchAll(/([^{}]+)\{/g)) {
    const selector = match[1].trim();
    if (selector.startsWith('@media')) continue;
    assert.ok(selector.startsWith('body[data-entry-style="teacher"]'), selector);
  }
  assert.doesNotMatch(rules, /:root|!important|@import|@font-face|\bzoom\s*:|scale\s*\(/);
});

test('entry, login and footer share a responsive width and teacher-sized desktop frame', () => {
  assert.match(css, /--confia-content-max: 1320px/);
  assert.match(css, /--entry-side: 56px/);
  assert.match(css, /--entry-side: 28px/);
  assert.match(css, /--entry-side: 18px/);
  assert.equal((css.match(/width: var\(--entry-width\)/g) || []).length, 3);
  assert.match(css, /padding: 10px var\(--entry-gutter\)/);
});

test('module text occupies the flexible third column rather than the icon column', () => {
  assert.match(css, /grid-template-columns: 54px 1px minmax\(0,1fr\) 16px/);
  assert.match(css, /\.home-action-copy \{\s*grid-column: 3; grid-row: 1; min-width: 0/);
  assert.match(css, /\.home-action > \.home-icon:last-child \{\s*grid-column: 4/);
  assert.match(css, /\.home-action-copy > strong \{\s*grid-column: 1; grid-row: auto/);
  assert.doesNotMatch(css, /text-overflow:\s*ellipsis|overflow:\s*hidden|white-space:\s*nowrap/);
});

test('one local ribbon trio is confined to the non-interactive illustration', () => {
  assert.match(css, /\.home-banner::after \{ content: none; \}/);
  assert.equal((css.match(/home-illustration-ribbons\.svg/g) || []).length, 1);
  assert.match(css, /\.home-illustration::before \{[\s\S]*?inset: 0;[\s\S]*?pointer-events: none/);
  const svg = fs.readFileSync(path.join(root, 'tme/home-illustration-ribbons.svg'), 'utf8');
  assert.match(svg, /aria-hidden="true"/);
  assert.equal((svg.match(/<path /g) || []).length, 3);
});

test('real form semantics, source scripts and the existing login shortcut are preserved', () => {
  for (const id of ['login-form', 'login', 'password', 'login-error', 'institutional-login', 'login-title'])
    assert.equal((html.match(new RegExp('id="' + id + '"', 'g')) || []).length, 1);
  assert.match(html, /href="#institutional-login"/);
  assert.match(html, /autocomplete="username" required maxlength="80"/);
  assert.match(html, /type="password" autocomplete="current-password" required/);
  assert.match(html, /id="login-error" role="alert" aria-live="polite"/);
  assert.match(html, /<button type="submit">Entrar<\/button>/);
  assert.match(html, /login\.js\?v=teacher-dashboard-login-20261203/);
  assert.match(html, /platform-presentation\.js\?v=entry-direction-20261203/);
});

test('interaction remains accessible without permanent selected cards or motion requirements', () => {
  assert.match(css, /:focus-visible/);
  assert.match(css, /@media \(hover: hover\) and \(pointer: fine\)/);
  assert.match(css, /:hover:not\(:disabled\)/);
  assert.match(css, /@media \(prefers-reduced-motion: reduce\)/);
  assert.match(css, /\.home-action \{[\s\S]*?background: #FFFFFF/);
  assert.match(css, /@media \(max-width: 1023px\)/);
});
