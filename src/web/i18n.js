// Dextend | Developed by Overev
// Copyright (c) 2026 Overev | https://overev.com/

'use strict';

const i18n = (() => {
  const names = {
    pl: 'Polski', en: 'English', de: 'Deutsch', fr: 'Français',
    es: 'Español', 'pt-BR': 'Português (Brasil)', it: 'Italiano', cs: 'Čeština',
  };
  const form = document.getElementById('language-form');
  const options = document.getElementById('language-options');
  const save = document.getElementById('language-save');
  const status = document.getElementById('language-status');
  const api = '/cgi-bin/dextend-phones?view=language';
  const scriptURL = new URL(document.currentScript.src);
  const bindings = new WeakMap();
  let messages = {};
  let language = 'pl';

  async function catalog(code) {
    if (!Object.hasOwn(names, code)) throw new Error('Unknown language');
    const url = new URL('locales/' + code + '.json', scriptURL);
    url.search = scriptURL.search;
    const response = await fetch(url);
    if (!response.ok) throw new Error('Language catalog unavailable');
    return response.json();
  }

  function t(key, values = {}) {
    const message = Object.hasOwn(messages, key) ? messages[key] : key;
    return message.replace(/\{(\w+)\}/g, (placeholder, name) => {
      const value = values[name];
      return typeof value === 'function' ? value() : (value ?? placeholder);
    });
  }

  function render(element) {
    for (const [attribute, { key, values }] of bindings.get(element)) {
      const value = t(key, values);
      if (attribute === 'text') {
        if (element.textContent !== value) element.textContent = value;
      } else if (element.getAttribute(attribute) !== value) {
        element.setAttribute(attribute, value);
      }
    }
  }

  function set(element, key, values, attribute = 'text') {
    if (!bindings.has(element)) {
      bindings.set(element, new Map());
      element.setAttribute('data-i18n', '');
    }
    bindings.get(element).set(attribute, { key, values });
    render(element);
  }

  // Translate the active panel without rebuilding form controls.
  function apply() {
    document.documentElement.lang = language;
    if (form) form.elements.language.value = language;
    for (const link of document.querySelectorAll('a[href^="/dextend/update/"]'))
      link.setAttribute('href','/dextend/update/?lang='+language);
    document.querySelectorAll('[data-i18n]').forEach(render);
  }

  document
    .querySelectorAll('[data-i18n]')
    .forEach((element) => set(element, element.textContent.trim().replace(/\s+/g, ' ')));
  document
    .querySelectorAll('[data-i18n-label]')
    .forEach((element) =>
      set(element, element.getAttribute('aria-label'), undefined, 'aria-label'),
    );
  document
    .querySelectorAll('[data-i18n-placeholder]')
    .forEach((element) =>
      set(element, element.getAttribute('placeholder'), undefined, 'placeholder'),
    );
  function useLanguage(code, dictionary) {
    language = code;
    messages = dictionary;
    apply();
    document.dispatchEvent(new Event('dextend-languagechange'));
  }

  async function preference(options) {
    const response = await fetch(api, { cache: 'no-store', ...options });
    if (!response.ok) throw new Error('Language preference unavailable');
    return response.json();
  }

  async function initialize() {
    if (options) {
      for (const [code, name] of Object.entries(names)) {
        const row = document.createElement('label');
        row.className = 'language-option';
        const input = document.createElement('input');
        input.type = 'radio';
        input.name = 'language';
        input.value = code;
        const face = document.createElement('span');
        face.className = 'language-option-label';
        face.lang = code;
        const svgNS = 'http://www.w3.org/2000/svg';
        const flag = document.createElementNS(svgNS, 'svg');
        flag.setAttribute('class', 'language-flag');
        flag.setAttribute('aria-hidden', 'true');
        const symbol = document.createElementNS(svgNS, 'use');
        symbol.setAttribute('href', new URL('assets/flags.svg#' + code, scriptURL).href);
        flag.append(symbol);
        face.append(flag, name);
        const check = document.createElement('span');
        check.className = 'language-check';
        check.setAttribute('aria-hidden', 'true');
        check.textContent = '✓';
        face.append(check);
        row.append(input, face);
        options.append(row);
      }
    }
    try {
      const data = await preference();
      useLanguage(data.language, await catalog(data.language));
      if (!form) return;
      const token = data.token;
      options.disabled = false;
      let savedCode = data.language;
      let savedDictionary = messages;
      let revision = 0;
      const panel = document.getElementById('language-panel');
      document.addEventListener('dextend-tab-change', () => {
        if (!panel.hidden) return;
        revision++;
        if (language !== savedCode) useLanguage(savedCode, savedDictionary);
        form.elements.language.value = savedCode;
        save.disabled = true;
      });
      options.addEventListener('change', async () => {
        const request = ++revision;
        const code = form.elements.language.value;
        save.disabled = true;
        set(status, '');
        try {
          const dictionary = code === savedCode ? savedDictionary : await catalog(code);
          if (revision !== request) return;
          useLanguage(code, dictionary);
          save.disabled = code === savedCode;
        } catch {
          if (revision !== request) return;
          useLanguage(savedCode, savedDictionary);
          set(status, 'Nie udało się wczytać języka z adaptera. Odśwież panel.');
        }
      });
      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (save.disabled) return;
        const code = form.elements.language.value;
        options.disabled = save.disabled = true;
        try {
          const dictionary = messages;
          const saved = await preference({
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-Dextend-Token': token },
            body: JSON.stringify(code),
          });
          if (saved.language !== code) throw new Error('Unexpected language');
          savedCode = code;
          savedDictionary = dictionary;
          useLanguage(code, dictionary);
          set(status, 'Zapisano język na adapterze. Panel jest już w nowym języku. Plansza Dextend odświeży się sama, gdy jest widoczna lub gdy do niej wrócisz. W innych otwartych kartach przeglądarki odśwież panel.');
        } catch {
          set(status, 'Nie udało się zapisać języka. Spróbuj ponownie.');
        } finally {
          options.disabled = false;
          save.disabled = form.elements.language.value === savedCode;
        }
      });
    } catch {
      if (status) set(status, 'Nie udało się wczytać języka z adaptera. Odśwież panel.');
    }
  }

  // Wait for other deferred scripts to register their translated elements.
  document.addEventListener('DOMContentLoaded', initialize, { once: true });

  function error(message, fallback) {
    return new Error(Object.hasOwn(messages, message) ? message : fallback);
  }

  function errorKey(error) {
    return Object.hasOwn(messages, error.message) ? error.message : 'Nie udało się połączyć z adapterem.';
  }

  return {
    t,
    set,
    error,
    errorKey,
    get language() {
      return language;
    },
  };
})();
