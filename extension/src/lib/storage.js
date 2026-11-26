/*
 * Small wrapper around chrome.storage.local for the extension's settings.
 * The token lives only here: extension storage is not readable by web pages
 * or content scripts on other sites, and it is removed on disconnect.
 */
(function (root) {
  'use strict';

  const KEYS = ['vaultUrl', 'token', 'username', 'shops', 'shopsUpdatedAt'];

  function get() {
    return chrome.storage.local.get(KEYS);
  }

  function set(values) {
    return chrome.storage.local.set(values);
  }

  function clear() {
    return chrome.storage.local.remove(KEYS);
  }

  async function isConnected() {
    const s = await get();
    return Boolean(s.vaultUrl && s.token);
  }

  root.VVStorage = { get: get, set: set, clear: clear, isConnected: isConnected };
})(typeof self !== 'undefined' ? self : this);
