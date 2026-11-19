# VoucherVault browser extension

Shows your VoucherVault vouchers on the shop website you are visiting.

## Development

```bash
cd extension
npm install
npm test           # Jest unit tests
npm run evaluate   # precision and recall of shop matching on the labelled URL set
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
