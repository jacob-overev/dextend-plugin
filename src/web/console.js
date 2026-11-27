/* Dextend | Developed by Overev */
'use strict';
const $ = (selector) => document.querySelector(selector);
const nav = $('nav');
const tabViews = Object.fromEntries(
  [...nav.children].map((tab) => [
    tab.hash.slice(2),
    document.getElementById(tab.getAttribute('aria-controls')),
  ]),
);
window.dextendDebugVisibility = (present) => {
  $('#nav-debug').hidden = !present;
  if (location.hash === '#/debug') {
    if (!present) history.replaceState(null, '', '#/pairing');
    navigate();
  }
};
function navigate() {
  const requested = location.hash.slice(2);
  const aliases = { phones: 'pairing', device: 'update', controls: 'joystick', pairing: 'pairing' };
  let route = aliases[requested] || requested;
  if (!Object.hasOwn(tabViews, route) || (route === 'debug' && $('#nav-debug').hidden))
    route = 'pairing';
  for (const [name, panel] of Object.entries(tabViews)) panel.hidden = name !== route;
  for (const link of nav.children) {
    const active = link.hash === '#/' + route;
    link.classList.toggle('active', active);
    link.setAttribute('aria-selected', String(active));
    link.tabIndex = active ? 0 : -1;
  }
  document.dispatchEvent(new Event('dextend-tab-change'));
}
nav.addEventListener('keydown', (event) => {
  const tabs = [...nav.children].filter((link) => !link.hidden);
  const i = tabs.indexOf(event.target);
  const positions = {
    ArrowLeft: (i + tabs.length - 1) % tabs.length,
    ArrowRight: (i + 1) % tabs.length,
    Home: 0,
    End: tabs.length - 1,
  };
  if (i < 0 || !Object.hasOwn(positions, event.key)) return;
  event.preventDefault();
  const next = tabs[positions[event.key]];
  next.focus();
  next.click();
});
window.addEventListener('hashchange', navigate);
const gestureNames = [
  'Krótko w lewo',
  'Krótko w prawo',
  'Przytrzymanie w lewo',
  'Przytrzymanie w prawo',
  'Góra',
  'Dół',
  'Wciśnięcie joysticka',
  'Przycisk Wstecz',
];
const commands = [
  'Poprzedni element',
  'Następny element',
  'Ruch w lewo',
  'Ruch w prawo',
  'Ruch w górę',
  'Ruch w dół',
  'Zatwierdź',
  'Wróć',
];
let savedMap = { mode: 'default', map: [0, 1, 2, 3, 4, 5, 6, 7] };
let joyToken = '',
  joyBusy = false;
const selectors = gestureNames.map((name, i) => {
  const row = document.createElement('div');
  row.className = 'row';
  row.append(document.createElement('label'), document.createElement('select'));
  const [label, select] = row.children;
  label.htmlFor = select.id = 'g' + i;
  i18n.set(label, name);
  commands.forEach((action, n) => {
    const opt = new Option('', n);
    select.add(opt);
    i18n.set(opt, action);
  });
  select.value = savedMap.map[i];
  $('#assign').append(row);
  return select;
});
function mapDraft() {
  const mode = $('[name=mode]:checked').value;
  return { mode, map: mode === 'default' ? savedMap.map : selectors.map((s) => Number(s.value)) };
}
function mapChanged() {
  const d = mapDraft();
  $('#assign').hidden = d.mode === 'default';
  $('#layout-help').hidden = d.mode !== 'default';
  const invalid = d.mode === 'custom' && (!d.map.includes(6) || !d.map.includes(7));
  $('#save-map').disabled =
    !joyToken || joyBusy || invalid || JSON.stringify(d) === JSON.stringify(savedMap);
  i18n.set($('#map-status'), invalid ? 'Przypisz akcje Zatwierdź i Wróć.' : '');
}
$('#joystick-editor').onchange = mapChanged;
$('[name=mode][value=' + savedMap.mode + ']').checked = true;
mapChanged();

const joyApi = '/cgi-bin/dextend-phones?view=joystick';
function joyControls() {
  for (const el of document.querySelectorAll('#joystick-editor input,#joystick-editor select'))
    el.disabled = !joyToken || joyBusy;
  mapChanged();
}
async function loadJoystick() {
  if (joyToken || joyBusy || tabViews.joystick.hidden) return;
  joyBusy = true;
  joyControls();
  try {
    const res = await fetch(joyApi, { cache: 'no-store', signal: AbortSignal.timeout(8000) });
    if (!res.ok) throw Error();
    const data = await res.json();
    if (!/^[DC][0-7]{8}$/.test(data.map) || !data.token) throw Error();
    savedMap = {
      mode: data.map[0] === 'D' ? 'default' : 'custom',
      map: [...data.map.slice(1)].map(Number),
    };
    joyToken = data.token;
    $('[name=mode][value=' + savedMap.mode + ']').checked = true;
    selectors.forEach((s, i) => (s.value = savedMap.map[i]));
  } catch {
    joyBusy = false;
    joyControls();
    i18n.set($('#map-status'), 'Nie udało się połączyć z adapterem.');
    return;
  }
  joyBusy = false;
  joyControls();
}
$('#save-map').onclick = async () => {
  if ($('#save-map').disabled) return;
  const draft = mapDraft();
  joyBusy = true;
  joyControls();
  try {
    const payload = (draft.mode === 'default' ? 'D' : 'C') + draft.map.join('');
    const res = await fetch(joyApi, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Dextend-Token': joyToken },
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(8000),
    });
    if (!res.ok || !(await res.json()).saved) throw Error();
    savedMap = draft;
    selectors.forEach((select,index)=>select.value=savedMap.map[index]);
    joyBusy = false;
    joyControls();
    i18n.set($('#map-status'), 'Zapisano na donglu');
  } catch {
    joyBusy = false;
    joyControls();
    i18n.set($('#map-status'), 'Nie udało się zapisać ustawień. Odśwież panel.');
  }
};
document.addEventListener('dextend-tab-change', loadJoystick);
$('#aa-profile').addEventListener('change', () => {
  if ($('#aa-profile').value === 'custom') {
    $('#crop').open = true;
    $('#aa-width')?.focus();
  }
});
joyControls();
navigate();
