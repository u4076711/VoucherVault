/*
 * Content script for one-click connect.
 *
 * Registered only for the vault address the user approved on the setup page.
 * It relays the token from the vault's "Connect browser extension" page to
 * the background worker. Messages from other windows or origins are ignored.
 */
(function () {
  'use strict';
  const ORIGIN = window.location.origin;

  function reply(data) {
    window.postMessage(data, ORIGIN);
  }

  window.addEventListener('message', (event) => {
    if (event.source !== window || event.origin !== ORIGIN || !event.data) return;
    const data = event.data;

    if (data.type === 'vv-extension-ping') {
      reply({ type: 'vv-extension-ready' });
    } else if (data.type === 'vv-connect' && typeof data.token === 'string') {
      chrome.runtime.sendMessage({ type: 'bridgeConnect', token: data.token }).then(
        (result) => reply({ type: 'vv-connect-result', ok: Boolean(result && result.ok), error: result && result.reason }),
        () => reply({ type: 'vv-connect-result', ok: false, error: 'The extension did not respond.' }),
      );
    }
  });

  // Announce ourselves in case the page loaded before this script.
  reply({ type: 'vv-extension-ready' });
})();
