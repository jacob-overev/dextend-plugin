// Dextend | Developed by Overev
// Copyright (c) 2026 Overev | https://overev.com/

'use strict';

const i18n = (() => {
  const names = {
    pl: 'Polski', en: 'English', de: 'Deutsch', fr: 'Français',
    es: 'Español', 'pt-BR': 'Português (Brasil)', it: 'Italiano', cs: 'Čeština',
  };
  const form = document.getElementById('language-form');
  const select = document.getElementById('panel-language');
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
    if (select) select.value = language;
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
  apply();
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
    for (const [code, name] of Object.entries(names)) {
      if (select) select.add(new Option(name, code));
    }
    try {
      const data = await preference();
      useLanguage(data.language, await catalog(data.language));
      if (!form) return;
      const token = data.token;
      select.disabled = false;
      select.addEventListener('change', () => {
        save.disabled = select.value === language;
        set(status, '');
      });
      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (save.disabled) return;
        const code = select.value;
        select.disabled = save.disabled = true;
        try {
          const dictionary = await catalog(code);
          const saved = await preference({
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-Dextend-Token': token },
            body: JSON.stringify(code),
          });
          if (saved.language !== code) throw new Error('Unexpected language');
          useLanguage(code, dictionary);
          set(status, 'Zapisano język na adapterze. Panel jest już w nowym języku. Plansza Dextend odświeży się sama, gdy jest widoczna lub gdy do niej wrócisz. W innych otwartych kartach przeglądarki odśwież panel.');
        } catch {
          set(status, 'Nie udało się zapisać języka. Spróbuj ponownie.');
        } finally {
          select.disabled = false;
          save.disabled = select.value === language;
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
