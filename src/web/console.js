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
const drafts = new Map();
let committing = false;
function refreshChanges() {
  const pending = [...drafts.values()].filter(entry => entry.dirty());
  $('#commit-changes').disabled = committing || !pending.length || pending.some(entry => !entry.valid());
  $('#discard-changes').disabled = committing || !pending.length;
  i18n.set($('#changes-status'), committing ? 'Zapisywanie na donglu…' : pending.length ? 'Niezapisane zmiany' : 'Brak niezapisanych zmian');
}
function trackDraft(name, dirty, valid, save, discard) {
  drafts.set(name, {dirty, valid, save, discard});
  refreshChanges();
}
$('#commit-changes').onclick = async () => {
  if ($('#commit-changes').disabled) return;
  committing = true;
  $('#pages').inert = true;
  refreshChanges();
  try {
    for (const entry of drafts.values()) {
      if (!entry.dirty()) continue;
      await entry.save();
      if (entry.dirty()) break;
    }
  } finally {
    committing = false;
    $('#pages').inert = false;
    refreshChanges();
  }
};
$('#discard-changes').onclick = () => {
  for (const [name, entry] of drafts) {
    if (!entry.dirty()) continue;
    entry.discard();
    document.getElementById('notice-' + name)?.remove();
  }
  refreshChanges();
};
window.addEventListener('beforeunload', event => {
  if ([...drafts.values()].some(entry => entry.dirty())) {
    event.preventDefault();
    event.returnValue = '';
  }
});
function settingNotice(section, message, retry, persistent = false) {
  const host = $('#save-notices');
  document.getElementById('notice-' + section)?.remove();
  const row = document.createElement('div');
  row.id = 'notice-' + section;
  const area = document.createElement('strong');
  i18n.set(area, {language:'Język', joystick:'Sterowanie joystickiem', phones:'Telefony', video:'Obraz AA'}[section]);
  const text = document.createElement('span');
  i18n.set(text, message);
  row.append(area, text);
  if (retry) {
    const button = document.createElement('button');
    i18n.set(button, 'Ponów');
    button.onclick = retry;
    row.append(button);
  }
  host.append(row);
  if (!retry && !persistent && message !== 'Zapisywanie na donglu…') setTimeout(() => row.remove(), 4500);
}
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
let mapCanSave = false;
function mapChanged() {
  const d = mapDraft();
  $('#assign').hidden = d.mode === 'default';
  $('#layout-help').hidden = d.mode !== 'default';
  const invalid = d.mode === 'custom' && (!d.map.includes(6) || !d.map.includes(7));
  mapCanSave = joyToken && !joyBusy && !invalid && JSON.stringify(d) !== JSON.stringify(savedMap);
  i18n.set($('#map-status'), invalid ? 'Przypisz akcje Zatwierdź i Wróć.' : '');
}
$('#joystick-editor').onchange = () => { mapChanged(); refreshChanges(); };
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
async function saveMap() {
  if (!mapCanSave) return;
  settingNotice('joystick','Zapisywanie na donglu…');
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
    settingNotice('joystick','Zapisano');
  } catch {
    joyBusy = false;
    joyControls();
    settingNotice('joystick','Błąd zapisu');
  }
}
trackDraft('joystick', () => joyToken && JSON.stringify(mapDraft()) !== JSON.stringify(savedMap),
  () => mapCanSave, saveMap, () => {
    $('[name=mode][value=' + savedMap.mode + ']').checked = true;
    selectors.forEach((select, index) => select.value = savedMap.map[index]);
    mapChanged();
  });
document.addEventListener('dextend-tab-change', loadJoystick);
$('#aa-profile').addEventListener('change', () => {
  if ($('#aa-profile').value === 'custom') {
    $('#crop').open = true;
    $('#aa-width')?.focus();
  }
});
joyControls();
navigate();
