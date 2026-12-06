// Dextend | Developed by Overev
// Copyright (c) 2026 Overev | https://overev.com/

'use strict';
(() => {
  const api = '/cgi-bin/dextend-phones';
  const form = document.querySelector('#phone-settings');
  const preference = document.querySelector('#phone-preferred');
  const list = document.querySelector('#phone-devices');
  const refresh = document.querySelector('#phone-refresh');
  const status = document.querySelector('#phone-status');
  const pair = document.querySelector('#phone-pair');
  let devices = [],
    token = '',
    saved = '',
    busy = false,
    registryReady = false,
    registryEmpty = false,
    projectionActive = false,
    pendingForget = null,
    forgetFocus = null;
  const dialog = document.querySelector('#phone-forget-dialog');
  const confirmForget = document.querySelector('#phone-forget-confirm');
  const cancelForget = document.querySelector('#phone-forget-cancel');
  function closeForget() {
    dialog.close();
    pendingForget = null;
    forgetFocus?.focus();
  }
  cancelForget.addEventListener('click', closeForget);
  dialog.addEventListener('cancel', (event) => {
    event.preventDefault();
    if (!busy) closeForget();
  });
  confirmForget.addEventListener('click', async () => {
    if (!pendingForget || busy) return;
    const id = pendingForget.id;
    busy = true;
    confirmForget.disabled = true;
    cancelForget.disabled = true;
    render();
    try {
      await request({
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Dextend-Token': token },
        body: JSON.stringify({ action: 'forget', id }),
      });
      devices = devices.filter((device) => device.id !== id);
      const previous = JSON.parse(saved);
      previous.order = previous.order.filter((value) => value !== id);
      saved = JSON.stringify(previous);
      dialog.close();
      pendingForget = null;
      i18n.set(
        status,
        'Usunięto sparowanie. Zapomnij Dextend w ustawieniach Bluetooth starego telefonu. Na iPhonie usuń go również w Ustawienia → Ogólne → CarPlay.',
      );
    } catch (error) {
      dialog.close();
      pendingForget = null;
      i18n.set(status, i18n.errorKey(error));
    } finally {
      busy = false;
      confirmForget.disabled = false;
      cancelForget.disabled = false;
      render();
      list.querySelector('button:not(:disabled)')?.focus();
      if (!list.querySelector('button:not(:disabled)')) refresh.focus();
    }
  });
  const labels = {
    carplay: 'CarPlay',
    'android-auto': 'Android Auto',
    unknown: 'Platforma jeszcze nierozpoznana',
  };
  const payload = () => ({
    schema: 1,
    preferred: preference.value,
    order: devices.map((d) => d.id),
  });
  const dirty = () => JSON.stringify(payload()) !== saved;
  function controls() {
    preference.disabled = busy || !registryReady || !token;
    pair.disabled = busy || !token || projectionActive;
    document.querySelector('#preference').hidden = devices.length < 2 && preference.value === 'none';
    refresh.disabled = busy || (!!token && dirty());
    form.setAttribute('aria-busy', String(busy));
    refreshChanges();
  }
  function group(device) {
    if (preference.value === 'none') return 0;
    if (device.platform === 'unknown') return 2;
    return preference.value !== 'none' && device.platform !== preference.value ? 1 : 0;
  }
  // Render the paired-phone order used by the adapter.
  function render(focusId, direction) {
    devices.sort((a, b) => group(a) - group(b));
    list.replaceChildren();
    if (!devices.length || !registryReady) {
      const empty = document.createElement('li');
      empty.className = 'muted';
      i18n.set(empty, registryReady || registryEmpty ? 'Nie ma jeszcze sparowanych telefonów.' : 'Rejestr parowań Bluetooth jest niedostępny.');
      list.append(empty);
    }
    devices.forEach((device, index) => {
      const row = document.createElement('li');
      row.className = 'network-row phone';

      const text = document.createElement('span');
      const name = document.createElement('span');
      name.className = 'name';
      name.textContent = `${index + 1}. ${device.name}`;
      const meta = document.createElement('small');
      meta.className = 'meta';
      const platform = Object.hasOwn(labels, device.platform)
        ? labels[device.platform]
        : labels.unknown;
      i18n.set(meta, platform); meta.title = device.id;
      text.append(name, meta);
      const actions = document.createElement('div');
      actions.className = 'actions';
      (devices.length > 1 ? [-1, 1] : []).forEach((step) => {
        const button = document.createElement('button');
        button.type = 'button';
        i18n.set(button, step < 0 ? '↑ Wyżej' : '↓ Niżej');
        i18n.set(
          button,
          step < 0 ? 'Wyżej: {name}' : 'Niżej: {name}',
          { name: device.name },
          'aria-label',
        );
        const target = index + step;
        button.disabled =
          busy || !registryReady ||
          target < 0 ||
          target >= devices.length ||
          group(devices[target]) !== group(device);
        button.addEventListener('click', () => {
          [devices[index], devices[target]] = [devices[target], devices[index]];
          render(device.id, step);
          refreshChanges();
        });
        actions.append(button);
        if (device.id === focusId && step === direction)
          requestAnimationFrame(() => {
            if (!button.disabled) button.focus();
            else actions.querySelector('button:not(:disabled)')?.focus();
          });
      });
      const forget = document.createElement('button');
      forget.type = 'button';
      i18n.set(forget, 'Usuń');
      i18n.set(forget, 'Usuń sparowanie: {name}', { name: device.name }, 'aria-label');
      forget.disabled = busy || !token || !registryReady;
      forget.addEventListener('click', () => {
        pendingForget = device;
        forgetFocus = forget;
        i18n.set(
          document.querySelector('#phone-forget-description'),
          'Usunąć sparowanie z {name}? Dextend przestanie automatycznie łączyć się z tym telefonem. Aktywna sesja będzie trwała, dopóki nie rozłączysz jej na smartfonie.',
          { name: device.name },
        );
        dialog.showModal();
        cancelForget.focus();
      });
      actions.append(forget);
      row.append(text, actions);
      list.append(row);
    });
    controls();
  }
  async function request(options) {
    const response = await fetch(api, {
      cache: 'no-store',
      signal: AbortSignal.timeout(10000),
      ...options,
    });
    const data = await response.json();
    if (!response.ok) throw i18n.error(data.error, 'Dongiel nie przyjął żądania.');
    return data;
  }
  async function load() {
    busy = true;
    controls();
    i18n.set(status, 'Pobieranie telefonów z dongla…');
    try {
      const data = await request();
      if (
        !Array.isArray(data.devices) ||
        !['none', 'carplay', 'android-auto'].includes(data.preferred)
      )
        throw new Error('Nieprawidłowa odpowiedź dongla.');
      devices = data.devices;
      token = data.token;
      registryReady = data.registryReady !== false;
      registryEmpty = data.registryEmpty === true;
      projectionActive = data.projectionActive === true;
      preference.value = data.preferred;
      saved = JSON.stringify(payload());
      i18n.set(status, projectionActive ? 'Rozłącz aktywną projekcję.' : registryReady || registryEmpty ? 'Ustawienia odczytane z dongla.' : 'Odśwież listę po uruchomieniu Bluetooth.');
    } catch (error) {
      token = '';
      i18n.set(status, 'Nie udało się odczytać ustawień. {detail}', {
        detail: () => i18n.t(i18n.errorKey(error)),
      });
      list.replaceChildren();
      const item = document.createElement('li');
      item.className = 'muted';
      i18n.set(item, 'Lista telefonów jest niedostępna. Spróbuj odświeżyć.');
      list.append(item);
    } finally {
      busy = false;
      if (token) render();
      else controls();
    }
  }
  preference.addEventListener('change', () => {
    render();
    refreshChanges();
  });
  refresh.addEventListener('click', load);
  pair.addEventListener('click', async () => {
    busy = true;
    render();
    try {
      await request({
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Dextend-Token': token },
        body: JSON.stringify({ action: 'pair' }),
      });
      i18n.set(status, 'Żądanie przyjęte. Otwórz Bluetooth w nowym telefonie, wybierz Dextend i potwierdź parowanie. Następnie odśwież listę.');
    } catch (error) {
      i18n.set(status, i18n.errorKey(error));
    } finally {
      busy = false;
      render();
    }
  });
  function refreshVisible() {
    if (!document.hidden && !document.querySelector('#phone-panel').hidden &&
        !busy && !pendingForget && (!token || !dirty())) load();
  }
  document.addEventListener('dextend-tab-change', refreshVisible);
  document.addEventListener('visibilitychange', refreshVisible);
  form.addEventListener('submit', event => event.preventDefault());
  async function savePhones() {
    if (busy || !registryReady || !token || !dirty()) return;
    const body = JSON.stringify(payload());
    busy = true;
    render();
    settingNotice('phones', 'Zapisywanie na donglu…');
    try {
      const result = await request({
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Dextend-Token': token },
        body,
      });
      if (!result.saved) throw Error();
      saved = body;
      settingNotice('phones', 'Zapisano');
      i18n.set(status, 'Zapisano na donglu. Kolejność obowiązuje przy następnym łączeniu.');
    } catch (error) {
      settingNotice('phones', 'Błąd zapisu');
      i18n.set(status, i18n.errorKey(error));
    } finally {
      busy = false;
      render();
    }
  }
  trackDraft('phones', () => !!token && dirty(), () => !busy && registryReady, savePhones, () => {
    const previous = JSON.parse(saved);
    preference.value = previous.preferred;
    devices.sort((a,b) => previous.order.indexOf(a.id) - previous.order.indexOf(b.id));
    render();
  });
  load();
})();
