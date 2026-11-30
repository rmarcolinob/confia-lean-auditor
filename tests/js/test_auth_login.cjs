const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../../app/confia_lean_auditor/static/login.js'), 'utf8');

async function login(responseOk, search = '') {
  const controls = { '#login': { value: ' aluno.demo ' }, '#password': { value: 'example-password' },
    '#login-error': { textContent: '' } };
  const button = { disabled: false };
  let submit, request, redirected;
  const form = {
    addEventListener(_name, callback) { submit = callback; },
    querySelector() { return button; },
  };
  const context = vm.createContext({
    document: { querySelector(selector) { return selector === '#login-form' ? form : controls[selector]; } },
    fetch: async (url, options) => { request = { url, options }; return { ok: responseOk }; },
    location: { search, replace(url) { redirected = url; } },
    URLSearchParams,
  });
  vm.runInContext(source, context);
  await submit({ preventDefault() {} });
  return { controls, request, redirected, button };
}

test('login sends only credentials and clears the password on success', async () => {
  const ui = await login(true);
  assert.equal(ui.request.url, '/auth/login');
  assert.deepEqual(JSON.parse(ui.request.options.body), { login: 'aluno.demo', password: 'example-password' });
  assert.equal(ui.request.options.credentials, 'same-origin');
  assert.equal(ui.controls['#password'].value, '');
  assert.equal(ui.redirected, '/');
  assert.equal(ui.button.disabled, false);
});

test('login failure reveals no role selector or credential detail', async () => {
  const ui = await login(false);
  assert.equal(ui.controls['#login-error'].textContent, 'Credenciais inválidas.');
  assert.equal(ui.controls['#password'].value, '');
  assert.equal(ui.redirected, undefined);
});

test('login returns only to an internal page given in next', async () => {
  assert.equal((await login(true, '?next=%2Ftme')).redirected, '/tme');
  assert.equal((await login(true, '?next=%2Ftme%3Fview%3Dqueue')).redirected, '/tme?view=queue');
  for (const unsafe of ['//evil.example', 'https://evil.example/tme', '/\\evil.example', 'tme', '']) {
    const ui = await login(true, '?next=' + encodeURIComponent(unsafe));
    assert.equal(ui.redirected, '/', unsafe);
  }
});
