// Dextend | Developed by Overev
// Run the shipped event handlers. DOM elements, adapters and timers are local fakes.
const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');

class Element {
  constructor() {
    this.children = [];
    this.events = new Map();
    this.value = '';
    this.hidden = false;
    this.disabled = false;
  }
  append(...items) { this.children.push(...items); }
  replaceChildren() { this.children = []; }
  setAttribute(name, value) { this[name] = value; }
  addEventListener(type, fn) { this.events.set(type, fn); }
  emit(type) { return this.events.get(type)({preventDefault() {}}); }
  showModal() { this.open = true; }
  close() { this.open = false; }
  focus() { this.focused = true; }
  get valueAsNumber() { return this.value === '' ? NaN : Number(this.value); }
}

function panel(file, language, responses) {
  const elements = new Map();
  const calls = [], timers = [], inputs = [];
  const moves = Array.from({length: 4}, () => new Element());
  const el = (name) => {
    if (!elements.has(name)) elements.set(name, new Element());
    return elements.get(name);
  };
  const document = new Element();
  document.querySelector = el;
  document.createElement = (tag) => {
    const element = new Element();
    if (tag === 'input') inputs.push(element);
    return element;
  };
  Object.assign(el('#aa-dpi'), {min: '120', max: '240'});
  el('#aa-video').querySelector = el;
  el('#aa-video').closest = () => el('#aa-panel');
  el('#aa-video').querySelectorAll = () => moves;
  el('#phone-devices').querySelector = () => null;
  const i18n = {
    language,
    set: (e, key, _vars, attr = 'textContent') => { e[attr] = key; },
    t: (key) => key,
    error: (msg) => new Error(msg),
    errorKey: (error) => error.message,
  };
  async function fetch(url, options) {
    calls.push({url, ...options});
    const item = responses.shift();
    assert.ok(item, 'unexpected fetch ' + url);
    const {status = 200, data, type = 'application/json'} = item;
    return {ok: status < 400, status, headers: {get: () => type}, json: async () => data};
  }
  const context = {document, window: new Element(), i18n, fetch, AbortSignal, clearTimeout() {},
    requestAnimationFrame() {}, setTimeout(fn, delay) { timers.push({fn, delay}); }};
  vm.runInNewContext(readFileSync(join(__dirname, '../../src/web', file), 'utf8'), context,
                     {filename: file});
  return {el, document, calls, timers, i18n, inputs, moves};
}

const settle = () => new Promise((resolve) => setImmediate(resolve));

for (const [language, phrase] of [['en', 'RESTORE'], ['pl', 'PRZYWRÓĆ']]) {
  test('restore confirmation and one submission in ' + language, async () => {
    const p = panel('restore.js', language, [
      {data: {state: 'idle', token: 'fixture'}}, {data: {state: 'checking'}},
      {data: {state: 'writing'}}, {data: {state: 'restored'}},
    ]);
    const e = p.el;
    e('#restore-open').emit('click');
    for (const invalid of ['', phrase.toLowerCase(), ' ' + phrase, phrase + ' ']) {
      e('#restore-phrase').value = invalid;
      e('#restore-phrase').emit('input');
      assert.equal(e('#restore-submit').disabled, true);
      await e('#restore-confirm').emit('submit');
      assert.equal(p.calls.length, 0);
    }
    e('#restore-phrase').value = phrase;
    e('#restore-phrase').emit('input');
    assert.equal(e('#restore-submit').disabled, false);
    await e('#restore-confirm').emit('submit');
    await settle();
    assert.equal(p.calls[1].url, '/cgi-bin/dextend-restore');
    assert.equal(p.calls[1].method, 'POST');
    assert.equal(p.calls[1].body, 'PRZYWRÓĆ');
    assert.equal(p.calls[1].headers['X-Dextend-Token'], 'fixture');
    assert.equal(e('#restore-oem').hidden, true);
    assert.equal(p.timers[0].delay, 1200);
    await p.timers.shift().fn();
    assert.equal(e('#restore-oem').hidden, false);
    await e('#restore-confirm').emit('submit');
    assert.equal(p.calls.filter((c) => c.method === 'POST').length, 1);
    assert.equal(p.timers.length, 0);
  });
}

for (const http of [400, 403, 405, 409, 500, 503]) {
  test('restore response ' + http + ' chooses retry or poll without a duplicate POST', async () => {
    const retryable = [400, 403, 405, 503].includes(http);
    const p = panel('restore.js', 'en', [{data: {state: 'idle', token: 'fixture'}},
      {status: http, data: {error: 'fixture error'}}, {data: {state: 'idle'}}]);
    p.el('#restore-phrase').value = 'RESTORE';
    await p.el('#restore-confirm').emit('submit');
    await settle();
    assert.equal(p.el('#restore-open').disabled, !retryable);
    assert.equal(p.calls.length, retryable ? 2 : 3);
    assert.deepEqual(p.timers.map((t) => t.delay), retryable ? [] : [4000]);
  });
}

for (const [direction, expected] of [[0,[46,74,32,40]], [1,[42,78,32,40]],
                                     [2,[44,76,34,38]], [3,[44,76,30,42]]]) {
  test('AA move ' + direction + ' preserves the visible size and saves exactly once', async () => {
    const original = [624,352,44,76,32,40];
    const p = panel('aa-video.js', 'en', [
      {data: {geometry: original, defaultGeometry: original, dpi: 140, defaultDpi: 140, token: 'session'}},
      {data: {saved: true, reloadRequested: true}}]);
    await settle();
    assert.equal(p.el('#aa-save').disabled, true);
    assert.equal(p.el('#aa-profile').value, 'yamaha');
    p.moves[direction].emit('click');
    assert.equal(p.el('#aa-save').disabled, false);
    p.el('#aa-video').emit('submit');
    p.el('#aa-video').emit('submit');
    await settle();
    assert.equal(p.calls.length, 2);
    assert.equal(p.calls[1].url, '/cgi-bin/dextend-phones?view=aa-video');
    assert.deepEqual(JSON.parse(p.calls[1].body), [624,352,...expected,140]);
    assert.equal(p.calls[1].headers['X-Dextend-Token'], 'session');
    assert.equal(p.el('#aa-save').disabled, true);
  });
}

test('AA rejects invalid geometry and permits a corrected manual edit', async () => {
  const original = [624,352,44,76,32,40];
  const p = panel('aa-video.js', 'pl', [
    {data: {geometry: original, defaultGeometry: original, dpi: 140, defaultDpi: 140, token: 'token'}}]);
  await settle();
  for (const [index, value] of [[0,0], [1,482], [2,1], [3,798], [4,478], [5,-2]]) {
    p.inputs[index].value = value;
    p.inputs[index].emit('input');
    assert.equal(p.el('#aa-save').disabled, true);
    assert.ok(p.moves.every((move) => move.disabled));
    p.el('#aa-video').emit('submit');
    p.inputs[index].value = original[index];
  }
  p.inputs[0].value = 640;
  p.inputs[0].emit('input');
  assert.equal(p.el('#aa-save').disabled, false);
  assert.equal(p.calls.length, 1);
});

test('AA saves a DPI-only change, validates its range and keeps it across geometry presets', async () => {
  const original = [624,352,44,76,32,40];
  const get = (dpi) => ({data: {geometry: original, defaultGeometry: original, dpi, defaultDpi: 140, token: 'session'}});
  const p = panel('aa-video.js', 'pl', [get(120), {data: {saved: true, reloadRequested: false}}, get(161)]);
  await settle();
  const dpi = p.el('#aa-dpi'), profile = p.el('#aa-profile'), save = p.el('#aa-save');
  assert.equal(dpi.valueAsNumber, 120);
  assert.equal(save.disabled, true);
  for (const invalid of ['', 119, 241, 140.5]) {
    dpi.value = invalid;
    dpi.emit('input');
    assert.equal(save.disabled, true);
    p.el('#aa-video').emit('submit');
  }
  for (const value of [240, 140, 160, 121]) {
    dpi.value = value;
    dpi.emit('input');
    assert.equal(save.disabled, false);
    assert.equal(profile.value, 'yamaha');
  }
  for (const preset of ['center', 'yamaha']) {
    profile.value = preset;
    profile.emit('change');
    assert.equal(dpi.valueAsNumber, 121);
    assert.equal(profile.value, preset);
  }
  p.el('#aa-video').emit('submit');
  await settle();
  assert.equal(p.calls.length, 2);
  assert.deepEqual(JSON.parse(p.calls[1].body), [...original,121]);
  assert.match(p.el('#aa-status').textContent, /Uruchom ponownie dongiel/);
  assert.equal(save.disabled, true);
  p.el('#aa-reload').emit('click');
  await settle();
  assert.equal(dpi.valueAsNumber, 161);
  assert.equal(save.disabled, true);
});

test('AA pattern controls send temporary requests independently of live display settings', async () => {
  const original = [624,352,44,76,32,40];
  const testResponse = (requested, phoneReady = false) => ({data: {token: 'session', requested, phoneReady}});
  const p = panel('aa-video.js', 'en', [
    {data: {geometry: original, defaultGeometry: original, dpi: 140, defaultDpi: 140, token: 'session'}},
    testResponse(null), testResponse('b'), testResponse('b', true), testResponse(null, true),
  ]);
  const e = p.el;
  await settle();
  e('#aa-test').open = true;
  e('#aa-test').emit('toggle');
  await settle();
  assert.equal(p.calls[1].url, '/cgi-bin/dextend-phones?view=aa-test');
  assert.equal(e('#aa-test-b').disabled, false);
  assert.equal(e('#aa-test-stop').disabled, true);
  e('#aa-test-b').emit('click');
  e('#aa-test-b').emit('click');
  await settle();
  assert.equal(p.calls.length, 3);
  assert.equal(p.calls[2].body, '"b"');
  assert.equal(p.calls[2].headers['X-Dextend-Token'], 'session');
  assert.equal(e('#aa-test-b')['aria-pressed'], 'true');
  await p.timers.at(-1).fn();
  assert.equal(e('#aa-test-b').disabled, true);
  assert.equal(e('#aa-test-stop').disabled, false);
  await e('#aa-test-stop').emit('click');
  assert.equal(p.calls[4].body, '"stop"');
  assert.equal(e('#aa-test-stop').disabled, true);
  assert.equal(e('#aa-save').disabled, true);
  assert.deepEqual(p.inputs.map((input) => input.valueAsNumber), original);
});

const phones = [{id: 'AA', name: 'First', platform: 'android-auto'},
                {id: 'BB', name: 'Second', platform: 'carplay'}];
test('phone order remains editable until saved and a tab change keeps pending changes', async () => {
  const p = panel('phones.js', 'en', [
    {data: {devices: phones, preferred: 'none', token: 'session'}}, {data: {saved: true}}]);
  await settle();
  const e = p.el;
  const down = e('#phone-devices').children[0].children[1].children[1];
  assert.equal(down.disabled, false);
  down.emit('click');
  assert.equal(e('#phone-save').disabled, false);
  assert.equal(e('#phone-refresh').disabled, true);
  p.document.emit('dextend-tab-change');
  assert.equal(p.calls.length, 1);
  await e('#phone-settings').emit('submit');
  assert.deepEqual(JSON.parse(p.calls[1].body), {schema: 1, preferred: 'none', order: ['BB','AA']});
  assert.equal(e('#phone-save').disabled, true);
  assert.equal(e('#phone-refresh').disabled, false);
});

test('pairing remains available while the registry is starting', async () => {
  const p = panel('phones.js', 'en', [
    {data: {devices: [], preferred: 'none', registryReady: false, token: 'session'}},
    {data: {requested: true}}]);
  await settle();
  assert.equal(p.el('#phone-save').disabled, true);
  assert.equal(p.el('#phone-preferred').disabled, true);
  assert.equal(p.el('#phone-pair').disabled, false);
  await p.el('#phone-pair').emit('click');
  assert.deepEqual(JSON.parse(p.calls[1].body), {action: 'pair'});
  assert.equal(p.calls[1].headers['X-Dextend-Token'], 'session');
});
