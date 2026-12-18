/*
 * Proton - browser side bridge.
 *
 * Injected automatically into every HTML page served by Proton.
 * Connects to the Python WebSocket server and executes the commands it sends.
 *
 * Globals available to your page: send(), getFormData(), proton.*
 * Licensed under the MIT License.
 */
(function () {
  'use strict';

  const params = new URL(window.location.href).searchParams;
  const serverAddress = params.get('url');
  const token = params.get('token') || '';
  const debug = params.get('debug') === '1';
  const root = document.documentElement;

  let originalTitle = null;

  function log(...args) {
    if (debug) console.log('[proton]', ...args);
  }

  // ---------------------------------------------------------------- helpers

  const FORBIDDEN_KEYS = ['__proto__', 'constructor', 'prototype'];

  /** Splits "style.color" into safe path segments (no prototype access). */
  function splitPath(path) {
    const parts = String(path).split('.');
    if (parts.some((p) => p === '' || FORBIDDEN_KEYS.includes(p))) {
      throw new Error('Invalid property path: ' + path);
    }
    return parts;
  }

  function getPath(obj, path) {
    return splitPath(path).reduce((cur, key) => (cur == null ? cur : cur[key]), obj);
  }

  function setPath(obj, path, value) {
    const parts = splitPath(path);
    const last = parts.pop();
    const target = parts.reduce((cur, key) => (cur == null ? cur : cur[key]), obj);
    if (target != null) target[last] = value;
  }

  /** Serializes a <form> into a plain object. */
  function getFormData(form) {
    if (!form) return null;
    const data = {};
    for (const [key, value] of new FormData(form)) {
      data[key] = value;
    }
    return data;
  }

  // ------------------------------------------------------------- connection

  let socket = null;

  function send(message) {
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      log('socket not open, message dropped', message);
      return;
    }
    socket.send(typeof message === 'string' ? message : JSON.stringify(message));
  }

  function closeWindow() {
    if (debug) return; // keep the window open so DevTools can be inspected
    log('closing...');
    document.title = '...';
    window.close();
  }

  function reply(rid, payload) {
    send({ action: 'response', rid: rid, text: payload });
  }

  // --------------------------------------------------------------- commands

  const setters = {
    setTextById: (el, data) => { el.innerHTML = data.text; },
    setValueById: (el, data) => { el.value = data.text; },
    checkId: (el, data) => { el.checked = Boolean(data.text); },
    setObject: (el, data) => { setPath(el, data.obj, data.text); },
  };

  const getters = {
    getTextById: (el) => el.innerHTML,
    getValueById: (el) => el.value,
    isCheckedId: (el) => el.checked,
    getObject: (el, data) => getPath(el, data.obj),
    getFormData: (el) => getFormData(el),
  };

  const commands = {
    title(data) {
      if (data.restore) {
        if (originalTitle !== null) document.title = originalTitle;
        return;
      }
      if (data.find && originalTitle === null) originalTitle = document.title;
      document.title = data.title;
    },

    url(data) {
      if (data.url) document.location.href = data.url;
    },

    close() {
      closeWindow();
    },

    setById(data) {
      const el = document.getElementById(data.id);
      const setter = setters[data.type];
      if (el && setter) setter(el, data);
    },

    getById(data) {
      const el = document.getElementById(data.id);
      const getter = getters[data.type];
      reply(data.rid, el && getter ? getter(el, data) : null);
    },

    setRadioChecked(data) {
      document.getElementsByName(data.name).forEach((radio) => {
        radio.checked = radio.value == data.value;
      });
    },

    getRadioChecked(data) {
      let value = null;
      document.getElementsByName(data.name).forEach((radio) => {
        if (radio.checked) value = radio.value;
      });
      reply(data.rid, value);
    },

    // Calls a function defined in the page: window[name](args)
    function(data) {
      const fn = window[data.function];
      if (typeof fn === 'function') {
        if ('args' in data) fn(data.args);
        else fn();
      } else {
        log('function not found', data.function);
      }
    },

    newPage(data) {
      root.innerHTML = data.page;
    },
  };

  function handleMessage(raw) {
    let data;
    try {
      data = JSON.parse(raw);
    } catch (error) {
      log('invalid JSON', error);
      return;
    }
    const handler = Object.prototype.hasOwnProperty.call(commands, data && data.action)
      ? commands[data.action]
      : null;
    if (!handler) {
      log('unknown action', data);
      return;
    }
    log('<<', data);
    try {
      handler(data);
    } catch (error) {
      console.error('[proton] command failed', data, error);
      if (data.rid !== undefined) reply(data.rid, null);
    }
  }

  // ------------------------------------------------------------------ start

  function connect() {
    if (!serverAddress) {
      console.error('[proton] missing "url" parameter');
      return;
    }
    socket = new WebSocket('ws://' + serverAddress);
    socket.addEventListener('open', () => {
      // The first message authenticates this page with the Python side.
      socket.send(JSON.stringify({ action: 'success', status: 1, token: token }));
    });
    socket.addEventListener('message', (event) => handleMessage(event.data));
    socket.addEventListener('close', closeWindow);
  }

  // Optional fixed size: <html width="300" height="400">
  const width = root.getAttribute('width');
  const height = root.getAttribute('height');
  if (width !== null && height !== null) {
    window.resizeTo(width, height);
    window.addEventListener('resize', () => window.resizeTo(width, height));
  }

  // Chromium shows the link URL in the bottom-left corner when hovering an <a href>.
  // Proton pages navigate from Python (new_page), so links that point outside the page
  // lose their href. In-page anchors ("#section") are kept.
  function linksIn(el) {
    if (el.nodeType !== 1) return [];
    const links = Array.from(el.querySelectorAll('a[href]'));
    if (el.matches('a[href]')) links.unshift(el);
    return links;
  }
  function dropLinkHref(el) {
    linksIn(el).forEach((a) => {
      const href = a.getAttribute('href').trim();
      if (!(href.startsWith('#') && href.length > 1)) a.removeAttribute('href');
    });
  }
  dropLinkHref(document);
  new MutationObserver((mutations) => {
    mutations.forEach((m) => {
      if (m.type === 'attributes') dropLinkHref(m.target);
      else m.addedNodes.forEach(dropLinkHref);
    });
  }).observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: ['href'] });

  // In debug mode the native right-click menu stays, so "Inspect" is available.
  document.addEventListener('contextmenu', (event) => {
    if (!debug) event.preventDefault();
  });

  // Behave like an app: block F1-F12 and Ctrl shortcuts except A, C, F, V (disabled in debug).
  const ALLOWED_CTRL_KEYS = ['a', 'c', 'f', 'v'];
  document.addEventListener('keydown', (event) => {
    if (debug) return;
    if (/^F([1-9]|1[0-2])$/.test(event.key)) {
      event.preventDefault();
    } else if (event.ctrlKey && !ALLOWED_CTRL_KEYS.includes(event.key.toLowerCase())) {
      event.preventDefault();
    }
  });

  window.send = send;
  window.getFormData = getFormData;
  window.proton = { send: send, close: closeWindow, getFormData: getFormData };
  // Legacy Portuguese names, kept so existing pages keep working.
  window.encerra = closeWindow;
  window.processa = handleMessage;

  connect();
})();
