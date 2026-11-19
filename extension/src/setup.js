/* Setup page: connect the extension to a VoucherVault instance with a token. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const form = $('setup-form');
  const urlInput = $('vault-url');
  const tokenInput = $('token');
  const statusBox = $('status');

  function showStatus(kind, text) {
    statusBox.className = 'status show ' + kind;
    statusBox.textContent = text;
  }

  function setBusy(busy) {
    $('test-btn').disabled = busy;
    $('save-btn').disabled = busy;
  }

  function updateTokenLink() {
    try {
      const origin = VaultApi.normaliseVaultUrl(urlInput.value);
      $('token-link').href = origin + '/user/api-tokens';
      $('token-link-row').hidden = false;
    } catch (e) {
      $('token-link-row').hidden = true;
    }
  }

  /* Must be called directly from a click so the browser shows the permission prompt. */
  function requestVaultPermission(vaultUrl) {
    return chrome.permissions.request({ origins: [VaultApi.originPattern(vaultUrl)] });
  }

  async function testConnection(save) {
    let vaultUrl;
    try {
      vaultUrl = VaultApi.normaliseVaultUrl(urlInput.value);
    } catch (e) {
      showStatus('error', e.message);
      return;
    }
    const token = tokenInput.value.trim();
    if (!token) {
      showStatus('error', 'Paste your API token.');
      return;
    }

    setBusy(true);
    showStatus('info', 'Asking for permission to reach ' + vaultUrl + '…');
    try {
      const granted = await requestVaultPermission(vaultUrl);
      if (!granted) {
        showStatus('error', 'Permission was not granted, so the extension cannot reach your vault.');
        return;
      }
      showStatus('info', 'Testing connection…');
      const me = await new VaultApi.Client(vaultUrl, token).me();
      if (save) {
        await VVStorage.set({ vaultUrl: vaultUrl, token: token, username: me.username, shops: [], shopsUpdatedAt: null });
        const result = await chrome.runtime.sendMessage({ type: 'connected' });
        tokenInput.value = '';
        await render();
        const shopText = result && result.ok ? ' ' + result.count + ' shop(s) loaded.' : '';
        showStatus('ok', 'Connected as ' + me.username + '.' + shopText);
      } else {
        showStatus('ok', 'Connected as ' + me.username + '. Click "Save and connect" to finish.');
      }
    } catch (e) {
      showStatus('error', e.message || 'Something went wrong.');
    } finally {
      setBusy(false);
    }
  }

  async function render() {
    const s = await VVStorage.get();
    const connected = Boolean(s.vaultUrl && s.token);
    $('connected-card').classList.toggle('hidden', !connected);
    if (connected) {
      $('connected-user').textContent = s.username || '?';
      $('connected-url').textContent = s.vaultUrl;
      const n = (s.shops || []).length;
      $('shops-info').textContent = s.shopsUpdatedAt
        ? n + ' shop(s) with vouchers · updated ' + new Date(s.shopsUpdatedAt).toLocaleString()
        : 'Shop list not downloaded yet.';
      urlInput.value = s.vaultUrl;
      $('oneclick-url').value = s.vaultUrl;
      updateTokenLink();
    }
  }

  $('oneclick-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    let vaultUrl;
    try {
      vaultUrl = VaultApi.normaliseVaultUrl($('oneclick-url').value);
    } catch (err) {
      showStatus('error', err.message);
      return;
    }
    // Ask first, directly inside the click, so the browser shows the prompt.
    const granted = await requestVaultPermission(vaultUrl);
    if (!granted) {
      showStatus('error', 'Permission was not granted, so the extension cannot reach your vault.');
      return;
    }
    const result = await chrome.runtime.sendMessage({ type: 'prepareConnect', vaultUrl: vaultUrl });
    if (result && result.ok) showStatus('info', 'Press "Connect" on the VoucherVault tab that just opened.');
    else showStatus('error', (result && result.reason) || 'Could not start one-click connect.');
  });

  chrome.storage.onChanged.addListener((changes, area) => {
    if (area === 'local' && changes.token) render();
  });

  $('test-btn').addEventListener('click', () => testConnection(false));
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    testConnection(true);
  });
  urlInput.addEventListener('input', updateTokenLink);

  $('refresh-btn').addEventListener('click', async () => {
    const result = await chrome.runtime.sendMessage({ type: 'refresh' });
    await render();
    if (result && result.ok) showStatus('ok', 'Shop list updated.');
    else if (result && result.reason === 'unauthorised') {
      await render();
      showStatus('error', 'Disconnected: the token was revoked or has expired.');
    } else showStatus('error', 'Could not refresh: ' + ((result && result.reason) || 'unknown error'));
  });

  $('disconnect-btn').addEventListener('click', async () => {
    await chrome.runtime.sendMessage({ type: 'disconnect' });
    await render();
    showStatus('info', 'Disconnected. The token was removed from this browser.');
  });

  render();
})();
