/* Client for the VoucherVault /api/v1/ endpoints. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.VaultApi = api;
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  class ApiError extends Error {
    constructor(message, status, body) {
      super(message);
      this.name = 'ApiError';
      this.status = status;
      this.body = body || {};
    }
  }

  /* "https://vault.example.com/en/" -> "https://vault.example.com" */
  function normaliseVaultUrl(input) {
    let text = String(input || '').trim();
    if (!text) throw new Error('Enter your VoucherVault address.');
    if (/^[a-z][a-z0-9+.-]*:\/\//i.test(text) && !/^https?:\/\//i.test(text)) {
      throw new Error('The address must start with http:// or https://');
    }
    if (!/^https?:\/\//i.test(text)) text = 'https://' + text;
    let url;
    try {
      url = new URL(text);
    } catch (e) {
      throw new Error('That does not look like a web address.');
    }
    if (url.protocol !== 'https:' && url.protocol !== 'http:') {
      throw new Error('The address must start with http:// or https://');
    }
    return url.origin;
  }

  /* Host permission pattern for the vault only, e.g. "https://vault.example.com/*" */
  function originPattern(vaultUrl) {
    return normaliseVaultUrl(vaultUrl) + '/*';
  }

  class Client {
    constructor(vaultUrl, token, fetchImpl) {
      this.baseUrl = normaliseVaultUrl(vaultUrl);
      this.token = token;
      this.fetch = fetchImpl || ((...args) => fetch(...args));
    }

    async request(path, options) {
      options = options || {};
      const headers = Object.assign({ Authorization: 'Bearer ' + this.token, Accept: 'application/json' }, options.headers);
      let response;
      try {
        response = await this.fetch(this.baseUrl + '/api/v1/' + path, {
          method: options.method || 'GET',
          headers: headers,
          body: options.body,
          credentials: 'omit',
          cache: 'no-store',
        });
      } catch (e) {
        throw new ApiError('Cannot reach VoucherVault. Check the address and your connection.', 0);
      }
      let body = {};
      try {
        body = await response.json();
      } catch (e) {
        body = {};
      }
      if (!response.ok) {
        let message = body.error || 'VoucherVault returned an error (' + response.status + ').';
        if (response.status === 401) message = 'Your token is invalid, expired or revoked.';
        if (response.status === 429) message = 'Too many requests. Please wait a minute and try again.';
        throw new ApiError(message, response.status, body);
      }
      return body;
    }

    me() { return this.request('me'); }
    shops() { return this.request('shops').then((b) => b.shops || []); }
    items(shop) { return this.request('items?shop=' + encodeURIComponent(shop || '')).then((b) => b.items || []); }
    item(id) { return this.request('items/' + encodeURIComponent(id)); }
    spend(id, amount, description) {
      return this.request('items/' + encodeURIComponent(id) + '/spend', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ amount: String(amount), description: description || undefined }),
      });
    }
  }

  return { Client: Client, ApiError: ApiError, normaliseVaultUrl: normaliseVaultUrl, originPattern: originPattern };
});
