/*
 * Background service worker.
 *
 * - Downloads the user's shop list when connected and every few hours.
 * - On every tab change, matches the tab's site locally and shows a badge
 *   with the number of vouchers. The tab URL never leaves the browser.
 */
// Chrome runs this as a service worker and loads the libraries here. Firefox
// runs it as an event page and loads them from the manifest's background.scripts.
if (typeof importScripts === 'function' && typeof ShopMatch === 'undefined') {
  importScripts('lib/browser-shim.js', 'lib/shopMatch.js', 'lib/api.js', 'lib/storage.js');
}

const REFRESH_ALARM = 'refresh-shops';
const REFRESH_MINUTES = 180;
const BADGE_COLOUR = '#4154f1';
const BRIDGE_SCRIPT_ID = 'vv-connect-bridge';

async function getClient() {
  const s = await VVStorage.get();
  if (!s.vaultUrl || !s.token) return null;
  return new VaultApi.Client(s.vaultUrl, s.token);
}

async function disconnect() {
  // Remove the token and every cached shop name from this browser.
  await VVStorage.clear();
  await chrome.storage.session.clear();
  try {
    await chrome.scripting.unregisterContentScripts({ ids: [BRIDGE_SCRIPT_ID] });
  } catch (e) { /* not registered */ }
  await clearAllBadges();
}

async function refreshShops() {
  const client = await getClient();
  if (!client) return { ok: false, reason: 'not-connected' };
  try {
    const shops = await client.shops();
    await VVStorage.set({ shops: shops, shopsUpdatedAt: Date.now() });
    await updateActiveTabBadge();
    return { ok: true, count: shops.length };
  } catch (e) {
    if (e.status === 401) {
      await disconnect();
      return { ok: false, reason: 'unauthorised' };
    }
    if (e.status === 429) {
      return { ok: false, reason: 'rate-limited' };
    }
    return { ok: false, reason: e.message };
  }
}

async function matchForUrl(url) {
  const s = await VVStorage.get();
  if (!s.token || !url) return ShopMatch.matchUrl('', []);
  return ShopMatch.matchUrl(url, s.shops || []);
}

async function setBadge(tabId, count) {
  const text = count > 0 ? String(count > 99 ? '99+' : count) : '';
  await chrome.action.setBadgeText({ tabId: tabId, text: text });
  if (text) {
    await chrome.action.setBadgeBackgroundColor({ tabId: tabId, color: BADGE_COLOUR });
    await chrome.action.setTitle({ tabId: tabId, title: 'VoucherVault: ' + count + ' voucher(s) for this shop' });
  } else {
    await chrome.action.setTitle({ tabId: tabId, title: 'VoucherVault' });
  }
}

async function updateBadge(tabId, url) {
  try {
    const result = await matchForUrl(url);
    await setBadge(tabId, result.count);
  } catch (e) {
    // The tab may have closed while we were matching.
  }
}

async function updateActiveTabBadge() {
  const tabs = await chrome.tabs.query({ active: true });
  await Promise.all(tabs.map((t) => updateBadge(t.id, t.url)));
}

async function clearAllBadges() {
  const tabs = await chrome.tabs.query({});
  await Promise.all(tabs.map((t) => chrome.action.setBadgeText({ tabId: t.id, text: '' }).catch(() => {})));
}

/*
 * One-click connect: register the bridge content script for the vault the
 * user approved, then open the vault's "Connect browser extension" page.
 */
async function prepareConnect(vaultUrl) {
  const origin = VaultApi.normaliseVaultUrl(vaultUrl);
  const pattern = VaultApi.originPattern(origin);
  const allowed = await chrome.permissions.contains({ origins: [pattern] });
  if (!allowed) return { ok: false, reason: 'Permission for ' + origin + ' was not granted.' };

  try {
    await chrome.scripting.unregisterContentScripts({ ids: [BRIDGE_SCRIPT_ID] });
  } catch (e) { /* not registered yet */ }
  await chrome.scripting.registerContentScripts([{
    id: BRIDGE_SCRIPT_ID,
    matches: [origin + '/*/user/connect-extension*', origin + '/user/connect-extension*'],
    js: ['connect-bridge.js'],
    runAt: 'document_start',
    persistAcrossSessions: false,
  }]);
  await chrome.storage.session.set({ pendingVaultUrl: origin });
  await chrome.tabs.create({ url: origin + '/user/connect-extension' });
  return { ok: true };
}

async function bridgeConnect(token, sender) {
  const { pendingVaultUrl } = await chrome.storage.session.get('pendingVaultUrl');
  const senderOrigin = sender.origin || (sender.url ? new URL(sender.url).origin : null);
  // Only accept tokens from the exact vault the user chose on the setup page.
  if (!pendingVaultUrl || senderOrigin !== pendingVaultUrl) {
    return { ok: false, reason: 'This page is not the vault you chose in the extension.' };
  }
  try {
    const me = await new VaultApi.Client(pendingVaultUrl, token).me();
    await VVStorage.set({ vaultUrl: pendingVaultUrl, token: token, username: me.username, shops: [], shopsUpdatedAt: null });
    await chrome.storage.session.remove('pendingVaultUrl');
    try {
      await chrome.scripting.unregisterContentScripts({ ids: [BRIDGE_SCRIPT_ID] });
    } catch (e) { /* already gone */ }
    await refreshShops();
    return { ok: true, username: me.username };
  } catch (e) {
    return { ok: false, reason: e.message };
  }
}

chrome.runtime.onInstalled.addListener(async (details) => {
  chrome.alarms.create(REFRESH_ALARM, { periodInMinutes: REFRESH_MINUTES });
  if (details.reason === 'install' && !(await VVStorage.isConnected())) {
    chrome.runtime.openOptionsPage();
  }
});

chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create(REFRESH_ALARM, { periodInMinutes: REFRESH_MINUTES });
  refreshShops();
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === REFRESH_ALARM) refreshShops();
});

chrome.tabs.onActivated.addListener(async ({ tabId }) => {
  try {
    const tab = await chrome.tabs.get(tabId);
    updateBadge(tabId, tab.url);
  } catch (e) { /* tab closed */ }
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.url || changeInfo.status === 'complete') {
    updateBadge(tabId, tab.url);
  }
});

// Messages from the setup page and popup (same extension only).
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (sender.id !== chrome.runtime.id) return false;
  const handlers = {
    connected: () => refreshShops(),
    refresh: () => refreshShops(),
    disconnect: () => disconnect().then(() => ({ ok: true })),
    matchUrl: () => matchForUrl(message.url),
    syncBadge: () => updateActiveTabBadge().then(() => ({ ok: true })),
    prepareConnect: () => prepareConnect(message.vaultUrl),
    bridgeConnect: () => bridgeConnect(message.token, sender),
  };
  const handler = handlers[message && message.type];
  if (!handler) return false;
  handler().then(sendResponse, (e) => sendResponse({ ok: false, reason: e.message }));
  return true; // keep the channel open for the async response
});
