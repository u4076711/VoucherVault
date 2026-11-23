/* Popup: list the vouchers for the current shop, copy codes and record spend. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const STATES = ['state-loading', 'state-setup', 'state-disconnected', 'state-empty', 'state-error'];
  let client = null;
  let settings = {};
  let forceNextRefresh = false;

  // Messaging a Manifest V3 service worker can reject while it is asleep;
  // the popup must not depend on it, so every send is best-effort.
  async function safeSend(message) {
    try { return await chrome.runtime.sendMessage(message); }
    catch (e) { return null; }
  }

  function show(stateId) {
    STATES.forEach((id) => $(id).classList.toggle('hidden', id !== stateId));
    $('items').classList.toggle('hidden', stateId !== 'items');
  }

  function openSetup() {
    chrome.runtime.openOptionsPage();
    window.close();
  }

  function setAccountLine(text) {
    $('account').textContent = text || '';
    $('account').classList.toggle('hidden', !text);
    $('header-refresh').classList.toggle('hidden', !text);
  }

  async function handleUnauthorised() {
    await safeSend({ type: 'disconnect' });
    client = null;
    settings = {};
    setAccountLine('');
    $('shop-name').textContent = '';
    show('state-disconnected');
  }

  function itemStatus(li, kind, text) {
    const box = li.querySelector('.item-status');
    box.className = 'status item-status show ' + kind;
    box.textContent = text;
  }

  async function loadDetail(item) {
    if (!item._detail) item._detail = await client.item(item.id);
    return item._detail;
  }

  async function withErrors(li, fn) {
    try {
      await fn();
    } catch (e) {
      if (e.status === 401) return handleUnauthorised();
      itemStatus(li, 'error', e.message || 'Something went wrong.');
    }
  }

  function renderItem(item) {
    const li = $('item-template').content.firstElementChild.cloneNode(true);
    li.querySelector('.item-name').textContent = item.name;
    li.querySelector('.item-value').textContent = VVFormat.formatValue(item);
    li.querySelector('.item-issuer').textContent = item.issuer;
    const expiry = li.querySelector('.item-expiry');
    expiry.textContent = VVFormat.expiryText(item.expiry_date);
    expiry.classList.toggle('soon', VVFormat.isExpiringSoon(item.expiry_date));
    li.querySelector('.shared').classList.toggle('hidden', !item.shared_with_me);

    const canSpend = item.is_owner && item.value_type === 'money';
    const spendBtn = li.querySelector('.spend-btn');
    spendBtn.classList.toggle('hidden', !canSpend);

    li.querySelector('.copy-btn').addEventListener('click', () => withErrors(li, async () => {
      const detail = await loadDetail(item);
      await navigator.clipboard.writeText(detail.redeem_code);
      itemStatus(li, 'ok', detail.pin ? 'Code copied. PIN: ' + detail.pin : 'Code copied.');
    }));

    li.querySelector('.show-btn').addEventListener('click', () => withErrors(li, async () => {
      const panel = li.querySelector('.code-panel');
      if (!panel.classList.contains('hidden')) {
        panel.classList.add('hidden');
        return;
      }
      const detail = await loadDetail(item);
      const img = li.querySelector('.code-image');
      if (detail.code_image_base64) {
        img.src = 'data:image/png;base64,' + detail.code_image_base64;
        img.classList.remove('hidden');
      } else {
        img.classList.add('hidden');
      }
      li.querySelector('.code-text').textContent = detail.redeem_code + (detail.pin ? '  ·  PIN ' + detail.pin : '');
      panel.classList.remove('hidden');
    }));

    const form = li.querySelector('.spend-form');
    const amountInput = li.querySelector('.spend-amount');
    spendBtn.addEventListener('click', () => {
      form.classList.toggle('hidden');
      if (!form.classList.contains('hidden')) amountInput.focus();
    });
    li.querySelector('.cancel-btn').addEventListener('click', () => {
      form.classList.add('hidden');
      const confirmBtn = li.querySelector('.confirm-btn');
      delete confirmBtn.dataset.pending;
      confirmBtn.textContent = 'Confirm';
    });

    form.addEventListener('submit', (event) => {
      event.preventDefault();
      withErrors(li, async () => {
        let amount;
        try {
          amount = VVFormat.parseAmount(amountInput.value);
        } catch (e) {
          itemStatus(li, 'error', e.message);
          return;
        }
        const confirmBtn = li.querySelector('.confirm-btn');
        // Two-step confirm inside the popup: the first press asks, the second records.
        if (confirmBtn.dataset.pending !== amount) {
          confirmBtn.dataset.pending = amount;
          confirmBtn.textContent = 'Record ' + VVFormat.formatMoney(amount, item.currency) + '?';
          itemStatus(li, 'info', 'Press again to confirm. This updates the balance in VoucherVault.');
          return;
        }
        delete confirmBtn.dataset.pending;
        confirmBtn.textContent = 'Confirm';
        confirmBtn.disabled = true;
        try {
          const result = await client.spend(item.id, amount);
          item.balance = result.balance;
          item._detail = null;
          li.querySelector('.item-value').textContent = VVFormat.formatValue(item);
          form.classList.add('hidden');
          amountInput.value = '';
          itemStatus(li, 'ok', 'Recorded. New balance ' + VVFormat.formatMoney(result.balance, result.currency) +
            (result.is_used ? ' (now marked as used).' : '.'));
        } catch (e) {
          if (e.status === 409 && e.body && e.body.balance !== undefined) {
            item.balance = e.body.balance;
            li.querySelector('.item-value').textContent = VVFormat.formatValue(item);
            itemStatus(li, 'error', 'Balance is now ' + VVFormat.formatMoney(e.body.balance, e.body.currency || item.currency) +
              '. Enter a smaller amount.');
          } else {
            throw e;
          }
        } finally {
          confirmBtn.disabled = false;
        }
      });
    });

    return li;
  }

  async function load() {
    show('state-loading');
    settings = await VVStorage.get();
    if (!settings.vaultUrl || !settings.token) {
      setAccountLine('');
      show('state-setup');
      return;
    }
    client = new VaultApi.Client(settings.vaultUrl, settings.token);

    // Refresh the shop list straight from the vault so newly added vouchers appear.
    // Done in the popup itself (not via the background worker) so it still works
    // when the Manifest V3 service worker is asleep. Forced on manual refresh;
    // otherwise only when the cached list is stale.
    const stale = !settings.shopsUpdatedAt || Date.now() - settings.shopsUpdatedAt > 60 * 1000;
    if (forceNextRefresh || stale) {
      forceNextRefresh = false;
      try {
        const shops = await client.shops();
        settings.shops = shops;
        settings.shopsUpdatedAt = Date.now();
        await VVStorage.set({ shops: shops, shopsUpdatedAt: settings.shopsUpdatedAt });
        safeSend({ type: 'syncBadge' }); // best-effort: let the worker repaint the badge
      } catch (e) {
        if (e.status === 401) return handleUnauthorised();
        // Network error or rate limit: carry on with the cached shop list.
      }
    }
    setAccountLine('Signed in as ' + (settings.username || '?') + ' · ' +
      (settings.shops || []).length + ' shop(s) with vouchers');

    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    const match = ShopMatch.matchUrl((tab && tab.url) || '', settings.shops || []);
    $('shop-name').textContent = match && match.shopKey ? '· ' + match.shopKey : '';

    if (!match || !match.matches || !match.matches.length) {
      $('empty-detail').textContent = match && match.shopKey
        ? 'You have no active vouchers that match ' + match.host + '.'
        : 'Open a shop website to see matching vouchers.';
      show('state-empty');
      return;
    }

    try {
      const lists = await Promise.all(match.matches.map((m) => client.items(m.shop.issuer)));
      const items = VVFormat.uniqueItems(lists);
      if (!items.length) {
        show('state-empty');
        return;
      }
      const list = $('items');
      list.replaceChildren(...items.map(renderItem));
      show('items');
    } catch (e) {
      if (e.status === 401) return handleUnauthorised();
      $('error-text').textContent = e.message;
      show('state-error');
    }
  }

  $('setup-btn').addEventListener('click', openSetup);
  $('reconnect-btn').addEventListener('click', openSetup);
  $('retry-btn').addEventListener('click', load);
  const forceRefresh = () => {
    forceNextRefresh = true;
    load();
  };
  $('refresh-btn').addEventListener('click', forceRefresh);
  $('header-refresh').addEventListener('click', forceRefresh);
  $('open-vault').addEventListener('click', async (e) => {
    e.preventDefault();
    const s = await VVStorage.get();
    if (s.vaultUrl) chrome.tabs.create({ url: s.vaultUrl + '/' });
    else openSetup();
  });

  load();
})();
