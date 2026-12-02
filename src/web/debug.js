'use strict';
(() => {
  const scanButton = $('#scan-now');
  const networkForm = $('#debug-network-form');
  const manualRow = networkForm.closest('li');
  const sshState = $('#ssh-settings summary small');
  const block = (html) => {
    const template = document.createElement('template');
    template.innerHTML = html;
    return template.content.firstElementChild;
  };
  const list = $('#service-list'),
    manual = manualRow.querySelector('details'),
    events = $('#debug-events');
  let sshDraft = null;
  let draftKey = '';
  let previousStage = '',
    current = null,
    last = '',
    pending = false;
  const t = (el, key) => i18n.set(el, key);
  const button = (key, fn) => {
    const b = document.createElement('button');
    b.type = 'button';
    t(b, key);
    b.onclick = fn;
    return b;
  };
  async function request(action) {
    const options = {
      headers: { 'X-Dextend-Request': '1' },
      cache: 'no-store',
      signal: AbortSignal.timeout(action?.action === 'scan' ? 22000 : 8000),
    };
    if (action) {
      options.method = 'POST';
      options.body = new URLSearchParams(action);
    }
    const response = await fetch('/cgi-bin/dextend-debug', options);
    if (!response.ok) {
      const detail = await response.json().catch(() => null);
      const failure = new Error();
      failure.panelMessage = detail?.error;
      throw failure;
    }
    return response.json();
  }
  function decodeSSID(value) {
    const bytes = [];
    for (let i = 0; i < value.length; i++) {
      if (
        value[i] === '\\' &&
        value[i + 1] === 'x' &&
        /^[0-9a-f]{2}$/i.test(value.slice(i + 2, i + 4))
      ) {
        bytes.push(parseInt(value.slice(i + 2, i + 4), 16));
        i += 3;
      } else if (value[i] === '\\' && ['\\', '"'].includes(value[i + 1])) {
        bytes.push(value.charCodeAt(++i));
      } else bytes.push(...new TextEncoder().encode(value[i]));
    }
    return new TextDecoder().decode(new Uint8Array(bytes));
  }
  function message(el, key) {
    t(el, key);
  }
  function record(key) {
    const li = document.createElement('li');
    li.append(document.createTextNode(new Date().toLocaleTimeString() + ' '));
    const text = document.createElement('span');
    t(text, key);
    li.append(text);
    events.prepend(li);
    while (events.children.length > 30) events.lastChild.remove();
  }
  async function perform(action, where, success) {
    if (pending || !current?.ready) return false;
    pending = true;
    try {
      await request(action);
      current = await request();
      record(
        current.target && ['connect', 'remember'].includes(action.action) ? 'Łączenie…' : success,
      );
      render(current, action.action === 'scan');
      return true;
    } catch (error) {
      const detail = error.panelMessage || 'Operacja nie powiodła się.';
      if (where) message(where, detail);
      else record(detail);
      return false;
    } finally {
      pending = false;
    }
  }
  function closeNetworkPassword() {
    const form = list.querySelector('.inline-password:not([hidden])');
    if (!form) return;
    form.hidden = true;
    form.reset();
    const toggle = form.closest('.wifi').querySelector('[aria-expanded]');
    toggle.setAttribute('aria-expanded', 'false');
    t(toggle, 'Połącz');
  }
  manual.ontoggle = () => {
    if (manual.open) closeNetworkPassword();
    else $('#debug-password').value = '';
  };
  function networkRow(name, id, seen, active, data) {
    const row = block(
      '<li class="service-row wifi"><div class="line"><strong></strong><div class="actions"></div></div><small role="status"></small></li>',
    );
    row.dataset.network = name;
    row.querySelector('strong').textContent = name;
    const actions = row.querySelector('.actions'),
      status = row.querySelector('small');
    const connecting = data.target === name;
    row.dataset.state = active
      ? 'connected'
      : connecting
        ? 'connecting'
        : !seen
          ? 'absent'
          : id !== undefined
            ? 'disconnected'
            : 'available';
    status.className = 'wifi-status';
    t(
      status,
      active
        ? 'Połączono'
        : connecting
          ? 'Łączenie…'
          : !seen
            ? 'Niewidoczna w ostatnim skanie'
            : id !== undefined
              ? 'Rozłączono'
              : 'Dostępna sieć',
    );
    const metrics = document.createElement('div');
    metrics.className = 'wifi-metrics';
    row.append(metrics);
    metrics.append(status);
    if (active && data.ip_address)
      metrics.append(
        Object.assign(document.createElement('small'), {
          className: 'ip-pill',
          textContent: 'IP ' + data.ip_address,
        }),
      );
    if (seen)
      metrics.append(
        Object.assign(document.createElement('small'), {
          className: 'signal-pill',
          textContent: seen.level + ' dBm',
        }),
      );
    if (active || connecting)
      actions.append(
        button('Rozłącz', () => perform({ action: 'disconnect' }, status, 'Rozłączono')),
      );
    else if (id !== undefined)
      actions.append(
        button('Połącz', () => perform({ action: 'connect', id }, status, 'Połączono')),
      );
    else if (seen?.supported) {
      const form = block(
        '<form class="inline-password" hidden><label><span></span><input type="password" required minlength="8" maxlength="63" autocomplete="new-password"></label><button class="primary"></button></form>',
      );
      t(form.querySelector('span'), 'Hasło');
      t(form.querySelector('button'), 'Zapamiętaj i połącz');
      const open = button('Połącz', () => {
        if (scanButton.hasAttribute('aria-busy')) return;
        const opening = form.hidden;
        closeNetworkPassword();
        if (!opening) return;
        manual.open = false;
        form.hidden = false;
        open.setAttribute('aria-expanded', 'true');
        t(open, 'Anuluj');
        form.querySelector('input').focus();
      });
      open.setAttribute('aria-expanded', 'false');
      actions.append(open);
      row.append(form);
      form.onsubmit = async (e) => {
        e.preventDefault();
        await perform(
          { action: 'remember', ssid: name, password: form.querySelector('input').value },
          status,
          'Połączono',
        );
      };
    } else t(status, 'Nieobsługiwane zabezpieczenia');
    if (id !== undefined)
      actions.append(
        button('Zapomnij', () =>
          perform({ action: 'forget', id }, status, 'Usunięto zapamiętaną sieć.'),
        ),
      );
    return row;
  }
  function render(d, rebuildNetworks = false) {
    window.dextendDebugVisibility(d.present);
    if (!d.present) return;
    d.scan = d.scan || '';
    d.networks = d.networks || '';
    d.ssid = d.ssid || '';
    d.target =
      d.ssid &&
      ['ASSOCIATING', 'ASSOCIATED', 'AUTHENTICATING', '4WAY_HANDSHAKE', 'GROUP_HANDSHAKE'].includes(
        d.wpa_state,
      )
        ? decodeSSID(d.ssid)
        : '';
    const fingerprint = JSON.stringify([
      d.scan,
      d.networks,
      d.ssid,
      d.ip_address,
      d.wpa_state,
      d.target,
    ]);
    if (rebuildNetworks || last !== fingerprint) {
      if (rebuildNetworks) list.querySelectorAll('.wifi').forEach(row => row.remove());
      const scan = new Map(),
        saved = new Map();
      for (const line of d.scan.split('\n').slice(1)) {
        const [, , level, security, name] = line.split('\t');
        if (name) scan.set(decodeSSID(name), { level, supported: /WPA2?-PSK/.test(security) });
      }
      for (const line of d.networks.split('\n').slice(1)) {
        const [id, name] = line.split('\t');
        if (name) saved.set(decodeSSID(name), id);
      }
      last = fingerprint;
      const active = d.wpa_state === 'COMPLETED' ? decodeSSID(d.ssid) : '';
      const existing = new Map(
        Array.from(list.querySelectorAll('.wifi'), (el) => [el.dataset.network, el]),
      );
      for (const name of new Set([active, d.target, ...scan.keys(), ...saved.keys()])) {
        if (!name) continue;
        const found = scan.get(name),
          id = saved.get(name);
        const signature = JSON.stringify([
          id,
          found?.supported,
          active === name,
          d.target === name,
          active === name ? d.ip_address : '',
        ]);
        const old = existing.get(name);
        existing.delete(name);
        if (old?.dataset.signature === signature) {
          const signal = old.querySelector('.signal-pill');
          if (signal && found) signal.textContent = found.level + ' dBm';
          continue;
        }
        if (old?.querySelector('form:not([hidden])') && id === undefined && !found) continue;
        const row = networkRow(name, id, found, active === name, d);
        row.dataset.signature = signature;
        if (old) old.replaceWith(row);
        else manualRow.before(row);
      }
      for (const old of existing.values())
        if (!old.querySelector('form:not([hidden])')) old.remove();
      const connected = list.querySelector('.wifi[data-state="connected"]');
      const first = list.querySelector('.wifi');
      if (connected && connected !== first) first.before(connected);
    }
    const stage = JSON.stringify([d.wpa_state, d.ssid, d.target]);
    if (stage !== previousStage) {
      record(
        d.wpa_state === 'COMPLETED' ? 'Połączono' : d.target ? 'Łączenie…' : 'Brak połączenia',
      );
      previousStage = stage;
    }
    t(
      $('#debug-storage-mode'),
      d.volatile
        ? 'Test w RAM: sieci i hasła znikną po ponownym uruchomieniu dongla.'
        : 'Zapamiętane sieci są zapisywane na donglu wyłącznie przy zmianie konfiguracji.',
    );
    for (const control of list.querySelectorAll('button,input')) control.disabled = !d.ready;
    scanButton.disabled = !d.ready || scanButton.hasAttribute('aria-busy');
    $('#service-ssh').disabled = !d.ready;
    $('#service-ssh').checked = sshDraft ?? d.ssh_enabled;
    $('#service-key').disabled = d.ssh_enabled || !d.ready;
    if (sshDraft === null && document.activeElement !== $('#service-key')) $('#service-key').value = d.ssh_key || '';
    t(sshState, d.ssh_enabled ? 'Włączony' : 'Wyłączony');
  }
  let enabled = false;
  let polling = false;
  let scanGeneration = 0;
  async function refresh() {
    if (!enabled || pending || polling || document.hidden) return;
    polling = true;
    const generation = scanGeneration;
    try {
      const response = await request();
      if (!pending && generation === scanGeneration) {
        current = response;
        render(current);
      }
    } catch {
      if (!pending && generation === scanGeneration) window.dextendDebugVisibility(false);
    } finally {
      polling = false;
    }
  }
  scanButton.onclick = async () => {
    if (pending || !current?.ready || scanButton.disabled) return;
    scanGeneration++;
    closeNetworkPassword();
    manual.open = false;
    manual.inert = true;
    scanButton.disabled = true;
    scanButton.setAttribute('aria-busy', 'true');
    try {
      await perform({ action: 'scan' }, null, 'Skanowanie zakończone');
    } finally {
      manual.inert = false;
      scanButton.removeAttribute('aria-busy');
      scanButton.disabled = !current?.ready;
    }
  };
  networkForm.onsubmit = async (e) => {
    e.preventDefault();
    const name = $('#debug-ssid');
    if (new TextEncoder().encode(name.value).length > 32) {
      name.setCustomValidity(i18n.t('SSID może mieć maksymalnie 32 bajty.'));
      name.reportValidity();
      return;
    }
    if (
      await perform(
        { action: 'remember', ssid: name.value, password: $('#debug-password').value },
        null,
        'Połączono',
      )
    ) {
      networkForm.reset();
      manual.open = false;
    }
  };
  $('#debug-ssid').oninput = (e) => e.target.setCustomValidity('');
  const ssh = $('#service-ssh');
  const key = $('#service-key');
  ssh.onchange = () => {
    sshDraft = ssh.checked === !!current.ssh_enabled ? null : ssh.checked;
    draftKey = key.value.trim();
    refreshChanges();
    if (sshDraft && !draftKey) key.focus();
  };
  key.oninput = () => { draftKey = key.value.trim(); refreshChanges(); };
  trackDraft('ssh', () => sshDraft !== null,
    () => current?.ready && !pending && (!sshDraft || !!draftKey),
    async () => {
      const enabling = sshDraft;
      const action = enabling ? { action:'ssh-on', key:draftKey } : { action:'ssh-off' };
      if (await perform(action, sshState, 'Zapisano ustawienie SSH.') &&
          !!current.ssh_enabled === enabling) {
        sshDraft = null;
        render(current);
      }
    },
    () => {
      sshDraft = null;
      key.value = current.ssh_key || '';
      render(current);
    });
  document.addEventListener('dextend-debug-mode', event => {
    enabled = event.detail;
    if (enabled) refresh();
    else {
      scanGeneration++;
      window.dextendDebugVisibility(false);
    }
  });
  setInterval(refresh, 5000);
})();
