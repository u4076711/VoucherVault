/*
 * Shop matching for the VoucherVault browser extension.
 *
 * Turns the URL of the current tab into a "shop key" and finds the user's
 * shops (downloaded from /api/v1/shops) that belong to it. Everything runs
 * locally in the browser: the visited URL is never sent to the server.
 *
 * Matching order for each shop:
 *   1. the voucher's website field      (method "website")
 *   2. the logo_slug domain             (method "logo")
 *   3. a fuzzy issuer-name score        (method "issuer"), only for shops
 *      without a known domain, and only above FUZZY_THRESHOLD
 *
 * Works as a classic script (service worker importScripts / popup <script>)
 * and as a CommonJS module (Jest).
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  } else {
    root.ShopMatch = api;
  }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  const FUZZY_THRESHOLD = 0.88;

  // Two-part public suffixes we need to understand (country second-level domains).
  const MULTI_PART_SUFFIXES = new Set([
    'co.uk', 'org.uk', 'me.uk', 'ltd.uk', 'plc.uk', 'ac.uk', 'gov.uk',
    'com.au', 'net.au', 'org.au', 'co.nz', 'org.nz', 'co.jp', 'ne.jp', 'or.jp',
    'co.in', 'net.in', 'org.in', 'com.br', 'com.mx', 'com.ar', 'com.tr', 'com.sg',
    'com.my', 'com.hk', 'com.tw', 'com.cn', 'com.np', 'co.za', 'co.kr', 'co.il',
    'com.pl', 'com.es', 'com.pt', 'com.ph', 'com.vn', 'com.eg', 'com.sa', 'co.id', 'co.th',
  ]);

  // Suffixes a shop may use for its national sites. A shop name on one of these
  // counts as the same shop (amazon.co.uk = amazon.de = amazon.com). Cheap
  // generic suffixes (.xyz, .shop, .top, ...) are deliberately not listed, so
  // "amazon.xyz" never matches Amazon unless the voucher itself says so.
  const RETAIL_SUFFIXES = new Set([
    'com', 'net', 'org', 'eu', 'co', 'io',
    'uk', 'co.uk', 'org.uk', 'ie', 'de', 'at', 'ch', 'fr', 'be', 'nl', 'lu', 'it', 'es', 'pt',
    'se', 'no', 'dk', 'fi', 'is', 'pl', 'cz', 'sk', 'hu', 'ro', 'bg', 'gr', 'hr', 'si',
    'us', 'ca', 'mx', 'com.mx', 'br', 'com.br', 'ar', 'com.ar', 'cl',
    'au', 'com.au', 'nz', 'co.nz', 'jp', 'co.jp', 'in', 'co.in', 'sg', 'com.sg',
    'hk', 'com.hk', 'cn', 'com.cn', 'tw', 'com.tw', 'kr', 'co.kr', 'my', 'com.my',
    'ae', 'sa', 'com.sa', 'tr', 'com.tr', 'za', 'co.za', 'np', 'com.np', 'il', 'co.il',
    'pk', 'ph', 'com.ph', 'th', 'co.th', 'id', 'co.id', 'vn', 'com.vn', 'eg', 'com.eg',
  ]);

  // Words that don't help identify a shop in an issuer name.
  const ISSUER_STOP_WORDS = new Set([
    'ltd', 'limited', 'plc', 'inc', 'llc', 'gmbh', 'ag', 'sa', 'bv', 'co', 'company', 'corp',
    'the', 'uk', 'online', 'store', 'stores', 'shop', 'gift', 'giftcard', 'card', 'cards',
    'voucher', 'vouchers', 'egift', 'ecard', 'coupon', 'www', 'com',
  ]);

  function hostFromUrl(url) {
    let parsed;
    try {
      parsed = new URL(url);
    } catch (e) {
      return null;
    }
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      return null;
    }
    return parsed.hostname.toLowerCase().replace(/\.$/, '') || null;
  }

  function isIpAddress(host) {
    return /^\d{1,3}(\.\d{1,3}){3}$/.test(host) || host.includes(':');
  }

  /*
   * Split a host name into { name, suffix, registrable }.
   * "smile.amazon.co.uk" -> { name: "amazon", suffix: "co.uk", registrable: "amazon.co.uk" }
   */
  function splitDomain(host) {
    if (!host) return null;
    host = String(host).toLowerCase().trim().replace(/^\.+|\.+$/g, '');
    if (host.startsWith('www.')) host = host.slice(4);
    if (!host || isIpAddress(host)) return null;
    const labels = host.split('.');
    if (labels.length < 2 || labels.some(function (l) { return !l; })) return null;

    const lastTwo = labels.slice(-2).join('.');
    const suffixLength = MULTI_PART_SUFFIXES.has(lastTwo) ? 2 : 1;
    if (labels.length <= suffixLength) return null;

    const suffix = labels.slice(-suffixLength).join('.');
    const name = labels[labels.length - suffixLength - 1];
    return { name: name, suffix: suffix, registrable: name + '.' + suffix };
  }

  /* Domain-like value stored on a voucher (website or logo_slug) -> parts, or null. */
  function splitStoredDomain(value) {
    if (!value) return null;
    let text = String(value).trim().toLowerCase();
    if (text.includes('://')) {
      const host = hostFromUrl(text);
      return host ? splitDomain(host) : null;
    }
    text = text.split('/')[0].split('?')[0].split(':')[0];
    return splitDomain(text);
  }

  /* True when two domains belong to the same shop. */
  function sameShopDomain(page, stored) {
    if (!page || !stored) return false;
    if (page.name !== stored.name) return false;
    if (page.suffix === stored.suffix) return true;
    return RETAIL_SUFFIXES.has(page.suffix) && RETAIL_SUFFIXES.has(stored.suffix);
  }

  function normaliseIssuer(issuer) {
    if (!issuer) return '';
    const words = String(issuer)
      .toLowerCase()
      .normalize('NFKD').replace(/[̀-ͯ]/g, '')
      .replace(/&/g, ' and ')
      .replace(/\.(com|co\.uk|de|fr|net|org)\b/g, ' ')
      .split(/[^a-z0-9]+/)
      .filter(function (w) { return w && !ISSUER_STOP_WORDS.has(w); });
    return words.join('');
  }

  function levenshtein(a, b) {
    if (a === b) return 0;
    if (!a.length) return b.length;
    if (!b.length) return a.length;
    let prev = new Array(b.length + 1);
    for (let j = 0; j <= b.length; j++) prev[j] = j;
    for (let i = 1; i <= a.length; i++) {
      const cur = [i];
      for (let j = 1; j <= b.length; j++) {
        const cost = a[i - 1] === b[j - 1] ? 0 : 1;
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
      }
      prev = cur;
    }
    return prev[b.length];
  }

  /* Similarity between 0 and 1 of a page's shop name and an issuer name. */
  function issuerScore(pageName, issuer) {
    const key = String(pageName || '').replace(/-/g, '');
    const normalised = normaliseIssuer(issuer);
    if (!key || !normalised) return 0;
    if (key === normalised) return 1;
    // Very short names are too risky to match fuzzily.
    if (Math.min(key.length, normalised.length) < 4) return 0;
    const distance = levenshtein(key, normalised);
    return 1 - distance / Math.max(key.length, normalised.length);
  }

  /*
   * Match one shop entry ({issuer, website, logo_slug, count}) against the
   * page's domain parts. Returns { method, score } or null.
   */
  function matchShop(page, shop) {
    const website = splitStoredDomain(shop.website);
    if (website && sameShopDomain(page, website)) {
      return { method: 'website', score: 1 };
    }
    const logo = splitStoredDomain(shop.logo_slug);
    if (logo && sameShopDomain(page, logo)) {
      return { method: 'logo', score: 1 };
    }
    if (website || logo) {
      // The shop's real domain is known and it isn't this site.
      return null;
    }
    if (!RETAIL_SUFFIXES.has(page.suffix)) {
      return null;
    }
    const score = issuerScore(page.name, shop.issuer);
    return score >= FUZZY_THRESHOLD ? { method: 'issuer', score: score } : null;
  }

  /*
   * Main entry point.
   * matchUrl("https://www.amazon.de/x", shops) ->
   *   { host, shopKey: "amazon", matches: [{shop, method, score}], count }
   */
  function matchUrl(url, shops) {
    const host = hostFromUrl(url);
    const page = host ? splitDomain(host) : null;
    const empty = { host: host, shopKey: null, matches: [], count: 0 };
    if (!page) return empty;

    const matches = [];
    (shops || []).forEach(function (shop) {
      const result = matchShop(page, shop);
      if (result) {
        matches.push({ shop: shop, method: result.method, score: result.score });
      }
    });
    matches.sort(function (a, b) { return b.score - a.score; });
    const count = matches.reduce(function (sum, m) { return sum + (Number(m.shop.count) || 0); }, 0);
    return { host: host, shopKey: page.name, matches: matches, count: count };
  }

  return {
    FUZZY_THRESHOLD: FUZZY_THRESHOLD,
    hostFromUrl: hostFromUrl,
    splitDomain: splitDomain,
    splitStoredDomain: splitStoredDomain,
    sameShopDomain: sameShopDomain,
    normaliseIssuer: normaliseIssuer,
    levenshtein: levenshtein,
    issuerScore: issuerScore,
    matchShop: matchShop,
    matchUrl: matchUrl,
  };
});
