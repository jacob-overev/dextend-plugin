// Dextend | Developed by Overev
// Copyright (c) 2026 Overev | https://overev.com/

'use strict';
(() => {
  const panel = document.querySelector('#diagnostics-panel');
  const output = document.querySelector('#diagnostics-output');
  const status = document.querySelector('#diagnostics-status');
  const refresh = document.querySelector('#diagnostics-refresh');
  const copy = document.querySelector('#diagnostics-copy');
  const download = document.querySelector('#diagnostics-download');
  const warning = document.querySelector('#selection-warning');
  const value = document.querySelector('#selection-value');
  const api = new URL('/v1/info', location.href);
  api.port = '8765';
  const logTools = document.querySelectorAll('.oem-log-tools');
  for (const section of logTools) {
    const button = section.querySelector('button');
    const feedback = section.querySelector('[role=status]');
    button.onclick = async () => {
      if (!window.confirm(i18n.t('Usunąć zapis poprzedniego restartu? Tej czynności nie można cofnąć.'))) return;
      button.disabled = true;
      try {
        const response = await fetch(new URL('/v1/clear-oem-log', api), {
          method: 'POST', headers: { 'X-Dextend-Token': token }, signal: AbortSignal.timeout(10000),
        });
        if (!response.ok) throw Error();
        i18n.set(feedback, 'Fabryczny log restartu usunięto.');
        await checkSelection();
      } catch {
        i18n.set(feedback, 'Nie udało się usunąć fabrycznego logu restartu.');
        button.disabled = false;
      }
    };
  }
  const restart = document.querySelector('#settings-restart');
  let restartingBoot = '', boot = '', token = '';
  const mode = document.querySelector('#debug-mode');
  const tools = document.querySelector('#debug-report-tools');
  let saved = false, draft = null, saving = false;
  mode.onchange = () => {
    draft = mode.checked === saved ? null : mode.checked;
    refreshChanges();
  };
  trackDraft('diagnostics', () => draft !== null, () => !!token && !saving, async () => {
    saving = true;
    try {
      const url = new URL(draft ? '/v1/debug-on' : '/v1/debug-off', api);
      const response = await fetch(url, {method:'POST', headers:{'X-Dextend-Token':token}, signal:AbortSignal.timeout(5000)});
      if (!response.ok) throw Error();
      saved = draft;
      draft = null;
      await checkSelection();
    } catch {
      settingNotice('diagnostics', 'Nie udało się połączyć z adapterem.');
    } finally { saving = false; refreshChanges(); }
  }, () => { draft = null; mode.checked = saved; });
  restart.onclick = async () => {
    restart.disabled = true;
    try {
      const url = new URL('/v1/settings-reboot', api);
      const response = await fetch(url, { method:'POST', headers:{'X-Dextend-Token':token}, signal:AbortSignal.timeout(5000) });
      if (!response.ok) throw Error();
      restartingBoot = boot;
    } catch {
      restart.disabled = false;
      settingNotice('video', 'Nie udało się połączyć z adapterem.', () => restart.click());
    }
  };
  async function checkSelection() {
    if (!document.hidden) {
      try {
        const response = await fetch(api, { cache: 'no-store', signal: AbortSignal.timeout(4500) });
        if (!response.ok) throw new Error('status');
        const info = await response.json();
        const { selection } = info;
        if (restartingBoot && info.boot && restartingBoot !== info.boot) {
          location.reload();
          return;
        }
        boot = info.boot;
        token = info.token;
        for (const section of logTools) {
          const button = section.querySelector('button');
          section.hidden = !info.oemLog && !section.querySelector('[role=status]').textContent;
          button.disabled = !info.oemLog || !['idle', 'rejected'].includes(info.state);
        }
        saved = info.debugSaved === true;
        mode.disabled = typeof info.debugSaved !== 'boolean';
        mode.checked = draft ?? saved;
        const active = info.debugActive === true;
        if (tools.hidden === active) {
          tools.hidden = !active;
          document.dispatchEvent(new CustomEvent('dextend-debug-mode', {detail:active}));
          if (active) load();
        }
        restart.hidden = !info.settingsRestart;
        restart.disabled = !!restartingBoot || info.state !== 'idle';

        warning.hidden = selection !== 'none';
        value.dataset.state = selection;
        i18n.set(
          value,
          selection === 'selected'
            ? 'Dodatek wybrany'
            : selection === 'none'
              ? 'Wyłączony'
              : 'Nie można odczytać stanu dodatku.',
        );
      } catch {
        warning.hidden = true;
        value.dataset.state = 'unknown';
        i18n.set(value, 'Nie można odczytać stanu dodatku.');
      }
    }
  }
  checkSelection();
  setInterval(checkSelection, 5000);

  let busy = false;
  async function load() {
    if (busy || tools.hidden || panel.hidden || document.hidden) return;
    busy = true;
    refresh.disabled = true;
    if (!output.value) i18n.set(status, 'Pobieranie raportu…');
    try {
      const response = await fetch('/cgi-bin/dextend-debug?diagnostics=1', {
        headers: { 'X-Dextend-Request': '1' },
        cache: 'no-store',
        signal: AbortSignal.timeout(10000),
      });
      if (!response.ok || !(response.headers.get('content-type') || '').includes('text/plain'))
        throw new Error('report');
      const text = await response.text();
      if (text.length > 150000 || !text.startsWith('DEXTEND DIAGNOSTICS'))
        throw new Error('report');
      // Preserve a manual selection while the reader copies from the field.
      if (document.activeElement !== output) output.value = text;
      copy.disabled = download.disabled = false;
      i18n.set(status, 'Raport odświeżony.');
    } catch {
      i18n.set(
        status,
        'Nie udało się pobrać raportu. Sprawdź połączenie z panelem i spróbuj ponownie.',
      );
    } finally {
      busy = false;
      refresh.disabled = false;
    }
  }
  refresh.addEventListener('click', load);
  copy.addEventListener('click', async () => {
    try {
      if (navigator.clipboard && window.isSecureContext)
        await navigator.clipboard.writeText(output.value);
      else {
        output.closest("details").open = true;
      output.focus();
        output.select();
        if (!document.execCommand('copy')) throw new Error('clipboard');
      }
      i18n.set(status, 'Skopiowano raport.');
    } catch {
      output.closest("details").open = true;
      output.focus();
      output.select();
      i18n.set(status, 'Nie udało się skopiować. Zaznaczony tekst możesz skopiować ręcznie.');
    }
  });
  download.addEventListener('click', () => {
    const url = URL.createObjectURL(new Blob([output.value], { type: 'text/plain;charset=utf-8' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'dextend-diagnostics.txt';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  document.addEventListener('dextend-tab-change', load);
  document.addEventListener('visibilitychange', load);
  setInterval(load, 5000);
})();
