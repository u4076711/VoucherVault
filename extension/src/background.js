/*
 * Background service worker.
 *
 * - Downloads the user's shop list when connected and every few hours.
 * - On every tab change, matches the tab's site locally and shows a badge
 *   with the number of vouchers. The tab URL never leaves the browser.
 */
importScripts('lib/shopMatch.js', 'lib/api.js', 'lib/storage.js');

const REFRESH_ALARM = 'refresh-shops';
const REFRESH_MINUTES = 180;
const BADGE_COLOUR = '#4154f1';

async function getClient() {
  const s = await VVStorage.get();
  if (!s.vaultUrl || !s.token) return null;
  return new VaultApi.Client(s.vaultUrl, s.token);
}

async function disconnect() {
  await VVStorage.clear();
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
  };
  const handler = handlers[message && message.type];
  if (!handler) return false;
  handler().then(sendResponse, (e) => sendResponse({ ok: false, reason: e.message }));
  return true; // keep the channel open for the async response
});
