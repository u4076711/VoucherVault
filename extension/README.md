# VoucherVault browser extension

Shows your VoucherVault vouchers on the shop website you are visiting.

## Install (unpacked)

Build the browser packages first:

```bash
cd extension
npm run build        # creates dist/chrome and dist/firefox
```

**Chrome / Edge / Brave**
1. Open `chrome://extensions` (or `edge://extensions`).
2. Turn on **Developer mode**.
3. Click **Load unpacked** and choose `extension/dist/chrome`.
   During development you can also load `extension/src` directly.

**Firefox (128 or newer)**
1. Open `about:debugging#/runtime/this-firefox`.
2. Click **Load Temporary Add-on…** and choose `extension/dist/firefox/manifest.json`.
3. Temporary add-ons are removed when Firefox restarts.

After installing, the setup page opens. Use **Connect with one click** or paste
a token from **Account → API Tokens** in VoucherVault.

### Chrome vs Firefox differences handled by the build

| | Chrome | Firefox |
|-|--------|---------|
| Background | `service_worker` that calls `importScripts` | `background.scripts` list (event page) |
| Add-on id | not needed | `browser_specific_settings.gecko.id` |
| API namespace | `chrome.*` | `browser.*`; `lib/browser-shim.js` maps it to `chrome` |
| Sender origin in messages | `sender.origin` | `sender.url` (used as a fallback) |

## Development

```bash
cd extension
npm install
npm test           # Jest unit tests
npm run evaluate   # precision and recall of shop matching on the labelled URL set
npm run build      # Chrome and Firefox packages in dist/
```

## Shop matching (`src/lib/shopMatch.js`)

The extension downloads the list of your shops from `/api/v1/shops` and
matches the current tab **locally**. The URL you are visiting is never sent to
VoucherVault.

1. The page host is reduced to its shop name: `smile.amazon.co.uk` becomes `amazon`
   (with suffix `co.uk`).
2. A shop matches when, in this order:
   1. its `website` has the same name and the suffix is identical or both are
      national retail suffixes (`amazon.de` = `amazon.co.uk`);
   2. the same check passes for its `logo_slug` domain;
   3. it has **no** known domain and the normalised issuer name scores
      at least 0.88 against the page's shop name (Levenshtein similarity).
3. Look-alike domains (`amazonia-travel.com`, `amazon.co.uk.secure-login.net`,
   `amazon.xyz`) do not match.

## Permissions and security

| Permission | Why it is needed |
|------------|------------------|
| `storage` | Keeps the vault address, your token and the shop list in extension storage (`chrome.storage.local`). Web pages cannot read it. |
| `tabs` | Reads the address of the active tab so it can be matched against your shops **locally** for the badge. The address is never sent anywhere. |
| `alarms` | Refreshes the shop list every 3 hours. |
| `scripting` | Registers the one-click connect helper, only on your own vault's *Connect browser extension* page, and only while you are connecting. |
| Optional host permission for **your vault only** | Requested on the setup page (`https://your-vault/*`). There are no broad host permissions and no content scripts on shop websites. |

Other safeguards:

* **Strict CSP** for extension pages: `script-src 'self'; object-src 'none'; base-uri 'none'`. No inline scripts and no remote code.
* **Disconnect** removes the token, the shop list and any pending one-click state.
  A `401` from the API (revoked or expired token) does the same automatically.
* **Server side:**
  * tokens are stored as SHA-256 hashes;
  * each token is limited to `API_RATE_LIMIT_PER_MINUTE` requests (default 60), after which the API returns `429` with `Retry-After`;
  * the last-used time and IP are shown on the API Tokens page, so you can spot misuse and revoke a token.
* **Rate-limit counting:** the limit uses Django's default cache. If you run several web server processes, configure a shared
  cache (e.g. Redis) so they all count against the same limit.
