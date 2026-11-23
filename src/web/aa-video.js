// Dextend | Developed by Overev | https://overev.com/
'use strict';
(() => {
  const form = document.querySelector('#aa-video');
  const panel = form.closest('[role="tabpanel"]');
  const profile = form.querySelector('#aa-profile');
  const dpi = form.querySelector('#aa-dpi');
  const dpiHelp = form.querySelector('#aa-dpi-help');
  const save = form.querySelector('#aa-save');
  const reload = form.querySelector('#aa-reload');
  const status = form.querySelector('#aa-status');
  const size = form.querySelector('#aa-size');
  const moves = [...form.querySelectorAll('#aa-move button')];
  const api = '/cgi-bin/dextend-phones?view=aa-video';
  const profiles = { yamaha: null, center: [640, 360, 80, 80, 60, 60] };
  const fields = [
    ['width', 'Szerokość AA', 2, 800],
    ['height', 'Wysokość AA', 2, 480],
    ['left', 'Lewy margines', 0, 798],
    ['right', 'Prawy margines', 0, 798],
    ['top', 'Górny margines', 0, 478],
    ['bottom', 'Dolny margines', 0, 478],
  ];
  const inputs = fields.map(([name, title, min, max]) => {
    const row = document.createElement('div');
    row.className = 'field';
    const label = document.createElement('label');
    const input = document.createElement('input');
    input.type = 'number';
    input.id = label.htmlFor = 'aa-' + name;
    input.min = min;
    input.max = max;
    input.step = 2;
    input.required = true;
    input.disabled = true;
    i18n.set(label, title + ' (px)');
    row.append(label, input);
    form.querySelector('#aa-values').append(row);
    return input;
  });
  let token = '',
    saved = '',
    busy = false,
    attempted = false;
  const geometry = () => inputs.map((input) => input.valueAsNumber);
  const values = () => [...geometry(), dpi.valueAsNumber];
  function validDpi(n) {
    return Number.isInteger(n) && n >= Number(dpi.min) && n <= Number(dpi.max);
  }
  function validGeometry(v) {
    return (
      v.length === 6 &&
      v.every(
        (n, i) => Number.isInteger(n) && n % 2 === 0 && n >= fields[i][2] && n <= fields[i][3],
      ) &&
      v[2] + v[3] < 800 &&
      v[4] + v[5] < 480
    );
  }
  function setValues(v) {
    inputs.forEach((input, i) => {
      input.value = v[i];
    });
  }
  // Moving the content left advances the left edge of the crop window.
  function shifted(v, direction) {
    const result = [...v];
    const axis = direction < 2 ? 2 : 4;
    const delta = direction % 2 === 0 ? 2 : -2;
    result[axis] += delta;
    result[axis + 1] -= delta;
    return result;
  }
  function render() {
    const v = geometry();
    const key = JSON.stringify(v);
    const editable = !!token && !busy;
    const ok = validGeometry(v);
    dpi.disabled = !editable;
    profile.disabled = !editable;
    inputs.forEach((input) => {
      input.disabled = !editable;
    });
    save.disabled =
      !editable || !ok || !validDpi(dpi.valueAsNumber) || JSON.stringify(values()) === saved;
    reload.disabled = busy;
    moves.forEach((button, i) => {
      button.disabled = !editable || !ok || !validGeometry(shifted(v, i));
    });
    profile.value =
      Object.keys(profiles).find((k) => JSON.stringify(profiles[k]) === key) || 'custom';
    i18n.set(
      size,
      !token
        ? ''
        : ok
          ? 'Widoczny kadr: {w} × {h} px'
          : 'Podaj wartości parzyste. Marginesy muszą pozostawić widoczny kadr.',
      { w: 800 - v[2] - v[3], h: 480 - v[4] - v[5] },
    );
    form.setAttribute('aria-busy', String(busy));
  }
  function edited() {
    render();
    i18n.set(
      status,
      !validDpi(dpi.valueAsNumber)
        ? 'Wpisz całkowitą wartość DPI od {min} do {max}.'
        : JSON.stringify(values()) === saved
          ? 'Brak niezapisanych zmian'
          : 'Niezapisane zmiany profilu.',
      { min: dpi.min, max: dpi.max },
    );
  }
  profile.addEventListener('change', () => {
    if (profiles[profile.value]) setValues(profiles[profile.value]);
    else {
      inputs[0].focus();
      return;
    }
    edited();
  });
  [...inputs, dpi].forEach((input) => input.addEventListener('input', edited));
  moves.forEach((button, i) =>
    button.addEventListener('click', () => {
      setValues(shifted(geometry(), i));
      edited();
    }),
  );
  async function transfer(write) {
    if (busy || (write && save.disabled)) return;
    const v = values();
    busy = true;
    render();
    try {
      const options = { cache: 'no-store', signal: AbortSignal.timeout(10000) };
      if (write)
        Object.assign(options, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Dextend-Token': token },
          body: JSON.stringify(v),
        });
      const response = await fetch(api, options);
      const data = await response.json();
      if (!response.ok) throw i18n.error(data.error, 'Nie udało się połączyć z adapterem.');
      if (write) {
        if (data.saved !== true) throw new Error();
        saved = JSON.stringify(v);
        i18n.set(
          status,
          data.reloadRequested
            ? 'Zapisano profil. Zlecono ponowne uruchomienie połączenia Android Auto.'
            : 'Zapisano profil. Uruchom ponownie dongiel, aby go zastosować.',
        );
      } else {
        if (
          !Array.isArray(data.geometry) ||
          !validGeometry(data.geometry) ||
          !Array.isArray(data.defaultGeometry) ||
          !validGeometry(data.defaultGeometry) ||
          !validDpi(data.dpi) ||
          !validDpi(data.defaultDpi) ||
          !data.token
        )
          throw new Error();
        profiles.yamaha = data.defaultGeometry;
        token = data.token;
        setValues(data.geometry);
        dpi.value = data.dpi;
        i18n.set(
          dpiHelp,
          'Wyższe DPI powiększa napisy i ikony na mapie. Zakres {min}–{max}, domyślnie {dpi}.',
          { min: dpi.min, max: dpi.max, dpi: data.defaultDpi },
        );
        saved = JSON.stringify(values());
        i18n.set(status, 'Wczytano profil z dongla.');
      }
    } catch (error) {
      i18n.set(status, i18n.errorKey(error));
    } finally {
      busy = false;
      render();
    }
  }
  reload.addEventListener('click', () => transfer(false));
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    transfer(true);
  });
  function loadWhenVisible() {
    if (panel.hidden || attempted) return;
    attempted = true;
    transfer(false);
  }
  document.addEventListener('dextend-tab-change', loadWhenVisible);
  loadWhenVisible();

  const test = document.querySelector('#aa-test');
  const testStatus = document.querySelector('#aa-test-status');
  const actions = ['a', 'b', 'd', 'stop'];
  const testButtons = actions.map((id) => document.querySelector('#aa-test-' + id));
  let testToken = '', requested = null, phoneReady = false, testBusy = false, refreshTimer;
  function testVisible() {
    return test.open && !panel.hidden && !document.hidden;
  }
  function renderTest() {
    testButtons.forEach((button, i) => {
      const id = actions[i];
      button.disabled = !testToken || testBusy || (id === 'stop' ? !requested : phoneReady);
      if (id !== 'stop') button.setAttribute('aria-pressed', String(requested === id));
    });
  }
  async function testRequest(action) {
    if (testBusy || !testVisible()) return;
    clearTimeout(refreshTimer);
    testBusy = true;
    renderTest();
    try {
      const options = { cache: 'no-store', signal: AbortSignal.timeout(10000) };
      if (action) {
        options.method = 'POST';
        options.headers = { 'Content-Type': 'application/json', 'X-Dextend-Token': testToken };
        options.body = JSON.stringify(action);
      }
      const response = await fetch('/cgi-bin/dextend-phones?view=aa-test', options);
      const data = await response.json();
      if (!response.ok) throw i18n.error(data.error, 'Nie udało się połączyć z adapterem.');
      if (!data.token || typeof data.phoneReady !== 'boolean' ||
          (data.requested !== null && !['a', 'b', 'd'].includes(data.requested))) throw new Error();
      testToken = data.token;
      phoneReady = data.phoneReady;
      requested = data.requested;
      if (phoneReady) i18n.set(testStatus, 'Rozłącz projekcję smartfona, aby uruchomić próbę.');
      else if (requested) i18n.set(testStatus, 'Zlecono planszę {clip}. Sprawdź obraz na liczniku.',
        { clip: requested.toUpperCase() });
      else i18n.set(testStatus, 'Brak zleconej próby.');
    } catch (error) {
      i18n.set(testStatus, i18n.errorKey(error));
    } finally {
      testBusy = false;
      renderTest();
      if (testVisible()) refreshTimer = setTimeout(() => testRequest(), 5000);
    }
  }
  function checkTest() {
    clearTimeout(refreshTimer);
    if (testVisible()) testRequest();
  }
  testButtons.forEach((button, i) => {
    button.addEventListener('click', () => { if (!button.disabled) return testRequest(actions[i]); });
  });
  test.addEventListener('toggle', checkTest);
  document.addEventListener('visibilitychange', checkTest);
  document.addEventListener('dextend-tab-change', checkTest);
})();
